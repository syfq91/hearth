/**
 * Hover-preview sprite coordinates.
 *
 * The server samples one frame every `interval_seconds` and lays them out in
 * `columns` across a single JPEG. This pure helper mirrors that math so the
 * tooltip only needs a background-position.
 */
import type { S } from '../api/types';

export type TrickplayInfo = NonNullable<S['PlaybackInfoResponse']['trickplay']>;

export interface SpriteFrame {
	index: number;
	x: number;
	y: number;
}

/** Frame containing a content-time position, with its sprite pixel offset. */
export function trickplayFrame(info: TrickplayInfo, seconds: number): SpriteFrame | null {
	if (!Number.isFinite(seconds) || seconds < 0) return null;
	if (info.interval_seconds <= 0 || info.count <= 0 || info.columns <= 0) return null;
	const index = Math.floor(seconds / info.interval_seconds);
	if (index < 0 || index >= info.count) return null;
	return {
		index,
		x: (index % info.columns) * info.frame_width,
		y: Math.floor(index / info.columns) * info.frame_height
	};
}
