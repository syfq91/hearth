/** Pure helpers for laying out comic pages into reader views. */

export interface PageDimensions {
	width: number;
	height: number;
}

/** Pages wider than this ratio are double-page spreads already. */
const WIDE_PAGE_RATIO = 1.3;

export function isWidePage(dimensions?: PageDimensions): boolean {
	return Boolean(dimensions && dimensions.width / dimensions.height > WIDE_PAGE_RATIO);
}

export interface Spread {
	/** 1-indexed pages shown in this view. */
	pages: number[];
	/** First page of the next view, or this page when at the end. */
	next: number;
	/** First page of the previous view, or this page when at the start. */
	prev: number;
}

type Dimensions = Record<number, PageDimensions>;
type DoublePages = readonly number[] | ReadonlySet<number>;

function isDoublePage(
	page: number,
	dimensions: Dimensions,
	doublePages?: ReadonlySet<number>
): boolean {
	return Boolean(doublePages?.has(page) || isWidePage(dimensions[page]));
}

function toSet(doublePages?: DoublePages): ReadonlySet<number> | undefined {
	if (!doublePages) return undefined;
	return doublePages instanceof Set ? doublePages : new Set(doublePages);
}

/** Next view's start and whether the current view holds a second page. */
function layoutAt(
	page: number,
	pageCount: number,
	dimensions: Dimensions,
	doublePages?: ReadonlySet<number>
) {
	const first = Math.max(1, Math.min(page, Math.max(pageCount, 1)));
	if (first === 1) {
		return { first, hasSecond: false, next: pageCount >= 2 ? 2 : 1 };
	}
	if (isDoublePage(first, dimensions, doublePages)) {
		return { first, hasSecond: false, next: first + 1 <= pageCount ? first + 1 : first };
	}
	const hasSecond =
		first + 1 <= pageCount && !isDoublePage(first + 1, dimensions, doublePages);
	const next = hasSecond
		? first + 2 <= pageCount
			? first + 2
			: first
		: first + 1 <= pageCount
			? first + 1
			: first;
	return { first, hasSecond, next };
}

/** First page of the view immediately before the one starting at `page`. */
function previousStart(
	page: number,
	pageCount: number,
	dimensions: Dimensions,
	doublePages?: ReadonlySet<number>
): number {
	let candidate = 1;
	let previous = 1;
	while (candidate < page) {
		const next = layoutAt(candidate, pageCount, dimensions, doublePages).next;
		if (next > page || next === candidate) break;
		previous = candidate;
		candidate = next;
	}
	return previous;
}

/** The cover stands alone; the rest of the book pairs up as (2,3), (4,5)… */
export function spreadAt(
	page: number,
	pageCount: number,
	dimensions: Dimensions = {},
	doublePages?: DoublePages
): Spread {
	const doubles = toSet(doublePages);
	const { first, hasSecond, next } = layoutAt(page, pageCount, dimensions, doubles);
	return {
		pages: hasSecond ? [first, first + 1] : [first],
		next,
		prev: previousStart(first, pageCount, dimensions, doubles)
	};
}

/** Single-page view used when the reader is not in double-page mode. */
export function singleSpread(page: number, pageCount: number): Spread {
	const first = Math.max(1, Math.min(page, Math.max(pageCount, 1)));
	return {
		pages: [first],
		next: first < pageCount ? first + 1 : first,
		prev: first > 1 ? first - 1 : first
	};
}

/** First page of the view containing `page`, used when switching modes. */
export function spreadStartFor(
	page: number,
	pageCount: number,
	dimensions: Dimensions = {},
	doublePages?: DoublePages
): number {
	const doubles = toSet(doublePages);
	let candidate = 1;
	while (candidate < page) {
		const { next } = layoutAt(candidate, pageCount, dimensions, doubles);
		if (next > page || next === candidate) break;
		candidate = next;
	}
	return candidate;
}
