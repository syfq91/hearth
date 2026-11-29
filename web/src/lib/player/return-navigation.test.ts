import assert from 'node:assert/strict';
import { test } from 'node:test';
import { getReturnTarget, rememberPage, resetReturnTarget } from './return-navigation.ts';

test('remembers the last non-player page, including its query', () => {
	resetReturnTarget();
	rememberPage('/movies/abc?tab=cast#episodes');
	assert.equal(getReturnTarget(), '/movies/abc?tab=cast#episodes');
});

test('player URLs never replace the remembered page', () => {
	resetReturnTarget();
	rememberPage('/');
	rememberPage('/watch/ep1');
	rememberPage('/watch/ep2?start=0');
	assert.equal(getReturnTarget(), '/');
});

test('direct player loads have no return target', () => {
	resetReturnTarget();
	rememberPage('/watch/movie');
	assert.equal(getReturnTarget(), null);
});
