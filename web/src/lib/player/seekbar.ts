/**
 * Seekbar time normalization for media with a container presentation offset.
 *
 * HTML media elements (and Hearth's probe data) report timestamps in raw
 * container time. Containers such as MKV can start well after zero, so a raw
 * `currentTime` of 70s may be only 60s into the actual content. The seekbar,
 * its buffered overlay and all time labels work in content time, which is
 * raw time minus the container's `start_time_seconds`.
 *
 * The same conversion must be applied to the denominator (duration) as to the
 * numerator (currentTime / buffered ranges). Mixing the two scales stretches
 * the seekbar and makes the buffered bar drift away from the playhead — most
 * visibly when playback resumes at a saved raw position.
 */

/** Convert a raw container timestamp into the content-time value the UI uses. */
export function contentTime(rawSeconds: number, startOffsetSeconds: number): number {
	return Math.max(0, rawSeconds - Math.max(0, startOffsetSeconds));
}

/**
 * UI timeline length for a media resource. Both the media element's `duration`
 * and the probed file duration report raw container time, so the container
 * offset has to be removed here too. Returns 0 for unknown/non-finite values.
 */
export function contentDuration(rawDuration: number, startOffsetSeconds: number): number {
	if (!Number.isFinite(rawDuration) || rawDuration <= 0) return 0;
	return contentTime(rawDuration, startOffsetSeconds);
}

/**
 * Pick the raw duration to report as the total timeline length.
 *
 * An HLS event playlist grows while ffmpeg produces segments, so the media
 * element's `duration` only covers the encoded-so-far part of the video. The
 * probed file duration is the authoritative total, so keep the larger of the
 * two. Returns 0 for unknown/non-finite values.
 */
export function mediaDuration(rawDuration: number, expectedDuration: number): number {
	const raw = Number.isFinite(rawDuration) && rawDuration > 0 ? rawDuration : 0;
	const expected = Number.isFinite(expectedDuration) && expectedDuration > 0 ? expectedDuration : 0;
	return Math.max(raw, expected);
}

/** Chapter as supplied by `playback-info` (raw container timestamps). */
export interface RawChapter {
	index?: number;
	start_seconds?: number;
	end_seconds?: number;
	title?: string | null;
}

/** Chapter normalized to the content timeline used by the seekbar. */
export interface ChapterMarker {
	/** Content-time seek target in seconds. */
	startSeconds: number;
	/** Position of the tick as a percentage of the content duration. */
	pct: number;
	title: string | null;
}

/**
 * Normalize probe chapters onto the content timeline.
 *
 * `displayTime` is the controller's raw-to-content conversion, so direct play
 * (which has a container start offset) and HLS (which starts at zero) agree on
 * the same target. A chapter at content zero is kept: it is the active chapter
 * from the start of playback.
 */
export function buildChapterMarkers(
	raw: readonly RawChapter[],
	displayTime: (rawSeconds: number) => number,
	duration: number
): ChapterMarker[] {
	if (!Number.isFinite(duration) || duration <= 0) return [];
	return raw
		.filter((chapter) => typeof chapter.start_seconds === 'number' && Number.isFinite(chapter.start_seconds))
		.map((chapter) => {
			const startSeconds = displayTime(chapter.start_seconds as number);
			return {
				startSeconds,
				pct: (startSeconds / duration) * 100,
				title: chapter.title ?? null
			};
		})
		.filter((marker) => marker.startSeconds >= 0 && marker.startSeconds < duration)
		.sort((a, b) => a.startSeconds - b.startSeconds);
}

/**
 * Index of the chapter containing a content-time position.
 *
 * The chapter becomes active at its exact start timestamp. Returns -1 when
 * there are no chapters.
 */
export function activeChapterIndex(
	markers: readonly ChapterMarker[],
	contentSeconds: number
): number {
	if (markers.length === 0) return -1;
	const time = Number.isFinite(contentSeconds) ? contentSeconds : 0;
	let active = 0;
	for (let i = 0; i < markers.length; i += 1) {
		if (markers[i].startSeconds > time) break;
		active = i;
	}
	return active;
}
