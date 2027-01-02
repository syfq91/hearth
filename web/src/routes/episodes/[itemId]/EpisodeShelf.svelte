<script lang="ts">
	import Poster from '../../../lib/components/Poster.svelte';
	import { api } from '../../../lib/api/client';
	import type { EpisodeDetail, SeriesDetail } from '../../../lib/api/types';
	import { Check, ChevronLeft, ChevronRight } from '@lucide/svelte';

	interface Props {
		seriesId: string;
		currentEpisodeId: string;
	}

	interface EpisodeEntry extends EpisodeDetail {
		seasonNumber: number;
	}

	let { seriesId, currentEpisodeId }: Props = $props();

	let episodes = $state<EpisodeEntry[]>([]);
	let seriesTitle = $state<string | null>(null);
	let seasonCount = $state(0);
	let loading = $state(true);
	let error = $state<string | null>(null);

	let rowEl = $state<HTMLElement | null>(null);
	let canScrollLeft = $state(false);
	let canScrollRight = $state(false);
	let hasOverflow = $state(false);

	$effect(() => {
		const id = seriesId;
		let cancelled = false;
		loading = true;
		error = null;
		episodes = [];

		void (async () => {
			try {
				const series = await api.get<SeriesDetail>(`/series/${id}`);
				if (cancelled) return;
				seriesTitle = series.title;
				const sortedSeasons = [...series.seasons].sort(
					(a, b) => a.season_number - b.season_number
				);
				seasonCount = sortedSeasons.length;
				const seasonLists = await Promise.all(
					sortedSeasons.map(async (season) => {
						const list = await api.get<EpisodeDetail[]>(`/seasons/${season.id}/episodes`);
						return list.map((ep) => ({
							...ep,
							seasonNumber: season.season_number
						}));
					})
				);
				if (cancelled) return;
				episodes = seasonLists
					.flat()
					.sort(
						(a, b) =>
							a.seasonNumber - b.seasonNumber ||
							(a.episode_number ?? 0) - (b.episode_number ?? 0)
					);
			} catch (e: unknown) {
				if (!cancelled) {
					error = e instanceof Error ? e.message : 'Failed to load episodes.';
				}
			} finally {
				if (!cancelled) loading = false;
			}
		})();

		return () => {
			cancelled = true;
		};
	});

	function updateScrollState(): void {
		if (!rowEl) return;
		const { scrollLeft, scrollWidth, clientWidth } = rowEl;
		hasOverflow = scrollWidth > clientWidth + 4;
		canScrollLeft = scrollLeft > 4;
		canScrollRight = scrollLeft + clientWidth < scrollWidth - 4;
	}

	let scrollFrame = 0;
	function scheduleScrollState(): void {
		if (scrollFrame) return;
		scrollFrame = requestAnimationFrame(() => {
			scrollFrame = 0;
			updateScrollState();
		});
	}

	function scrollRow(direction: 'left' | 'right'): void {
		if (!rowEl) return;
		const distance = rowEl.clientWidth * 0.75;
		rowEl.scrollBy({
			left: direction === 'left' ? -distance : distance,
			behavior: 'smooth'
		});
	}

	$effect(() => {
		if (!rowEl || episodes.length === 0) return;
		const el = rowEl;
		updateScrollState();

		const activeEl = el.querySelector<HTMLElement>('[aria-current="page"]');
		if (activeEl) {
			activeEl.scrollIntoView({ behavior: 'auto', block: 'nearest', inline: 'center' });
			updateScrollState();
		}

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

	function episodeCode(ep: EpisodeEntry): string {
		if (seasonCount > 1) return `Season ${ep.seasonNumber} Episode ${ep.episode_number}`;
		return `Episode ${ep.episode_number}`;
	}

	function progressPercent(ep: EpisodeEntry): number {
		const watched = ep.watch_state?.watched ?? false;
		if (watched) return 0;
		const pos = ep.watch_state?.position_ms ?? 0;
		const dur = (ep.runtime_seconds ?? 0) * 1000;
		if (pos <= 0 || dur <= 0) return 0;
		return Math.min(100, (pos / dur) * 100);
	}
</script>

{#if !error && (loading || episodes.length > 0)}
	<section class="episode-shelf" aria-label="All episodes">
		<div class="shelf-header">
			<h2 class="heading">
				<a class="heading-link" href={`/series/${seriesId}`}>
					{seriesTitle ? `All episodes · ${seriesTitle}` : 'All episodes'}
				</a>
			</h2>
			{#if hasOverflow}
				<div class="scroll-arrows">
					<button
						type="button"
						class="scroll-btn"
						onclick={() => scrollRow('left')}
						disabled={!canScrollLeft}
						aria-label="Scroll episodes left"
						title="Scroll left"
					>
						<ChevronLeft size={18} />
					</button>
					<button
						type="button"
						class="scroll-btn"
						onclick={() => scrollRow('right')}
						disabled={!canScrollRight}
						aria-label="Scroll episodes right"
						title="Scroll right"
					>
						<ChevronRight size={18} />
					</button>
				</div>
			{/if}
		</div>

		{#if loading}
			<p class="muted" role="status">Loading episodes…</p>
		{:else}
			<ol class="row" bind:this={rowEl}>
				{#each episodes as episode (episode.id)}
					{const isCurrent = $derived(episode.id === currentEpisodeId)}
					{const watched = $derived(episode.watch_state?.watched ?? false)}
					{const pct = $derived(progressPercent(episode))}
					<li class="card">
						<a
							class={['card-link', { current: isCurrent }]}
							href={`/episodes/${episode.id}`}
							aria-current={isCurrent ? 'page' : undefined}
						>
							<div class="still">
								<Poster image={episode.still} alt="" aspect="16 / 9" width={280} />
								{#if watched}
									<span class="badge checkmark-badge" aria-label="Watched" title="Watched">
										<Check size={12} strokeWidth={3} />
									</span>
								{/if}
								{#if pct > 0}
									<div class="progress" role="presentation">
										<span style:width="{pct}%"></span>
									</div>
								{/if}
							</div>
							<p class="code">{episodeCode(episode)}</p>
							<p class="title">{episode.title}</p>
						</a>
					</li>
				{/each}
			</ol>
		{/if}
	</section>
{/if}

<style>
	.episode-shelf {
		margin-top: 2rem;
	}

	.shelf-header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 1rem;
		margin-bottom: 0.75rem;
	}

	.heading {
		font-size: 1rem;
		margin: 0;
	}

	.heading-link {
		color: inherit;
		text-decoration: none;
	}

	.heading-link:hover {
		color: var(--accent);
		text-decoration: underline;
	}

	.scroll-arrows {
		display: flex;
		gap: 0.35rem;
		flex-shrink: 0;
	}

	.scroll-btn {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 2rem;
		height: 2rem;
		border-radius: var(--radius);
		background: var(--surface);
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

	.row {
		display: grid;
		grid-auto-flow: column;
		grid-auto-columns: clamp(190px, 20vw, 240px);
		gap: 1rem;
		overflow-x: auto;
		scroll-snap-type: x proximity;
		list-style: none;
		padding: 0.15rem 0.15rem 0.75rem;
		margin: -0.15rem -0.15rem 0;
		scrollbar-width: thin;
		scrollbar-color: var(--border) transparent;
	}

	.card {
		scroll-snap-align: start;
		min-width: 0;
	}

	.card-link {
		display: flex;
		flex-direction: column;
		gap: 0.3rem;
		color: inherit;
		text-decoration: none;
		border-radius: var(--radius);
	}

	.card-link:hover .title {
		color: var(--accent);
		text-decoration: underline;
	}

	.still {
		position: relative;
		border-radius: var(--radius);
		overflow: hidden;
		border: 1px solid var(--border);
		background: var(--surface);
	}

	.card-link.current .still {
		border-color: var(--accent);
		box-shadow: 0 0 0 1px var(--accent);
	}

	.badge {
		position: absolute;
		top: 0.4rem;
		right: 0.4rem;
		background: var(--accent);
		color: var(--on-accent);
		width: 1.35rem;
		height: 1.35rem;
		border-radius: var(--radius-full);
		display: inline-flex;
		align-items: center;
		justify-content: center;
		z-index: 2;
	}

	.progress {
		position: absolute;
		left: 0;
		right: 0;
		bottom: 0;
		height: 4px;
		background: rgba(255, 255, 255, 0.2);
	}

	.progress span {
		display: block;
		height: 100%;
		background: var(--accent);
	}

	.code {
		margin: 0;
		font-size: 0.75rem;
		font-weight: 600;
		color: var(--text-muted);
		font-variant-numeric: tabular-nums;
	}

	.card-link.current .code {
		color: var(--accent);
	}

	.title {
		margin: 0;
		font-size: 0.875rem;
		font-weight: 600;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.muted {
		color: var(--text-muted);
	}
</style>
