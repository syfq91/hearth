import assert from 'node:assert/strict';
import test from 'node:test';

import { groupItemsByLibraryType, libraryTypeForItem } from './history-groups.ts';

test('maps every media item type to its library type', () => {
	assert.equal(libraryTypeForItem('movie'), 'movie');
	assert.equal(libraryTypeForItem('series'), 'tv');
	assert.equal(libraryTypeForItem('season'), 'tv');
	assert.equal(libraryTypeForItem('episode'), 'tv');
	assert.equal(libraryTypeForItem('artist'), 'music');
	assert.equal(libraryTypeForItem('album'), 'music');
	assert.equal(libraryTypeForItem('track'), 'music');
	assert.equal(libraryTypeForItem('music'), 'music');
	assert.equal(libraryTypeForItem('book'), 'book');
	assert.equal(libraryTypeForItem('unknown'), 'other');
});

test('groups items in canonical library order and omits empty groups', () => {
	const items = [
		{ id: '1', type: 'book' },
		{ id: '2', type: 'episode' },
		{ id: '3', type: 'track' },
		{ id: '4', type: 'movie' },
		{ id: '5', type: 'series' },
		{ id: '6', type: 'album' },
		{ id: '7', type: 'podcast' }
	];

	const groups = groupItemsByLibraryType(items);

	assert.deepEqual(
		groups.map((g) => ({
			key: g.key,
			label: g.label,
			ids: g.items.map((item) => item.id)
		})),
		[
			{ key: 'movie', label: 'Movies', ids: ['4'] },
			{ key: 'tv', label: 'TV Shows', ids: ['2', '5'] },
			{ key: 'music', label: 'Music', ids: ['3', '6'] },
			{ key: 'book', label: 'Books', ids: ['1'] },
			{ key: 'other', label: 'Other', ids: ['7'] }
		]
	);
});

test('returns an empty list for no items', () => {
	assert.deepEqual(groupItemsByLibraryType([]), []);
});
