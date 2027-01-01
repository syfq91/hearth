<script lang="ts">
	import { untrack } from 'svelte';
	import { goto } from '$app/navigation';
	import {
		ArrowLeft,
		Play,
		Pause,
		RotateCcw,
		RotateCw,
		Volume2,
		Volume1,
		VolumeX,
		Maximize,
		Minimize,
		PictureInPicture2,
		SlidersHorizontal,
		Info,
		Languages,
		Captions,
		MonitorPlay,
		ListVideo,
		Settings,
		Settings2,
		SkipBack,
		SkipForward,
		X
	} from '@lucide/svelte';
	import { api } from '../api/client';
	import { PlaybackController, type QualityLevel } from '../player/playback-controller.svelte';
	import { seekbarArrowDelta } from '../player/seekbar-keys';
	import { resolvePlayerAction } from '../player/input-bindings';
	import {
		activeChapterIndex,
		buildChapterMarkers,
		type RawChapter
	} from '../player/seekbar';
	import {
		loadSubtitleStyle,
		subtitleCueCssVars,
		type SubtitleStylePreferences
	} from '../player/subtitle-style';
	import {
		activeMediaSegment,
		buildMediaSegments,
		type RawMediaSegment
	} from '../player/segments';
	import { trickplayFrame } from '../player/trickplay';
	import SubtitleStyleControl from './SubtitleStyleControl.svelte';
	import SubtitleSyncControl from './SubtitleSyncControl.svelte';
	import ActivityBridge from '../chrome/ActivityBridge.svelte';
	import { createAutoHideChrome } from '../chrome/auto-hide.ts';
	import '../chrome/chrome.css';

	interface Props {
		itemId: string;
		/** Resume point in milliseconds, from the item's watch state. */
		startAtMs?: number;
		title: string;
		/** Fired once when playback reaches the end of the item. */
		onEnded?: () => void;
		/** Content-time progress, used for early up-next prompts. */
		onTimeUpdate?: (currentSeconds: number, durationSeconds: number) => void;
		/** Media Session next-track action, wired to the next episode. */
		onNextTrack?: () => void;
	}

	let { itemId, startAtMs = 0, title, onEnded, onTimeUpdate, onNextTrack }: Props = $props();

	const DEBUG_SEEK =
		typeof window !== 'undefined' &&
		new URLSearchParams(window.location.search).has('debugseek');

	const controller = new PlaybackController({
		itemId: untrack(() => itemId),
		startAtMs: untrack(() => startAtMs),
		debug: DEBUG_SEEK,
		onEnded: () => onEnded?.()
	});

	let containerEl = $state<HTMLDivElement | null>(null);
	let videoEl = $state<HTMLVideoElement | null>(null);
	let seekbarEl = $state<HTMLDivElement | null>(null);

	let showSubSync = $state(false);
	let showSubStyle = $state(false);
	let subtitleStyle = $state<SubtitleStylePreferences>(loadSubtitleStyle());
	const subtitleCueVars = $derived(subtitleCueCssVars(subtitleStyle));
	let showModeBadge = $state(false);
	let transcodeStats = $state<{ fps: number | null; speed: string | null; is_paused: boolean } | null>(
		null
	);
	let openMenu = $state<
		'audio' | 'subtitle' | 'tracks' | 'chapter' | 'speed' | 'quality' | 'settings' | null
	>(null);
	let aspectMode = $state<AspectMode>('contain');
	let pointerHeld = $state(false);
	let chromeVisible = $state(true);
	let isFullscreen = $state(false);
	let isPip = $state(false);
	let isHoveringSeekbar = $state(false);
	let hoverTime = $state(0);
	let hoverPct = $state(0);
	let isScrubbing = $state(false);
	let scrubTime = $state(0);
	let scrubPct = $state(0);
	let suppressNextSeekClick = false;
	let focusTaken = false;
	let wasChromeVisibleOnPointerDown: boolean | null = null;
	let attached = false;
	let lastItemId = untrack(() => itemId);

	const PLAYBACK_RATES = [0.5, 0.75, 1, 1.25, 1.5, 2] as const;
	const ASPECT_MODES = [
		{ value: 'contain', label: 'Contain' },
		{ value: 'cover', label: 'Cover' },
		{ value: 'fill', label: 'Fill' }
	] as const;
	type AspectMode = (typeof ASPECT_MODES)[number]['value'];
	const QUALITY_OPTIONS: { value: QualityLevel; label: string; detail: string }[] = [
		{ value: 'auto', label: 'Auto', detail: 'Best available' },
		{ value: 'sd', label: 'SD', detail: 'up to 480p' },
		{ value: 'hd', label: 'HD', detail: 'up to 720p' },
		{ value: 'fhd', label: 'FHD', detail: 'up to 1080p' },
		{ value: '4k', label: '4K', detail: 'up to 2160p' }
	];

	const COMPACT_MEDIA_QUERY = '(max-width: 720px)';
	let isCompact = $state(
		typeof window !== 'undefined' && window.matchMedia(COMPACT_MEDIA_QUERY).matches
	);
	$effect(() => {
		if (typeof window === 'undefined') return;
		const query = window.matchMedia(COMPACT_MEDIA_QUERY);
		const update = () => (isCompact = query.matches);
		update();
		query.addEventListener('change', update);
		return () => query.removeEventListener('change', update);
	});
	$effect(() => {
		if (!isCompact && (openMenu === 'settings' || openMenu === 'tracks')) openMenu = null;
	});

	const info = $derived(controller.info);
	const loadError = $derived(controller.loadError);
	const loading = $derived(controller.loading);
	const isWaiting = $derived(controller.isWaiting);
	const isPaused = $derived(controller.isPaused);
	const currentTime = $derived(controller.currentTime);
	const duration = $derived(controller.duration);
	const progressPct = $derived(controller.progressPct);
	const bufferedRanges = $derived(controller.bufferedRanges);
	const volume = $derived(controller.volume);
	const isMuted = $derived(controller.isMuted);
	const playbackRate = $derived(controller.playbackRate);
	const quality = $derived(controller.quality);
	const streamStats = $derived(controller.streamStats);
	const audioTrackIndex = $derived(controller.audioTrackIndex);
	const subtitleChoice = $derived(controller.subtitleChoice);
	const currentSubOffset = $derived(controller.currentSubOffset);
	const nowMs = $derived(controller.nowMs);
	const subtitleManager = $derived(controller.subtitleManager);
	// Fixed transport skip lengths for the buttons, keyboard and seekbar arrows.
	const skipForward = 10;
	const skipBack = 10;

	const availableAudio = $derived(info?.audio_streams ?? []);
	const availableSubtitles = $derived(info?.subtitles ?? []);
	const availableEmbeddedSubtitles = $derived(info?.embedded_subtitles ?? []);
	// Server burn-in renders cues into the video, so a client offset cannot apply.
	const burnInSubtitles = $derived(info?.plan?.subtitle_action === 'burn_in');

	$effect(() => {
		if (burnInSubtitles) {
			showSubSync = false;
			showSubStyle = false;
		}
	});

	$effect(() => {
		subtitleManager?.setChromeVisible(chromeVisible);
	});

	$effect(() => {
		subtitleManager?.setBottomOffset(subtitleStyle.bottomOffset);
	});

	/** Chapter markers normalised to the content timeline the seekbar uses. */
	const chapterMarkers = $derived.by(() => {
		if (!info || duration <= 0) return [];
		return buildChapterMarkers(
			(info.chapters ?? []) as RawChapter[],
			(rawSeconds) => controller.displayTime(rawSeconds),
			duration
		);
	});

	const displayedTime = $derived(isScrubbing ? scrubTime : currentTime);
	const displayedPct = $derived(isScrubbing ? scrubPct : progressPct);

	/** Chapter containing the current content time, or -1 without chapters. */
	const activeChapter = $derived(activeChapterIndex(chapterMarkers, currentTime));

	const mediaSegments = $derived.by(() => {
		if (!info || duration <= 0) return [];
		return buildMediaSegments(
			(info.segments ?? []) as RawMediaSegment[],
			(rawSeconds) => controller.displayTime(rawSeconds),
			duration
		);
	});

	const activeSegment = $derived(activeMediaSegment(mediaSegments, currentTime));

	/** Chapter title for the time currently hovered, if any. */
	const hoverChapterTitle = $derived.by(() => {
		if ((!isHoveringSeekbar && !isScrubbing) || chapterMarkers.length === 0) return null;
		// Find the latest chapter whose start is before the hover position
		let best: string | null = null;
		for (const c of chapterMarkers) {
			if (c.pct <= hoverPct) best = c.title;
		}
		return best;
	});

	const trickplay = $derived(info?.trickplay ?? null);
	const hoverSprite = $derived.by(() => {
		if ((!isHoveringSeekbar && !isScrubbing) || !trickplay) return null;
		const frame = trickplayFrame(trickplay, hoverTime);
		if (!frame) return null;
		return {
			...frame,
			url: trickplay.url,
			width: trickplay.frame_width,
			height: trickplay.frame_height
		};
	});

	const chrome = createAutoHideChrome({
		persist: () =>
			isPaused ||
			loading ||
			!!loadError ||
			!!openMenu ||
			showSubSync ||
			showSubStyle ||
			pointerHeld,
		onChange: (visible) => {
			chromeVisible = visible;
			if (!visible) {
				openMenu = null;
				showSubSync = false;
				showSubStyle = false;
			}
		}
	});
	$effect(() => () => chrome.dispose());

	$effect(() => {
		void isPaused;
		chrome.reveal();
	});

	// Object-fit changes the rendered video box, so ASS/SSA overlays must be
	// remeasured. Fullscreen uses the same resize path.
	$effect(() => {
		void aspectMode;
		controller.resizeSubtitles();
	});

	$effect(() => {
		if (duration > 0) onTimeUpdate?.(currentTime, duration);
	});

	// OS media controls use title-only metadata: no token-bearing artwork URL
	// is ever placed in a global Media Session object.
	$effect(() => {
		if (typeof navigator === 'undefined' || !('mediaSession' in navigator)) return;
		if (typeof MediaMetadata === 'undefined') return;
		navigator.mediaSession.metadata = new MediaMetadata({ title });
	});

	$effect(() => {
		if (typeof navigator === 'undefined' || !('mediaSession' in navigator)) return;
		navigator.mediaSession.playbackState = isPaused ? 'paused' : 'playing';
	});

	$effect(() => {
		if (typeof navigator === 'undefined' || !('mediaSession' in navigator)) return;
		const mediaSession = navigator.mediaSession;
		const set = (action: MediaSessionAction, handler: MediaSessionActionHandler | null) => {
			try {
				mediaSession.setActionHandler(action, handler);
			} catch {
				/* action unsupported on this browser */
			}
		};
		set('play', () => {
			if (isPaused) togglePlay();
		});
		set('pause', () => {
			if (!isPaused) togglePlay();
		});
		set('seekto', (details) => {
			if (details.seekTime != null && Number.isFinite(details.seekTime)) {
				handleSeek(details.seekTime);
			}
		});
		set('nexttrack', () => onNextTrack?.());
		return () => {
			set('play', null);
			set('pause', null);
			set('seekto', null);
			set('nexttrack', null);
		};
	});

	function toggleVideoControls(): void {
		const wasVisible = wasChromeVisibleOnPointerDown ?? chromeVisible;
		wasChromeVisibleOnPointerDown = null;
		if (!wasVisible) {
			chrome.reveal();
			return;
		}
		togglePlay();
	}

	function toggleMenu(
		menu: 'audio' | 'subtitle' | 'tracks' | 'chapter' | 'speed' | 'quality' | 'settings'
	): void {
		openMenu = openMenu === menu ? null : menu;
		chrome.reveal();
	}

	function formatTime(seconds: number): string {
		if (!Number.isFinite(seconds) || seconds < 0) return '0:00';
		const totalSecs = Math.floor(seconds);
		const hrs = Math.floor(totalSecs / 3600);
		const mins = Math.floor((totalSecs % 3600) / 60);
		const secs = totalSecs % 60;
		const paddedSecs = secs.toString().padStart(2, '0');
		if (hrs > 0) {
			return `${hrs}:${mins.toString().padStart(2, '0')}:${paddedSecs}`;
		}
		return `${mins}:${paddedSecs}`;
	}

	function formatBitrate(bitsPerSecond: number): string {
		if (!Number.isFinite(bitsPerSecond) || bitsPerSecond <= 0) return '';
		const mbps = bitsPerSecond / 1_000_000;
		return mbps >= 1 ? `${mbps.toFixed(1)} Mbps` : `${Math.round(bitsPerSecond / 1000)} kbps`;
	}

	function activeAudioStream() {
		if (!info) return undefined;
		return (
			(audioTrackIndex !== null
				? (info.audio_streams ?? []).find((s) => s.index === audioTrackIndex)
				: null) ??
			(info.audio_streams ?? []).find((s) => s.is_default) ??
			info.audio_streams?.[0]
		);
	}

	const streamBitrate = $derived.by(() => {
		if (streamStats?.levelBitrate) return streamStats.levelBitrate;
		const planBitrate = info?.plan?.target_bitrate;
		if (planBitrate) return planBitrate;
		const videoBitrate = info?.video_stream?.bit_rate ?? 0;
		const audioBitrate = activeAudioStream()?.bit_rate ?? 0;
		const probed = videoBitrate + audioBitrate;
		if (probed > 0) return probed;
		const sizeBytes = info?.file?.size_bytes ?? 0;
		const durationSecs = info?.file?.duration_seconds ?? 0;
		if (sizeBytes > 0 && durationSecs > 0) return (sizeBytes * 8) / durationSecs;
		return 0;
	});

	const endsAt = $derived.by(() => {
		if (duration <= 0) return '';
		const rate = playbackRate > 0 ? playbackRate : 1;
		const remainingSecs = Math.max(0, duration - currentTime) / rate;
		const finish = new Date(nowMs + remainingSecs * 1000);
		return finish.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
	});

	const togglePlay = () => controller.togglePlay();
	const seekBy = (deltaSeconds: number) => {
		controller.seekBy(deltaSeconds);
		chrome.reveal();
	};
	const handleSeek = (targetSeconds: number) => controller.seek(targetSeconds);
	function seekChapter(index: number): void {
		const marker = chapterMarkers[index];
		if (!marker) return;
		handleSeek(marker.startSeconds);
		openMenu = null;
		chrome.reveal();
	}
	function stepChapter(direction: -1 | 1): void {
		if (activeChapter < 0) return;
		seekChapter(activeChapter + direction);
	}
	const toggleMute = () => controller.toggleMute();
	const handleVolumeInput = (newVol: number) => controller.setVolume(newVol);
	const handleOffsetSyncChange = (offsetSeconds: number) => controller.setSubOffset(offsetSeconds);

	function selectAudioTrack(value: string): void {
		controller.selectAudioTrack(value);
		openMenu = null;
	}

	function selectSubtitle(value: string): void {
		controller.selectSubtitle(value);
		openMenu = null;
	}

	function selectPlaybackRate(rate: number): void {
		controller.setPlaybackRate(rate);
		openMenu = null;
	}

	function selectQuality(value: QualityLevel): void {
		controller.selectQuality(value);
		openMenu = null;
	}

	function selectAspectMode(mode: AspectMode): void {
		aspectMode = mode;
		openMenu = null;
		chrome.reveal();
	}

	function seekbarPosition(clientX: number): { pct: number; seconds: number } | null {
		if (!seekbarEl || duration <= 0) return null;
		const rect = seekbarEl.getBoundingClientRect();
		if (rect.width <= 0) return null;
		const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
		return { pct: ratio * 100, seconds: ratio * duration };
	}

	function handleSeekbarClick(e: MouseEvent): void {
		if (suppressNextSeekClick) {
			suppressNextSeekClick = false;
			return;
		}
		const pos = seekbarPosition(e.clientX);
		if (pos) handleSeek(pos.seconds);
	}

	function handleSeekbarPointerDown(e: PointerEvent): void {
		if (e.button !== 0) return;
		if ((e.target as HTMLElement | null)?.closest('.chapter-marker')) return;
		const pos = seekbarPosition(e.clientX);
		if (!pos) return;
		e.preventDefault();
		try {
			seekbarEl?.setPointerCapture(e.pointerId);
		} catch {
			/* ignore synthetic events without active pointer */
		}
		isScrubbing = true;
		scrubPct = pos.pct;
		scrubTime = pos.seconds;
		hoverPct = pos.pct;
		hoverTime = pos.seconds;
		chrome.reveal();
	}

	function handleSeekbarPointerMove(e: PointerEvent): void {
		const pos = seekbarPosition(e.clientX);
		if (!pos) return;
		hoverPct = pos.pct;
		hoverTime = pos.seconds;
		if (isScrubbing) {
			scrubPct = pos.pct;
			scrubTime = pos.seconds;
			chrome.reveal();
		}
	}

	function handleSeekbarPointerUp(e: PointerEvent): void {
		if (!isScrubbing) return;
		const pos = seekbarPosition(e.clientX);
		const targetSeconds = pos ? pos.seconds : scrubTime;
		isScrubbing = false;
		suppressNextSeekClick = true;
		try {
			if (seekbarEl?.hasPointerCapture(e.pointerId)) {
				seekbarEl.releasePointerCapture(e.pointerId);
			}
		} catch {
			/* ignore */
		}
		handleSeek(targetSeconds);
	}

	function handleSeekbarPointerCancel(e: PointerEvent): void {
		if (!isScrubbing) return;
		isScrubbing = false;
		try {
			if (seekbarEl?.hasPointerCapture(e.pointerId)) {
				seekbarEl.releasePointerCapture(e.pointerId);
			}
		} catch {
			/* ignore */
		}
	}

	function toggleFullscreen(): void {
		if (!containerEl) return;
		if (document.fullscreenElement) {
			void document.exitFullscreen().catch(() => {});
		} else {
			void containerEl.requestFullscreen().catch(() => {});
		}
	}

	function togglePip(): void {
		if (!videoEl) return;
		if (document.pictureInPictureElement) {
			void document.exitPictureInPicture().catch(() => {});
		} else if (document.pictureInPictureEnabled && videoEl.requestPictureInPicture) {
			void videoEl.requestPictureInPicture().catch(() => {});
		}
	}

	function stepRate(direction: -1 | 1): void {
		let index = PLAYBACK_RATES.findIndex((rate) => rate >= playbackRate);
		if (index < 0) index = PLAYBACK_RATES.length - 1;
		const next = Math.min(PLAYBACK_RATES.length - 1, Math.max(0, index + direction));
		controller.setPlaybackRate(PLAYBACK_RATES[next]);
	}

	function handleKeydown(event: KeyboardEvent): void {
		const action = resolvePlayerAction(
			{ key: event.key, shiftKey: event.shiftKey, target: event.target },
			{
				skipForwardSeconds: skipForward,
				skipBackSeconds: skipBack,
				hasOpenMenu: !!openMenu,
				burnInSubtitles
			}
		);
		if (!action) return;
		event.preventDefault();
		chrome.reveal();

		switch (action.type) {
			case 'togglePlay':
				togglePlay();
				break;
			case 'seekBy':
				seekBy(action.seconds);
				break;
			case 'seekToPercent':
				handleSeek((action.percent / 100) * duration);
				break;
			case 'seekToStart':
				handleSeek(0);
				break;
			case 'seekToEnd':
				// Leave a 5 s tail so HLS server-side seeks land inside the final segment.
				handleSeek(Math.max(0, duration - 5));
				break;
			case 'chapter':
				stepChapter(action.direction);
				break;
			case 'frameStep':
				// HLS segments do not expose exact frames; a short seek is the
				// common approximation for both direct play and HLS.
				seekBy(action.frames / 30);
				break;
			case 'rateStep':
				stepRate(action.direction);
				break;
			case 'volume':
				handleVolumeInput(volume + action.delta);
				break;
			case 'mute':
				toggleMute();
				break;
			case 'fullscreen':
				toggleFullscreen();
				break;
			case 'pip':
				togglePip();
				break;
			case 'subtitleSync':
				showSubSync = !showSubSync;
				break;
			case 'stats':
				showModeBadge = !showModeBadge;
				break;
			case 'closeMenu':
				openMenu = null;
				showSubStyle = false;
				break;
		}
	}

	function codecLabel(name: string | null | undefined): string {
		const raw = name ?? 'unknown';
		if (raw === 'hevc') return 'x265';
		if (raw === 'h264') return 'x264';
		return raw;
	}

	function targetVideoLabel(codec: string | undefined): string {
		switch (codec) {
			case 'libx264':
				return 'x264';
			case 'h264_vaapi':
				return 'vaapi x264';
			case 'hevc_vaapi':
				return 'vaapi x265';
			case 'h264_qsv':
				return 'qsv x264';
			case 'hevc_qsv':
				return 'qsv x265';
			default:
				return codec ?? 'transcode';
		}
	}

	function playbackModeDetail(): string {
		if (!info) return '';
		if (info.mode === 'direct_play') return 'Direct play';
		if (info.mode === 'remux_hls') return 'Remux';
		return 'Transcoding';
	}

	function videoStreamDetail(): string {
		if (!info) return '';
		const src = codecLabel(info.video_stream?.codec_name);
		if (info.mode === 'direct_play') return src;
		const plan = info.plan;
		if ((plan?.video_action ?? 'transcode') === 'copy') return `${src} > copy`;
		return `${src} > ${targetVideoLabel(plan?.video_codec)}`;
	}

	function audioStreamDetail(): string {
		if (!info) return '';
		const src = codecLabel(activeAudioStream()?.codec_name ?? 'audio');
		if (info.mode === 'direct_play') return src;
		const plan = info.plan;
		if ((plan?.audio_action ?? 'transcode') === 'copy') return `${src} > copy`;
		return `${src} > ${plan?.audio_codec ?? 'aac'}`;
	}

	$effect(() => {
		if (videoEl && !attached) {
			attached = true;
			lastItemId = itemId;
			controller.attachVideo(videoEl);
		}
	});

	$effect(() => {
		if (attached && itemId !== lastItemId) {
			lastItemId = itemId;
			controller.switchItem(itemId, startAtMs);
		}
	});

	$effect(() => {
		const el = videoEl;
		if (!el || focusTaken) return;
		focusTaken = true;
		el.focus({ preventScroll: true });
	});

	$effect(() => {
		const handleFsChange = () => {
			isFullscreen = Boolean(document.fullscreenElement);
			controller.resizeSubtitles();
		};
		const el = videoEl;
		const onEnterPip = () => {
			isPip = true;
		};
		const onLeavePip = () => {
			isPip = false;
		};
		document.addEventListener('fullscreenchange', handleFsChange);
		if (el) {
			el.addEventListener('enterpictureinpicture', onEnterPip);
			el.addEventListener('leavepictureinpicture', onLeavePip);
		}
		return () => {
			document.removeEventListener('fullscreenchange', handleFsChange);
			if (el) {
				el.removeEventListener('enterpictureinpicture', onEnterPip);
				el.removeEventListener('leavepictureinpicture', onLeavePip);
			}
		};
	});

	$effect(() => {
		const onPageHide = () => {
			void controller.report('paused');
			controller.sendBeaconStop();
		};
		const onVisibilityChange = () => {
			if (document.visibilityState === 'hidden') {
				void controller.report('paused');
			}
		};
		window.addEventListener('pagehide', onPageHide);
		document.addEventListener('visibilitychange', onVisibilityChange);
		return () => {
			window.removeEventListener('pagehide', onPageHide);
			document.removeEventListener('visibilitychange', onVisibilityChange);
		};
	});

	$effect(() => () => controller.destroy());

	$effect(() => {
		const sid = controller.sessionId;
		const active = showModeBadge && info?.mode === 'transcode_hls' && Boolean(sid);
		if (!active || !sid) {
			transcodeStats = null;
			return;
		}
		let cancelled = false;
		const fetchStats = async () => {
			try {
				const res = await api.get<{
					fps: number | null;
					speed: string | null;
					is_paused: boolean;
				}>(`/hls/${sid}/stats`);
				if (!cancelled) transcodeStats = res;
			} catch {
				/* ignore transient stats errors */
			}
		};
		void fetchStats();
		const timer = setInterval(() => void fetchStats(), 2000);
		return () => {
			cancelled = true;
			clearInterval(timer);
		};
	});
</script>

<ActivityBridge
	onactivity={chrome.reveal}
	onhold={(held) => {
		pointerHeld = held;
	}}
/>
<svelte:window onkeydown={handleKeydown} />

<div
	class="player media-chrome-host"
	data-theme-scope="dark"
	data-chrome-hidden={!chromeVisible}
	bind:this={containerEl}
>
	{#if loadError}
		<p class="banner" role="alert">{loadError}</p>
	{:else if loading}
		<p class="status" role="status">Preparing playback…</p>
	{/if}

	{#if isWaiting && !loading && !loadError}
		<div class="buffering-spinner" role="status" aria-label="Buffering"></div>
	{/if}

	<div class={["video-container", { "has-jassub": subtitleManager?.isAss }]} >
		<!-- svelte-ignore a11y_media_has_caption -->
		<video
			bind:this={videoEl}
			tabindex="0"
			playsinline
			preload="metadata"
			style:object-fit={aspectMode}
			style:--sub-font-size={subtitleCueVars.fontSize}
			style:--sub-color={subtitleCueVars.color}
			style:--sub-bg={subtitleCueVars.background}
			style:--sub-text-shadow={subtitleCueVars.textShadow}
			style:--sub-font-family={subtitleCueVars.fontFamily}
			onpointerdown={() => {
				wasChromeVisibleOnPointerDown = chromeVisible;
			}}
			onclick={toggleVideoControls}
		></video>
	</div>

	<!-- Top Overlay Navigation Bar -->
	<div
		class={['top-overlay', 'media-chrome', 'media-chrome--top']}
		data-hidden={!chromeVisible}
		role="navigation"
		aria-label="Player navigation"
	>
		<div class="top-left">
			<a
				href="/"
				class="back-btn"
				onclick={async (e) => {
					e.preventDefault();
					await controller.report('stopped');
					if (typeof window !== 'undefined' && window.history.length > 1) {
						window.history.back();
					} else {
						await goto('/');
					}
				}}
				aria-label="Home"
				title="Close (Back)"
			>
				<ArrowLeft size={22} />
				<span class="visually-hidden">Home</span>
			</a>
			<h1 class="player-title" title={title}>{title}</h1>
		</div>
	</div>

	{#if activeSegment}
		<button
			type="button"
			class="skip-segment-btn"
			onclick={() => controller.seek(activeSegment.endSeconds)}
			aria-label={activeSegment.title ? `${activeSegment.label}: ${activeSegment.title}` : activeSegment.label}
		>
			<SkipForward size={16} />
			<span>{activeSegment.label}</span>
		</button>
	{/if}

	<!-- Bottom Overlay Controls Bar -->
	<div
		class={['bottom-overlay', 'media-chrome', 'media-chrome--bottom']}
		data-hidden={!chromeVisible}
		role="toolbar"
		aria-label="Player controls"
		tabindex="-1"
	>
		{#if openMenu}
			<div
				class="control-menu"
				role="menu"
				aria-label={openMenu === 'audio'
					? 'Audio tracks'
					: openMenu === 'subtitle'
						? 'Subtitle tracks'
						: openMenu === 'tracks'
							? 'Audio and subtitles'
							: openMenu === 'chapter'
								? 'Chapters'
								: openMenu === 'quality'
									? 'Playback quality'
									: openMenu === 'settings'
										? 'Player settings'
										: 'Playback speed'}
			>
				{#if openMenu === 'audio' || openMenu === 'subtitle' || openMenu === 'tracks'}
					{#if openMenu === 'audio' || (openMenu === 'tracks' && availableAudio.length > 1)}
						<div class="menu-heading" role="presentation">Audio</div>
						<button
							type="button"
							role="menuitemradio"
							aria-checked={audioTrackIndex === null}
							class={["menu-item", { "selected": audioTrackIndex === null }]}

							onclick={() => selectAudioTrack('')}
						>
							Default audio
						</button>
						{#each availableAudio as track (track.index)}
							<button
								type="button"
								role="menuitemradio"
								aria-checked={audioTrackIndex === track.index}
								class={["menu-item", { "selected": audioTrackIndex === track.index }]}

								onclick={() => selectAudioTrack(String(track.index))}
							>
								{track.title ?? track.language ?? 'Audio'} ({track.codec_name ?? '?'})
							</button>
						{/each}
					{/if}
					{#if openMenu === 'subtitle' || (openMenu === 'tracks' && (availableSubtitles.length > 0 || availableEmbeddedSubtitles.length > 0))}
						{#if !burnInSubtitles}
							<div class="menu-heading" role="presentation">Appearance</div>
							<button
								type="button"
								role="menuitem"
								class="menu-item"
								onclick={() => {
									openMenu = null;
									showSubSync = false;
									showSubStyle = true;
								}}
							>
								Subtitle style
							</button>
						{/if}
						<div class="menu-heading" role="presentation">Subtitles</div>
						<button
							type="button"
							role="menuitemradio"
							aria-checked={subtitleChoice === ''}
							class={["menu-item", { "selected": subtitleChoice === '' }]}

							onclick={() => selectSubtitle('')}
						>
							Subtitles off
						</button>
						{#each availableSubtitles as track (track.id)}
							<button
								type="button"
								role="menuitemradio"
								aria-checked={subtitleChoice === `ext:${track.id}`}
								class={["menu-item", { "selected": subtitleChoice === `ext:${track.id}` }]}

								onclick={() => selectSubtitle(`ext:${track.id}`)}
							>
								{track.name || track.language || 'Subtitles'} ({track.format})
							</button>
						{/each}
						{#each availableEmbeddedSubtitles as stream (stream.index)}
							<button
								type="button"
								role="menuitemradio"
								aria-checked={subtitleChoice === `emb:${stream.index}`}
								class={["menu-item", { "selected": subtitleChoice === `emb:${stream.index}` }]}

								onclick={() => selectSubtitle(`emb:${stream.index}`)}
							>
								{stream.title ?? stream.language ?? 'Subtitle'} (embedded)
							</button>
						{/each}
					{/if}
				{:else if openMenu === 'quality'}
					<div class="menu-heading" role="presentation">Quality</div>
					{#each QUALITY_OPTIONS as option (option.value)}
						<button
							type="button"
							role="menuitemradio"
							aria-checked={quality === option.value}
							class={["menu-item", { "selected": quality === option.value }]}

							onclick={() => selectQuality(option.value)}
						>
							<span>{option.label}</span>
							<span class="menu-item-detail">{option.detail}</span>
						</button>
					{/each}
				{:else if openMenu === 'settings'}
					<div class="menu-heading" role="presentation">Playback speed</div>
					{#each PLAYBACK_RATES as rate (rate)}
						<button
							type="button"
							role="menuitemradio"
							aria-checked={playbackRate === rate}
							class={["menu-item", { "selected": playbackRate === rate }]}

							onclick={() => selectPlaybackRate(rate)}
						>
							{rate}x
						</button>
					{/each}
					<div class="menu-heading" role="presentation">Quality</div>
					{#each QUALITY_OPTIONS as option (option.value)}
						<button
							type="button"
							role="menuitemradio"
							aria-checked={quality === option.value}
							class={["menu-item", { "selected": quality === option.value }]}

							onclick={() => selectQuality(option.value)}
						>
							<span>{option.label}</span>
							<span class="menu-item-detail">{option.detail}</span>
						</button>
					{/each}
					<div class="menu-heading" role="presentation">Aspect ratio</div>
					{#each ASPECT_MODES as option (option.value)}
						<button
							type="button"
							role="menuitemradio"
							aria-checked={aspectMode === option.value}
							class={["menu-item", { "selected": aspectMode === option.value }]}

							onclick={() => selectAspectMode(option.value)}
						>
							{option.label}
						</button>
					{/each}
					<div class="menu-heading" role="presentation">More</div>
					{#if !burnInSubtitles}
						<button
							type="button"
							role="menuitem"
							class="menu-item"
							onclick={() => {
								openMenu = null;
								showSubStyle = false;
								showSubSync = true;
							}}
						>
							Subtitle sync
						</button>
						<button
							type="button"
							role="menuitem"
							class="menu-item"
							onclick={() => {
								openMenu = null;
								showSubSync = false;
								showSubStyle = true;
							}}
						>
							Subtitle style
						</button>
					{/if}
					{#if info}
						<button
							type="button"
							role="menuitemcheckbox"
							aria-checked={showModeBadge}
							class={["menu-item", { "selected": showModeBadge }]}

							onclick={() => {
								showModeBadge = !showModeBadge;
								openMenu = null;
							}}
						>
							Stream info
						</button>
					{/if}
					<button
						type="button"
						role="menuitemcheckbox"
						aria-checked={isPip}
						class={["menu-item", { "selected": isPip }]}

						onclick={() => {
							openMenu = null;
							togglePip();
						}}
					>
						Picture in picture
					</button>
				{:else if openMenu === 'chapter'}
					<div class="menu-heading" role="presentation">Chapters</div>
					{#if isCompact}
						<button
							type="button"
							role="menuitem"
							class="menu-item"
							disabled={activeChapter <= 0}
							onclick={() => stepChapter(-1)}
						>
							Previous chapter
						</button>
						<button
							type="button"
							role="menuitem"
							class="menu-item"
							disabled={activeChapter >= chapterMarkers.length - 1}
							onclick={() => stepChapter(1)}
						>
							Next chapter
						</button>
					{/if}
					{#each chapterMarkers as marker, index (marker.startSeconds)}
						<button
							type="button"
							role="menuitemradio"
							aria-checked={index === activeChapter}
							class={["menu-item", { "selected": index === activeChapter }]}

							onclick={() => seekChapter(index)}
						>
							<span>{marker.title ?? `Chapter ${index + 1}`}</span>
							<span class="menu-item-detail">{formatTime(marker.startSeconds)}</span>
						</button>
					{/each}
				{:else}
					<div class="menu-heading" role="presentation">Playback speed</div>
					{#each PLAYBACK_RATES as rate (rate)}
						<button
							type="button"
							role="menuitemradio"
							aria-checked={playbackRate === rate}
							class={["menu-item", { "selected": playbackRate === rate }]}

							onclick={() => selectPlaybackRate(rate)}
						>
							{rate}x
						</button>
					{/each}
					<div class="menu-heading" role="presentation">Aspect ratio</div>
					{#each ASPECT_MODES as option (option.value)}
						<button
							type="button"
							role="menuitemradio"
							aria-checked={aspectMode === option.value}
							class={["menu-item", { "selected": aspectMode === option.value }]}

							onclick={() => selectAspectMode(option.value)}
						>
							{option.label}
						</button>
					{/each}
				{/if}
			</div>
		{/if}

		<!-- Seekbar with elapsed time on the left and total duration on the right -->
		<div class="seek-row">
			<span class="time-current" aria-live="off">{formatTime(displayedTime)}</span>
			<div
				class={["seekbar-container", { "scrubbing": isScrubbing }]}

				bind:this={seekbarEl}
				onclick={handleSeekbarClick}
				onpointerdown={handleSeekbarPointerDown}
				onpointermove={handleSeekbarPointerMove}
				onpointerup={handleSeekbarPointerUp}
				onpointercancel={handleSeekbarPointerCancel}
				onmouseenter={() => (isHoveringSeekbar = true)}
				onmouseleave={() => (isHoveringSeekbar = false)}
				role="slider"
				tabindex="0"
				aria-label="Seek timeline"
				aria-valuemin="0"
				aria-valuemax={duration}
				aria-valuenow={displayedTime}
				aria-valuetext={`${formatTime(displayedTime)} of ${formatTime(duration)}`}
				onkeydown={(e) => {
					const delta = seekbarArrowDelta(e, skipForward, skipBack);
					if (delta !== null) seekBy(delta);
				}}
			>
				<div class="seekbar-track">
					{#each bufferedRanges as range}
						<div
							class="buffered-bar"
							style="left: {range.startPct}%; width: {range.widthPct}%;"
						></div>
					{/each}
					<div class="played-bar" style="width: {displayedPct}%;"></div>
					{#each chapterMarkers as marker, index (marker.startSeconds)}
						<button
							type="button"
							class="chapter-marker"
							style="left: {marker.pct}%;"
							aria-label="Go to chapter: {marker.title ?? `Chapter ${index + 1}`} at {formatTime(
								marker.startSeconds
							)}"
							onclick={(e) => {
								e.stopPropagation();
								seekChapter(index);
							}}
						></button>
					{/each}
					<div class="scrub-thumb" style="left: {displayedPct}%;"></div>
				</div>

				{#if (isHoveringSeekbar || isScrubbing) && duration > 0}
					<div class="hover-tooltip" style="left: {hoverPct}%;">
						{#if hoverSprite}
							<div
								class="hover-sprite"
								style="background-image: url('{hoverSprite.url}'); background-position: -{hoverSprite.x}px -{hoverSprite.y}px; width: {hoverSprite.width}px; height: {hoverSprite.height}px;"
							></div>
						{/if}
						{#if hoverChapterTitle}
							<span class="hover-chapter">{hoverChapterTitle}</span>
						{/if}
						{formatTime(hoverTime)}
					</div>
				{/if}
			</div>
			<span class="time-remaining" title="Remaining time">
				-{formatTime(Math.max(0, duration - displayedTime))}
			</span>
		</div>

		<!-- Control Buttons Row -->
		<div class="controls-row">
			<div class="controls-left">
				<button
					type="button"
					class="icon-btn play-btn"
					onclick={togglePlay}
					title={isPaused ? 'Play (Space/k)' : 'Pause (Space/k)'}
					aria-label={isPaused ? 'Play' : 'Pause'}
				>
					{#if isPaused}
						<Play size={22} />
					{:else}
						<Pause size={22} />
					{/if}
				</button>

				<div class="controls-pill">
					<button
						type="button"
						class="icon-btn"
						onclick={() => seekBy(-skipBack)}
						title="Replay {skipBack} seconds (Left Arrow/j)"
						aria-label="Replay {skipBack} seconds"
					>
						<RotateCcw size={19} />
					</button>

					<button
						type="button"
						class="icon-btn"
						onclick={() => seekBy(skipForward)}
						title="Forward {skipForward} seconds (Right Arrow/l)"
						aria-label="Forward {skipForward} seconds"
					>
						<RotateCw size={19} />
					</button>
				</div>

				{#if !isCompact && chapterMarkers.length > 0}
					<div class="controls-pill">
						<button
							type="button"
							class="icon-btn"
							onclick={() => stepChapter(-1)}
							disabled={activeChapter <= 0}
							title="Previous chapter (PageUp)"
							aria-label="Previous chapter"
						>
							<SkipBack size={18} />
						</button>
						<button
							type="button"
							class="icon-btn"
							onclick={() => stepChapter(1)}
							disabled={activeChapter >= chapterMarkers.length - 1}
							title="Next chapter (PageDown)"
							aria-label="Next chapter"
						>
							<SkipForward size={18} />
						</button>
					</div>
				{/if}

				{#if !isCompact}
					<!-- Volume; the slider reveals on hover or focus -->
					<div class="volume-group">
						<button
							type="button"
							class="icon-btn"
							onclick={toggleMute}
							title={isMuted ? 'Unmute (m)' : 'Mute (m)'}
							aria-label={isMuted ? 'Unmute' : 'Mute'}
						>
							{#if isMuted || volume === 0}
								<VolumeX size={20} />
							{:else if volume < 0.5}
								<Volume1 size={20} />
							{:else}
								<Volume2 size={20} />
							{/if}
						</button>
						<div class="volume-slider-wrap">
							<input
								type="range"
								min="0"
								max="1"
								step="0.05"
								value={isMuted ? 0 : volume}
								oninput={(e) => handleVolumeInput(Number.parseFloat(e.currentTarget.value))}
								class="volume-slider"
								aria-label="Volume slider"
							/>
						</div>
					</div>
				{/if}
			</div>

			{#if endsAt}
				<span class="end-time" title="Ends at {endsAt}">End at {endsAt}</span>
			{/if}

			<div class="controls-right">
				<div class="controls-pill">
					<!-- Chapters -->
					{#if chapterMarkers.length > 0}
						<button
							type="button"
							class={["icon-btn", { "active": openMenu === 'chapter' }]}

							onclick={() => toggleMenu('chapter')}
							title="Chapters"
							aria-label="Chapters"
							aria-haspopup="menu"
							aria-expanded={openMenu === 'chapter'}
						>
							<ListVideo size={18} />
						</button>
					{/if}

					{#if isCompact}
						{#if availableAudio.length > 1 || availableSubtitles.length > 0 || availableEmbeddedSubtitles.length > 0}
							<button
								type="button"
								class={["icon-btn", { "active": openMenu === 'tracks' ||
									audioTrackIndex !== null ||
									subtitleChoice !== '' }]}

								onclick={() => toggleMenu('tracks')}
								title="Audio & Subtitles"
								aria-label="Audio and subtitles"
								aria-haspopup="menu"
								aria-expanded={openMenu === 'tracks'}
							>
								{#if availableSubtitles.length > 0 || availableEmbeddedSubtitles.length > 0}
									<Captions size={19} />
								{:else}
									<Languages size={18} />
								{/if}
							</button>
						{/if}
					{:else}
						<!-- Audio selector -->
						{#if availableAudio.length > 1}
							<button
								type="button"
								class={["icon-btn", { "active": openMenu === 'audio' || audioTrackIndex !== null }]}

								onclick={() => toggleMenu('audio')}
								title="Audio track"
								aria-label="Select audio track"
								aria-haspopup="menu"
								aria-expanded={openMenu === 'audio'}
							>
								<Languages size={18} />
							</button>
						{/if}

						<!-- Subtitles selector -->
						{#if availableSubtitles.length > 0 || availableEmbeddedSubtitles.length > 0}
							<button
								type="button"
								class={["icon-btn", { "active": openMenu === 'subtitle' || subtitleChoice !== '' }]}

								onclick={() => toggleMenu('subtitle')}
								title="Subtitles"
								aria-label="Select subtitle track"
								aria-haspopup="menu"
								aria-expanded={openMenu === 'subtitle'}
							>
								<Captions size={19} />
							</button>

							{#if !burnInSubtitles}
								<!-- Subtitle Sync Button -->
								<button
									type="button"
									class={["icon-btn", { "active": showSubSync }]}

									onclick={() => {
										openMenu = null;
										showSubSync = !showSubSync;
									}}
									title="Subtitle Sync / Calibration"
									aria-label="Subtitle synchronization"
								>
									<SlidersHorizontal size={18} />
								</button>
							{/if}
						{/if}
					{/if}

				{#if !isCompact}
					<!-- Playback speed / settings -->
					<button
						type="button"
						class={["icon-btn", { "active": openMenu === 'speed' || playbackRate !== 1 }]}

						onclick={() => toggleMenu('speed')}
						title="Playback speed"
						aria-label="Playback speed"
						aria-haspopup="menu"
						aria-expanded={openMenu === 'speed'}
					>
						<Settings size={18} />
					</button>

					<!-- Quality selector -->
					<button
						type="button"
						class={["icon-btn", { "active": openMenu === 'quality' || quality !== 'auto' }]}

						onclick={() => toggleMenu('quality')}
						title="Playback quality"
						aria-label="Playback quality"
						aria-haspopup="menu"
						aria-expanded={openMenu === 'quality'}
					>
						<MonitorPlay size={18} />
					</button>

					<!-- Stream Info -->
					{#if info}
						<button
							type="button"
							class={["icon-btn", { "active": showModeBadge }]}

							onclick={() => (showModeBadge = !showModeBadge)}
							title="Stream Info / Transcode Status"
							aria-label="Stream information"
						>
							<Info size={19} />
						</button>
					{/if}
				{:else}
					<!-- Settings groups speed, quality, subtitle sync, PiP and info -->
					<button
						type="button"
						class={["icon-btn", { "active": openMenu === 'settings' }]}

						onclick={() => toggleMenu('settings')}
						title="Player settings"
						aria-label="Player settings"
						aria-haspopup="menu"
						aria-expanded={openMenu === 'settings'}
					>
						<Settings2 size={18} />
					</button>
				{/if}

				{#if !isCompact}
					<!-- Picture in Picture -->
					<button
						type="button"
						class="icon-btn"
						onclick={togglePip}
						title="Picture in Picture (p)"
						aria-label="Picture in picture"
					>
						<PictureInPicture2 size={19} />
					</button>
				{/if}

				<!-- Fullscreen -->
				<button
					type="button"
					class="icon-btn"
					onclick={toggleFullscreen}
					title={isFullscreen ? 'Exit Fullscreen (f)' : 'Fullscreen (f)'}
					aria-label={isFullscreen ? 'Exit Fullscreen' : 'Fullscreen'}
				>
					{#if isFullscreen}
						<Minimize size={20} />
					{:else}
						<Maximize size={20} />
					{/if}
				</button>
				</div>
			</div>
		</div>
	</div>

	<!-- Subtitle Sync Control Modal -->
	{#if showSubSync && !burnInSubtitles}
		<SubtitleSyncControl
			{itemId}
			currentOffset={currentSubOffset}
			onOffsetChange={handleOffsetSyncChange}
			onClose={() => (showSubSync = false)}
		/>
	{/if}

	<!-- Subtitle Appearance Modal -->
	{#if showSubStyle && !burnInSubtitles}
		<SubtitleStyleControl
			style={subtitleStyle}
			onStyleChange={(next) => (subtitleStyle = next)}
			onClose={() => (showSubStyle = false)}
		/>
	{/if}

	<!-- Mode Badge Popup -->
	{#if showModeBadge && info}
		<div
			class="mode-badge-popup"
			role="status"
			title={(info.reasons ?? []).join('\n')}
		>
			<div class="mode-badge-header">
				<span class="mode-line mode-headline">{playbackModeDetail()}</span>
				<button
					type="button"
					class="mode-badge-close"
					onclick={() => (showModeBadge = false)}
					aria-label="Close stream information"
					title="Close"
				>
					<X size={14} />
				</button>
			</div>
			<span class="mode-line">{videoStreamDetail()}</span>
			<span class="mode-line">{audioStreamDetail()}</span>
			{#if info.mode === 'transcode_hls'}
				<span class="mode-line">
					{#if transcodeStats?.is_paused}
						Transcode: paused
					{:else if transcodeStats?.fps != null}
						Transcode: {transcodeStats.fps.toFixed(1)} fps{#if transcodeStats.speed}
							({transcodeStats.speed})
						{/if}
					{:else}
						Transcode: starting…
					{/if}
				</span>
			{/if}
			<div class="stats-panel" role="status" aria-label="Stream statistics">
				<span class="stats-label">Bitrate</span>
				<span class="stats-value">{formatBitrate(streamBitrate)}</span>
				{#if streamStats && streamStats.levelBitrate > 0}
					<span class="stats-label">Rendition</span>
					<span class="stats-value">{formatBitrate(streamStats.levelBitrate)}</span>
				{/if}
				{#if streamStats && streamStats.bandwidthEstimate > 0}
					<span class="stats-label">Bandwidth</span>
					<span class="stats-value">{formatBitrate(streamStats.bandwidthEstimate)}</span>
				{/if}
				{#if streamStats && streamStats.measuredBitrate > 0}
					<span class="stats-label">Segment</span>
					<span class="stats-value">{formatBitrate(streamStats.measuredBitrate)}</span>
				{/if}
				{#if transcodeStats?.fps != null}
					<span class="stats-label">Encoder</span>
					<span class="stats-value">
						{transcodeStats.fps.toFixed(1)} fps{#if transcodeStats.speed} {transcodeStats.speed}{/if}
					</span>
				{/if}
			</div>
		</div>
	{/if}
</div>

<style>
	.player {
		position: relative;
		width: 100%;
		height: 100vh;
		background: var(--player-bg);
		overflow: hidden;
		display: flex;
		flex-direction: column;
		user-select: none;
	}

	.video-container {
		width: 100%;
		height: 100%;
		flex: 1;
		min-height: 0;
		background: var(--player-bg);
		overflow: hidden;
		position: relative;
		margin: 0;
		display: flex;
		align-items: center;
		justify-content: center;
	}

	video {
		width: 100%;
		height: 100%;
		background-color: var(--player-bg);
		border-radius: 0;
	}

	video:focus-visible {
		outline: 2px solid var(--focus);
		outline-offset: -2px;
	}

	video::cue {
		font-size: var(--sub-font-size, 100%);
		color: var(--sub-color, var(--on-media));
		background-color: var(--sub-bg, color-mix(in srgb, var(--player-bg) 75%, transparent));
		text-shadow: var(--sub-text-shadow, 0 2px 4px color-mix(in srgb, var(--player-bg) 90%, transparent));
		font-family: var(--sub-font-family, system-ui, -apple-system, sans-serif);
	}

	/* Prevent WebKit/Chromium shadow-DOM cue containers from painting a second
	   backdrop box behind the styled ::cue background. */
	video::-webkit-media-text-track-display,
	video::-webkit-media-text-track-display-backdrop {
		background-color: transparent !important;
	}

	:global(.video-container .JASSUB) {
		position: absolute;
		top: 0;
		left: 0;
		width: 100%;
		height: 100%;
		pointer-events: none;
		z-index: 1;
		/* Prevent Android Chromium's SurfaceControl overlay processor from promoting
		   the OffscreenCanvas to the hardware underlay instead of <video>. */
		filter: opacity(1);
	}

	/* Chrome positioning, dark gradient scrim, fade and hidden state come from
	   the shared chrome.css stylesheet. */
	.top-overlay {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 1rem;
		padding: 1rem 1.5rem 2rem;
	}

	.top-left {
		display: flex;
		align-items: center;
		gap: 0.75rem;
		min-width: 0;
		flex: 1;
	}

	.back-btn {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 2.5rem;
		height: 2.5rem;
		border-radius: var(--radius-full);
		background: transparent;
		border: none;
		color: var(--on-media);
		cursor: pointer;
		text-decoration: none;
		flex-shrink: 0;
		transition:
			background 0.15s ease,
			color 0.15s ease;
	}

	.back-btn:hover {
		background: color-mix(in srgb, var(--on-media) 20%, transparent);
		color: var(--accent);
		text-decoration: none;
	}

	.player-title {
		font-size: 1rem;
		font-weight: 600;
		color: var(--on-media);
		margin: 0;
		padding: 0.25rem 0;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}

	.bottom-overlay {
		display: flex;
		flex-direction: column;
		gap: 0.5rem;
		padding: 2.5rem 1.5rem 1rem;
	}

	.seek-row {
		display: flex;
		align-items: center;
		gap: 0.65rem;
		width: 100%;
	}

	.seekbar-container {
		position: relative;
		flex: 1;
		min-width: 0;
		height: 1.25rem;
		display: flex;
		align-items: center;
		cursor: pointer;
		touch-action: none;
	}

	.seekbar-container:focus-visible {
		outline: 2px solid var(--focus);
		outline-offset: 2px;
		border-radius: var(--radius-xs);
	}

	.seekbar-track {
		position: relative;
		width: 100%;
		height: 5px;
		background: color-mix(in srgb, var(--on-media) 25%, transparent);
		border-radius: 3px;
		transition: height 0.15s ease;
	}

	.seekbar-container:hover .seekbar-track,
	.seekbar-container:focus-visible .seekbar-track,
	.seekbar-container.scrubbing .seekbar-track {
		height: 8px;
	}

	.buffered-bar {
		position: absolute;
		top: 0;
		bottom: 0;
		background: color-mix(in srgb, var(--on-media) 40%, transparent);
		border-radius: 3px;
		pointer-events: none;
	}

	.played-bar {
		position: absolute;
		top: 0;
		bottom: 0;
		left: 0;
		background: var(--accent);
		border-radius: 3px;
		pointer-events: none;
	}

	.scrub-thumb {
		position: absolute;
		top: 50%;
		width: 13px;
		height: 13px;
		border-radius: var(--radius-full);
		background: var(--on-media);
		transform: translate(-50%, -50%) scale(0);
		box-shadow: 0 0 6px color-mix(in srgb, var(--player-bg) 60%, transparent);
		pointer-events: none;
		transition: transform 0.15s ease;
	}

	.seekbar-container:hover .scrub-thumb,
	.seekbar-container:focus-visible .scrub-thumb,
	.seekbar-container.scrubbing .scrub-thumb {
		transform: translate(-50%, -50%) scale(1);
	}

	.hover-tooltip {
		position: absolute;
		bottom: 1.5rem;
		transform: translateX(-50%);
		background: var(--overlay-menu-bg);
		border: 1px solid var(--border);
		border-radius: var(--radius-xs);
		padding: 0.2rem 0.45rem;
		font-size: 0.75rem;
		font-family: var(--font-mono);
		color: var(--on-media);
		pointer-events: none;
		white-space: nowrap;
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 0.1rem;
	}

	.hover-chapter {
		font-family: inherit;
		font-size: 0.75rem;
		color: color-mix(in srgb, var(--on-media) 70%, transparent);
		max-width: 14rem;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.hover-sprite {
		position: absolute;
		bottom: 100%;
		left: 50%;
		transform: translateX(-50%);
		margin-bottom: 0.35rem;
		background-repeat: no-repeat;
		border: 1px solid var(--border);
		border-radius: var(--radius-xs);
		box-shadow: 0 4px 16px color-mix(in srgb, var(--player-bg) 55%, transparent);
	}

	.chapter-marker {
		position: absolute;
		top: 0;
		bottom: 0;
		width: 2px;
		padding: 0;
		border: none;
		background: color-mix(in srgb, var(--on-media) 55%, transparent);
		transform: translateX(-50%);
		cursor: pointer;
		border-radius: 1px;
		transition: background 0.15s ease;
	}

	.seekbar-container:hover .chapter-marker,
	.seekbar-container:focus-visible .chapter-marker {
		background: color-mix(in srgb, var(--on-media) 75%, transparent);
	}

	.chapter-marker:focus-visible {
		outline: 2px solid var(--focus);
		outline-offset: 2px;
	}

	.controls-row {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 0.75rem;
		width: 100%;
	}

	.controls-left,
	.controls-right {
		display: flex;
		align-items: center;
		gap: 0.5rem;
		flex: 1 1 0;
		flex-wrap: wrap;
	}

	.controls-right {
		justify-content: flex-end;
	}

	.controls-pill {
		display: inline-flex;
		align-items: center;
		gap: 0.15rem;
		border-radius: var(--radius-full);
		padding: 0.2rem 0.35rem;
	}

	.icon-btn {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		background: transparent;
		border: none;
		color: var(--on-media);
		padding: 0.42rem;
		border-radius: var(--radius-full);
		cursor: pointer;
		transition:
			background 0.15s ease,
			color 0.15s ease;
	}

	.icon-btn:hover {
		background: color-mix(in srgb, var(--on-media) 18%, transparent);
		color: var(--on-media);
	}

	.icon-btn.active {
		color: var(--accent);
	}

	.icon-btn:disabled {
		opacity: 0.4;
		cursor: default;
	}

	.icon-btn:disabled:hover {
		background: transparent;
		color: var(--on-media);
	}

	.icon-btn:focus-visible {
		outline: 2px solid var(--focus);
		outline-offset: 2px;
	}

	.play-btn {
		width: 2.5rem;
		height: 2.5rem;
		padding: 0;
		background: transparent;
	}

	.play-btn:hover {
		background: color-mix(in srgb, var(--on-media) 20%, transparent);
	}

	.end-time {
		flex: 0 0 auto;
		font-size: 0.875rem;
		font-family: var(--font-mono);
		color: var(--on-media);
		padding: 0.35rem 0.5rem;
		border-radius: var(--radius-full);
		white-space: nowrap;
		font-variant-numeric: tabular-nums;
		text-align: center;
	}

	.volume-group {
		display: flex;
		align-items: center;
		gap: 0.25rem;
		border-radius: var(--radius-full);
		padding: 0.2rem;
		transition: padding-right 0.18s ease;
	}

	.volume-group:hover,
	.volume-group:focus-within {
		padding-right: 0.65rem;
	}

	.volume-slider-wrap {
		display: flex;
		align-items: center;
		max-width: 0;
		opacity: 0;
		overflow: hidden;
		transition:
			max-width 0.18s ease,
			opacity 0.18s ease;
	}

	.volume-group:hover .volume-slider-wrap,
	.volume-group:focus-within .volume-slider-wrap {
		max-width: 5rem;
		opacity: 1;
	}

	.volume-slider {
		width: 4.5rem;
		height: 4px;
		accent-color: var(--accent);
		cursor: pointer;
	}

	.time-current,
	.time-remaining {
		font-size: 0.875rem;
		font-family: var(--font-mono);
		color: var(--on-media);
		padding: 0.2rem 0.4rem;
		border-radius: var(--radius-full);
		white-space: nowrap;
		font-variant-numeric: tabular-nums;
	}

	.time-remaining {
		color: color-mix(in srgb, var(--on-media) 85%, transparent);
	}

	.control-menu {
		position: absolute;
		right: 1.5rem;
		bottom: 100%;
		z-index: 20;
		display: flex;
		flex-direction: column;
		gap: 0.1rem;
		min-width: 11rem;
		max-width: min(20rem, 80vw);
		max-height: 22rem;
		overflow-y: auto;
		margin-bottom: 0.4rem;
		padding: 0.4rem;
		background: var(--overlay-menu-bg);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		box-shadow: 0 8px 24px color-mix(in srgb, var(--player-bg) 55%, transparent);
		backdrop-filter: blur(10px);
	}

	.menu-heading {
		padding: 0.3rem 0.6rem 0.2rem;
		font-size: 0.75rem;
		font-weight: 600;
		letter-spacing: 0.06em;
		text-transform: uppercase;
		color: var(--text-muted);
	}

	.menu-item {
		background: transparent;
		border: none;
		border-radius: var(--radius-sm);
		padding: 0.45rem 0.6rem;
		color: var(--text);
		font-size: 0.875rem;
		text-align: left;
		cursor: pointer;
	}

	.menu-item:hover,
	.menu-item:focus-visible {
		background: color-mix(in srgb, var(--on-media) 12%, transparent);
		color: var(--on-media);
	}

	.menu-item.selected {
		color: var(--accent);
		font-weight: 600;
	}

	.menu-item-detail {
		margin-left: 0.5rem;
		color: var(--text-muted);
		font-size: 0.75rem;
		font-weight: 400;
	}

	.buffering-spinner {
		position: absolute;
		top: 50%;
		left: 50%;
		width: 3.5rem;
		height: 3.5rem;
		margin-top: -1.75rem;
		margin-left: -1.75rem;
		border: 3px solid color-mix(in srgb, var(--on-media) 20%, transparent);
		border-top-color: var(--accent);
		border-radius: var(--radius-full);
		animation: spin 0.8s linear infinite;
		pointer-events: none;
		z-index: 5;
	}

	@keyframes spin {
		to {
			transform: rotate(360deg);
		}
	}

	.mode-badge-popup {
		position: absolute;
		top: 4.5rem;
		right: 1.5rem;
		z-index: 15;
		display: flex;
		flex-direction: column;
		gap: 0.2rem;
		font-size: 0.875rem;
		font-family: var(--font-mono);
		font-weight: 500;
		letter-spacing: 0.02em;
		color: var(--on-media);
		background: var(--overlay-menu-bg);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 0.55rem 0.8rem;
		box-shadow: 0 4px 16px color-mix(in srgb, var(--player-bg) 50%, transparent);
		pointer-events: auto;
	}

	.mode-badge-header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 0.75rem;
	}

	.mode-badge-close {
		background: transparent;
		border: none;
		color: var(--text-muted);
		cursor: pointer;
		padding: 0.15rem;
		border-radius: var(--radius-xs);
		display: flex;
		align-items: center;
		justify-content: center;
		flex-shrink: 0;
		transition:
			color 0.15s ease,
			background 0.15s ease;
	}

	.mode-badge-close:hover {
		color: var(--on-media);
		background: var(--surface-raised);
	}

	.mode-badge-close:focus-visible {
		outline: 2px solid var(--focus);
		outline-offset: 2px;
	}

	.mode-line {
		white-space: nowrap;
	}

	.mode-headline {
		font-weight: 700;
		color: var(--accent);
	}

	.stats-panel {
		display: grid;
		grid-template-columns: auto auto;
		gap: 0.12rem 0.75rem;
		margin-top: 0.3rem;
		padding-top: 0.3rem;
		border-top: 1px solid var(--border);
	}

	.stats-label {
		color: var(--text-muted);
	}

	.stats-value {
		font-variant-numeric: tabular-nums;
		text-align: right;
	}

	.banner {
		position: absolute;
		top: 50%;
		left: 50%;
		transform: translate(-50%, -50%);
		z-index: 25;
		background: var(--surface);
		border: 1px solid var(--border);
		border-left: 4px solid var(--danger);
		border-radius: var(--radius);
		padding: 1rem 1.5rem;
		color: var(--text);
		max-width: min(90vw, 30rem);
		box-shadow: 0 8px 30px color-mix(in srgb, var(--player-bg) 50%, transparent);
	}

	.status {
		position: absolute;
		top: 50%;
		left: 50%;
		transform: translate(-50%, -50%);
		z-index: 25;
		color: var(--text-muted);
		font-size: 1rem;
		background: color-mix(in srgb, var(--surface) 92%, transparent);
		padding: 0.75rem 1.5rem;
		border-radius: var(--radius);
		border: 1px solid var(--border);
	}

	.skip-segment-btn {
		position: absolute;
		right: 1.5rem;
		bottom: 6.25rem;
		z-index: 24;
		display: inline-flex;
		align-items: center;
		gap: 0.45rem;
		padding: 0.55rem 1rem;
		border-radius: var(--radius-full);
		border: 1px solid color-mix(in srgb, var(--on-media) 25%, transparent);
		background: color-mix(in srgb, var(--bg) 92%, transparent);
		color: var(--text);
		font-size: 0.875rem;
		font-weight: 600;
		cursor: pointer;
		box-shadow: 0 6px 20px color-mix(in srgb, var(--player-bg) 45%, transparent);
		transition:
			background-color 140ms ease,
			border-color 140ms ease,
			transform 140ms ease;
	}

	.skip-segment-btn:hover {
		background: color-mix(in srgb, var(--accent) 92%, transparent);
		border-color: var(--accent);
		color: var(--on-accent);
	}

	.skip-segment-btn:focus-visible {
		outline: 2px solid var(--focus);
		outline-offset: 2px;
	}

	@media (max-width: 720px) {
		/* Compact screens need the full row for transport controls. */
		.end-time {
			display: none;
		}

		.skip-segment-btn {
			right: 1rem;
			bottom: 5.75rem;
			padding: 0.45rem 0.85rem;
			font-size: 0.875rem;
		}
	}
</style>
