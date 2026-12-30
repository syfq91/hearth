export interface BookCardFields {
	title: string;
	seriesName?: string | null;
	seriesIndex?: number | null;
	volume?: string | null;
	authorName?: string | null;
	year?: number | null;
}

/** Extract a normalized volume label such as "Vol. 1" from a book title. */
export function extractBookVolume(title: string): string | null {
	const match = title.match(/\b(?:vol(?:ume)?\.?|v)\s*(\d+(?:\.\d+)?)\b/i);
	if (!match) return null;
	const num = match[1].replace(/^0+/, '') || match[1];
	return `Vol. ${num}`;
}

/** Title shown on book cards: prefer the series name over the individual title. */
export function bookCardTitle(book: BookCardFields): string {
	return book.seriesName?.trim() || book.title;
}

/** Subtitle shown on book cards: volume, then author, then year. */
export function bookCardSubtitle(book: BookCardFields): string | null {
	const volume =
		(book.seriesIndex != null ? `Vol. ${book.seriesIndex}` : null) ||
		book.volume?.trim() ||
		extractBookVolume(book.title ?? '');
	if (volume) return volume;
	const author = book.authorName?.trim();
	if (author) return author;
	if (book.year != null) return String(book.year);
	return null;
}
