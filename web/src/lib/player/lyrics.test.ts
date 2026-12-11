import { test } from 'node:test';
import assert from 'node:assert/strict';
import { activeLyricIndex } from './lyrics.ts';

const synced = [
	{ time_seconds: 1, text: 'one' },
	{ time_seconds: 5, text: 'five' },
	{ time_seconds: 9, text: 'nine' }
];

test('activeLyricIndex returns the last line at or before the position', () => {
	assert.equal(activeLyricIndex(synced, 0), -1);
	assert.equal(activeLyricIndex(synced, 1), 0);
	assert.equal(activeLyricIndex(synced, 4.9), 0);
	assert.equal(activeLyricIndex(synced, 5), 1);
	assert.equal(activeLyricIndex(synced, 600), 2);
});

test('activeLyricIndex ignores unsynced lines', () => {
	const plain = [
		{ time_seconds: null, text: 'one' },
		{ time_seconds: null, text: 'two' }
	];
	assert.equal(activeLyricIndex(plain, 10), -1);
	assert.equal(activeLyricIndex([], 10), -1);
});
