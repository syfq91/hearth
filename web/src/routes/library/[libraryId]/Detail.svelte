<script lang="ts">
	import { replaceState } from '$app/navigation';
	import { page as pageState } from '$app/state';
	import { Folder, SlidersHorizontal } from '@lucide/svelte';
	import { untrack } from 'svelte';
	import { api } from '../../../lib/api/client';
	import MediaCard from '../../../lib/components/MediaCard.svelte';
	import MusicTabs from '../../../lib/components/MusicTabs.svelte';
	import Pagination from '../../../lib/components/Pagination.svelte';
	import Poster from '../../../lib/components/Poster.svelte';
	import type { ItemPage, LibraryFolderPage } from '../../../lib/api/types';
	import type { PageProps } from './$types';

	let { data }: { data: Awaited<PageProps['data']['detail']> } = $props();

	// Book libraries keep their on-disk directory tree: the grid shows one
	// folder at a time, starting at the library root.
	const isBook = $derived(data.library.type === 'book');
	const isMusic = $derived(data.library.type === 'music');
	const initialParams = untrack(() => pageState.url.searchParams);
	const initialSort = initialParams.get('sort');
	const initialOrder = initialParams.get('order');
	const initialWatched = initialParams.get('watched');
	const initialPage = Number.parseInt(initialParams.get('page') ?? '1', 10);

	let folder = $state(initialParams.get('folder') ?? '');
	let folders = $state<LibraryFolderPage['folders']>([]);
	let foldersLoading = $state(false);
	let folderSegments = $derived(folder ? folder.split('/') : []);

	type SortKey = 'title' | 'added' | 'year' | 'rating';

	const SORTS: { value: SortKey; label: string }[] = [
		{ value: 'title', label: 'Title' },
		{ value: 'added', label: 'Date added' },
		{ value: 'year', label: 'Year' },
		{ value: 'rating', label: 'Rating' }
	];

	let sort = $state<SortKey>(
		initialSort === 'title' ||
			initialSort === 'added' ||
			initialSort === 'year' ||
			initialSort === 'rating'
			? initialSort
			: 'title'
	);
	let order = $state<'asc' | 'desc'>(
		initialOrder === 'asc' || initialOrder === 'desc' ? initialOrder : 'asc'
	);
	let genre = $state(initialParams.get('genre') ?? '');
	let year = $state(initialParams.get('year') ?? '');
	let watched = $state<'' | 'true' | 'false'>(
		initialWatched === 'true' || initialWatched === 'false' ? initialWatched : ''
	);
	let debouncedGenre = $state(initialParams.get('genre') ?? '');
	let debouncedYear = $state(initialParams.get('year') ?? '');
	let showFilters = $state(false);
	let hasActiveFilters = $derived(
		Boolean(genre || year || watched || sort !== 'title' || order !== 'asc')
	);

	// Text/number filters wait for a short pause before hitting the API.
	$effect(() => {
		const nextGenre = genre;
		const nextYear = year;
		const timer = setTimeout(() => {
			debouncedGenre = nextGenre;
			debouncedYear = nextYear;
		}, 250);
		return () => clearTimeout(timer);
	});

	const PAGE_SIZE = 48;

	let items = $state<ItemPage['items']>([]);
	let total = $state(0);
	let page = $state(Number.isFinite(initialPage) && initialPage > 0 ? initialPage : 1);
	let loading = $state(false);
	let error = $state<string | null>(null);

	let totalPages = $derived(Math.max(1, Math.ceil(total / PAGE_SIZE)));

	// Changing any filter or folder starts again at the first page.
	let filterKey = $derived(
		`${sort}|${order}|${debouncedGenre}|${debouncedYear}|${watched}|${folder}`
	);
	let lastFilterKey = untrack(() => filterKey);

	$effect(() => {
		const nextKey = filterKey;
		if (nextKey === lastFilterKey) return;
		lastFilterKey = nextKey;
		page = 1;
	});

	// Keep active filters and page number in the URL without re-running route loads.
	$effect(() => {
		const params = new URLSearchParams();
		if (sort !== 'title') params.set('sort', sort);
		if (order !== 'asc') params.set('order', order);
		if (debouncedGenre) params.set('genre', debouncedGenre);
		if (debouncedYear) params.set('year', debouncedYear);
		if (watched) params.set('watched', watched);
		if (isBook && folder) params.set('folder', folder);
		if (page > 1) params.set('page', String(page));
		const query = params.toString();
		const target = `${pageState.url.pathname}${query ? `?${query}` : ''}`;
		const current = `${pageState.url.pathname}${pageState.url.search}`;
		if (target !== current) {
			replaceState(target, pageState.state);
		}
	});

	let pageRequestId = 0;
	let pageAbort: AbortController | null = null;

	$effect(() => {
		void loadPage();
		return () => {
			pageAbort?.abort();
		};
	});

	$effect(() => {
		void loadFolders();
	});

	async function loadPage(): Promise<void> {
		// Read every input before the await so Svelte tracks them: any filter or
		// page change reloads the list and aborts the previous request.
		const requestId = ++pageRequestId;
		pageAbort?.abort();
		const controller = new AbortController();
		pageAbort = controller;
		const currentPage = page;
		const currentSort = sort;
		const currentOrder = order;
		const currentGenre = debouncedGenre;
		const currentYear = debouncedYear;
		const currentWatched = watched;
		const currentFolder = folder;
		const isBookLibrary = isBook;

		loading = true;
		error = null;
		try {
			const result = await api.get<ItemPage>(`/libraries/${data.library.id}/items`, {
				query: {
					sort: currentSort,
					order: currentOrder,
					limit: PAGE_SIZE,
					offset: (currentPage - 1) * PAGE_SIZE,
					genre: currentGenre || undefined,
					year: currentYear ? Number(currentYear) : undefined,
					watched: currentWatched === '' ? undefined : currentWatched === 'true',
					folder: isBookLibrary ? currentFolder || '.' : undefined
				},
				signal: controller.signal
			});
			if (requestId !== pageRequestId) return;
			items = result.items;
			total = result.total;
			// Filters can shrink the result set while an older page is selected.
			const lastPage = Math.max(1, Math.ceil(total / PAGE_SIZE));
			if (currentPage > lastPage && page === currentPage) page = lastPage;
		} catch (e) {
			if (
				requestId !== pageRequestId ||
				controller.signal.aborted ||
				(e instanceof DOMException && e.name === 'AbortError')
			) {
				return;
			}
			error = e instanceof Error ? e.message : String(e);
			items = [];
			total = 0;
		} finally {
			if (requestId === pageRequestId) {
				loading = false;
			}
		}
	}

	function goToPage(next: number): void {
		page = Math.min(Math.max(next, 1), totalPages);
	}

	async function loadFolders(): Promise<void> {
		if (!isBook) return;
		foldersLoading = true;
		folders = [];
		try {
			const page = await api.get<LibraryFolderPage>(
				`/libraries/${data.library.id}/folders`,
				{ query: { path: folder || undefined } }
			);
			folders = page.folders;
		} catch {
			folders = [];
		} finally {
			foldersLoading = false;
		}
	}

	function openFolder(path: string): void {
		folder = path;
	}

	// Genre suggestions come from the cards already on screen, so the filter
	// works before any dedicated genres endpoint exists.
	let genreSuggestions = $derived(
		[...new Set(items.flatMap((item) => item.genres))].sort((a, b) => a.localeCompare(b))
	);
</script>

<svelte:head>
	<title>{data.library.name} · Senjya</title>
</svelte:head>

<div class="title-row">
	<nav class="crumbs" aria-label="Breadcrumb">
		<a href="/library">Libraries</a>
		<span aria-hidden="true">/</span>
		<span>{data.library.name}</span>
	</nav>
	<button
		type="button"
		class={["filter-toggle", { "active": showFilters || hasActiveFilters }]}

		aria-expanded={showFilters}
		aria-controls="library-filters"
		onclick={() => (showFilters = !showFilters)}
	>
		<SlidersHorizontal size={16} />
		<span>Filter</span>
	</button>
</div>

{#if isMusic}
	<MusicTabs current="albums" />
{/if}

{#if isBook && folder}
	<nav class="folder-crumbs" aria-label="Folder breadcrumb">
		<button type="button" class="crumb" onclick={() => (folder = '')}>All folders</button>
		{#each folderSegments as segment, index (index)}
			<span aria-hidden="true">/</span>
			<button
				type="button"
				class="crumb"
				onclick={() => (folder = folderSegments.slice(0, index + 1).join('/'))}
			>
				{segment}
			</button>
		{/each}
	</nav>
{/if}

{#if showFilters}
	<form id="library-filters" class="filters" aria-label="Filter items">
	<label>
		<span>Sort by</span>
		<select bind:value={sort}>
			{#each SORTS as option (option.value)}
				<option value={option.value}>{option.label}</option>
			{/each}
		</select>
	</label>
	<label>
		<span>Order</span>
		<select bind:value={order}>
			<option value="asc">Ascending</option>
			<option value="desc">Descending</option>
		</select>
	</label>
	<label>
		<span>Genre</span>
		<input
			type="search"
			name="genre"
			list="genre-options"
			bind:value={genre}
			placeholder="Any"
			autocorrect="off"
			autocapitalize="none"
			spellcheck="false"
			enterkeyhint="search"
			aria-describedby="genre-hint"
		/>
		<datalist id="genre-options">
			{#each genreSuggestions as option (option)}
				<option value={option}></option>
			{/each}
		</datalist>
		<span id="genre-hint" class="visually-hidden">
			Type a genre; suggestions appear from the loaded items.
		</span>
	</label>
	<label>
		<span>Year</span>
		<input type="number" min="1800" max="2100" bind:value={year} placeholder="Any" />
	</label>
	<label>
		<span>Watched</span>
		<select bind:value={watched}>
			<option value="">Any</option>
			<option value="false">Unwatched</option>
			<option value="true">Watched</option>
		</select>
	</label>
	</form>
{/if}

{#if error}
	<p class="banner" role="alert">{error}</p>
{/if}

{#if isBook && (folders.length > 0 || foldersLoading)}
	<section class="folders" aria-label="Folders">
		<h2 class="section-title">Folders</h2>
		{#if folders.length > 0}
			<ul class="folder-grid">
				{#each folders as entry (entry.path)}
					<li>
						<button
							type="button"
							class="folder-card"
							onclick={() => openFolder(entry.path)}
							aria-label={`Open folder ${entry.name}`}
						>
							<div class="folder-poster-wrap">
								{#if entry.poster}
									<Poster image={entry.poster} alt="" aspect="2 / 3" />
								{:else}
									<div class="folder-fallback-poster" aria-hidden="true">
										<Folder size={36} />
									</div>
								{/if}
								<span class="folder-badge" aria-hidden="true">
									<Folder size={13} />
								</span>
							</div>
							<span class="folder-name" title={entry.name}>{entry.name}</span>
							<span class="folder-count">
								{entry.item_count}
								{entry.item_count === 1 ? 'book' : 'books'}
							</span>
						</button>
					</li>
				{/each}
			</ul>
		{:else}
			<p class="muted" role="status">Loading folders…</p>
		{/if}
	</section>
{/if}

{#if loading}
	<p class="muted" role="status">Loading…</p>
{:else if items.length === 0 && !error && !(isBook && folders.length > 0)}
	<p class="muted">No items match these filters.</p>
{:else if items.length > 0}
	<section class="books" aria-label={isBook ? 'Books' : 'Items'}>
		{#if isBook && folders.length > 0}
			<h2 class="section-title">Books</h2>
		{/if}
		<ul class={["grid", { "music-grid": isMusic }]} >
			{#each items as item (item.id)}
				<li>
					<MediaCard item={item} overlay={isMusic} aspect={isMusic ? '1 / 1' : undefined} />
				</li>
			{/each}
		</ul>
		<Pagination
			{page}
			{totalPages}
			{total}
			onPage={goToPage}
			disabled={loading}
		/>
	</section>
{/if}

<style>
	.crumbs {
		display: flex;
		gap: 0.5rem;
		color: var(--text-muted);
		font-size: 0.875rem;
	}

	.title-row {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 1rem;
		margin-bottom: 1rem;
	}

	.filter-toggle {
		display: inline-flex;
		align-items: center;
		gap: 0.45rem;
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		color: var(--text);
		font-size: 0.875rem;
		font-weight: 500;
		padding: 0.45rem 0.85rem;
		cursor: pointer;
		transition: border-color 0.15s ease, background 0.15s ease, color 0.15s ease;
	}

	.filter-toggle:hover {
		background: var(--surface-raised);
		border-color: var(--border-strong);
	}

	.filter-toggle.active {
		border-color: var(--accent);
		color: var(--accent);
	}

	.filters {
		display: flex;
		flex-wrap: wrap;
		gap: 1rem;
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 0.9rem 1rem;
		margin-bottom: 1.25rem;
	}

	.filters label {
		display: flex;
		flex-direction: column;
		gap: 0.25rem;
		font-size: 0.875rem;
		color: var(--text-muted);
	}

	.filters select,
	.filters input {
		background: var(--surface-raised);
		border: 1px solid var(--border-strong);
		border-radius: var(--radius-sm);
		padding: 0.35rem 0.5rem;
		min-width: 8rem;
	}

	.banner {
		background: var(--surface);
		border: 1px solid var(--border);
		border-left: 3px solid var(--danger);
		border-radius: var(--radius);
		padding: 0.6rem 1rem;
		color: var(--text-muted);
	}

	.folder-crumbs {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 0.4rem;
		color: var(--text-muted);
		font-size: 0.875rem;
		margin-bottom: 0.75rem;
	}

	.crumb {
		background: none;
		border: 0;
		color: inherit;
		font: inherit;
		padding: 0;
		cursor: pointer;
	}

	.crumb:hover {
		color: var(--accent);
		text-decoration: underline;
	}

	.section-title {
		font-size: 1rem;
		font-weight: 600;
		margin: 0 0 0.75rem;
	}

	.folders {
		margin-bottom: 1.75rem;
	}

	.folder-grid {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
		gap: 1.25rem 1rem;
		list-style: none;
		padding: 0;
		margin: 0;
	}

	.folder-card {
		display: flex;
		flex-direction: column;
		gap: 0.4rem;
		width: 100%;
		background: transparent;
		border: 0;
		padding: 0;
		color: inherit;
		text-align: left;
		cursor: pointer;
		position: relative;
	}

	.folder-card:hover .folder-poster-wrap {
		filter: brightness(1.08);
	}

	.folder-poster-wrap {
		position: relative;
		width: 100%;
		border-radius: var(--radius);
		overflow: hidden;
		transition: filter 0.15s ease;
	}

	.folder-fallback-poster {
		width: 100%;
		aspect-ratio: 2 / 3;
		border-radius: var(--radius);
		background: var(--surface-raised);
		border: 1px solid var(--border);
		display: flex;
		align-items: center;
		justify-content: center;
		color: var(--text-muted);
	}

	.folder-badge {
		position: absolute;
		top: 0.5rem;
		right: 0.5rem;
		background: var(--overlay-bg);
		backdrop-filter: blur(4px);
		border: 1px solid var(--border);
		color: var(--accent);
		border-radius: var(--radius-sm);
		padding: 0.25rem 0.35rem;
		display: flex;
		align-items: center;
		justify-content: center;
		pointer-events: none;
	}

	.folder-name {
		font-size: 1rem;
		font-weight: 600;
		margin: 0;
		line-height: 1.3;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		max-width: 100%;
	}

	.folder-count {
		color: var(--text-muted);
		font-size: 0.875rem;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.grid {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(175px, 1fr));
		gap: 1.25rem 1rem;
		list-style: none;
		padding: 0;
		margin: 0;
	}

	.grid.music-grid {
		grid-template-columns: repeat(auto-fill, minmax(175px, 1fr));
	}

	@media (max-width: 640px) {
		.grid,
		.grid.music-grid {
			grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
		}
	}

	.muted {
		color: var(--text-muted);
	}
</style>
