<script lang="ts">
	import Shelf from '../lib/components/Shelf.svelte';
	import Poster from '../lib/components/Poster.svelte';
	import PosterOverlay from '../lib/components/PosterOverlay.svelte';
	import BookCover from '../lib/components/BookCover.svelte';
	import { playAlbum, queueAlbum } from '../lib/music-play';
	import { Check, ChevronLeft, ChevronRight } from '@lucide/svelte';
	import { invalidateAll } from '$app/navigation';
	import type { PageProps } from './$types';
	import type { BookShelf, LibrarySummary } from '../lib/api/types';

	let { data }: PageProps = $props();

	let libraries = $state<LibrarySummary[]>([]);
	$effect(() => {
		const pending = data.nav;
		let cancelled = false;
		void pending.then((nav) => {
			if (!cancelled) libraries = nav.libraries;
		});
		return () => {
			cancelled = true;
		};
	});

	const musicLibrary = $derived(libraries.find((l) => l.type === 'music'));
	const musicTitle = $derived(musicLibrary ? `New in ${musicLibrary.name}` : 'New in Music');
	const musicHref = $derived(musicLibrary ? `/library/${musicLibrary.id}` : '/music');

	let readingRowEl = $state<HTMLElement | null>(null);
	let canReadingScrollLeft = $state(false);
	let canReadingScrollRight = $state(false);
	let readingHasOverflow = $state(false);

	let albumRowEl = $state<HTMLElement | null>(null);
	let canAlbumScrollLeft = $state(false);
	let canAlbumScrollRight = $state(false);
	let albumHasOverflow = $state(false);

	function updateReadingScroll() {
		if (!readingRowEl) return;
		const { scrollLeft, scrollWidth, clientWidth } = readingRowEl;
		readingHasOverflow = scrollWidth > clientWidth + 4;
		canReadingScrollLeft = scrollLeft > 4;
		canReadingScrollRight = scrollLeft + clientWidth < scrollWidth - 4;
	}

	function updateAlbumScroll() {
		if (!albumRowEl) return;
		const { scrollLeft, scrollWidth, clientWidth } = albumRowEl;
		albumHasOverflow = scrollWidth > clientWidth + 4;
		canAlbumScrollLeft = scrollLeft > 4;
		canAlbumScrollRight = scrollLeft + clientWidth < scrollWidth - 4;
	}

	function scrollRow(el: HTMLElement | null, direction: 'left' | 'right') {
		if (!el) return;
		const distance = el.clientWidth * 0.75;
		el.scrollBy({
			left: direction === 'left' ? -distance : distance,
			behavior: 'smooth'
		});
	}

	function getBookVolume(book: BookShelf['items'][number]): string | null {
		if (book.series?.index != null) {
			const idx = book.series.index;
			return `Vol. ${idx}`;
		}
		const match = book.title.match(/\b(?:vol(?:ume)?\.?|v)\s*(\d+(?:\.\d+)?)\b/i);
		if (match) {
			const num = match[1].replace(/^0+/, '') || match[1];
			return `Vol. ${num}`;
		}
		return null;
	}

	$effect(() => {
		if (readingRowEl) {
			const el = readingRowEl;
			let frame = 0;
			const schedule = () => {
				if (frame) return;
				frame = requestAnimationFrame(() => {
					frame = 0;
					updateReadingScroll();
				});
			};
			updateReadingScroll();
			el.addEventListener('scroll', schedule, { passive: true });
			const ro = new ResizeObserver(schedule);
			ro.observe(el);
			return () => {
				el.removeEventListener('scroll', schedule);
				ro.disconnect();
				if (frame) cancelAnimationFrame(frame);
			};
		}
	});

	$effect(() => {
		if (albumRowEl) {
			const el = albumRowEl;
			let frame = 0;
			const schedule = () => {
				if (frame) return;
				frame = requestAnimationFrame(() => {
					frame = 0;
					updateAlbumScroll();
				});
			};
			updateAlbumScroll();
			el.addEventListener('scroll', schedule, { passive: true });
			const ro = new ResizeObserver(schedule);
			ro.observe(el);
			return () => {
				el.removeEventListener('scroll', schedule);
				ro.disconnect();
				if (frame) cancelAnimationFrame(frame);
			};
		}
	});
</script>

<svelte:head>
	<title>Home · Hearth</title>
</svelte:head>

<h1 class="visually-hidden">Home</h1>

{#await data.home}
	<div class="skeleton-shelf" aria-busy="true">
		<span class="visually-hidden" role="status">Loading…</span>
		<div class="skeleton-heading" aria-hidden="true"></div>
		<ul class="row" aria-hidden="true">
			{#each [0, 1, 2, 3, 4] as idx (idx)}
				<li>
					<div class="skeleton-poster"></div>
					<div class="skeleton-line"></div>
				</li>
			{/each}
		</ul>
	</div>
{:then home}
	{#if home.error}
		<div class="banner" role="alert">
			<span>Some shelves failed to load: {home.error}</span>
			<button type="button" class="retry-btn" onclick={() => void invalidateAll()}>Retry</button>
		</div>
	{/if}

	{#if home.continueWatching.items.length > 0}
		<Shelf title="Continue watching" items={home.continueWatching.items} directPlay overlay />
	{/if}

	{#if home.continueReading.items.length > 0}
		<section class="shelf" aria-label="Continue reading">
			<div class="shelf-header">
				<h2 class="heading">Continue reading</h2>
				{#if readingHasOverflow}
					<div class="scroll-arrows">
						<button
							type="button"
							class="scroll-btn"
							onclick={() => scrollRow(readingRowEl, 'left')}
							disabled={!canReadingScrollLeft}
							aria-label="Scroll Continue reading left"
							title="Scroll left"
						>
							<ChevronLeft size={18} />
						</button>
						<button
							type="button"
							class="scroll-btn"
							onclick={() => scrollRow(readingRowEl, 'right')}
							disabled={!canReadingScrollRight}
							aria-label="Scroll Continue reading right"
							title="Scroll right"
						>
							<ChevronRight size={18} />
						</button>
					</div>
				{/if}
			</div>
			<ul class="row" bind:this={readingRowEl}>
				{#each home.continueReading.items as book (book.id)}
					{@const volume = getBookVolume(book)}
					<li>
						<article class="book">
							<div class="poster-wrap">
								<a class="cover-link" href={`/books/${book.id}`} aria-label={book.title}>
									<BookCover coverImageId={book.cover_image_id} alt="" />
									{#if book.progress?.completed}
										<div class="badge checkmark-badge" aria-label="Completed">
											<Check size={13} strokeWidth={2.8} />
										</div>
									{:else if book.progress && book.progress.percentage > 0}
										<div
											class="progress"
											role="progressbar"
											aria-valuenow={Math.round(book.progress.percentage)}
											aria-valuemin="0"
											aria-valuemax="100"
											aria-label="Reading progress"
										>
											<span style:width="{book.progress.percentage}%"></span>
										</div>
									{/if}
								</a>
								<PosterOverlay
									itemId={book.id}
									title={book.title}
									playHref={`/books/${book.id}/read`}
									favorite={book.watch_state?.favorite ?? false}
									watched={book.watch_state?.watched ?? book.progress?.completed ?? false}
									bookProgress={{
										locator: book.progress?.locator ?? '',
										percentage: book.progress?.percentage ?? 0,
										device_name: book.progress?.device_name
									}}
								/>
							</div>
							<h3 class="title">
								<a class="text-link" href={`/books/${book.id}`}>{book.title}</a>
							</h3>
							{#if volume}
								<p class="subtitle">{volume}</p>
							{:else if book.author}
								<p class="subtitle">{book.author.name}</p>
							{/if}
						</article>
					</li>
				{/each}
			</ul>
		</section>
	{/if}

	<Shelf title="Next up" items={home.nextUp.items} overlay />

	{#if home.recentAlbums.length > 0}
		<section class="shelf" aria-label={musicTitle}>
			<div class="shelf-header">
				<h2 class="heading">
					<a class="heading-link" href={musicHref}>{musicTitle}</a>
				</h2>
				{#if albumHasOverflow}
					<div class="scroll-arrows">
						<button
							type="button"
							class="scroll-btn"
							onclick={() => scrollRow(albumRowEl, 'left')}
							disabled={!canAlbumScrollLeft}
							aria-label={`Scroll ${musicTitle} left`}
							title="Scroll left"
						>
							<ChevronLeft size={18} />
						</button>
						<button
							type="button"
							class="scroll-btn"
							onclick={() => scrollRow(albumRowEl, 'right')}
							disabled={!canAlbumScrollRight}
							aria-label={`Scroll ${musicTitle} right`}
							title="Scroll right"
						>
							<ChevronRight size={18} />
						</button>
					</div>
				{/if}
			</div>
			<ul class="row" bind:this={albumRowEl}>
				{#each home.recentAlbums as album (album.id)}
					<li>
						<article class="album">
							<div class="poster-wrap">
								<a href={`/music/album/${album.id}`} aria-label={album.title}>
									<Poster image={album.poster} alt="" aspect="1 / 1" width={300} />
								</a>
								<PosterOverlay
									itemId={album.id}
									title={album.title}
									playHref={`/music/album/${album.id}`}
									favorite={album.watch_state?.favorite ?? false}
									showWatched={false}
									onPlay={() => void playAlbum(album.id, album.poster?.url)}
									onAddToQueue={() => void queueAlbum(album.id, album.poster?.url)}
									onPlayNext={() => void queueAlbum(album.id, album.poster?.url, 'next')}
								/>
							</div>
							<h3 class="title">
								<a class="text-link" href={`/music/album/${album.id}`}>{album.title}</a>
							</h3>
							{#if album.artist_name}
								<p class="subtitle">{album.artist_name}</p>
							{/if}
						</article>
					</li>
				{/each}
			</ul>
		</section>
	{/if}

	{#each home.recentLibraries as entry (entry.library.id)}
		<Shelf
			title={`New in ${entry.library.name}`}
			items={entry.shelf.items}
			href={`/library/${entry.library.id}`}
			overlay
		/>
	{/each}

	{#if home.recentAlbums.length === 0 && home.continueWatching.items.length === 0 && home.continueReading.items.length === 0 && home.nextUp.items.length === 0 && home.recentLibraries.length === 0 && !home.error}
		<div class="empty-state">
			<p>Nothing here yet.</p>
			<p class="muted">Add a library from the admin area to get started.</p>
			<a class="button" href="/admin/libraries">Set up libraries</a>
		</div>
	{/if}
{:catch error}
	<p class="banner" role="alert">{error instanceof Error ? error.message : String(error)}</p>
{/await}

<style>
	.banner {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 0.75rem;
		flex-wrap: wrap;
		background: var(--surface);
		border: 1px solid var(--border);
		border-left: 3px solid var(--danger);
		border-radius: var(--radius);
		padding: 0.6rem 1rem;
		color: var(--text);
	}

	.retry-btn {
		padding: 0.3rem 0.75rem;
		border-radius: var(--radius-sm);
		border: 1px solid var(--border-control);
		background: var(--surface-2);
		color: var(--text);
		cursor: pointer;
		font-size: 0.85rem;
	}

	.retry-btn:hover {
		border-color: var(--accent);
	}

	.skeleton-shelf {
		margin-bottom: 2rem;
	}

	.skeleton-heading {
		width: 10rem;
		height: 1.25rem;
		border-radius: var(--radius-xs);
		background: var(--surface-2);
		margin-bottom: 0.75rem;
	}

	.skeleton-poster {
		width: 100%;
		aspect-ratio: 2 / 3;
		border-radius: var(--radius);
		background: var(--surface-2);
	}

	.skeleton-line {
		width: 75%;
		height: 0.9rem;
		margin-top: 0.4rem;
		border-radius: var(--radius-xs);
		background: var(--surface-2);
	}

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
		background: var(--surface-2);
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
		background: var(--surface-2);
		color: var(--text);
		border-color: var(--border-control);
	}

	.scroll-btn:disabled {
		opacity: 0.3;
		cursor: default;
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
		content-visibility: auto;
		contain-intrinsic-size: 200px 300px;
	}

	.album,
	.book {
		display: flex;
		flex-direction: column;
		gap: 0.4rem;
		width: 100%;
	}

	.poster-wrap {
		position: relative;
		border-radius: var(--radius);
		overflow: hidden;
	}

	.cover-link {
		position: relative;
		display: block;
		border-radius: var(--radius);
		overflow: hidden;
	}

	.badge {
		position: absolute;
		top: 0.4rem;
		right: 0.4rem;
		background: var(--surface-2);
		color: var(--text);
		border: 1px solid var(--border);
		font-size: 0.75rem;
		font-weight: 700;
		min-width: 1.35rem;
		height: 1.35rem;
		line-height: 1.35rem;
		padding: 0 0.35rem;
		border-radius: 999px;
		display: inline-flex;
		align-items: center;
		justify-content: center;
		z-index: 2;
	}

	.checkmark-badge {
		background: var(--accent);
		color: var(--accent-contrast);
		border-color: var(--accent);
		width: 1.35rem;
		height: 1.35rem;
		padding: 0;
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

	.title {
		font-size: 0.95rem;
		font-weight: 600;
		margin: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.text-link {
		color: inherit;
		text-decoration: none;
		display: block;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.text-link:hover {
		color: var(--accent);
		text-decoration: underline;
	}

	.text-link:focus-visible {
		outline: 3px solid var(--focus-ring);
		outline-offset: 2px;
		border-radius: var(--radius-xs);
	}

	.subtitle {
		font-size: 0.8rem;
		color: var(--muted);
		margin: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.empty-state {
		text-align: center;
		padding: 3rem 1rem;
		color: var(--muted);
	}

	.button {
		display: inline-block;
		margin-top: 1rem;
		padding: 0.5rem 1rem;
		background: var(--accent);
		color: var(--accent-contrast);
		border-radius: var(--radius);
		text-decoration: none;
		font-weight: 500;
	}
</style>
