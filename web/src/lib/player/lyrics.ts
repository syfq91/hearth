/** Pure helpers for rendering (possibly synced) track lyrics in the player. */

interface LyricLineLike {
	/** Optional to match the generated API type, where the field may be absent. */
	time_seconds?: number | null;
	text: string;
}

/**
 * Index of the last timed line at or before `seconds`, or -1 when playback is
 * before the first line (or the lyrics are unsynced). Lines must be sorted by
 * `time_seconds`, which the lyrics endpoint guarantees for synced lyrics.
 */
export function activeLyricIndex(lines: readonly LyricLineLike[], seconds: number): number {
	let active = -1;
	for (let index = 0; index < lines.length; index++) {
		const time = lines[index].time_seconds;
		if (time == null) continue;
		if (time > seconds) break;
		active = index;
	}
	return active;
}
