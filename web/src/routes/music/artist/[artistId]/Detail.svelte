<script lang="ts">
	import MusicPlayActions from '../../../../lib/components/MusicPlayActions.svelte';
	import Poster from '../../../../lib/components/Poster.svelte';
	import { formatDuration, startTrackQueue, toPlayerTrack } from '../../../../lib/music-play';
	import { playQueue, player } from '../../../../lib/player.svelte';
	import type { PageProps } from './$types';

	let { data }: { data: Awaited<PageProps['data']['detail']> } = $props();

	/** Top tracks play as their own queue, starting at the clicked row. */
	function playTracks(startIndex: number): void {
		const queue = data.artist.top_tracks.map((track) => toPlayerTrack(track));
		if (queue.length > 0) void playQueue(queue, startIndex);
	}

	function playAll(shuffle: boolean): void {
		const queue = data.artist.top_tracks.map((track) => toPlayerTrack(track));
		void startTrackQueue(queue, shuffle, 0);
	}
</script>

<svelte:head>
	<title>{data.artist.name} · Senjya</title>
</svelte:head>

<article class="artist">
	<div class="art">
		<Poster image={data.artist.poster} alt="" aspect="1 / 1" width={400} />
	</div>

	<div class="info">
		<nav class="crumbs" aria-label="Breadcrumb">
			<a href="/music">Music</a>
			<span aria-hidden="true">/</span>
			<a href="/music/artists">Artists</a>
		</nav>
		<h1>{data.artist.name}</h1>
		{#if data.artist.disambiguation}
			<p class="disambiguation">{data.artist.disambiguation}</p>
		{/if}
		<p class="meta">
			{[
				data.artist.country,
				data.artist.genres?.length ? data.artist.genres.join(', ') : null
			]
				.filter(Boolean)
				.join(' · ')}
		</p>
		{#if data.artist.overview}
			<p class="overview">{data.artist.overview}</p>
		{/if}
		{#if data.artist.top_tracks.length > 0}
			<div class="actions">
				<MusicPlayActions
					playLabel="Play top tracks"
					shuffleLabel="Shuffle top tracks"
					onPlay={() => playAll(false)}
					onShuffle={() => playAll(true)}
				/>
			</div>
		{/if}
	</div>
</article>

{#if data.artist.top_tracks.length > 0}
	<section aria-label="Top tracks">
		<h2>Top tracks</h2>
		<ol class="tracks">
			{#each data.artist.top_tracks as track, index (track.id)}
				<li class={["track", { "current": player.track?.id === track.id }]} >
					<span class="number">{index + 1}</span>
					<button type="button" class="name" onclick={() => playTracks(index)}>
						{track.title}
					</button>
					<span class="album">
						{#if track.album_id}
							<a href={`/music/album/${track.album_id}`}>{track.album_title ?? 'Album'}</a>
						{:else}
							{track.album_title ?? ''}
						{/if}
					</span>
					<span class="duration">{formatDuration(track.duration_seconds)}</span>
				</li>
			{/each}
		</ol>
	</section>
{/if}

{#if data.artist.albums.length > 0}
	<section aria-label="Albums">
		<h2>Albums</h2>
		<ul class="grid">
			{#each data.artist.albums as album (album.id)}
				<li>
					<a href={`/music/album/${album.id}`} aria-label={album.title}>
						<Poster image={album.poster} alt="" aspect="1 / 1" width={300} />
					</a>
					<p class="album-title">
						<a href={`/music/album/${album.id}`}>{album.title}</a>
					</p>
					{#if album.year}
						<p class="album-year">{album.year}</p>
					{/if}
				</li>
			{/each}
		</ul>
	</section>
{/if}

<style>
	.artist {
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

	.crumbs {
		font-size: 0.875rem;
		color: var(--text-muted);
		margin-bottom: 0.5rem;
	}

	.crumbs span {
		margin: 0 0.35rem;
	}

	.info h1 {
		font-size: 2rem;
		margin: 0 0 0.25rem;
	}

	.disambiguation {
		color: var(--text-muted);
		margin: 0 0 0.4rem;
	}

	.meta {
		color: var(--text-muted);
		font-size: 0.875rem;
		margin: 0 0 0.75rem;
	}

	.overview {
		max-width: 60ch;
		margin: 0 0 1rem;
		line-height: 1.55;
	}

	.actions {
		margin-top: 0.5rem;
	}

	section h2 {
		font-size: 1rem;
		margin: 0 0 0.75rem;
	}

	section {
		margin-bottom: 2rem;
	}

	.tracks {
		list-style: none;
		padding: 0;
		margin: 0;
		display: grid;
		gap: 0.15rem;
	}

	.track {
		display: grid;
		grid-template-columns: 2.5rem 1fr minmax(0, 18rem) auto;
		align-items: center;
		gap: 0.75rem;
		padding: 0.4rem 0.6rem;
		border-radius: var(--radius-sm);
	}

	.track:hover {
		background: var(--surface);
	}

	.track.current .name {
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

	.grid {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
		gap: 1.25rem 1rem;
		list-style: none;
		padding: 0;
		margin: 0;
	}

	.album-title {
		font-size: 0.875rem;
		font-weight: 600;
		margin: 0.4rem 0 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.album-year {
		color: var(--text-muted);
		font-size: 0.75rem;
		margin: 0.15rem 0 0;
	}

	@media (max-width: 720px) {
		.artist {
			grid-template-columns: 1fr;
		}

		.art {
			max-width: 200px;
		}

		.track {
			grid-template-columns: 2rem 1fr auto;
		}

		.album {
			display: none;
		}
	}
</style>
