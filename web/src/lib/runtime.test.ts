import assert from 'node:assert/strict';
import { test } from 'node:test';
import { formatEndsAt, formatReleaseDate, formatRuntime } from './runtime.ts';

test('formatRuntime omits the hour part for sub-hour runtimes', () => {
	assert.equal(formatRuntime(24 * 60), '24m');
	assert.equal(formatRuntime(90), '2m');
});

test('formatRuntime keeps hours and minutes for longer runtimes', () => {
	assert.equal(formatRuntime(2 * 3600 + 4 * 60), '2h 4m');
	assert.equal(formatRuntime(2 * 3600), '2h');
});

test('formatRuntime returns null for missing or invalid runtimes', () => {
	assert.equal(formatRuntime(0), null);
	assert.equal(formatRuntime(null), null);
	assert.equal(formatRuntime(undefined), null);
});

test('formatReleaseDate formats ISO dates without timezone shift', () => {
	assert.equal(formatReleaseDate('2026-12-19', 'en-US'), '12/19/2026');
	assert.equal(formatReleaseDate('2026-12-19T00:00:00Z', 'en-US'), '12/19/2026');
});

test('formatReleaseDate falls back to raw string or null', () => {
	assert.equal(formatReleaseDate('2026'), '2026');
	assert.equal(formatReleaseDate(''), null);
	assert.equal(formatReleaseDate(null), null);
	assert.equal(formatReleaseDate(undefined), null);
});

test('formatEndsAt calculates remaining end time', () => {
	const now = new Date(2026, 11, 20, 9, 5);
	assert.equal(formatEndsAt(24 * 60, 0, now, 'en-US'), 'Ends at 9:29 AM');
	assert.equal(formatEndsAt(24 * 60, 10 * 60 * 1000, now, 'en-US'), 'Ends at 9:19 AM');
});

test('formatEndsAt returns null when runtime is missing or elapsed', () => {
	const now = new Date(2026, 11, 20, 9, 5);
	assert.equal(formatEndsAt(0, 0, now, 'en-US'), null);
	assert.equal(formatEndsAt(null, 0, now, 'en-US'), null);
	assert.equal(formatEndsAt(24 * 60, 24 * 60 * 1000, now, 'en-US'), null);
	assert.equal(formatEndsAt(24 * 60, 30 * 60 * 1000, now, 'en-US'), null);
});
