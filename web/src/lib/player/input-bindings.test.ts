import assert from 'node:assert/strict';
import test from 'node:test';
import { resolvePlayerAction, type PlayerBindingContext } from './input-bindings.ts';

const context: PlayerBindingContext = {
	skipForwardSeconds: 30,
	skipBackSeconds: 20,
	hasOpenMenu: false,
	burnInSubtitles: false
};

type Target = { closest(selector: string): unknown | null };

/** Stand-in for a DOM target without a renderer. */
function target(tag: string): Target {
	return {
		closest(selector: string) {
			return selector.split(',').map((part) => part.trim()).includes(tag) ? { tag } : null;
		}
	};
}

function resolve(key: string, shiftKey = false, targetNode: unknown = target('video')) {
	return resolvePlayerAction({ key, shiftKey, target: targetNode }, context);
}

test('digits seek to ten-percent steps with zero at the start', () => {
	assert.deepEqual(resolve('0'), { type: 'seekToPercent', percent: 0 });
	assert.deepEqual(resolve('5'), { type: 'seekToPercent', percent: 50 });
	assert.deepEqual(resolve('9'), { type: 'seekToPercent', percent: 90 });
});

test('existing playback and skip keys are preserved', () => {
	assert.deepEqual(resolve(' '), { type: 'togglePlay' });
	assert.deepEqual(resolve('k'), { type: 'togglePlay' });
	assert.deepEqual(resolve('ArrowRight'), { type: 'seekBy', seconds: 30 });
	assert.deepEqual(resolve('j'), { type: 'seekBy', seconds: -20 });
	assert.deepEqual(resolve('ArrowUp'), { type: 'volume', delta: 0.05 });
	assert.deepEqual(resolve('ArrowDown'), { type: 'volume', delta: -0.05 });
});

test('Home, End and chapter keys map to absolute and chapter seeks', () => {
	assert.deepEqual(resolve('Home'), { type: 'seekToStart' });
	assert.deepEqual(resolve('End'), { type: 'seekToEnd' });
	assert.deepEqual(resolve('PageUp'), { type: 'chapter', direction: -1 });
	assert.deepEqual(resolve('PageDown'), { type: 'chapter', direction: 1 });
});

test('comma and dot frame-step; Shift changes them to speed steps', () => {
	assert.deepEqual(resolve(','), { type: 'frameStep', frames: -1 });
	assert.deepEqual(resolve('.'), { type: 'frameStep', frames: 1 });
	assert.deepEqual(resolve(',', true), { type: 'rateStep', direction: -1 });
	assert.deepEqual(resolve('.', true), { type: 'rateStep', direction: 1 });
	assert.deepEqual(resolve('<', true), { type: 'rateStep', direction: -1 });
	assert.deepEqual(resolve('>', true), { type: 'rateStep', direction: 1 });
});

test('Escape closes a menu only when one is open', () => {
	assert.equal(resolve('Escape'), null);
	assert.deepEqual(
		resolvePlayerAction(
			{ key: 'Escape', shiftKey: false, target: target('video') },
			{ ...context, hasOpenMenu: true }
		),
		{ type: 'closeMenu' }
	);
});

test('burn-in subtitles suppress the sync shortcut', () => {
	assert.deepEqual(resolve('s'), { type: 'subtitleSync' });
	assert.equal(
		resolvePlayerAction(
			{ key: 's', shiftKey: false, target: target('video') },
			{ ...context, burnInSubtitles: true }
		),
		null
	);
});

test('focused interactive targets keep their native key behaviour', () => {
	for (const key of [' ', '5', 'ArrowRight', '.', 'Enter']) {
		assert.equal(resolve(key, false, target('button')), null, key);
	}
	assert.deepEqual(resolve(' ', false, null), { type: 'togglePlay' });
});

test('unknown keys are ignored', () => {
	assert.equal(resolve('F7'), null);
	assert.equal(resolve('Tab'), null);
});
