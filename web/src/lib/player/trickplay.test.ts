import assert from 'node:assert/strict';
import test from 'node:test';
import { trickplayFrame, type TrickplayInfo } from './trickplay.ts';

const info: TrickplayInfo = {
	url: '/api/v1/trickplay/file-1/sprite.jpg?interval=10&token=t',
	interval_seconds: 10,
	columns: 10,
	rows: 1,
	frame_width: 320,
	frame_height: 180,
	count: 8
};

test('hover time selects the frame containing it', () => {
	assert.deepEqual(trickplayFrame(info, 0), { index: 0, x: 0, y: 0 });
	assert.deepEqual(trickplayFrame(info, 9.9), { index: 0, x: 0, y: 0 });
	assert.deepEqual(trickplayFrame(info, 10), { index: 1, x: 320, y: 0 });
	assert.deepEqual(trickplayFrame(info, 75), { index: 7, x: 2240, y: 0 });
});

test('frames wrap to the next sprite row', () => {
	const wide: TrickplayInfo = { ...info, columns: 2, count: 5 };
	assert.deepEqual(trickplayFrame(wide, 20), { index: 2, x: 0, y: 180 });
	assert.deepEqual(trickplayFrame(wide, 30), { index: 3, x: 320, y: 180 });
});

test('times outside the sprite have no frame', () => {
	assert.equal(trickplayFrame(info, -1), null);
	assert.equal(trickplayFrame(info, Number.NaN), null);
	assert.equal(trickplayFrame(info, 80), null);
	assert.equal(trickplayFrame({ ...info, count: 0 }, 1), null);
	assert.equal(trickplayFrame({ ...info, columns: 0 }, 1), null);
});
