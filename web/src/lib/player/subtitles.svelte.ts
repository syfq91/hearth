/**
 * Subtitle Subsystem Controller.
 *
 * Coordinates:
 * 1. WebAssembly client-side ASS/SSA subtitle rendering using JASSUB.
 * 2. Dynamic container font attachment feeding (MediaAttachments).
 * 3. User sync calibration applied to whichever renderer is active.
 * 4. Zero-reload track switching between external WebVTT and ASS subtitles.
 * 5. Crash reporting for laddered fallback to server burn-in.
 */

import type JASSUB from 'jassub';
import { logger } from '../logger.ts';
import { toAss } from '../video-subtitles.ts';

/**
 * A valid, empty ASS document used to let libass finish initialising (including
 * the container font catalog) while the real track is still downloading.
 */
const EMPTY_ASS = [
	'[Script Info]',
	'ScriptType: v4.00+',
	'',
	'[V4+ Styles]',
	'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding',
	'Style: Default,Liberation Sans,20,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,2,2,10,10,10,1',
	'',
	'[Events]',
	'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text'
].join('\n');

export interface SubtitleTrackItem {
	id: string;
	url: string;
	format?: string | null;
	language?: string | null;
	label?: string | null;
	/** True when cues already carry container PTS (e.g. embedded tracks extracted with -copyts). */
	isContainerAligned?: boolean;
}

export interface SubtitleManagerOptions {
	video: HTMLVideoElement;
	onCrash?: (error: unknown) => void;
}

/**
 * Wait for an initial subtitle load to finish before starting playback,
 * bounded so a stalled subtitle or font request cannot block video start forever.
 */
export async function waitForInitialSubtitles(
	promise: Promise<void>,
	timeoutMs = 10_000
): Promise<void> {
	let timer: ReturnType<typeof setTimeout> | null = null;
	const timeout = new Promise<void>((resolve) => {
		timer = setTimeout(resolve, timeoutMs);
	});
	try {
		await Promise.race([promise.catch(() => {}), timeout]);
	} finally {
		if (timer !== null) clearTimeout(timer);
	}
}

export class SubtitleManager {
	private video: HTMLVideoElement;
	private jassubInstance: JASSUB | null = null;
	private activeTrackElement: HTMLTrackElement | null = null;
	private onCrash?: (error: unknown) => void;
	/** Bumped on every mount/clear so a superseded async load cannot mount. */
	private loadGeneration = 0;
	/** Serializes mounts and clears so only one track is ever attached. */
	private switchChain: Promise<void> = Promise.resolve();
	/** The mounted track, kept so an offset change can remount a native track. */
	private activeTrack: SubtitleTrackItem | null = null;
	private activeFontUrls: string[] = [];
	private offsetRemountTimer: ReturnType<typeof setTimeout> | null = null;
	/** Offset (seconds) between the element timeline and content zero. */
	private timelineOffsetSeconds = 0;
	/** Container presentation start PTS (seconds) baked into extracted cues. */
	private containerStartSeconds = 0;
	/** Shift (seconds) baked into the currently mounted native track's cues. */
	private appliedNativeShiftSeconds = 0;
	private originalCueTimes = new WeakMap<TextTrackCue, { start: number; end: number }>();
	private originalCueLines = new WeakMap<
		TextTrackCue,
		{ line: number | 'auto'; snapToLines: boolean; lineAlign?: 'start' | 'center' | 'end' }
	>();
	private chromeVisible = false;
	private bottomOffset: number | null = null;
	private fetchAbortController: AbortController | null = null;

	public activeTrackId = $state<string | null>(null);
	public isAss = $state(false);
	public isLoading = $state(false);
	public userOffsetSeconds = $state(0);

	constructor(options: SubtitleManagerOptions) {
		this.video = options.video;
		this.onCrash = options.onCrash;
	}

	/**
	 * Set both timeline origins (in seconds).
	 *
	 * ``timelineOffsetSeconds`` shifts the element's ``currentTime`` away from
	 * content zero (direct play reports raw container PTS). ``containerStartSeconds``
	 * is the container start PTS already baked into cues extracted with
	 * ``-copyts``. The cue shift is the difference: an element that starts at
	 * the container PTS shows container-aligned cues unshifted, while an HLS
	 * element on the 0-based playlist timeline pulls them back by the start PTS.
	 */
	public setTimingOffsets(timelineOffsetSeconds: number, containerStartSeconds: number): void {
		const timeline = Number.isFinite(timelineOffsetSeconds) ? timelineOffsetSeconds : 0;
		const container = Number.isFinite(containerStartSeconds) ? containerStartSeconds : 0;
		if (
			this.timelineOffsetSeconds === timeline &&
			this.containerStartSeconds === container
		) {
			return;
		}
		this.timelineOffsetSeconds = timeline;
		this.containerStartSeconds = container;
		if (this.jassubInstance) {
			this.jassubInstance.timeOffset = this.effectiveJassubOffset();
			this.renderManualFrame(true);
			return;
		}
		if (!this.applyNativeCueShift()) {
			this.scheduleOffsetRemount();
		}
	}

	/** Seconds to add to a cue so it lands on the element's timeline. */
	private cueShiftSeconds(): number {
		const cueOrigin = this.activeTrack?.isContainerAligned ? this.containerStartSeconds : 0;
		return this.timelineOffsetSeconds - cueOrigin;
	}

	/**
	 * JASSUB evaluates cues at ``mediaTime + timeOffset``. Subtracting the cue
	 * shift and ``userOffsetSeconds`` aligns cues with the element timeline and
	 * makes positive user offsets delay subtitles (matching SubtitleSyncControl).
	 */
	private effectiveJassubOffset(): number {
		return -this.cueShiftSeconds() - this.userOffsetSeconds;
	}

	/**
	 * Update user subtitle timing sync offset (in seconds).
	 * Negative values display subtitles earlier; positive values delay them.
	 */
	public setOffset(offsetSeconds: number): void {
		if (this.userOffsetSeconds === offsetSeconds) return;
		this.userOffsetSeconds = offsetSeconds;
		if (this.jassubInstance) {
			this.jassubInstance.timeOffset = this.effectiveJassubOffset();
			this.renderManualFrame(true);
			return;
		}
		// Shift loaded TextTrack cues in-memory for instant feedback without
		// tearing down <track> or re-fetching from the server; fall back to
		// remounting only if cues are not yet accessible.
		if (!this.applyNativeCueShift()) {
			this.scheduleOffsetRemount();
		}
	}

	/** Position default bottom-aligned native cues, or lift above the seekbar when chrome is visible. */
	public setChromeVisible(visible: boolean): void {
		if (this.chromeVisible === visible) return;
		this.chromeVisible = visible;
		this.applyNativeCuePosition();
	}

	/** Set custom bottom margin (% from bottom, or `null` for browser default). */
	public setBottomOffset(offset: number | null): void {
		if (this.bottomOffset === offset) return;
		this.bottomOffset = offset;
		this.applyNativeCuePosition();
	}

	private chromeLine(): number {
		const height = this.video?.clientHeight ?? 0;
		if (height <= 0) return 90;
		const pct = Math.round(100 - (96 / height) * 100);
		return Math.max(82, Math.min(93, pct));
	}

	private applyNativeCuePosition(): void {
		const track = this.activeTrackElement?.track;
		const cues = track?.cues;
		if (!track || !cues || cues.length === 0) return;
		const chromeTargetLine = this.chromeLine();
		let changed = false;
		for (let i = 0; i < cues.length; i++) {
			const cue = cues[i] as TextTrackCue & {
				line?: number | 'auto';
				snapToLines?: boolean;
				lineAlign?: 'start' | 'center' | 'end';
			};
			if (cue.line === undefined || cue.snapToLines === undefined) continue;
			let orig = this.originalCueLines.get(cue);
			if (!orig) {
				orig = {
					line: cue.line,
					snapToLines: cue.snapToLines,
					lineAlign: cue.lineAlign
				};
				this.originalCueLines.set(cue, orig);
			}
			if (orig.line !== 'auto') continue;
			if (this.bottomOffset !== null) {
				const targetLine = 100 - this.bottomOffset;
				cue.snapToLines = false;
				if (cue.lineAlign !== undefined) cue.lineAlign = 'end';
				cue.line = this.chromeVisible ? Math.min(targetLine, chromeTargetLine) : targetLine;
			} else if (this.chromeVisible) {
				cue.snapToLines = false;
				if (cue.lineAlign !== undefined) cue.lineAlign = 'end';
				cue.line = chromeTargetLine;
			} else {
				cue.snapToLines = orig.snapToLines;
				if (cue.lineAlign !== undefined && orig.lineAlign !== undefined) {
					cue.lineAlign = orig.lineAlign;
				}
				cue.line = orig.line;
			}
			changed = true;
		}
		if (changed && track.mode === 'showing' && track.activeCues && track.activeCues.length > 0) {
			track.mode = 'hidden';
			track.mode = 'showing';
		}
	}

	private applyNativeCueShift(): boolean {
		const cues = this.activeTrackElement?.track?.cues;
		if (!cues || cues.length === 0) return false;
		const targetShift = this.cueShiftSeconds() + this.userOffsetSeconds;
		const initialShift = this.appliedNativeShiftSeconds;
		for (let i = 0; i < cues.length; i++) {
			const cue = cues[i];
			let orig = this.originalCueTimes.get(cue);
			if (!orig) {
				orig = {
					start: cue.startTime - initialShift,
					end: cue.endTime - initialShift
				};
				this.originalCueTimes.set(cue, orig);
			}
			const nextStart = Math.max(0, orig.start + targetShift);
			const nextEnd = Math.max(nextStart, orig.end + targetShift);
			cue.startTime = nextStart;
			cue.endTime = nextEnd;
		}
		this.appliedNativeShiftSeconds = targetShift;
		return true;
	}

	private scheduleOffsetRemount(): void {
		const track = this.activeTrack;
		if (!track || this.isAss) return;
		if (this.offsetRemountTimer) clearTimeout(this.offsetRemountTimer);
		this.offsetRemountTimer = setTimeout(() => {
			this.offsetRemountTimer = null;
			if (this.isAss || this.activeTrack?.id !== track.id) return;
			void this.loadTrack(track, this.activeFontUrls);
		}, 200);
	}

	/**
	 * Native cue times are adjusted server-side. Positive ``shift_ms`` moves
	 * cues later, compensating for the element/cue timeline difference and
	 * delaying cues when ``userOffsetSeconds`` is positive.
	 */
	private nativeTrackUrl(track: SubtitleTrackItem): string {
		const cueOrigin = track.isContainerAligned ? this.containerStartSeconds : 0;
		const shiftMs = Math.round(
			(this.timelineOffsetSeconds - cueOrigin + this.userOffsetSeconds) * 1000
		);
		if (shiftMs === 0) return track.url;
		const separator = track.url.includes('?') ? '&' : '?';
		return `${track.url}${separator}shift_ms=${shiftMs}`;
	}

	/**
	 * Load and render a subtitle track without reloading the video stream.
	 *
	 * Calls are serialized and tagged with a generation: a load superseded by a
	 * newer selection or by {@link clearTrack} bails out after every await, so
	 * an overlapping switch cannot leave two tracks mounted.
	 */
	public loadTrack(track: SubtitleTrackItem, fontUrls: string[] = []): Promise<void> {
		if (this.isTrackMounted(track)) return this.switchChain;
		const generation = ++this.loadGeneration;
		this.isLoading = true;
		const run = this.switchChain.then(() => this.mount(track, fontUrls, generation));
		this.switchChain = run.catch(() => {});
		return run;
	}

	/**
	 * True when ``track`` is already rendered with current cue timing.
	 *
	 * A quality change attaches a new adapter to the same `<video>` element, so
	 * remounting an identical track only causes a subtitle gap. Track ids also
	 * stay stable while their tokenized URLs rotate.
	 */
	private isTrackMounted(track: SubtitleTrackItem): boolean {
		const active = this.activeTrack;
		if (!active || active.id !== track.id) return false;
		if ((active.format || '').toLowerCase() !== (track.format || '').toLowerCase()) return false;
		if (Boolean(active.isContainerAligned) !== Boolean(track.isContainerAligned)) return false;
		if (this.jassubInstance) {
			return this.jassubInstance.timeOffset === this.effectiveJassubOffset();
		}
		if (!this.activeTrackElement) return false;
		return this.appliedNativeShiftSeconds === this.cueShiftSeconds() + this.userOffsetSeconds;
	}

	private async mount(
		track: SubtitleTrackItem,
		fontUrls: string[],
		generation: number
	): Promise<void> {
		await this.detach();
		if (generation !== this.loadGeneration) return;
		this.activeTrackId = track.id;
		this.activeTrack = track;
		this.activeFontUrls = fontUrls;

		const format = (track.format || '').toLowerCase();
		if (format === 'ass' || format === 'ssa') {
			try {
				const delimiter = track.url.includes('?') ? '&' : '?';
				const fetchUrl = `${track.url}${delimiter}raw=true`;
				const abortController = new AbortController();
				this.fetchAbortController = abortController;
				// Fetch the document while JASSUB initializes its worker,
				// WebAssembly and font catalog. Waiting for the document first
				// serialized two network/CPU phases and delayed the first cue.
				const trackPromise = fetch(fetchUrl, { signal: abortController.signal }).then(
					async (response) => {
						if (!response.ok) throw new Error(`HTTP ${response.status} fetching subtitles`);
						return response.text();
					}
				);
				void trackPromise.catch(() => {
					/* the awaited path reports a useful error */
				});
				const modulePromise = import('jassub');
				void modulePromise.catch(() => {
					/* the awaited path reports a useful error */
				});

				const { default: JASSUBConstructor } = await modulePromise;
				if (generation !== this.loadGeneration) return;

				this.isAss = true;
				const instance = new JASSUBConstructor({
					video: this.video,
					subContent: EMPTY_ASS,
					fonts: fontUrls,
					timeOffset: this.effectiveJassubOffset(),
					prescaleFactor: 0.8,
					prescaleHeightLimit: 1080,
					maxRenderHeight: 2160,
					libassMemoryLimit: 40,
					libassGlyphLimit: 40
				});

				try {
					const [text] = await Promise.all([trackPromise, instance.ready]);
					if (generation !== this.loadGeneration) {
						void instance.destroy();
						return;
					}
					await instance.renderer.setTrack(toAss(text));
					instance.timeOffset = this.effectiveJassubOffset();
					this.jassubInstance = instance;
					this.renderManualFrame(true);
				} catch (error) {
					void instance.destroy();
					throw error;
				}
			} catch (err) {
				logger.error('SubtitleManager', 'Failed to initialize JASSUB:', err);
				if (generation === this.loadGeneration) {
					await this.detach();
					this.onCrash?.(err);
				}
			} finally {
				if (generation === this.loadGeneration) this.isLoading = false;
			}
			return;
		}

		// WebVTT / native text track
		try {
			const el = document.createElement('track');
			el.kind = 'subtitles';
			el.label = track.label || track.language || 'Subtitles';
			el.srclang = track.language || '';
			this.appliedNativeShiftSeconds = this.cueShiftSeconds() + this.userOffsetSeconds;
			el.src = this.nativeTrackUrl(track);
			el.default = true;
			el.addEventListener?.('load', () => {
				if (this.activeTrackElement === el) {
					this.applyNativeCueShift();
					this.applyNativeCuePosition();
				}
			});

			this.video.appendChild(el);
			el.track.mode = 'showing';
			this.activeTrackElement = el;
		} catch (err) {
			logger.error('SubtitleManager', 'Failed to mount native text track:', err);
		} finally {
			if (generation === this.loadGeneration) this.isLoading = false;
		}
	}

	/**
	 * Clear any currently active JASSUB or native subtitle track.
	 */
	public clearTrack(): Promise<void> {
		++this.loadGeneration;
		this.isLoading = false;
		const run = this.switchChain.then(() => this.detach());
		this.switchChain = run.catch(() => {});
		return run;
	}

	/** Remove whatever is mounted. Callers must be on the switch chain. */
	private async detach(): Promise<void> {
		this.activeTrackId = null;
		this.isAss = false;
		this.activeTrack = null;
		this.activeFontUrls = [];
		if (this.offsetRemountTimer) {
			clearTimeout(this.offsetRemountTimer);
			this.offsetRemountTimer = null;
		}
		if (this.fetchAbortController) {
			this.fetchAbortController.abort();
			this.fetchAbortController = null;
		}
		this.appliedNativeShiftSeconds = 0;

		if (this.activeTrackElement) {
			try {
				this.activeTrackElement.track.mode = 'disabled';
				this.video.removeChild(this.activeTrackElement);
			} catch {
				/* ignore DOM errors */
			}
			this.activeTrackElement = null;
		}

		const inst = this.jassubInstance;
		this.jassubInstance = null;
		if (inst) {
			try {
				await inst.destroy();
			} catch {
				/* ignore destroy errors */
			}
		}
	}

	/**
	 * Request a manual render frame on paused seek / resize.
	 */
	public renderManualFrame(repaint = true): void {
		if (!this.jassubInstance || !this.video) return;
		const curTime = this.video.currentTime;
		const w = this.video.videoWidth || this.video.clientWidth;
		const h = this.video.videoHeight || this.video.clientHeight;
		if (w > 0 && h > 0) {
			void this.jassubInstance.manualRender(
				{
					mediaTime: curTime,
					width: w,
					height: h,
					expectedDisplayTime: performance.now()
				},
				repaint
			);
		}
	}

	/**
	 * Resize the canvas overlay when video container bounds change.
	 */
	public resize(): void {
		if (this.jassubInstance) {
			void this.jassubInstance.resize();
			this.renderManualFrame(true);
		}
	}

	/**
	 * Full cleanup on player unmount.
	 */
	public async destroy(): Promise<void> {
		await this.clearTrack();
	}
}
