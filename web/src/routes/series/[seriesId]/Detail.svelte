<script lang="ts">
	import Poster from '../../../lib/components/Poster.svelte';
	import PosterOverlay from '../../../lib/components/PosterOverlay.svelte';
	import FixMatchDialog from '../../../lib/components/FixMatchDialog.svelte';
	import { api, clearApiCache } from '../../../lib/api/client';
	import type { EpisodeDetail, NextUpEpisode } from '../../../lib/api/types';
	import type { PageProps } from './$types';
	import { Star, Play, Check, RotateCcw } from '@lucide/svelte';

	let { data }: { data: Awaited<PageProps['data']['detail']> } = $props();

	// SvelteKit passes the load result as `data`; keep the template reading
	// `series` while staying reactive across param changes.
	const series = $derived(data.series);

	let selectedSeason = $state<string | null>(null);
	let episodes = $state<EpisodeDetail[]>([]);
	let watchedOverrides = $state<Record<string, boolean>>({});
	let nextUp = $state<NextUpEpisode | null>(null);
	let loading = $state(false);
	let error = $state<string | null>(null);
	let seriesWatchedOverride = $state<boolean | null>(null);
	let togglingSeriesWatched = $state(false);
	let actionError = $state<string | null>(null);

	const seriesWatched = $derived(seriesWatchedOverride ?? series.watch_state?.watched ?? false);

	$effect(() => {
		const sId = series.id;
		let cancelled = false;
		seriesWatchedOverride = null;
		actionError = null;
		void api
			.get<NextUpEpisode>(`/series/${sId}/next-up`)
			.then((res) => {
				if (!cancelled) nextUp = res;
			})
			.catch(() => {
				if (!cancelled) nextUp = null;
			});
		return () => {
			cancelled = true;
		};
	});

	async function toggleSeriesWatched(): Promise<void> {
		if (togglingSeriesWatched) return;
		const sId = series.id;
		const next = !seriesWatched;
		togglingSeriesWatched = true;
		actionError = null;
		try {
			await api.post(`/series/${sId}/watched`, { body: { watched: next } });
			clearApiCache();
			seriesWatchedOverride = next;
			const nextOverrides: Record<string, boolean> = {};
			for (const ep of episodes) {
				nextOverrides[ep.id] = next;
			}
			watchedOverrides = nextOverrides;
			if (next) {
				nextUp = null;
			} else {
				try {
					nextUp = await api.get<NextUpEpisode>(`/series/${sId}/next-up`, { cache: false });
				} catch {
					nextUp = null;
				}
			}
		} catch (e: unknown) {
			actionError = e instanceof Error ? e.message : String(e);
		} finally {
			togglingSeriesWatched = false;
		}
	}

	const playTarget = $derived.by(() => {
		if (nextUp) {
			const pos = nextUp.watch_state?.position_ms ?? 0;
			return {
				href: `/watch/${nextUp.id}`,
				label: pos > 0 ? 'Resume' : 'Play',
				isResume: pos > 0,
				sub: `S${nextUp.season_number}:E${nextUp.episode_number}`
			};
		}
		const firstEp = episodes[0];
		if (firstEp) {
			return {
				href: `/watch/${firstEp.id}`,
				label: 'Play',
				isResume: false,
				sub: null
			};
		}
		return {
			href: `/watch/${series.id}`,
			label: 'Play',
			isResume: false,
			sub: null
		};
	});

	// Default to the first season, and re-default if the series changes or
	// the selected season no longer belongs to it.
	$effect(() => {
		const seasons = series.seasons;
		if (selectedSeason === null || !seasons.some((season) => season.id === selectedSeason)) {
			selectedSeason = seasons[0]?.id ?? null;
		}
	});

	$effect(() => {
		const seasonId = selectedSeason;
		if (!seasonId) return;
		let cancelled = false;
		loading = true;
		error = null;
		void api
			.get<EpisodeDetail[]>(`/seasons/${seasonId}/episodes`)
			.then((list) => {
				if (!cancelled) {
					episodes = list;
					watchedOverrides = {};
				}
			})
			.catch((e: unknown) => {
				if (!cancelled) error = e instanceof Error ? e.message : String(e);
			})
			.finally(() => {
				if (!cancelled) loading = false;
			});
		return () => {
			cancelled = true;
		};
	});

	function runtimeLabel(seconds: number | null | undefined): string | null {
		if (!seconds || seconds <= 0) return null;
		const minutes = Math.round(seconds / 60);
		return `${minutes} min`;
	}
</script>

<svelte:head>
	<title>{series.title} · Senjya</title>
</svelte:head>

<article class="series">
	<header class="head">
		<div class="art">
			<Poster image={series.poster} alt="" width={400} />
		</div>
		<div class="info">
			<h1>{series.title}</h1>
			<p class="meta">
				{#each [
					series.year,
					series.runtime_seconds ? `${Math.round(series.runtime_seconds / 60)} min/ep` : null,
					series.total_seasons ? `${series.total_seasons} seasons` : null
				].filter(Boolean) as item, i}
					{#if i > 0}<span class="dot">·</span>{/if}
					<span>{item}</span>
				{/each}
				{#if series.rating}
					<span class="dot">·</span>
					<span class="rating"><Star size={14} class="star-icon" fill="currentColor" /> {series.rating.toFixed(1)}</span>
				{/if}
			</p>
			<div class="actions">
				<a class="play" href={playTarget.href}>
					{#if playTarget.isResume}
						<RotateCcw size={16} /> <span>Resume {playTarget.sub ? `(${playTarget.sub})` : ''}</span>
					{:else}
						<Play size={16} /> <span>Play {playTarget.sub ? `(${playTarget.sub})` : ''}</span>
					{/if}
				</a>
				<button
					type="button"
					class="ghost icon"
					onclick={toggleSeriesWatched}
					disabled={togglingSeriesWatched}
					aria-pressed={seriesWatched}
					aria-label={seriesWatched ? 'Mark all episodes as unwatched' : 'Mark all episodes as watched'}
					title={seriesWatched ? 'Mark all episodes as unwatched' : 'Mark all episodes as watched'}
				>
					<Check size={16} color={seriesWatched ? 'var(--accent)' : 'currentColor'} />
				</button>
				<FixMatchDialog itemId={series.id} title={series.title} year={series.year} />
			</div>
			{#if actionError}
				<p class="banner action-error" role="alert">{actionError}</p>
			{/if}
			{#if series.genres.length > 0}
				<p class="genres">{series.genres.join(' · ')}</p>
			{/if}
			{#if series.overview}
				<p class="overview">{series.overview}</p>
			{/if}
		</div>
	</header>

	<section class="episodes" aria-label="Episodes">
		<h2>Episodes</h2>
		{#if series.seasons.length === 0}
			<p class="muted">No seasons yet.</p>
		{:else}
			<label class="season-picker">
				<span>Season</span>
				<select bind:value={selectedSeason}>
					{#each series.seasons as season (season.id)}
						<option value={season.id}>
							{season.title ?? `Season ${season.season_number}`}
						</option>
					{/each}
				</select>
			</label>

			{#if error}
				<p class="banner" role="alert">{error}</p>
			{:else if loading}
				<p class="muted" role="status">Loading episodes…</p>
			{:else if episodes.length === 0}
				<p class="muted">No episodes in this season.</p>
			{:else}
				<ol class="episode-list">
					{#each episodes as episode (episode.id)}
						{const watched = $derived(watchedOverrides[episode.id] ?? episode.watch_state?.watched ?? false)}
						<li class="episode">
							<div class="still poster-wrap">
								<a class="still-link" href={`/episodes/${episode.id}`} aria-label={`Details for ${episode.title}`}>
									<Poster image={episode.still} alt="" aspect="16 / 9" width={320} />
									{#if episode.watch_state?.position_ms && !watched}
										{const pos = $derived(episode.watch_state.position_ms)}
										{const dur = $derived((episode.runtime_seconds ?? 0) * 1000)}
										{const pct = $derived(dur > 0 ? Math.min(100, (pos / dur) * 100) : 0)}
										{#if pct > 0}
											<div class="progress" role="presentation">
												<span style:width="{pct}%"></span>
											</div>
										{/if}
									{/if}
								</a>
								<PosterOverlay
									itemId={episode.id}
									title={episode.title}
									playHref={`/watch/${episode.id}`}
									favorite={episode.watch_state?.favorite ?? false}
									{watched}
									onWatchedChange={(value) => (watchedOverrides[episode.id] = value)}
								/>
							</div>
							<div class="episode-info">
								<h3 class="episode-title">
									<a href={`/episodes/${episode.id}`}>
										{episode.episode_number}. {episode.title}
									</a>
								</h3>
								<p class="episode-meta">
									{[runtimeLabel(episode.runtime_seconds), episode.air_date]
										.filter(Boolean)
										.join(' · ')}
									{#if watched}
										<span class="watched"><Check size={13} /> Watched</span>
									{/if}
								</p>
								{#if episode.overview}
									<p class="episode-overview">{episode.overview}</p>
								{/if}
							</div>
						</li>
					{/each}
				</ol>
			{/if}
		{/if}
	</section>
</article>

<style>
	.head {
		display: grid;
		grid-template-columns: minmax(180px, 260px) 1fr;
		gap: 2rem;
		align-items: start;
		margin-bottom: 2rem;
	}

	.art {
		border-radius: var(--radius);
		overflow: hidden;
	}

	.info h1 {
		font-size: 2rem;
	}

	.meta {
		display: inline-flex;
		align-items: center;
		flex-wrap: wrap;
		gap: 0.35rem;
		color: var(--text-muted);
		margin: 0 0 1rem;
	}

	.rating {
		display: inline-flex;
		align-items: center;
		gap: 0.25rem;
		color: var(--rating);
		font-weight: 600;
	}

	.actions {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 0.75rem;
		margin-bottom: 1rem;
	}

	.action-error {
		margin: 0 0 1rem;
	}

	.ghost {
		display: inline-flex;
		align-items: center;
		gap: 0.4rem;
		background: var(--surface-raised);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 0.6rem 1.1rem;
		color: inherit;
		cursor: pointer;
	}

	.ghost:hover:not(:disabled) {
		background: var(--surface);
	}

	.ghost:disabled {
		opacity: 0.6;
		cursor: default;
	}

	.ghost.icon {
		justify-content: center;
		padding: 0.6rem;
		min-width: 2.5rem;
	}

	.play {
		display: inline-flex;
		align-items: center;
		gap: 0.4rem;
		background: var(--accent);
		color: var(--on-accent);
		font-weight: 600;
		border-radius: var(--radius);
		padding: 0.6rem 1.6rem;
	}

	.play:hover {
		text-decoration: none;
		filter: brightness(1.05);
	}

	.genres {
		color: var(--text-muted);
		font-size: 0.875rem;
	}

	.overview {
		max-width: 60ch;
		margin: 1rem 0 0;
	}

	.episodes h2 {
		font-size: 1rem;
		margin-bottom: 0.75rem;
	}

	.season-picker {
		display: flex;
		align-items: center;
		gap: 0.5rem;
		margin-bottom: 1rem;
		color: var(--text-muted);
		font-size: 0.875rem;
	}

	.season-picker select {
		background: var(--surface-raised);
		border: 1px solid var(--border-strong);
		border-radius: var(--radius-sm);
		padding: 0.35rem 0.5rem;
	}

	.episode-list {
		list-style: none;
		padding: 0;
		margin: 0;
		display: grid;
		gap: 1.25rem;
	}

	.episode {
		display: grid;
		grid-template-columns: minmax(160px, 260px) 1fr;
		gap: 1rem;
	}

	.still {
		position: relative;
		border-radius: var(--radius);
		overflow: hidden;
	}

	.still-link {
		position: relative;
		display: block;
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

	.episode-title {
		font-size: 1rem;
		margin: 0 0 0.25rem;
	}

	.episode-meta {
		color: var(--text-muted);
		font-size: 0.875rem;
		margin: 0 0 0.5rem;
	}

	.watched {
		display: inline-flex;
		align-items: center;
		gap: 0.25rem;
		color: var(--accent);
		margin-left: 0.5rem;
	}

	.episode-overview {
		font-size: 0.875rem;
		color: var(--text-muted);
		margin: 0;
		max-width: 70ch;
	}

	.banner {
		background: var(--surface);
		border: 1px solid var(--border);
		border-left: 3px solid var(--danger);
		border-radius: var(--radius);
		padding: 0.6rem 1rem;
		color: var(--text-muted);
	}

	.muted {
		color: var(--text-muted);
	}

	@media (max-width: 720px) {
		.head,
		.episode {
			grid-template-columns: 1fr;
		}

		.art {
			max-width: 200px;
		}

		.still {
			max-width: 260px;
		}
	}
</style>
