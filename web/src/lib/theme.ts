export type ThemePreference = 'system' | 'dark' | 'light';
export type ResolvedTheme = 'dark' | 'light';

export const THEME_STORAGE_KEY = 'senjya:theme';

export function parseThemePreference(value: string | null | undefined): ThemePreference {
	return value === 'dark' || value === 'light' || value === 'system' ? value : 'system';
}

export function resolveTheme(preference: ThemePreference, prefersLight: boolean): ResolvedTheme {
	if (preference === 'dark' || preference === 'light') return preference;
	return prefersLight ? 'light' : 'dark';
}
