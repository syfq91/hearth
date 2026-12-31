<script lang="ts">
	import MediaCard from './MediaCard.svelte';
	import type { S } from '../api/types';
	import { ChevronLeft, ChevronRight } from '@lucide/svelte';

	type CardItem = S['ItemSummary'] | S['NextUpEpisode'];

	interface Props {
		title: string;
		items: CardItem[];
		/** Heading level for the shelf title. */
		level?: 2;
		/** When true, video cards navigate directly to playback. */
		directPlay?: boolean;
		/** Optional destination link for the shelf heading. */
		href?: string;
		/** Show playback/favorite/watched controls over each poster. */
		overlay?: boolean;
	}

	let { title, items, level = 2, directPlay = false, href, overlay = false }: Props = $props();

	let rowEl = $state<HTMLElement | null>(null);
	let canScrollLeft = $state(false);
	let canScrollRight = $state(false);
	let hasOverflow = $state(false);

	function updateScrollState() {
		if (!rowEl) return;
		const { scrollLeft, scrollWidth, clientWidth } = rowEl;
		hasOverflow = scrollWidth > clientWidth + 4;
		canScrollLeft = scrollLeft > 4;
		canScrollRight = scrollLeft + clientWidth < scrollWidth - 4;
	}

	// Scroll fires far more often than the browser paints. Coalesce the
	// layout reads and state writes into one animation frame.
	let scrollFrame = 0;
	function scheduleScrollState() {
		if (scrollFrame) return;
		scrollFrame = requestAnimationFrame(() => {
			scrollFrame = 0;
			updateScrollState();
		});
	}

	function scrollRow(direction: 'left' | 'right') {
		if (!rowEl) return;
		const distance = rowEl.clientWidth * 0.75;
		rowEl.scrollBy({
			left: direction === 'left' ? -distance : distance,
			behavior: 'smooth'
		});
	}

	$effect(() => {
		if (!rowEl) return;
		const el = rowEl;
		updateScrollState();

		el.addEventListener('scroll', scheduleScrollState, { passive: true });
		const ro = new ResizeObserver(scheduleScrollState);
		ro.observe(el);

		return () => {
			el.removeEventListener('scroll', scheduleScrollState);
			ro.disconnect();
			if (scrollFrame) cancelAnimationFrame(scrollFrame);
			scrollFrame = 0;
		};
	});
</script>

<section class="shelf" aria-label={title}>
	<div class="shelf-header">
		<svelte:element this={`h${level}`} class="heading">
			{#if href}
				<a class="heading-link" {href}>{title}</a>
			{:else}
				{title}
			{/if}
		</svelte:element>
		{#if hasOverflow}
			<div class="scroll-arrows">
				<button
					type="button"
					class="scroll-btn"
					onclick={() => scrollRow('left')}
					disabled={!canScrollLeft}
					aria-label={`Scroll ${title} left`}
					title="Scroll left"
				>
					<ChevronLeft size={18} />
				</button>
				<button
					type="button"
					class="scroll-btn"
					onclick={() => scrollRow('right')}
					disabled={!canScrollRight}
					aria-label={`Scroll ${title} right`}
					title="Scroll right"
				>
					<ChevronRight size={18} />
				</button>
			</div>
		{/if}
	</div>
	{#if items.length === 0}
		<p class="empty">Nothing here yet.</p>
	{:else}
		<ul class="row" bind:this={rowEl}>
			{#each items as entry, index (entry.id)}
				<li><MediaCard item={entry} {directPlay} {overlay} priority={index === 0} /></li>
			{/each}
		</ul>
	{/if}
</section>

<style>
	.shelf {
		margin-bottom: 2rem;
		content-visibility: auto;
		contain-intrinsic-size: auto 340px;
	}

	.shelf-header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		margin-bottom: 0.75rem;
		gap: 0.5rem;
	}

	.heading {
		font-size: 1.1rem;
		margin: 0;
	}

	.heading-link {
		color: inherit;
		text-decoration: none;
		display: inline-flex;
		align-items: center;
		gap: 0.35rem;
	}

	.heading-link:hover {
		color: var(--accent);
		text-decoration: underline;
	}

	.scroll-arrows {
		display: inline-flex;
		align-items: center;
		gap: 0.35rem;
	}

	.scroll-btn {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 1.85rem;
		height: 1.85rem;
		padding: 0;
		border-radius: var(--radius);
		background: var(--surface-raised);
		border: 1px solid var(--border);
		color: var(--text);
		cursor: pointer;
		transition:
			background 0.15s ease,
			opacity 0.15s ease,
			color 0.15s ease,
			border-color 0.15s ease;
	}

	.scroll-btn:hover:not(:disabled) {
		background: var(--surface-raised);
		color: var(--text);
		border-color: var(--border-strong);
	}

	.scroll-btn:disabled {
		opacity: 0.3;
		cursor: default;
	}

	@media (pointer: coarse) {
		.scroll-btn {
			width: 2.75rem;
			height: 2.75rem;
		}
	}

	.row {
		display: grid;
		grid-auto-flow: column;
		grid-auto-columns: clamp(140px, 18vw, 200px);
		gap: 1rem;
		overflow-x: auto;
		padding: 0.25rem 0.25rem 0.75rem;
		margin: 0;
		list-style: none;
		scroll-snap-type: x proximity;
	}

	.row li {
		scroll-snap-align: start;
	}

	.empty {
		color: var(--text-muted);
	}
</style>
