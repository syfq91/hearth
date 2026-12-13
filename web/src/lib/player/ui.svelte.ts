/** Shared UI state for the two music player views (mini dock + full page). */

import type { S } from '../api/types';
import { readReplayGainPreference, writeReplayGainPreference } from './replaygain';

export const playerUi = $state<{
	/** Full-page player overlay. */
	expanded: boolean;
	/** Tokenized artwork URL resolved by the component that owns the audio element. */
	artworkSrc: string | null;
	/** Lyrics for the current track, resolved by AudioBar; null when none exist. */
	lyrics: S['TrackLyricsResponse'] | null;
	/** Whether the fullscreen lyrics view is open over the mini dock. */
	lyricsOpen: boolean;
	currentTime: number;
	duration: number;
	/** True while the user drags a seekbar, so time updates do not fight it. */
	scrubbing: boolean;
	volume: number;
	/** Mirrors the reader header's visibility so the dock can fade with it. */
	readerChromeVisible: boolean;
	/**
	 * Distance in px from the viewport bottom to the top of the reader status
	 * bar (the percentage/chapter/page footer). The overlay dock sits above it
	 * instead of covering it; 0 when no reader status bar is mounted.
	 */
	readerStatusBarOffset: number;
	/**
	 * Opt-in ReplayGain leveling. Off by default: the Web Audio graph it needs
	 * suspends in background tabs on mobile, stopping the music.
	 */
	replayGain: boolean;
}>({
	expanded: false,
	artworkSrc: null,
	lyrics: null,
	lyricsOpen: false,
	currentTime: 0,
	duration: 0,
	scrubbing: false,
	volume: 1,
	readerChromeVisible: true,
	readerStatusBarOffset: 0,
	replayGain: false
});

function browserStorage(): Storage | null {
	return typeof localStorage === 'undefined' ? null : localStorage;
}

/** Load the persisted preference before the audio element is created. */
export function loadReplayGain(): void {
	playerUi.replayGain = readReplayGainPreference(browserStorage());
}

/** Toggle leveling and remember the choice for future visits. */
export function setReplayGain(enabled: boolean): void {
	playerUi.replayGain = enabled;
	writeReplayGainPreference(browserStorage(), enabled);
}

/** Last non-zero volume, for mute toggling. */
let lastVolume = 1;

export function openFullPlayer(): void {
	playerUi.lyricsOpen = false;
	playerUi.expanded = true;
}

export function closeFullPlayer(): void {
	playerUi.expanded = false;
}

/** Minimize to the dock and show lyrics fullscreen. */
export function openLyrics(): void {
	playerUi.expanded = false;
	playerUi.lyricsOpen = true;
}

export function closeLyrics(): void {
	playerUi.lyricsOpen = false;
}

export function toggleMute(): void {
	if (playerUi.volume > 0) {
		lastVolume = playerUi.volume;
		playerUi.volume = 0;
	} else {
		playerUi.volume = lastVolume > 0 ? lastVolume : 1;
	}
}

/** Keep `lastVolume` in sync after a direct slider change. */
export function rememberVolume(value: number): void {
	if (value > 0) lastVolume = value;
}

export function formatTime(seconds: number): string {
	if (!Number.isFinite(seconds) || seconds < 0) return '0:00';
	const m = Math.floor(seconds / 60);
	const s = Math.floor(seconds % 60);
	return `${m}:${s.toString().padStart(2, '0')}`;
}

/** Time left in a track, displayed as a countdown (for example `-3:29`). */
export function formatRemaining(current: number, duration: number): string {
	if (!Number.isFinite(duration) || duration <= 0) return '0:00';
	const left = Number.isFinite(current) ? Math.max(0, duration - current) : duration;
	return `-${formatTime(left)}`;
}
