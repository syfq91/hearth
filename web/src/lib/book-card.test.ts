import test from 'node:test';
import assert from 'node:assert/strict';
import { bookCardSubtitle, bookCardTitle, extractBookVolume } from './book-card.ts';

test('bookCardTitle prefers seriesName over title', () => {
	assert.equal(bookCardTitle({ title: 'One Piece Vol. 03', seriesName: 'One Piece' }), 'One Piece');
	assert.equal(bookCardTitle({ title: 'Dune', seriesName: '  ' }), 'Dune');
	assert.equal(bookCardTitle({ title: 'Dune', seriesName: null }), 'Dune');
});

test('bookCardSubtitle prioritizes volume, then author, then year', () => {
	assert.equal(
		bookCardSubtitle({
			title: 'One Piece Vol. 03',
			seriesIndex: 2,
			authorName: 'Eiichiro Oda',
			year: 1998
		}),
		'Vol. 2'
	);
	assert.equal(
		bookCardSubtitle({
			title: 'One Piece Vol. 03',
			authorName: 'Eiichiro Oda',
			year: 1998
		}),
		'Vol. 3'
	);
	assert.equal(
		bookCardSubtitle({
			title: 'Dune',
			volume: 'Vol. 1',
			authorName: 'Frank Herbert',
			year: 1965
		}),
		'Vol. 1'
	);
	assert.equal(
		bookCardSubtitle({
			title: 'Dune',
			authorName: 'Frank Herbert',
			year: 1965
		}),
		'Frank Herbert'
	);
	assert.equal(bookCardSubtitle({ title: 'Dune', year: 1965 }), '1965');
	assert.equal(bookCardSubtitle({ title: 'Dune' }), null);
});

test('extractBookVolume strips leading zeros and handles decimals', () => {
	assert.equal(extractBookVolume('Series v01'), 'Vol. 1');
	assert.equal(extractBookVolume('Series Volume 12.5'), 'Vol. 12.5');
	assert.equal(extractBookVolume('Standalone Novel'), null);
});
