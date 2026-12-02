import assert from 'node:assert/strict';
import test from 'node:test';
import { seekbarArrowDelta, type SeekbarKeyEvent } from './seekbar-keys.ts';

function fakeEvent(key: string): SeekbarKeyEvent & { prevented: number; stopped: number } {
	return {
		key,
		prevented: 0,
		stopped: 0,
		preventDefault() {
			this.prevented += 1;
		},
		stopPropagation() {
			this.stopped += 1;
		}
	};
}

test('right arrow seeks forward five seconds and is consumed', () => {
	const event = fakeEvent('ArrowRight');
	assert.equal(seekbarArrowDelta(event), 5);
	assert.equal(event.prevented, 1);
	assert.equal(event.stopped, 1);
});

test('left arrow seeks back five seconds and is consumed', () => {
	const event = fakeEvent('ArrowLeft');
	assert.equal(seekbarArrowDelta(event), -5);
	assert.equal(event.prevented, 1);
	assert.equal(event.stopped, 1);
});

test('configured skip lengths replace the defaults', () => {
	const forward = fakeEvent('ArrowRight');
	const back = fakeEvent('ArrowLeft');
	assert.equal(seekbarArrowDelta(forward, 30, 20), 30);
	assert.equal(seekbarArrowDelta(back, 30, 20), -20);
	assert.equal(forward.stopped, 1);
	assert.equal(back.stopped, 1);
});

test('other keys are left for the window handler', () => {
	for (const key of [' ', 'l', 'j', 'Enter', 'ArrowUp']) {
		const event = fakeEvent(key);
		assert.equal(seekbarArrowDelta(event), null);
		assert.equal(event.prevented, 0);
		assert.equal(event.stopped, 0);
	}
});
