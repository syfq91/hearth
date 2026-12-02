/**
 * Local player preferences.
 *
 * Browser playback settings stay in localStorage: no API, schema or account
 * sync is involved. Stored values are validated on read; malformed JSON and
 * out-of-range fields fall back to defaults instead of driving the player with
 * a bad skip length or hide delay.
 */
import { CHROME_HIDE_MS } from '../chrome/auto-hide.ts';

const STORAGE_KEY = 'hearth.player_preferences_v1';

/** The subset of Storage used here, injectable for unit tests. */
export interface PreferenceStorage {
	getItem(key: string): string | null;
	setItem(key: string, value: string): void;
}

export interface PlayerPreferences {
	skip_forward_seconds: number;
	skip_back_seconds: number;
	chrome_hide_ms: number;
}

export const DEFAULT_PLAYER_PREFERENCES: PlayerPreferences = {
	skip_forward_seconds: 10,
	skip_back_seconds: 10,
	chrome_hide_ms: CHROME_HIDE_MS
};

const LIMITS: Record<keyof PlayerPreferences, { min: number; max: number }> = {
	skip_forward_seconds: { min: 1, max: 120 },
	skip_back_seconds: { min: 1, max: 120 },
	chrome_hide_ms: { min: 1000, max: 10000 }
};

function currentStorage(): PreferenceStorage | null {
	try {
		return typeof localStorage === 'undefined' ? null : localStorage;
	} catch {
		return null;
	}
}

/** Bring a UI value into the allowed range, falling back for invalid numbers. */
export function clampPreference<K extends keyof PlayerPreferences>(
	key: K,
	value: number
): PlayerPreferences[K] {
	const { min, max } = LIMITS[key];
	const bounded = Number.isFinite(value) ? Math.min(max, Math.max(min, value)) : DEFAULT_PLAYER_PREFERENCES[key];
	return bounded as PlayerPreferences[K];
}

/** Keep only finite, in-range fields; every other field uses its default. */
export function normalizePlayerPreferences(value: unknown): PlayerPreferences {
	const result: PlayerPreferences = { ...DEFAULT_PLAYER_PREFERENCES };
	if (!value || typeof value !== 'object' || Array.isArray(value)) return result;
	const record = value as Record<string, unknown>;
	for (const key of Object.keys(LIMITS) as (keyof PlayerPreferences)[]) {
		const raw = record[key];
		if (typeof raw !== 'number' || !Number.isFinite(raw)) continue;
		const { min, max } = LIMITS[key];
		if (raw < min || raw > max) continue;
		result[key] = raw as PlayerPreferences[typeof key];
	}
	return result;
}

/** Read preferences, ignoring missing, corrupt or out-of-range storage. */
export function loadPlayerPreferences(
	storage: PreferenceStorage | null = currentStorage()
): PlayerPreferences {
	if (!storage) return { ...DEFAULT_PLAYER_PREFERENCES };
	try {
		const raw = storage.getItem(STORAGE_KEY);
		if (!raw) return { ...DEFAULT_PLAYER_PREFERENCES };
		return normalizePlayerPreferences(JSON.parse(raw) as unknown);
	} catch {
		return { ...DEFAULT_PLAYER_PREFERENCES };
	}
}

/** Clamp and persist preferences. Storage failures are non-fatal. */
export function savePlayerPreferences(
	preferences: PlayerPreferences,
	storage: PreferenceStorage | null = currentStorage()
): void {
	if (!storage) return;
	const normalized = normalizePlayerPreferences({
		skip_forward_seconds: clampPreference('skip_forward_seconds', preferences.skip_forward_seconds),
		skip_back_seconds: clampPreference('skip_back_seconds', preferences.skip_back_seconds),
		chrome_hide_ms: clampPreference('chrome_hide_ms', preferences.chrome_hide_ms)
	});
	try {
		storage.setItem(STORAGE_KEY, JSON.stringify(normalized));
	} catch {
		/* private mode or a full quota must not break playback */
	}
}
