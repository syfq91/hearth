import assert from 'node:assert/strict';
import test from 'node:test';
import {
	findNextEpisodeForItem,
	type NextEpisode
} from './next-episode.ts';

const next: NextEpisode = { id: 'ep-2', label: 'S1E2', title: 'The Departure' };

test('keeps the lookup result while the player still shows the same episode', async () => {
	const result = await findNextEpisodeForItem('ep-1', () => 'ep-1', async () => next);
	assert.equal(result, next);
});

test('drops a lookup result that arrives after navigation to another episode', async () => {
	let currentId = 'ep-1';
	let resolveLookup: (value: NextEpisode | null) => void = () => {};
	const pending = new Promise<NextEpisode | null>((resolve) => {
		resolveLookup = resolve;
	});

	const result = findNextEpisodeForItem('ep-1', () => currentId, () => pending);
	currentId = 'ep-2';
	resolveLookup(next);

	assert.equal(await result, null);
});
