import test from 'node:test';
import assert from 'node:assert';

import {
	clampSubOffset,
	readStoredSubOffset,
	subOffsetStorageKey,
	writeStoredSubOffset
} from './sub-offset.ts';

function fakeStorage(initial: Record<string, string> = {}) {
	const values = new Map(Object.entries(initial));
	return {
		values,
		getItem: (key: string) => values.get(key) ?? null,
		setItem: (key: string, value: string) => {
			values.set(key, value);
		}
	};
}

test('subtitle offsets use a per-item storage key', () => {
	assert.strictEqual(subOffsetStorageKey('abc'), 'hearth_sub_offset_abc');
});

test('stored subtitle offsets are read per item', () => {
	const storage = fakeStorage({ 'hearth_sub_offset_abc': '1.25' });
	assert.strictEqual(readStoredSubOffset('abc', storage), 1.25);
	assert.strictEqual(readStoredSubOffset('other', storage), 0);
});

test('missing, corrupt, and blocked storage read as zero', () => {
	assert.strictEqual(readStoredSubOffset('abc', null), 0);
	assert.strictEqual(readStoredSubOffset('abc', fakeStorage({ 'hearth_sub_offset_abc': 'x' })), 0);
	const blocked = {
		getItem: () => {
			throw new Error('blocked');
		}
	};
	assert.strictEqual(readStoredSubOffset('abc', blocked), 0);
});

test('subtitle offsets clamp to the sync control range', () => {
	assert.strictEqual(clampSubOffset(9), 5);
	assert.strictEqual(clampSubOffset(-9), -5);
	assert.strictEqual(clampSubOffset(0.12345), 0.123);
	assert.strictEqual(readStoredSubOffset('abc', fakeStorage({ 'hearth_sub_offset_abc': '99' })), 5);
});

test('writing a subtitle offset persists the clamped value', () => {
	const storage = fakeStorage();
	writeStoredSubOffset('abc', 2.5, storage);
	assert.strictEqual(storage.values.get('hearth_sub_offset_abc'), '2.5');
	writeStoredSubOffset('abc', -7, storage);
	assert.strictEqual(storage.values.get('hearth_sub_offset_abc'), '-5');
});
