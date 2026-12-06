export type MediaSegmentType = 'intro' | 'outro' | 'recap' | 'preview' | 'commercial';

export interface RawMediaSegment {
	type?: string;
	start_seconds?: number;
	end_seconds?: number;
	title?: string | null;
}

export interface MediaSegment {
	type: MediaSegmentType;
	startSeconds: number;
	endSeconds: number;
	title: string | null;
	label: string;
}

const SEGMENT_LABELS: Record<MediaSegmentType, string> = {
	intro: 'Skip Intro',
	outro: 'Skip Credits',
	recap: 'Skip Recap',
	preview: 'Skip Preview',
	commercial: 'Skip Ad'
};

function isSegmentType(value: unknown): value is MediaSegmentType {
	return (
		value === 'intro' ||
		value === 'outro' ||
		value === 'recap' ||
		value === 'preview' ||
		value === 'commercial'
	);
}

/**
 * Normalize server media segments onto the player's content timeline.
 *
 * Uses `displayTime` so direct-play container offsets and HLS zero-based
 * timelines produce matching seek targets.
 */
export function buildMediaSegments(
	raw: readonly RawMediaSegment[],
	displayTime: (rawSeconds: number) => number,
	duration: number
): MediaSegment[] {
	if (!Number.isFinite(duration) || duration <= 0) return [];
	const segments: MediaSegment[] = [];
	for (const item of raw) {
		if (!isSegmentType(item.type)) continue;
		if (
			typeof item.start_seconds !== 'number' ||
			!Number.isFinite(item.start_seconds) ||
			typeof item.end_seconds !== 'number' ||
			!Number.isFinite(item.end_seconds)
		) {
			continue;
		}
		const startSeconds = Math.max(0, displayTime(item.start_seconds));
		const endSeconds = Math.min(duration, displayTime(item.end_seconds));
		if (endSeconds <= startSeconds) continue;
		segments.push({
			type: item.type,
			startSeconds,
			endSeconds,
			title: item.title ?? null,
			label: SEGMENT_LABELS[item.type]
		});
	}
	return segments.sort((a, b) => a.startSeconds - b.startSeconds);
}

/**
 * Return the active segment at `contentSeconds`, or `null` if none applies.
 *
 * Hides within the final 0.5s of the segment so the skip button does not
 * linger right as the segment finishes.
 */
export function activeMediaSegment(
	segments: readonly MediaSegment[],
	contentSeconds: number
): MediaSegment | null {
	if (!Number.isFinite(contentSeconds) || segments.length === 0) return null;
	for (const segment of segments) {
		if (contentSeconds >= segment.startSeconds && contentSeconds < segment.endSeconds - 0.5) {
			return segment;
		}
	}
	return null;
}
