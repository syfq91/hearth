/**
 * Local text-subtitle appearance preferences for native WebVTT `<track>` cues.
 *
 * Stored in `localStorage`; invalid or missing entries fall back to defaults.
 */

const STORAGE_KEY = 'hearth.subtitle_style_v1';

export type SubtitleFontSize = 'small' | 'medium' | 'large' | 'xlarge';
export type SubtitleColor = 'white' | 'yellow' | 'cyan' | 'green';
export type SubtitleBgOpacity = 0 | 0.25 | 0.5 | 0.75 | 1;
export type SubtitleEdgeStyle = 'none' | 'drop-shadow' | 'outline';
export type SubtitleFontFamily = 'sans' | 'serif' | 'mono';

export interface SubtitleStylePreferences {
	fontSize: SubtitleFontSize;
	color: SubtitleColor;
	bgOpacity: SubtitleBgOpacity;
	edge: SubtitleEdgeStyle;
	fontFamily: SubtitleFontFamily;
	/** Percentage from bottom edge (`2`–`25`), or `null` for browser default (`auto`). */
	bottomOffset: number | null;
}

export const SUBTITLE_BOTTOM_MIN = 2;
export const SUBTITLE_BOTTOM_MAX = 25;

export const DEFAULT_SUBTITLE_STYLE: SubtitleStylePreferences = {
	fontSize: 'medium',
	color: 'white',
	bgOpacity: 0.75,
	edge: 'drop-shadow',
	fontFamily: 'sans',
	bottomOffset: null
};

export const SUBTITLE_FONT_SIZES: { value: SubtitleFontSize; label: string; css: string }[] = [
	{ value: 'small', label: 'Small', css: '170%' },
	{ value: 'medium', label: 'Medium', css: '200%' },
	{ value: 'large', label: 'Large', css: '250%' },
	{ value: 'xlarge', label: 'Extra large', css: '300%' }
];

export const SUBTITLE_COLORS: { value: SubtitleColor; label: string; css: string }[] = [
	{ value: 'white', label: 'White', css: '#ffffff' },
	{ value: 'yellow', label: 'Yellow', css: '#fde047' },
	{ value: 'cyan', label: 'Cyan', css: '#67e8f9' },
	{ value: 'green', label: 'Green', css: '#86efac' }
];

export const SUBTITLE_BG_OPACITIES: { value: SubtitleBgOpacity; label: string }[] = [
	{ value: 0, label: '0%' },
	{ value: 0.25, label: '25%' },
	{ value: 0.5, label: '50%' },
	{ value: 0.75, label: '75%' },
	{ value: 1, label: '100%' }
];

export const SUBTITLE_EDGE_STYLES: { value: SubtitleEdgeStyle; label: string; css: string }[] = [
	{ value: 'none', label: 'None', css: 'none' },
	{ value: 'drop-shadow', label: 'Drop shadow', css: '0 2px 4px rgba(0, 0, 0, 0.9)' },
	{
		value: 'outline',
		label: 'Outline',
		css: '-1px -1px 0 #000, 1px -1px 0 #000, -1px 1px 0 #000, 1px 1px 0 #000, 0 2px 4px rgba(0, 0, 0, 0.8)'
	}
];

export const SUBTITLE_FONT_FAMILIES: { value: SubtitleFontFamily; label: string; css: string }[] = [
	{ value: 'sans', label: 'Sans-serif', css: 'system-ui, -apple-system, sans-serif' },
	{ value: 'serif', label: 'Serif', css: 'Georgia, "Times New Roman", serif' },
	{ value: 'mono', label: 'Monospace', css: 'ui-monospace, SFMono-Regular, Menlo, monospace' }
];

export interface SubtitleStorage {
	getItem(key: string): string | null;
	setItem(key: string, value: string): void;
}

function currentStorage(): SubtitleStorage | null {
	try {
		return typeof localStorage === 'undefined' ? null : localStorage;
	} catch {
		return null;
	}
}

function pickOption<T>(
	raw: unknown,
	options: readonly { value: T }[],
	fallback: T
): T {
	return options.some((opt) => opt.value === raw) ? (raw as T) : fallback;
}

function normalizeBottomOffset(raw: unknown): number | null {
	if (raw === null || raw === undefined) return null;
	if (typeof raw !== 'number' || !Number.isFinite(raw)) return DEFAULT_SUBTITLE_STYLE.bottomOffset;
	return Math.round(Math.min(SUBTITLE_BOTTOM_MAX, Math.max(SUBTITLE_BOTTOM_MIN, raw)));
}

/** Validate raw parsed JSON into a complete `SubtitleStylePreferences`. */
export function normalizeSubtitleStyle(value: unknown): SubtitleStylePreferences {
	if (!value || typeof value !== 'object' || Array.isArray(value)) {
		return { ...DEFAULT_SUBTITLE_STYLE };
	}
	const record = value as Record<string, unknown>;
	return {
		fontSize: pickOption(record.fontSize, SUBTITLE_FONT_SIZES, DEFAULT_SUBTITLE_STYLE.fontSize),
		color: pickOption(record.color, SUBTITLE_COLORS, DEFAULT_SUBTITLE_STYLE.color),
		bgOpacity: pickOption(record.bgOpacity, SUBTITLE_BG_OPACITIES, DEFAULT_SUBTITLE_STYLE.bgOpacity),
		edge: pickOption(record.edge, SUBTITLE_EDGE_STYLES, DEFAULT_SUBTITLE_STYLE.edge),
		fontFamily: pickOption(
			record.fontFamily,
			SUBTITLE_FONT_FAMILIES,
			DEFAULT_SUBTITLE_STYLE.fontFamily
		),
		bottomOffset: normalizeBottomOffset(record.bottomOffset)
	};
}

export function loadSubtitleStyle(
	storage: SubtitleStorage | null = currentStorage()
): SubtitleStylePreferences {
	if (!storage) return { ...DEFAULT_SUBTITLE_STYLE };
	try {
		const raw = storage.getItem(STORAGE_KEY);
		if (!raw) return { ...DEFAULT_SUBTITLE_STYLE };
		return normalizeSubtitleStyle(JSON.parse(raw) as unknown);
	} catch {
		return { ...DEFAULT_SUBTITLE_STYLE };
	}
}

export function saveSubtitleStyle(
	style: SubtitleStylePreferences,
	storage: SubtitleStorage | null = currentStorage()
): void {
	if (!storage) return;
	const normalized = normalizeSubtitleStyle(style);
	try {
		storage.setItem(STORAGE_KEY, JSON.stringify(normalized));
	} catch {
		/* private mode or full quota must not break playback */
	}
}

export interface SubtitleCueCssVars {
	fontSize: string;
	color: string;
	background: string;
	textShadow: string;
	fontFamily: string;
}

/** Resolve CSS custom property values for `video::cue` from preferences. */
export function subtitleCueCssVars(style: SubtitleStylePreferences): SubtitleCueCssVars {
	const fontSize =
		SUBTITLE_FONT_SIZES.find((o) => o.value === style.fontSize)?.css ?? '200%';
	const color = SUBTITLE_COLORS.find((o) => o.value === style.color)?.css ?? '#ffffff';
	const textShadow =
		SUBTITLE_EDGE_STYLES.find((o) => o.value === style.edge)?.css ??
		'0 2px 4px rgba(0, 0, 0, 0.9)';
	const fontFamily =
		SUBTITLE_FONT_FAMILIES.find((o) => o.value === style.fontFamily)?.css ??
		'system-ui, -apple-system, sans-serif';
	return {
		fontSize,
		color,
		background: `rgba(0, 0, 0, ${style.bgOpacity})`,
		textShadow,
		fontFamily
	};
}
