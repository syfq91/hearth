/** Comic reader display preferences, persisted locally per browser. */

export interface ComicSettings {
	/** Physical page order: left-to-right (Western) or right-to-left (manga). */
	direction: 'ltr' | 'rtl';
	/** Show one page per view, or two pages side by side. */
	pageMode: 'single' | 'double';
}

export const DEFAULT_COMIC_SETTINGS: ComicSettings = {
	direction: 'ltr',
	pageMode: 'single'
};

const STORAGE_KEY = 'senjya:cbz-reader-settings';

export function loadComicSettings(defaultDirection?: string | null): ComicSettings {
	const bookDirection =
		defaultDirection === 'rtl' || defaultDirection === 'ltr' ? defaultDirection : null;
	const fallback: ComicSettings = {
		...DEFAULT_COMIC_SETTINGS,
		...(bookDirection ? { direction: bookDirection } : {})
	};
	if (typeof localStorage === 'undefined') return fallback;
	try {
		const raw = localStorage.getItem(STORAGE_KEY);
		if (!raw) return fallback;
		const parsed = JSON.parse(raw) as Partial<ComicSettings>;
		return {
			direction: bookDirection ?? (parsed.direction === 'rtl' ? 'rtl' : 'ltr'),
			pageMode: parsed.pageMode === 'double' ? 'double' : 'single'
		};
	} catch {
		return fallback;
	}
}

export function saveComicSettings(settings: ComicSettings): void {
	if (typeof localStorage === 'undefined') return;
	try {
		localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
	} catch {
		// Storage may be unavailable (private mode, quota); settings still
		// apply for the current session.
	}
}
