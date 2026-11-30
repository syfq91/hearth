import test from 'node:test';
import assert from 'node:assert';

import {
	clearStoredSubtitleChoice,
	readStoredSubtitleChoice,
	SUBTITLE_OFF,
	subtitleChoiceStorageKey,
	writeStoredSubtitleChoice
} from './subtitle-choice.ts';

function fakeStorage(initial: Record<string, string> = {}) {
	const values = new Map(Object.entries(initial));
	return {
		values,
		getItem: (key: string) => values.get(key) ?? null,
		setItem: (key: string, value: string) => {
			values.set(key, value);
		},
		removeItem: (key: string) => {
			values.delete(key);
		}
	};
}

test('subtitle choices use a per-item storage key', () => {
	assert.strictEqual(subtitleChoiceStorageKey('abc'), 'hearth_subtitle_choice_abc');
});

test('stored choices distinguish Off from no choice', () => {
	const storage = fakeStorage();
	assert.strictEqual(readStoredSubtitleChoice('abc', storage), null);
	writeStoredSubtitleChoice('abc', 'emb:3', storage);
	assert.strictEqual(readStoredSubtitleChoice('abc', storage), 'emb:3');
	assert.strictEqual(readStoredSubtitleChoice('other', storage), null);

	writeStoredSubtitleChoice('abc', '', storage);
	assert.strictEqual(storage.values.get('hearth_subtitle_choice_abc'), SUBTITLE_OFF);
	assert.strictEqual(readStoredSubtitleChoice('abc', storage), '');
});

test('a choice is cleared after the player consumes it', () => {
	const storage = fakeStorage({ hearth_subtitle_choice_abc: 'ext:42' });
	assert.strictEqual(readStoredSubtitleChoice('abc', storage), 'ext:42');
	clearStoredSubtitleChoice('abc', storage);
	assert.strictEqual(readStoredSubtitleChoice('abc', storage), null);
});

test('blocked storage never throws', () => {
	const blocked = {
		getItem: () => {
			throw new Error('blocked');
		},
		setItem: () => {
			throw new Error('blocked');
		},
		removeItem: () => {
			throw new Error('blocked');
		}
	};
	assert.strictEqual(readStoredSubtitleChoice('abc', blocked), null);
	assert.doesNotThrow(() => writeStoredSubtitleChoice('abc', 'ext:7', blocked));
	assert.doesNotThrow(() => clearStoredSubtitleChoice('abc', blocked));
});
