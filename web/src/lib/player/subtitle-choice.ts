/**
 * Per-item subtitle preselection from a detail page.
 *
 * The choice lives in `sessionStorage`, so it survives the navigation into the
 * player but never leaks into another tab or a later visit. An explicit "Off"
 * is stored as a sentinel: `null` means "no choice", while `''` means "play
 * without subtitles even if auto-select would normally enable them".
 */

export const SUBTITLE_OFF = 'off';

type SubtitleStorage = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;

export function subtitleChoiceStorageKey(itemId: string): string {
	return `hearth_subtitle_choice_${itemId}`;
}

function defaultStorage(): SubtitleStorage | null {
	return typeof window !== 'undefined' ? window.sessionStorage : null;
}

/** Save a player choice (`emb:<index>`, `ext:<id>`) or `SUBTITLE_OFF`. */
export function writeStoredSubtitleChoice(
	itemId: string,
	choice: string,
	storage: SubtitleStorage | null = defaultStorage()
): void {
	if (!storage) return;
	try {
		storage.setItem(subtitleChoiceStorageKey(itemId), choice || SUBTITLE_OFF);
	} catch {
		/* sessionStorage quota or privacy restrictions */
	}
}

/** `null` means no saved choice; `''` means an explicit Off. */
export function readStoredSubtitleChoice(
	itemId: string,
	storage: Pick<Storage, 'getItem'> | null = defaultStorage()
): string | null {
	if (!storage) return null;
	try {
		const raw = storage.getItem(subtitleChoiceStorageKey(itemId));
		if (raw === null) return null;
		return raw === SUBTITLE_OFF ? '' : raw;
	} catch {
		return null;
	}
}

/** Drop a choice once the player has applied it. */
export function clearStoredSubtitleChoice(
	itemId: string,
	storage: SubtitleStorage | null = defaultStorage()
): void {
	if (!storage) return;
	try {
		storage.removeItem(subtitleChoiceStorageKey(itemId));
	} catch {
		/* blocked storage */
	}
}
