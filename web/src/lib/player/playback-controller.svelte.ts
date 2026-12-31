import { api } from '../api/client.ts';
import type { PlaybackInfoRequest, PlaybackInfoResponse } from '../api/types.ts';
import { session } from '../auth.svelte.ts';
import {
	detectBrowserCapabilities,
	getCapabilitiesWithBurnInFallback,
	normalizeVideoCodec,
	suppressVideoCodec
} from '../capabilities.ts';
import { resolveAutoSubtitle } from '../languages.ts';
import { logger } from '../logger.ts';
import { sendStopBeacon } from '../video-resilience.ts';
import { attachmentFontUrls } from '../video-subtitles.ts';
import { DirectPlayAdapter } from './direct-adapter.ts';
import { isCodecFailure } from './fallback.ts';
import type { HlsStreamStats } from './hls-engine.ts';
import type { MediaAdapter, MediaAdapterCallbacks } from './media-adapter.ts';
import { contentDuration, contentTime, mediaDuration } from './seekbar.ts';
import { readStoredSubOffset } from './sub-offset.ts';
import {
	clearStoredSubtitleChoice,
	readStoredSubtitleChoice
} from './subtitle-choice.ts';
import { SubtitleManager, waitForInitialSubtitles } from './subtitles.svelte.ts';

export type QualityLevel = NonNullable<PlaybackInfoRequest['quality']>;

const REPORT_INTERVAL_MS = 10_000;
const INITIAL_SUBTITLE_WAIT_MS = 10_000;
const DEVICE_ID_KEY = 'senjya.device_id';

let fallbackDeviceId: string | null = null;

function getBrowserDeviceId(): string {
	try {
		const existing = window.localStorage.getItem(DEVICE_ID_KEY);
		if (existing) return existing;
		const created =
			typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
				? crypto.randomUUID()
				: `web-${Math.random().toString(36).slice(2, 10)}`;
		window.localStorage.setItem(DEVICE_ID_KEY, created);
		return created;
	} catch {
		if (!fallbackDeviceId) {
			fallbackDeviceId = `web-${Math.random().toString(36).slice(2, 10)}`;
		}
		return fallbackDeviceId;
	}
}

export interface PlaybackControllerOptions {
	itemId: string;
	startAtMs?: number;
	debug?: boolean;
	onEnded?: () => void;
}

export class PlaybackController {
	public itemId: string;
	public startAtMs: number;
	private debug: boolean;
	private onEnded?: () => void;

	private videoEl: HTMLVideoElement | null = null;
	private adapter: MediaAdapter | null = null;
	public subtitleManager = $state<SubtitleManager | null>(null);

	public info = $state<PlaybackInfoResponse | null>(null);
	public loading = $state(true);
	public loadError = $state<string | null>(null);
	public isWaiting = $state(false);
	public isPaused = $state(true);

	public currentTime = $state(0);
	public rawDuration = $state(0);
	public expectedDuration = $state(0);
	public bufferedRanges = $state<{ startPct: number; widthPct: number }[]>([]);

	public volume = $state(1);
	public isMuted = $state(false);
	public playbackRate = $state(1);
	public quality = $state<QualityLevel>('auto');
	public streamStats = $state<HlsStreamStats | null>(null);

	public audioTrackIndex = $state<number | null>(null);
	public subtitleChoice = $state<string>('');
	public currentSubOffset = $state(0);
	public nowMs = $state(Date.now());

	public sessionId: string | null = null;
	public sessionMediaToken: string | null = null;

	private embeddedSubtitleIndex: number | null = null;
	/** True when the choice came from a detail page or the player controls. */
	private subtitleExplicit = false;
	private forceBurnIn = false;
	private resumePositionMs = 0;
	private lastReportWallMs = 0;
	private stoppedSent = false;
	private destroyed = false;
	private startGeneration = 0;
	private triedVttFallbackFor = new Set<string>();

	constructor(options: PlaybackControllerOptions) {
		this.itemId = options.itemId;
		this.startAtMs = options.startAtMs ?? 0;
		this.debug = options.debug ?? false;
		this.onEnded = options.onEnded;
		this.applyStoredSubtitleChoice();
	}

	/** A choice made on the detail page overrides auto-select on first play. */
	private applyStoredSubtitleChoice(): void {
		const stored = readStoredSubtitleChoice(this.itemId);
		this.subtitleExplicit = stored !== null;
		this.subtitleChoice = stored ?? '';
	}

	/** Ignore a saved track that disappeared after a rescan. */
	private hasChosenSubtitle(info: PlaybackInfoResponse): boolean {
		if (!this.subtitleChoice) return true;
		if (this.subtitleChoice.startsWith('ext:')) {
			const id = this.subtitleChoice.slice('ext:'.length);
			return (info.subtitles ?? []).some((track) => track.id === id);
		}
		if (this.subtitleChoice.startsWith('emb:')) {
			const index = Number.parseInt(this.subtitleChoice.slice('emb:'.length), 10);
			return (info.embedded_subtitles ?? []).some((stream) => stream.index === index);
		}
		return false;
	}

	/**
	 * Offset between the element timeline and content zero.
	 *
	 * Direct play reports raw container PTS, so the probe's start time applies.
	 * HLS playlists are built from segment 0 and hls.js maps fragment `tfdt` to
	 * playlist time, so the element is already on the content timeline there.
	 */
	public get timelineStartSec(): number {
		if (this.info?.mode !== 'direct_play') return 0;
		return this.info.start_time_seconds ?? 0;
	}

	public get mediaDurationRaw(): number {
		return mediaDuration(this.rawDuration, this.expectedDuration);
	}

	public get duration(): number {
		return contentDuration(this.mediaDurationRaw, this.timelineStartSec);
	}

	public get progressPct(): number {
		if (this.duration <= 0) return 0;
		return Math.min(100, Math.max(0, (this.currentTime / this.duration) * 100));
	}

	public displayTime(rawSeconds: number): number {
		return contentTime(rawSeconds, this.timelineStartSec);
	}

	public attachVideo(video: HTMLVideoElement): void {
		this.videoEl = video;
		void this.startPlayback();
	}

	public switchItem(itemId: string, startAtMs = 0): void {
		this.itemId = itemId;
		this.startAtMs = startAtMs;
		this.audioTrackIndex = null;
		this.applyStoredSubtitleChoice();
		this.resumePositionMs = 0;
		this.info = null;
		this.forceBurnIn = false;
		this.triedVttFallbackFor.clear();
		// VideoPlayer stays mounted across episode navigation, so restore this
		// item's calibration instead of inheriting the previous item's offset.
		this.currentSubOffset = readStoredSubOffset(itemId);
		this.subtitleManager?.setOffset(this.currentSubOffset);
		if (this.videoEl) {
			void this.startPlayback();
		}
	}

	public async startPlayback(options: { forceBurnIn?: boolean } = {}): Promise<void> {
		if (!this.videoEl) return;
		const generation = ++this.startGeneration;
		this.destroyed = false;
		this.loading = true;
		this.loadError = null;
		this.expectedDuration = 0;

		if (options.forceBurnIn) {
			this.forceBurnIn = true;
		}

		this.stopActiveSession();

		this.embeddedSubtitleIndex = this.subtitleChoice.startsWith('emb:')
			? Number.parseInt(this.subtitleChoice.slice('emb:'.length), 10)
			: null;
		const externalSubtitleId = this.subtitleChoice.startsWith('ext:')
			? this.subtitleChoice.slice('ext:'.length)
			: null;

		const cur = this.videoEl.currentTime ?? 0;
		if (cur > 0) {
			this.resumePositionMs = Math.floor(cur * 1000);
		} else if (this.startAtMs > 0) {
			this.resumePositionMs = this.startAtMs;
		}
		const offsetSeconds = this.resumePositionMs > 0 ? this.resumePositionMs / 1000 : 0;

		const clientCapabilities = this.forceBurnIn
			? getCapabilitiesWithBurnInFallback()
			: detectBrowserCapabilities();

		let response: PlaybackInfoResponse;
		try {
			response = await api.post<PlaybackInfoResponse>(`/items/${this.itemId}/playback-info`, {
				body: {
					capabilities: clientCapabilities,
					audio_track_index: this.audioTrackIndex,
					subtitle_track_index: this.embeddedSubtitleIndex,
					subtitle_id: externalSubtitleId,
					start_time_offset_seconds: offsetSeconds,
					force_burn_in_subtitles: this.forceBurnIn,
					quality: this.quality
				}
			});
		} catch (e) {
			if (generation !== this.startGeneration || this.destroyed) return;
			this.loadError = e instanceof Error ? e.message : String(e);
			this.loading = false;
			return;
		}

		if (generation !== this.startGeneration || this.destroyed) return;
		this.info = response;
		clearStoredSubtitleChoice(this.itemId);
		if (this.subtitleExplicit && !this.hasChosenSubtitle(response)) {
			this.subtitleChoice = '';
			this.subtitleExplicit = false;
		}

		if (this.audioTrackIndex === null && response.plan?.audio_stream_index != null) {
			this.audioTrackIndex = response.plan.audio_stream_index;
		}

		if (!this.subtitleExplicit && this.subtitleChoice === '') {
			const activeAudio =
				(response.audio_streams ?? []).find((s) => s.index === this.audioTrackIndex) ??
				(response.audio_streams ?? []).find((s) => s.is_default) ??
				response.audio_streams?.[0];
			const autoSub = resolveAutoSubtitle({
				subtitles: response.subtitles,
				embeddedSubtitles: response.embedded_subtitles,
				activeAudio,
				preferredAudioLanguage: session.user?.preferred_audio_language,
				preferredSubtitleLanguage: session.user?.preferred_subtitle_language,
				subtitleMode: session.user?.subtitle_mode
			});
			if (autoSub) {
				this.subtitleChoice = autoSub;
				const autoNeedsServerBurnIn =
					(autoSub.startsWith('emb:') &&
						!(response.embedded_subtitle_urls ?? []).some(
							(e) => e.index === Number.parseInt(autoSub.slice('emb:'.length), 10)
						)) ||
					(autoSub.startsWith('ext:') &&
						this.sidecarRequiresBurnIn(autoSub.slice('ext:'.length), response));
				if (autoNeedsServerBurnIn) {
					await this.startPlayback();
					return;
				}
			}
		}

		this.sessionId = response.session_id ?? null;
		if (response.hls_url) {
			try {
				const parsed = new URL(response.hls_url, window.location.origin);
				this.sessionMediaToken = parsed.searchParams.get('token');
			} catch {
				this.sessionMediaToken = null;
			}
		}

		await this.attachSource(response, generation);
	}

	private stopActiveSession(): void {
		const previousSession = this.sessionId;
		const previousToken = this.sessionMediaToken;
		this.sessionId = null;
		this.sessionMediaToken = null;
		if (previousSession) {
			sendStopBeacon(previousSession, previousToken);
		}
	}

	private async attachSource(response: PlaybackInfoResponse, generation: number): Promise<void> {
		if (!this.videoEl) return;
		this.lastReportWallMs = 0;
		this.streamStats = null;
		this.rawDuration = 0;

		if (this.adapter) {
			this.adapter.destroy();
			this.adapter = null;
		}

		if (!this.subtitleManager) {
			this.subtitleManager = new SubtitleManager({
				video: this.videoEl,
				onCrash: (err) => this.handleSubtitleCrash(err)
			});
			this.currentSubOffset = readStoredSubOffset(this.itemId);
			this.subtitleManager.setOffset(this.currentSubOffset);
		}
		const containerStart = response.start_time_seconds ?? 0;
		const timelineStart = response.mode === 'direct_play' ? containerStart : 0;
		this.subtitleManager.setTimingOffsets(timelineStart, containerStart);

		const source = response.mode === 'direct_play' ? response.url : response.hls_url;
		if (!source) {
			this.loadError = 'The server returned no playable source.';
			this.loading = false;
			return;
		}

		this.expectedDuration = response.file?.duration_seconds ?? 0;
		const startPositionSeconds = this.resumePositionMs > 0 ? this.resumePositionMs / 1000 : 0;

		const callbacks: MediaAdapterCallbacks = {
			onReady: () => {
				this.subtitleManager?.resize();
			},
			onDurationChange: (dur) => {
				this.rawDuration = dur;
				this.updateBufferedRanges();
			},
			onTimeUpdate: (rawTime) => {
				this.currentTime = this.displayTime(rawTime);
				const now = Date.now();
				this.nowMs = now;
				if (now - this.lastReportWallMs >= REPORT_INTERVAL_MS) {
					this.lastReportWallMs = now;
					void this.report('playing');
				}
				if (this.videoEl && (this.videoEl.paused || !('requestVideoFrameCallback' in this.videoEl))) {
					this.subtitleManager?.renderManualFrame(false);
				}
			},
			onBuffering: (waiting) => {
				this.isWaiting = waiting;
			},
			onPlayStateChange: (paused) => {
				this.isPaused = paused;
				this.nowMs = Date.now();
				if (paused) {
					this.subtitleManager?.renderManualFrame(true);
					void this.report('paused');
				} else {
					this.stoppedSent = false;
				}
			},
			onSeeked: () => {
				this.nowMs = Date.now();
				this.stoppedSent = false;
				this.subtitleManager?.renderManualFrame(true);
			},
			onEnded: () => {
				// Wait for the final progress report before invoking onEnded so
				// leaving immediately to Home sees the updated watched state.
				void this.report('stopped').finally(() => {
					if (!this.destroyed) this.onEnded?.();
				});
			},
			onProgress: () => this.updateBufferedRanges(),
			onStats: (stats) => {
				this.streamStats = stats;
			},
			onError: (msg, code) => {
				if (generation !== this.startGeneration) return;
				this.handlePlaybackError(msg, code);
			}
		};

		const isHls = response.mode !== 'direct_play' || source.includes('.m3u8');
		if (isHls) {
			const { HlsAdapter } = await import('./hls-adapter.ts');
			if (this.destroyed || generation !== this.startGeneration || !this.videoEl) return;
			this.adapter = new HlsAdapter({
				url: source,
				sessionId: this.sessionId,
				isRemux: response.mode === 'remux_hls' || response.plan?.video_action === 'copy',
				startPositionSeconds,
				maxBitrate: response.video_stream?.bit_rate ?? undefined,
				debug: this.debug,
				callbacks
			});
		} else {
			this.adapter = new DirectPlayAdapter({
				url: source,
				startPositionSeconds,
				callbacks
			});
		}

		this.adapter.attach(this.videoEl);
		this.adapter.setPlaybackRate(this.playbackRate);

		// Wait for the initial subtitle track (e.g. ASS/SSA via JASSUB WASM + fonts)
		// to finish mounting before starting playback so opening dialogue is not missed.
		// Bounded so a stalled subtitle or font request cannot block playback forever.
		await waitForInitialSubtitles(this.applySubtitleChoice(), INITIAL_SUBTITLE_WAIT_MS);

		if (this.destroyed || generation !== this.startGeneration) return;
		this.loading = false;
		void this.adapter.play().catch(() => {
			/* Autoplay might be blocked by browser policy */
		});
	}

	/**
	 * Turn a decode failure into a renegotiation.
	 *
	 * Browsers sometimes advertise a codec through `isTypeSupported` /
	 * `canPlayType` and then fail to decode it (HEVC on Firefox for Android is
	 * the common case). Without this, the server trusts the advertised profile,
	 * keeps attempting direct play or an HEVC remux, and the user sees an error.
	 * Suppressing the codec drops it from the next capability profile, so the
	 * decision engine reports it unsupported and requests a transcode.
	 *
	 * `suppressVideoCodec` returns false once a codec is already suppressed, so
	 * a second failure cannot loop.
	 */
	private handlePlaybackError(message: string, code?: number | null): void {
		if (this.destroyed) return;
		if (isCodecFailure(code)) {
			const codec = this.info?.video_stream?.codec_name;
			// H.264 is the universal transcode target; suppressing it would leave
			// nothing to fall back to.
			if (
				codec &&
				normalizeVideoCodec(codec) !== 'h264' &&
				suppressVideoCodec(codec)
			) {
				logger.warn(
					'PlaybackController',
					`${codec} could not be decoded; retrying with a transcode`
				);
				void this.startPlayback();
				return;
			}
		}
		this.loadError = message;
	}

	private embeddedSubtitleUrl(index: number) {
		return (this.info?.embedded_subtitle_urls ?? []).find((entry) => entry.index === index) ?? null;
	}

	private sidecarRequiresBurnIn(
		id: string,
		playbackInfo: PlaybackInfoResponse | null = this.info
	): boolean {
		if (!playbackInfo?.burn_in_complex_subtitles) return false;
		const track = (playbackInfo.subtitles ?? []).find((t) => t.id === id);
		if (!track) return false;
		const fmt = track.format.toLowerCase();
		return fmt === 'ass' || fmt === 'ssa';
	}

	private handleSubtitleCrash(error: unknown): void {
		logger.warn('PlaybackController', 'Subtitle engine crashed, recovering:', error);

		if (this.subtitleChoice.startsWith('emb:')) {
			const index = Number.parseInt(this.subtitleChoice.slice('emb:'.length), 10);
			const entry = this.embeddedSubtitleUrl(index);
			const rawUrl = entry?.url ?? this.info?.embedded_subtitle_url;

			// 3-step ladder: JASSUB -> Native WebVTT -> Server Burn-In
			if (rawUrl && !this.triedVttFallbackFor.has(this.subtitleChoice) && this.subtitleManager) {
				this.triedVttFallbackFor.add(this.subtitleChoice);
				const vttUrl = rawUrl.replace(/\.ass(\?|$)/i, '.vtt$1');
				const stream = (this.info?.embedded_subtitles ?? []).find((s) => s.index === index);
				void this.subtitleManager.loadTrack(
					{
						id: this.subtitleChoice,
						url: vttUrl,
						format: 'vtt',
						language: stream?.language,
						label: stream?.title || stream?.language || 'Subtitles',
						isContainerAligned: true
					},
					[]
				);
				return;
			}

			this.forceBurnIn = true;
			void this.startPlayback({ forceBurnIn: true });
			return;
		}

		const externalId = this.subtitleChoice.startsWith('ext:')
			? this.subtitleChoice.slice('ext:'.length)
			: null;
		const track = externalId ? (this.info?.subtitles ?? []).find((t) => t.id === externalId) : null;
		if (!track || !this.subtitleManager) return;

		void this.subtitleManager.loadTrack(
			{
				id: track.id,
				url: track.url,
				format: 'vtt',
				language: track.language,
				label: track.name || track.language || 'Subtitles'
			},
			[]
		);
	}

	public async applySubtitleChoice(): Promise<void> {
		if (!this.subtitleManager) return;
		if (this.info?.plan?.subtitle_action === 'burn_in') {
			await this.subtitleManager.clearTrack();
			return;
		}

		const fontUrls = attachmentFontUrls(this.info?.attachments);

		if (this.subtitleChoice.startsWith('emb:')) {
			const index = Number.parseInt(this.subtitleChoice.slice('emb:'.length), 10);
			const entry = this.embeddedSubtitleUrl(index);
			const url = entry?.url ?? this.info?.embedded_subtitle_url;
			if (!url) {
				await this.subtitleManager.clearTrack();
				return;
			}
			const stream = (this.info?.embedded_subtitles ?? []).find((s) => s.index === index);
			await this.subtitleManager.loadTrack(
				{
					id: this.subtitleChoice,
					url,
					format: entry?.format ?? this.info?.embedded_subtitle_format,
					language: stream?.language,
					label: stream?.title || stream?.language || 'Subtitles',
					isContainerAligned: true
				},
				fontUrls
			);
			return;
		}

		const externalId = this.subtitleChoice.startsWith('ext:')
			? this.subtitleChoice.slice('ext:'.length)
			: null;
		if (!externalId) {
			await this.subtitleManager.clearTrack();
			return;
		}

		const selectedTrack = (this.info?.subtitles ?? []).find((t) => t.id === externalId);
		if (!selectedTrack) {
			await this.subtitleManager.clearTrack();
			return;
		}

		await this.subtitleManager.loadTrack(
			{
				id: selectedTrack.id,
				url: selectedTrack.url,
				format: selectedTrack.format,
				language: selectedTrack.language,
				label: selectedTrack.name || selectedTrack.language || 'Subtitles'
			},
			fontUrls
		);
	}

	public selectAudioTrack(value: string): void {
		const next = value === '' ? null : Number.parseInt(value, 10);
		if (next === this.audioTrackIndex) return;
		this.audioTrackIndex = next;
		void this.startPlayback();
	}

	public selectSubtitle(value: string): void {
		this.subtitleChoice = value;
		this.subtitleExplicit = true;

		if (this.info?.plan?.subtitle_action === 'burn_in') {
			this.forceBurnIn = false;
			void this.startPlayback();
			return;
		}

		if (value.startsWith('emb:')) {
			const index = Number.parseInt(value.slice('emb:'.length), 10);
			if (!this.embeddedSubtitleUrl(index)) {
				void this.startPlayback();
				return;
			}
		} else if (value.startsWith('ext:') && this.sidecarRequiresBurnIn(value.slice('ext:'.length))) {
			void this.startPlayback();
			return;
		}

		void this.applySubtitleChoice();
	}

	public selectQuality(value: QualityLevel): void {
		if (value === this.quality) return;
		this.quality = value;
		void this.startPlayback();
	}

	public setPlaybackRate(rate: number): void {
		this.playbackRate = rate;
		this.adapter?.setPlaybackRate(rate);
	}

	public setSubOffset(offsetSeconds: number): void {
		this.currentSubOffset = offsetSeconds;
		this.subtitleManager?.setOffset(offsetSeconds);
	}

	public togglePlay(): void {
		if (!this.videoEl || !this.adapter) return;
		if (this.videoEl.paused) {
			void this.adapter.play().catch(() => {});
		} else {
			this.adapter.pause();
		}
	}

	public seek(contentTargetSeconds: number): void {
		const maxTime = this.duration > 0 ? this.duration : Number.POSITIVE_INFINITY;
		const nextTime = Math.max(0, Math.min(maxTime, contentTargetSeconds));
		const fileTime = nextTime + this.timelineStartSec;
		this.currentTime = nextTime;
		// Subtitle repaint waits for the adapter's `seeked` callback. Rendering
		// here would draw the outgoing frame: an unbuffered HLS seek only moves
		// the playhead after the server restarts FFmpeg.
		void this.adapter?.seek(fileTime);
	}

	public seekBy(deltaSeconds: number): void {
		if (!this.videoEl) return;
		const cur = this.displayTime(this.videoEl.currentTime ?? 0);
		this.seek(cur + deltaSeconds);
	}

	public toggleMute(): void {
		if (!this.videoEl) return;
		this.videoEl.muted = !this.videoEl.muted;
		this.isMuted = this.videoEl.muted;
	}

	public setVolume(newVol: number): void {
		if (!this.videoEl) return;
		this.volume = Math.max(0, Math.min(1, newVol));
		this.videoEl.volume = this.volume;
		if (this.volume > 0 && this.isMuted) {
			this.videoEl.muted = false;
			this.isMuted = false;
		}
	}

	public updateBufferedRanges(): void {
		if (!this.videoEl || this.duration <= 0) {
			this.bufferedRanges = [];
			return;
		}
		const buf = this.videoEl.buffered;
		const ranges: { startPct: number; widthPct: number }[] = [];
		for (let i = 0; i < buf.length; i++) {
			const start = this.displayTime(buf.start(i));
			const end = this.displayTime(buf.end(i));
			const startPct = Math.max(0, Math.min(100, (start / this.duration) * 100));
			const endPct = Math.max(0, Math.min(100, (end / this.duration) * 100));
			ranges.push({
				startPct,
				widthPct: Math.max(0, endPct - startPct)
			});
		}
		this.bufferedRanges = ranges;
	}

	public resizeSubtitles(): void {
		this.subtitleManager?.resize();
	}

	public async report(state: 'playing' | 'paused' | 'stopped'): Promise<void> {
		if (!this.videoEl || this.destroyed) return;
		if (state === 'stopped') {
			this.stoppedSent = true;
		} else {
			this.stoppedSent = false;
		}
		const cur = this.videoEl.currentTime ?? 0;
		const dur = this.mediaDurationRaw;
		const position_ms = Math.max(0, Math.floor(cur * 1000));
		const duration_ms = dur > 0 ? Math.floor(dur * 1000) : undefined;
		this.lastReportWallMs = Date.now();
		try {
			await api.post(`/items/${this.itemId}/progress`, {
				body: {
					position_ms,
					duration_ms,
					state,
					device_id: getBrowserDeviceId(),
					client_name: 'Senjya Web'
				}
			});
		} catch {
			/* progress is best-effort */
		}
	}

	public sendBeaconStop(): void {
		if (this.sessionId) {
			sendStopBeacon(this.sessionId, this.sessionMediaToken);
		}
	}

	public destroy(): void {
		if (!this.destroyed && !this.stoppedSent) {
			void this.report('stopped');
		}
		this.destroyed = true;
		++this.startGeneration;
		this.stopActiveSession();
		this.adapter?.destroy();
		this.adapter = null;
		void this.subtitleManager?.destroy();
		this.subtitleManager = null;
		this.videoEl = null;
	}
}
