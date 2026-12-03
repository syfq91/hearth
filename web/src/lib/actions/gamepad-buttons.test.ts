import assert from 'node:assert/strict';
import test from 'node:test';
import { newlyPressed, pressedDpadButtons, type GamepadLike } from './gamepad-buttons.ts';

function pad(pressed: number[]): GamepadLike {
	return {
		buttons: Array.from({ length: 16 }, (_, index) => ({ pressed: pressed.includes(index) }))
	};
}

test('only d-pad buttons are collected', () => {
	assert.deepEqual([...pressedDpadButtons(pad([0, 12, 15]))], [12, 15]);
	assert.deepEqual([...pressedDpadButtons(null)], []);
});

test('a held d-pad button fires once until released', () => {
	const held = pressedDpadButtons(pad([14]));
	assert.deepEqual(newlyPressed(new Set(), held), [14]);
	assert.deepEqual(newlyPressed(held, held), []);
	assert.deepEqual(newlyPressed(held, new Set()), []);
	assert.deepEqual(newlyPressed(new Set(), pressedDpadButtons(pad([12]))), [12]);
});
