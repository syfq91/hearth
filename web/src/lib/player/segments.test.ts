import assert from 'node:assert/strict';
import test from 'node:test';
import { activeMediaSegment, buildMediaSegments } from './segments.ts';

test('buildMediaSegments normalizes and filters invalid entries', () => {
	const segments = buildMediaSegments(
		[
			{ type: 'outro', start_seconds: 120, end_seconds: 150, title: 'Credits' },
			{ type: 'intro', start_seconds: 10, end_seconds: 40, title: 'Opening' },
			{ type: 'unknown', start_seconds: 50, end_seconds: 60 },
			{ type: 'recap', start_seconds: 5, end_seconds: 5 }
		],
		(raw) => raw - 5,
		140
	);

	assert.deepStrictEqual(segments, [
		{
			type: 'intro',
			startSeconds: 5,
			endSeconds: 35,
			title: 'Opening',
			label: 'Skip Intro'
		},
		{
			type: 'outro',
			startSeconds: 115,
			endSeconds: 140,
			title: 'Credits',
			label: 'Skip Credits'
		}
	]);
});

test('activeMediaSegment matches inside bounds and hides near segment end', () => {
	const segments = buildMediaSegments(
		[{ type: 'intro', start_seconds: 10, end_seconds: 40, title: 'Intro' }],
		(raw) => raw,
		200
	);

	assert.strictEqual(activeMediaSegment(segments, 9.9), null);
	assert.strictEqual(activeMediaSegment(segments, 10)?.label, 'Skip Intro');
	assert.strictEqual(activeMediaSegment(segments, 39.4)?.type, 'intro');
	assert.strictEqual(activeMediaSegment(segments, 39.5), null);
	assert.strictEqual(activeMediaSegment(segments, 40), null);
});
