/**
 * Per-item subtitle calibration storage.
 *
 * Offsets persist in `localStorage` keyed by item id, so a calibration survives
 * reloads and quality changes without leaking into the next episode.
 */

export const SUB_OFFSET_LIMIT_SECONDS = 5;

export function subOffsetStorageKey(itemId: string): string {
	return `hearth_sub_offset_${itemId}`;
}

/** Clamp and round to milliseconds, matching the sync control's range. */
export function clampSubOffset(seconds: number): number {
	const bounded = Math.max(
		-SUB_OFFSET_LIMIT_SECONDS,
		Math.min(SUB_OFFSET_LIMIT_SECONDS, seconds)
	);
	return Math.round(bounded * 1000) / 1000;
}

function defaultStorage(): Storage | null {
	return typeof window !== 'undefined' ? window.localStorage : null;
}

/** Read the saved offset for an item. Missing, corrupt, or blocked storage is zero. */
export function readStoredSubOffset(
	itemId: string,
	storage: Pick<Storage, 'getItem'> | null = defaultStorage()
): number {
	if (!storage) return 0;
	try {
		const raw = storage.getItem(subOffsetStorageKey(itemId));
		if (!raw) return 0;
		const value = Number.parseFloat(raw);
		return Number.isFinite(value) ? clampSubOffset(value) : 0;
	} catch {
		return 0;
	}
}

/** Persist a clamped offset for an item, ignoring blocked or full storage. */
export function writeStoredSubOffset(
	itemId: string,
	seconds: number,
	storage: Pick<Storage, 'setItem'> | null = defaultStorage()
): void {
	if (!storage) return;
	try {
		storage.setItem(subOffsetStorageKey(itemId), String(clampSubOffset(seconds)));
	} catch {
		/* localStorage quota or privacy restrictions */
	}
}
