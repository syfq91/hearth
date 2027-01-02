<script lang="ts">
	import MusicPlayActions from '../../../lib/components/MusicPlayActions.svelte';
	import MusicTabs from '../../../lib/components/MusicTabs.svelte';
	import Pagination from '../../../lib/components/Pagination.svelte';
	import { api } from '../../../lib/api/client';
	import { formatDuration, startTrackQueue, toPlayerTrack } from '../../../lib/music-play';
	import type { TrackListResponse, TrackSummary } from '../../../lib/api/types';
	import { playQueue, player } from '../../../lib/player.svelte';
	import { goto } from '$app/navigation';
	import { untrack } from 'svelte';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	const PAGE_SIZE = 48;

	let search = $state(untrack(() => data.query));
	let items = $state(untrack(() => data.tracks.items));
	let total = $state(untrack(() => data.tracks.total));
	let page = $state(1);
	let loading = $state(false);
	let error = $state<string | null>(null);

	let totalPages = $derived(Math.max(1, Math.ceil(total / PAGE_SIZE)));

	// The first page arrives from the loader. A new search replaces it and
	// starts again at page 1.
	$effect(() => {
		items = data.tracks.items;
		total = data.tracks.total;
		page = 1;
	});

	function submitSearch(event: SubmitEvent): void {
		event.preventDefault();
		const trimmed = search.trim();
		void goto(trimmed ? `/music/songs?q=${encodeURIComponent(trimmed)}` : '/music/songs');
	}

	function play(track: TrackSummary): void {
		const queue = items.map((item) => toPlayerTrack(item));
		const index = queue.findIndex((item) => item.id === track.id);
		void playQueue(queue, Math.max(0, index));
	}

	function playAll(shuffle: boolean): void {
		const queue = items.map((item) => toPlayerTrack(item));
		void startTrackQueue(queue, shuffle, 0);
	}

	function goToPage(next: number): void {
		const target = Math.min(Math.max(next, 1), totalPages);
		if (target === page) return;
		page = target;
		void loadPage();
	}

	async function loadPage(): Promise<void> {
		loading = true;
		error = null;
		try {
			const result = await api.get<TrackListResponse>('/tracks', {
				query: {
					query: search.trim() || undefined,
					limit: PAGE_SIZE,
					offset: (page - 1) * PAGE_SIZE
				}
			});
			items = result.items;
			total = result.total;
		} catch (e) {
			error = e instanceof Error ? e.message : String(e);
		} finally {
			loading = false;
		}
	}
</script>

<svelte:head>
	<title>Songs · Senjya</title>
</svelte:head>

<h1>Songs</h1>

<MusicTabs current="songs" />

<search>
	<form class="search" onsubmit={submitSearch}>
		<label class="visually-hidden" for="song-search">Search songs</label>
		<input
			id="song-search"
			name="q"
			type="search"
			bind:value={search}
			placeholder="Search songs…"
			autocorrect="off"
			autocapitalize="none"
			spellcheck="false"
			enterkeyhint="search"
		/>
		<button type="submit">Search</button>
	</form>
</search>

{#if data.query}
	<p class="muted">
		Results for “{data.query}” —
		<a href="/music/songs">clear</a>
	</p>
{/if}

{#if error}
	<p class="error" role="alert">{error}</p>
{/if}

{#if items.length === 0}
	<p class="muted">No songs found.</p>
{:else}
	<div class="list-actions">
		<MusicPlayActions
			playLabel="Play songs"
			shuffleLabel="Shuffle songs"
			onPlay={() => playAll(false)}
			onShuffle={() => playAll(true)}
		/>
	</div>

	<ol class="songs">
		{#each items as track (track.id)}
			<li class={["song", { "current": player.track?.id === track.id }]} >
				<span class="number">{track.track_number ?? ''}</span>
				<button type="button" class="name" onclick={() => play(track)}>{track.title}</button>
				<span class="artist">
					{#if track.artist_id}
						<a href={`/music/artist/${track.artist_id}`}>{track.artist_name}</a>
					{:else}
						{track.artist_name ?? ''}
					{/if}
				</span>
				<span class="album">
					{#if track.album_id}
						<a href={`/music/album/${track.album_id}`}>{track.album_title}</a>
					{:else}
						{track.album_title ?? ''}
					{/if}
				</span>
				<span class="duration">{formatDuration(track.duration_seconds)}</span>
			</li>
		{/each}
	</ol>

	<Pagination
		{page}
		{totalPages}
		{total}
		onPage={goToPage}
		disabled={loading}
		itemLabel="song"
	/>
{/if}

<style>
	.search {
		display: flex;
		gap: 0.5rem;
		margin-bottom: 1.25rem;
		max-width: 28rem;
	}

	.search input {
		flex: 1;
		background: var(--surface-raised);
		border: 1px solid var(--border-strong);
		border-radius: var(--radius);
		padding: 0.5rem 0.75rem;
	}

	.search button {
		background: var(--accent);
		color: var(--on-accent);
		font-weight: 600;
		border: 0;
		border-radius: var(--radius);
		padding: 0.5rem 1.1rem;
		cursor: pointer;
	}

	.list-actions {
		margin-bottom: 1rem;
	}

	.songs {
		list-style: none;
		padding: 0;
		margin: 0;
		display: grid;
		gap: 0.15rem;
	}

	.song {
		display: grid;
		grid-template-columns: 2.5rem minmax(8rem, 2fr) minmax(0, 1.5fr) minmax(0, 1.5fr) auto;
		align-items: center;
		gap: 0.75rem;
		padding: 0.4rem 0.6rem;
		border-radius: var(--radius-sm);
	}

	.song:hover {
		background: var(--surface);
	}

	.song.current .name {
		color: var(--accent);
	}

	.number {
		color: var(--text-muted);
		text-align: right;
		font-variant-numeric: tabular-nums;
	}

	.name {
		background: none;
		border: 0;
		color: inherit;
		text-align: left;
		padding: 0;
		cursor: pointer;
		font: inherit;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.name:hover {
		text-decoration: underline;
	}

	.artist,
	.album {
		color: var(--text-muted);
		font-size: 0.875rem;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.duration {
		color: var(--text-muted);
		font-size: 0.875rem;
		font-variant-numeric: tabular-nums;
	}

	.muted {
		color: var(--text-muted);
	}

	.error {
		color: var(--danger);
	}

	@media (max-width: 720px) {
		.song {
			grid-template-columns: 2rem 1fr auto;
		}

		.artist,
		.album {
			display: none;
		}
	}
</style>
