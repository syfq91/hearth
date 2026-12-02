import assert from 'node:assert/strict';
import test from 'node:test';
import {
	DEFAULT_PLAYER_PREFERENCES,
	clampPreference,
	loadPlayerPreferences,
	normalizePlayerPreferences,
	savePlayerPreferences,
	type PreferenceStorage
} from './preferences.ts';

class FakeStorage implements PreferenceStorage {
	readonly values = new Map<string, string>();
	throwOnGet = false;
	throwOnSet = false;

	getItem(key: string): string | null {
		if (this.throwOnGet) throw new Error('blocked');
		return this.values.get(key) ?? null;
	}

	setItem(key: string, value: string): void {
		if (this.throwOnSet) throw new Error('blocked');
		this.values.set(key, value);
	}
}

const KEY = 'hearth.player_preferences_v1';

test('missing storage or a missing entry yields defaults', () => {
	assert.deepEqual(loadPlayerPreferences(null), DEFAULT_PLAYER_PREFERENCES);
	assert.deepEqual(loadPlayerPreferences(new FakeStorage()), DEFAULT_PLAYER_PREFERENCES);
});

test('malformed JSON and non-object values yield defaults', () => {
	for (const raw of ['{', 'null', '[]', '"10"']) {
		const storage = new FakeStorage();
		storage.values.set(KEY, raw);
		assert.deepEqual(loadPlayerPreferences(storage), DEFAULT_PLAYER_PREFERENCES, raw);
	}
});

test('out-of-range and non-numeric fields are ignored, valid fields kept', () => {
	const storage = new FakeStorage();
	storage.values.set(
		KEY,
		JSON.stringify({
			skip_forward_seconds: 200,
			skip_back_seconds: '20',
			chrome_hide_ms: 4000
		})
	);
	assert.deepEqual(loadPlayerPreferences(storage), {
		skip_forward_seconds: 10,
		skip_back_seconds: 10,
		chrome_hide_ms: 4000
	});
});

test('a partial object fills the remaining defaults', () => {
	assert.deepEqual(normalizePlayerPreferences({ skip_forward_seconds: 30 }), {
		skip_forward_seconds: 30,
		skip_back_seconds: 10,
		chrome_hide_ms: 2500
	});
});

test('saving clamps out-of-range UI values to the allowed bounds', () => {
	const storage = new FakeStorage();
	savePlayerPreferences(
		{ skip_forward_seconds: 0, skip_back_seconds: 500, chrome_hide_ms: 999 },
		storage
	);
	assert.deepEqual(loadPlayerPreferences(storage), {
		skip_forward_seconds: 1,
		skip_back_seconds: 120,
		chrome_hide_ms: 1000
	});
});

test('clampPreference falls back for non-finite input', () => {
	assert.equal(clampPreference('skip_forward_seconds', Number.NaN), 10);
	assert.equal(clampPreference('chrome_hide_ms', 20_000), 10_000);
});

test('blocked storage never throws', () => {
	const storage = new FakeStorage();
	storage.throwOnGet = true;
	storage.throwOnSet = true;
	assert.deepEqual(loadPlayerPreferences(storage), DEFAULT_PLAYER_PREFERENCES);
	assert.doesNotThrow(() =>
		savePlayerPreferences(DEFAULT_PLAYER_PREFERENCES, storage)
	);
});
