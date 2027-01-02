<script lang="ts">
	/**
	 * Comic reader (CBZ/CBR/PDF page mode).
	 *
	 * Consumes Senjya's on-demand page API (`/books/{id}/pages/{n}`) rather
	 * than shipping the whole archive to the browser, and keeps a 5-page
	 * window in memory with priority-ordered prefetch
	 * (docs/development/reader-integration.md §4).
	 */
	import { withMediaToken } from '../media-token.svelte';
	import { untrack } from 'svelte';
	import { ChevronLeft, ChevronRight } from '@lucide/svelte';
	import {
		horizontalSwipe,
		isTap,
		tapZoneAt,
		type Point,
		type TapZone
	} from '../reader/tap-zones';
	import { DEFAULT_COMIC_SETTINGS, type ComicSettings } from '../reader/comic-settings';
	import {
		singleSpread,
		spreadAt,
		spreadStartFor,
		type PageDimensions
	} from '../reader/spreads';

	interface Props {
		bookId: string;
		pageCount: number;
		/** Book title shown in the middle of the footer when there is room. */
		title?: string;
		/** 1-indexed page to start on (from the stored locator `page:N`). */
		startPage?: number;
		onPageChange?: (page: number) => void;
		/** Middle-third tap toggles the host page's header. */
		onToggleHeader?: () => void;
		/** Fires when a user turn actually changes the displayed page. */
		onPageTurned?: () => void;
		/** Header visibility; the edge buttons fade with the host chrome. */
		chromeVisible?: boolean;
		/** Reading direction and single/double page mode. */
		settings?: ComicSettings;
		/** 1-indexed pages explicitly declared as double-page spreads in ComicInfo.xml. */
		doublePages?: number[];
		/** Bindable jump function for external controls (e.g. bookmark menu). */
		goToPage?: (target: number) => void;
	}

	let {
		bookId,
		pageCount,
		title,
		startPage = 1,
		onPageChange,
		onToggleHeader,
		onPageTurned,
		chromeVisible = true,
		settings = DEFAULT_COMIC_SETTINGS,
		doublePages = [],
		goToPage = $bindable()
	}: Props = $props();

	// Seeded once from the server locator; clamped into the valid range.
	let page = $state(untrack(() => Math.min(Math.max(startPage, 1), Math.max(pageCount, 1))));
	/** Resolved URLs for the pages currently in the window. */
	let cache = $state<Record<number, string>>({});
	/** Measured natural sizes, used to detect already-wide double pages. */
	let dimensions = $state<Record<number, PageDimensions>>({});
	let loading = $state(false);
	let error = $state<string | null>(null);
	let pageArea = $state<HTMLElement | null>(null);

	const WINDOW_BEFORE = 2;
	const WINDOW_AFTER = 2;

	const direction = $derived(settings.direction);
	const pageMode = $derived(settings.pageMode);
	const currentStart = $derived(
		pageMode === 'double' ? spreadStartFor(page, pageCount, dimensions, doublePages) : page
	);
	const view = $derived(
		pageMode === 'double'
			? spreadAt(currentStart, pageCount, dimensions, doublePages)
			: singleSpread(page, pageCount)
	);
	const firstPage = $derived(view.pages[0]);
	const lastPage = $derived(view.pages[view.pages.length - 1]);
	const percentage = $derived(
		pageCount > 0 ? Math.round((firstPage / pageCount) * 100) : 0
	);
	// Double page mode still counts raw images: show the last page of the
	// current view over the total, so turning advances 1 → 3 → 5.
	const counter = $derived(
		pageMode === 'double' ? `${lastPage} / ${pageCount}` : `${page} / ${pageCount}`
	);

	async function urlFor(target: number): Promise<string> {
		return withMediaToken(`/api/v1/books/${bookId}/pages/${target}`, { width: 1600 });
	}

	function aspectRatio(number: number): string | undefined {
		const size = dimensions[number];
		return size ? `${size.width} / ${size.height}` : undefined;
	}

	/** Cached pages are already downloaded; decoding them reveals their ratio. */
	function trackDimensions(number: number, url: string): void {
		if (untrack(() => dimensions)[number]) return;
		const image = new Image();
		image.onload = () => {
			if (image.naturalWidth && image.naturalHeight) {
				dimensions = {
					...untrack(() => dimensions),
					[number]: { width: image.naturalWidth, height: image.naturalHeight }
				};
			}
		};
		image.src = url;
	}

	$effect(() => {
		// Only depend on the current view, `bookId`, and `pageCount`
		const current = firstPage;
		const total = pageCount;
		const mode = pageMode;
		let cancelled = false;

		void (async () => {
			error = null;
			const initialCache = untrack(() => cache);
			if (!initialCache[current]) {
				loading = true;
				try {
					const resolved = await urlFor(current);
					if (cancelled) return;
					cache = { ...untrack(() => cache), [current]: resolved };
					trackDimensions(current, resolved);
				} catch (e) {
					if (cancelled) return;
					error = e instanceof Error ? e.message : String(e);
				} finally {
					if (!cancelled) loading = false;
				}
			}

			// Prefetch the window around `current`, nearest first. Double mode
			// looks a little further ahead so upcoming wide pages are measured
			// before their spread becomes current.
			const offsets =
				mode === 'double' ? [1, -1, 2, -2, 3, 4] : [1, -1, 2, -2];
			for (const offset of offsets) {
				const target = current + offset;
				if (target < 1 || target > total) continue;
				if (untrack(() => cache)[target]) continue;
				try {
					const resolved = await urlFor(target);
					if (cancelled) return;
					if (untrack(() => cache)[target]) continue;
					cache = { ...untrack(() => cache), [target]: resolved };
					trackDimensions(target, resolved);
				} catch {
					// Prefetch is best-effort
				}
			}

			// Trim pages far outside the window so memory stays bounded.
			const keep = new Set<number>();
			for (let i = -WINDOW_BEFORE; i <= WINDOW_AFTER; i += 1) {
				const target = current + i;
				if (target >= 1 && target <= total) keep.add(target);
			}
			const latestCache = untrack(() => cache);
			let needsTrim = false;
			const trimmed: Record<number, string> = {};
			for (const [key, value] of Object.entries(latestCache)) {
				const numKey = Number(key);
				if (keep.has(numKey)) {
					trimmed[numKey] = value;
				} else {
					needsTrim = true;
				}
			}
			if (needsTrim && !cancelled) {
				cache = trimmed;
			}
		})();

		return () => {
			cancelled = true;
		};
	});

	$effect(() => {
		onPageChange?.(firstPage);
	});

	/** Move directly to a 1-indexed page (used by bookmark menu). */
	function jumpToPage(target: number): void {
		const next = Math.min(Math.max(Math.round(target), 1), Math.max(pageCount, 1));
		const changed = next !== currentStart;
		if (changed) {
			page = next;
			onPageTurned?.();
		}
	}

	$effect(() => {
		goToPage = jumpToPage;
		return () => {
			goToPage = undefined;
		};
	});

	/** Move by whole views (one page, or one two-page spread). */
	function go(delta: number): boolean {
		const target = delta > 0 ? view.next : view.prev;
		const next = Math.min(Math.max(target, 1), Math.max(pageCount, 1));
		const changed = next !== currentStart;
		if (changed) page = next;
		return changed;
	}

	/** Turn in reading direction; RTL reverses the physical page movement. */
	function turn(delta: number): void {
		if (go(direction === 'rtl' ? -delta : delta)) onPageTurned?.();
	}

	// A tap is a pointer press/release with almost no movement; the third of
	// the page that received it decides which way to turn. Movement above the
	// tap threshold is a swipe (handled separately) and never double-turns.
	//
	// Pointer events on the page surface are stopped below so they cannot reach
	// the shared activity bridge. EPUB pages live in iframes whose pointer
	// events never bubble to the host, so a middle tap always toggles the state
	// the reader actually sees; the comic page surface behaves the same way.
	let pointerStart: (Point & { zone: TapZone }) | null = null;

	function handlePointerDown(event: PointerEvent): void {
		if (event.button !== 0 || !pageArea) return;
		if ((event.target as HTMLElement | null)?.closest('button')) return;
		event.stopPropagation();
		pointerStart = {
			x: event.clientX,
			y: event.clientY,
			zone: tapZoneAt(event.clientX, pageArea.getBoundingClientRect())
		};
	}

	function handlePointerUp(event: PointerEvent): void {
		const start = pointerStart;
		pointerStart = null;
		if (!start) return;
		const swipe = horizontalSwipe(start, event);
		if (swipe === 'left') {
			turn(1);
			return;
		}
		if (swipe === 'right') {
			turn(-1);
			return;
		}
		if (!isTap(start, event)) return;
		if (start.zone === 'prev') turn(-1);
		else if (start.zone === 'next') turn(1);
		else onToggleHeader?.();
	}

	function handleKeydown(event: KeyboardEvent): void {
		// Arrow keys turn pages anywhere in the reader, including while a
		// header popover has focus. Form fields and popover controls keep
		// their own arrow-key meaning.
		const target = event.target as HTMLElement | null;
		if (
			target &&
			(target.tagName === 'INPUT' ||
				target.tagName === 'SELECT' ||
				target.tagName === 'TEXTAREA' ||
				target.isContentEditable ||
				target.closest('[role="dialog"], [role="menu"]'))
		) {
			return;
		}
		switch (event.key) {
			case 'ArrowRight':
				event.preventDefault();
				event.stopPropagation();
				turn(1);
				break;
			case 'ArrowLeft':
				event.preventDefault();
				event.stopPropagation();
				turn(-1);
				break;
			default:
				break;
		}
	}

</script>

<svelte:window onkeydown={handleKeydown} />

<div class="comic" role="document" aria-label={`Page ${page} of ${pageCount}`}>
	<div
		class="page-area"
		role="presentation"
		bind:this={pageArea}
		onpointerdown={handlePointerDown}
		onpointerup={handlePointerUp}
		onpointercancel={() => (pointerStart = null)}
		onpointermove={(event) => event.stopPropagation()}
	>
		{#if error}
			<p class="banner" role="alert">Could not load page: {error}</p>
		{:else if cache[firstPage]}
			<div class={["pages", { "double": pageMode === 'double', "rtl": direction === 'rtl' }]}  >
				{#each view.pages as number (number)}
					<img
						class="page"
						src={cache[number]}
						alt={`Page ${number}`}
						decoding="async"
						draggable={false}
						style:aspect-ratio={aspectRatio(number)}
					/>
				{/each}
			</div>
		{:else}
			<p class="status" role="status">Loading page…</p>
		{/if}

		<button
			type="button"
			class="edge-nav prev"
			data-hidden={!chromeVisible}
			onclick={() => turn(-1)}
			disabled={view.prev === currentStart}
			aria-label={direction === 'rtl' ? 'Next page' : 'Previous page'}
			title={direction === 'rtl' ? 'Next page' : 'Previous page'}
		>
			<ChevronLeft size={28} />
		</button>
		<button
			type="button"
			class="edge-nav next"
			data-hidden={!chromeVisible}
			onclick={() => turn(1)}
			disabled={view.next === currentStart}
			aria-label={direction === 'rtl' ? 'Previous page' : 'Next page'}
			title={direction === 'rtl' ? 'Previous page' : 'Next page'}
		>
			<ChevronRight size={28} />
		</button>
	</div>

	<div class="controls">
		<span class="percentage" aria-live="polite">{percentage}%</span>
		{#if title}
			<span class="title" {title}>{title}</span>
		{/if}
		<span class="counter" aria-live="polite">{counter}</span>
	</div>

	{#if loading}
		<p class="visually-hidden" role="status">Fetching page</p>
	{/if}
</div>

<style>
	.comic {
		display: flex;
		flex-direction: column;
		align-items: center;
		height: 100%;
		flex: 1;
		min-height: 0;
		gap: 0.5rem;
		padding: 0.5rem 0;
	}

	/* The page fills only the space actually left over, so the audio dock
	   cannot push the controls out of view when music is playing. */
	.page-area {
		position: relative;
		flex: 1;
		min-height: 0;
		width: 100%;
		touch-action: pan-y;
		user-select: none;
	}

	.edge-nav {
		position: absolute;
		top: 50%;
		transform: translateY(-50%);
		z-index: 2;
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 2.75rem;
		height: 2.75rem;
		padding: 0;
		background: rgba(0, 0, 0, 0.45);
		border: 1px solid var(--border);
		border-radius: var(--radius-full);
		color: var(--on-media);
		cursor: pointer;
		opacity: 0.75;
		transition:
			opacity 0.15s ease,
			background 0.15s ease,
			visibility 0.15s ease;
	}

	.edge-nav:hover:not(:disabled) {
		opacity: 1;
		background: rgba(0, 0, 0, 0.7);
	}

	.edge-nav:disabled {
		opacity: 0.25;
		cursor: default;
	}

	/* The edge buttons follow the auto-hiding header instead of lingering over
	   a page the reader has settled on. */
	.edge-nav[data-hidden='true'] {
		visibility: hidden;
		opacity: 0;
		pointer-events: none;
	}

	/* Keep keyboard access: a button already focused when the chrome hides
	   must not vanish mid-navigation, like the header's :focus-within rule. */
	.edge-nav[data-hidden='true']:focus-visible {
		visibility: visible;
		opacity: 1;
		pointer-events: auto;
	}

	.edge-nav.prev {
		left: 0.75rem;
	}

	.edge-nav.next {
		right: 0.75rem;
	}

	.pages {
		display: flex;
		align-items: center;
		justify-content: center;
		gap: 0;
		width: 100%;
		height: 100%;
		min-height: 0;
	}

	/* Manga spreads read right-to-left, so the higher page sits on the left. */
	.pages.rtl {
		flex-direction: row-reverse;
	}

	/* Each page keeps its natural proportions and is sized to the available
	   height, so the two halves of a spread meet flush in the middle. */
	.page {
		display: block;
		flex: 0 0 auto;
		width: auto;
		height: 100%;
		max-width: 100%;
		object-fit: contain;
		background: var(--player-bg);
		border-radius: var(--radius);
	}

	/* No inner rounded corners at the seam of a spread. */
	.pages.double .page {
		border-radius: 0;
	}

	.controls {
		display: flex;
		align-items: center;
		gap: 0.75rem;
		align-self: stretch;
		flex-shrink: 0;
		padding: 0.1rem 0.75rem;
		font-size: 0.75rem;
		line-height: 1.2;
		container-type: inline-size;
	}

	.percentage,
	.counter {
		flex: 1;
		color: var(--text-muted);
		font-variant-numeric: tabular-nums;
	}

	.percentage {
		text-align: left;
	}

	.counter {
		text-align: right;
	}

	/* Centered between the flexed edges; hidden on narrow footers where it
	   would crowd the progress and page counter. */
	.title {
		display: none;
		flex: 0 1 auto;
		min-width: 0;
		max-width: 50%;
		overflow: hidden;
		color: var(--text-muted);
		text-align: center;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	@container (min-width: 24rem) {
		.title {
			display: block;
		}
	}

	.status {
		color: var(--text-muted);
		padding: 2rem;
	}

	.banner {
		background: color-mix(in srgb, var(--danger) 15%, transparent);
		border: 1px solid color-mix(in srgb, var(--danger) 40%, transparent);
		color: var(--danger);
		padding: 1rem 1.5rem;
		border-radius: var(--radius);
	}
</style>
