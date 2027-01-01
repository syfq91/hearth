import {
	THEME_STORAGE_KEY,
	parseThemePreference,
	resolveTheme,
	type ResolvedTheme,
	type ThemePreference
} from './theme';

export type { ResolvedTheme, ThemePreference };

const THEME_COLOR: Record<ResolvedTheme, string> = {
	dark: '#2A2430',
	light: '#FFF8F1'
};

function readStored(): ThemePreference {
	if (typeof localStorage === 'undefined') return 'system';
	try {
		return parseThemePreference(localStorage.getItem(THEME_STORAGE_KEY));
	} catch {
		return 'system';
	}
}

function systemPrefersLight(): boolean {
	if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return false;
	return window.matchMedia('(prefers-color-scheme: light)').matches;
}

export const themeState = $state<{ preference: ThemePreference; resolved: ResolvedTheme }>({
	preference: 'system',
	resolved: 'dark'
});

function apply(preference: ThemePreference): void {
	const resolved = resolveTheme(preference, systemPrefersLight());
	themeState.preference = preference;
	themeState.resolved = resolved;
	if (typeof document === 'undefined') return;
	document.documentElement.dataset.theme = resolved;
	const meta = document.querySelector('meta[name="theme-color"]');
	if (meta) meta.setAttribute('content', THEME_COLOR[resolved]);
}

export function setThemePreference(preference: ThemePreference): void {
	if (typeof localStorage !== 'undefined') {
		try {
			localStorage.setItem(THEME_STORAGE_KEY, preference);
		} catch {
			// Ignore storage quota/privacy failures.
		}
	}
	apply(preference);
}

export function initTheme(): () => void {
	apply(readStored());
	if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
		return () => {};
	}
	const mq = window.matchMedia('(prefers-color-scheme: light)');
	const onChange = () => {
		if (themeState.preference === 'system') apply('system');
	};
	mq.addEventListener('change', onChange);
	return () => mq.removeEventListener('change', onChange);
}
