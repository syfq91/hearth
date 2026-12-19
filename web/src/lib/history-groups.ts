export type HistoryLibraryType = 'movie' | 'tv' | 'music' | 'book' | 'other';

export interface HistoryGroup<T extends { type: string }> {
	key: HistoryLibraryType;
	label: string;
	items: T[];
}

const GROUP_ORDER: readonly { key: HistoryLibraryType; label: string }[] = [
	{ key: 'movie', label: 'Movies' },
	{ key: 'tv', label: 'TV Shows' },
	{ key: 'music', label: 'Music' },
	{ key: 'book', label: 'Books' },
	{ key: 'other', label: 'Other' }
];

export function libraryTypeForItem(type: string): HistoryLibraryType {
	switch (type) {
		case 'movie':
			return 'movie';
		case 'series':
		case 'season':
		case 'episode':
			return 'tv';
		case 'artist':
		case 'album':
		case 'track':
		case 'music':
			return 'music';
		case 'book':
			return 'book';
		default:
			return 'other';
	}
}

export function groupItemsByLibraryType<T extends { type: string }>(
	items: readonly T[]
): HistoryGroup<T>[] {
	const buckets = new Map<HistoryLibraryType, T[]>();
	for (const item of items) {
		const key = libraryTypeForItem(item.type);
		const bucket = buckets.get(key);
		if (bucket) bucket.push(item);
		else buckets.set(key, [item]);
	}
	return GROUP_ORDER.flatMap(({ key, label }) => {
		const bucket = buckets.get(key);
		return bucket ? [{ key, label, items: bucket }] : [];
	});
}
