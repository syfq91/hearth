<script lang="ts">
	import { api } from '../../../lib/api/client';
	import { withMediaToken } from '../../../lib/media-token.svelte';
	import FixMatchDialog from '../../../lib/components/FixMatchDialog.svelte';
	import type {
		EditableImage,
		EditableMetadataResponse,
		ItemPage,
		LibraryFolderPage,
		MetadataTreeItem,
		MetadataTreeResponse,
		MetadataUpdateRequest
	} from '../../../lib/api/types';
	import type { PageProps } from './$types';
	import {
		ChevronDown,
		ChevronRight,
		ExternalLink,
		Folder,
		Search,
		Upload
	} from '@lucide/svelte';

	type TreeRow = MetadataTreeItem & {
		is_folder?: boolean;
		folder_path?: string;
		item_count?: number;
	};

	let { data }: PageProps = $props();

	const PAGE_SIZE = 100;

	let selectedLibraryId = $state('');
	let searchQuery = $state('');
	let matchFilter = $state<'' | 'matched' | 'unmatched' | 'pending'>('');

	const selectedLibrary = $derived(
		data.libraries.find((lib) => lib.id === selectedLibraryId) ?? null
	);

	let topItems = $state<TreeRow[]>([]);
	let totalTop = $state(0);
	let hasMoreTop = $state(false);
	let loadingList = $state(false);
	let listError = $state<string | null>(null);

	let expanded = $state<Record<string, boolean>>({});
	let childrenByParent = $state<Record<string, TreeRow[]>>({});
	let loadingChildren = $state<Record<string, boolean>>({});

	let selectedId = $state<string | null>(null);
	let snapshot = $state<EditableMetadataResponse | null>(null);
	let loadingItem = $state(false);
	let itemError = $state<string | null>(null);

	// Editable form state (string values for clean blank/null handling)
	let formTitle = $state('');
	let formSortTitle = $state('');
	let sortTitleTouched = $state(false);
	let formYear = $state('');
	let formRating = $state('');
	let formContentRating = $state('');
	let formRuntimeSeconds = $state('');
	let formOverview = $state('');
	let formGenres = $state('');

	// Type-specific fields
	let formOriginalTitle = $state('');
	let formEdition = $state('');
	let formPart = $state('');
	let formTagline = $state('');
	let formReleaseDate = $state('');
	let formStatus = $state('');
	let formFirstAirDate = $state('');
	let formNetwork = $state('');
	let formSeasonNumber = $state('');
	let formEpisodeNumber = $state('');
	let formAirDate = $state('');
	let formAbsoluteNumber = $state('');
	let formAuthorName = $state('');
	let formSeriesName = $state('');
	let formSeriesIndex = $state('');
	let formIsbn = $state('');
	let formPublisher = $state('');
	let formPublishedDate = $state('');
	let formPageCount = $state('');
	let formLanguage = $state('');
	let formSortName = $state('');
	let formCountry = $state('');
	let formDisambiguation = $state('');
	let formAlbumArtist = $state('');
	let formTotalDiscs = $state('');
	let formTotalTracks = $state('');
	let formDiscNumber = $state('');
	let formTrackNumber = $state('');
	let formDurationSeconds = $state('');

	let saving = $state(false);
	let saveMessage = $state<string | null>(null);
	let saveError = $state<string | null>(null);

	// Artwork upload state
	let uploadKind = $state<'poster' | 'backdrop' | 'still' | 'thumbnail'>('poster');
	let uploading = $state(false);
	let uploadMessage = $state<string | null>(null);
	let uploadError = $state<string | null>(null);
	let previewSrc = $state<string | null>(null);

	function str(value: string | number | null | undefined): string {
		return value == null ? '' : String(value);
	}

	function nullableText(value: string): string | null {
		const trimmed = value.trim();
		return trimmed === '' ? null : trimmed;
	}

	function nullableInt(value: string): number | null {
		const trimmed = value.trim();
		if (trimmed === '') return null;
		const parsed = Number.parseInt(trimmed, 10);
		return Number.isNaN(parsed) ? null : parsed;
	}

	function nullableFloat(value: string): number | null {
		const trimmed = value.trim();
		if (trimmed === '') return null;
		const parsed = Number.parseFloat(trimmed);
		return Number.isNaN(parsed) ? null : parsed;
	}

	function populateForm(item: EditableMetadataResponse): void {
		formTitle = item.title;
		formSortTitle = item.sort_title;
		sortTitleTouched = false;
		formYear = str(item.year);
		formRating = str(item.rating);
		formContentRating = str(item.content_rating);
		formRuntimeSeconds = str(item.runtime_seconds);
		formOverview = str(item.overview);
		formGenres = (item.genres ?? []).join(', ');

		formOriginalTitle = str(item.original_title);
		formEdition = str(item.edition);
		formPart = str(item.part);
		formTagline = str(item.tagline);
		formReleaseDate = str(item.release_date);
		formStatus = str(item.status);
		formFirstAirDate = str(item.first_air_date);
		formNetwork = str(item.network);
		formSeasonNumber = str(item.season_number);
		formEpisodeNumber = str(item.episode_number);
		formAirDate = str(item.air_date);
		formAbsoluteNumber = str(item.absolute_number);
		formAuthorName = str(item.author_name);
		formSeriesName = str(item.series_name);
		formSeriesIndex = str(item.series_index);
		formIsbn = str(item.isbn);
		formPublisher = str(item.publisher);
		formPublishedDate = str(item.published_date);
		formPageCount = str(item.page_count);
		formLanguage = str(item.language);
		formSortName = str(item.sort_name);
		formCountry = str(item.country);
		formDisambiguation = str(item.disambiguation);
		formAlbumArtist = str(item.album_artist);
		formTotalDiscs = str(item.total_discs);
		formTotalTracks = str(item.total_tracks);
		formDiscNumber = str(item.disc_number);
		formTrackNumber = str(item.track_number);
		formDurationSeconds = str(item.duration_seconds);

		uploadKind = item.type === 'episode' ? 'still' : 'poster';
	}

	function buildPatch(): MetadataUpdateRequest {
		if (!snapshot) return {};
		const patch: MetadataUpdateRequest = {};

		if (formTitle.trim() !== snapshot.title) patch.title = formTitle.trim();
		if (sortTitleTouched && formSortTitle.trim() !== snapshot.sort_title) {
			patch.sort_title = nullableText(formSortTitle);
		}
		if (nullableInt(formYear) !== (snapshot.year ?? null)) patch.year = nullableInt(formYear);
		if (nullableFloat(formRating) !== (snapshot.rating ?? null)) {
			patch.rating = nullableFloat(formRating);
		}
		if (nullableText(formContentRating) !== (snapshot.content_rating ?? null)) {
			patch.content_rating = nullableText(formContentRating);
		}
		if (nullableInt(formRuntimeSeconds) !== (snapshot.runtime_seconds ?? null)) {
			patch.runtime_seconds = nullableInt(formRuntimeSeconds);
		}
		if (nullableText(formOverview) !== (snapshot.overview ?? null)) {
			patch.overview = nullableText(formOverview);
		}
		const genres = formGenres
			.split(',')
			.map((g) => g.trim())
			.filter(Boolean);
		const origGenres = snapshot.genres ?? [];
		if (
			genres.length !== origGenres.length ||
			genres.some((g, i) => g !== origGenres[i])
		) {
			patch.genres = genres;
		}

		if (snapshot.type === 'movie') {
			if (nullableText(formOriginalTitle) !== (snapshot.original_title ?? null)) {
				patch.original_title = nullableText(formOriginalTitle);
			}
			if (nullableText(formEdition) !== (snapshot.edition ?? null)) {
				patch.edition = nullableText(formEdition);
			}
			if (nullableInt(formPart) !== (snapshot.part ?? null)) patch.part = nullableInt(formPart);
			if (nullableText(formTagline) !== (snapshot.tagline ?? null)) {
				patch.tagline = nullableText(formTagline);
			}
			if (nullableText(formReleaseDate) !== (snapshot.release_date ?? null)) {
				patch.release_date = nullableText(formReleaseDate);
			}
		} else if (snapshot.type === 'series') {
			if (nullableText(formOriginalTitle) !== (snapshot.original_title ?? null)) {
				patch.original_title = nullableText(formOriginalTitle);
			}
			if (nullableText(formStatus) !== (snapshot.status ?? null)) {
				patch.status = nullableText(formStatus);
			}
			if (nullableText(formFirstAirDate) !== (snapshot.first_air_date ?? null)) {
				patch.first_air_date = nullableText(formFirstAirDate);
			}
			if (nullableText(formNetwork) !== (snapshot.network ?? null)) {
				patch.network = nullableText(formNetwork);
			}
		} else if (snapshot.type === 'season') {
			if (nullableInt(formSeasonNumber) !== (snapshot.season_number ?? null)) {
				patch.season_number = nullableInt(formSeasonNumber);
			}
			if (nullableText(formAirDate) !== (snapshot.air_date ?? null)) {
				patch.air_date = nullableText(formAirDate);
			}
		} else if (snapshot.type === 'episode') {
			if (nullableInt(formSeasonNumber) !== (snapshot.season_number ?? null)) {
				patch.season_number = nullableInt(formSeasonNumber);
			}
			if (nullableInt(formEpisodeNumber) !== (snapshot.episode_number ?? null)) {
				patch.episode_number = nullableInt(formEpisodeNumber);
			}
			if (nullableText(formAirDate) !== (snapshot.air_date ?? null)) {
				patch.air_date = nullableText(formAirDate);
			}
			if (nullableInt(formAbsoluteNumber) !== (snapshot.absolute_number ?? null)) {
				patch.absolute_number = nullableInt(formAbsoluteNumber);
			}
		} else if (snapshot.type === 'book') {
			if (nullableText(formAuthorName) !== (snapshot.author_name ?? null)) {
				patch.author_name = nullableText(formAuthorName);
			}
			if (nullableText(formSeriesName) !== (snapshot.series_name ?? null)) {
				patch.series_name = nullableText(formSeriesName);
			}
			if (nullableFloat(formSeriesIndex) !== (snapshot.series_index ?? null)) {
				patch.series_index = nullableFloat(formSeriesIndex);
			}
			if (nullableText(formIsbn) !== (snapshot.isbn ?? null)) patch.isbn = nullableText(formIsbn);
			if (nullableText(formPublisher) !== (snapshot.publisher ?? null)) {
				patch.publisher = nullableText(formPublisher);
			}
			if (nullableText(formPublishedDate) !== (snapshot.published_date ?? null)) {
				patch.published_date = nullableText(formPublishedDate);
			}
			if (nullableInt(formPageCount) !== (snapshot.page_count ?? null)) {
				patch.page_count = nullableInt(formPageCount);
			}
			if (nullableText(formLanguage) !== (snapshot.language ?? null)) {
				patch.language = nullableText(formLanguage);
			}
		} else if (snapshot.type === 'artist') {
			if (nullableText(formSortName) !== (snapshot.sort_name ?? null)) {
				patch.sort_name = nullableText(formSortName);
			}
			if (nullableText(formCountry) !== (snapshot.country ?? null)) {
				patch.country = nullableText(formCountry);
			}
			if (nullableText(formDisambiguation) !== (snapshot.disambiguation ?? null)) {
				patch.disambiguation = nullableText(formDisambiguation);
			}
		} else if (snapshot.type === 'album') {
			if (nullableText(formAlbumArtist) !== (snapshot.album_artist ?? null)) {
				patch.album_artist = nullableText(formAlbumArtist);
			}
			if (nullableText(formReleaseDate) !== (snapshot.release_date ?? null)) {
				patch.release_date = nullableText(formReleaseDate);
			}
			if (nullableInt(formTotalDiscs) !== (snapshot.total_discs ?? null)) {
				patch.total_discs = nullableInt(formTotalDiscs);
			}
			if (nullableInt(formTotalTracks) !== (snapshot.total_tracks ?? null)) {
				patch.total_tracks = nullableInt(formTotalTracks);
			}
		} else if (snapshot.type === 'track') {
			if (nullableInt(formDiscNumber) !== (snapshot.disc_number ?? null)) {
				patch.disc_number = nullableInt(formDiscNumber);
			}
			if (nullableInt(formTrackNumber) !== (snapshot.track_number ?? null)) {
				patch.track_number = nullableInt(formTrackNumber);
			}
			if (nullableFloat(formDurationSeconds) !== (snapshot.duration_seconds ?? null)) {
				patch.duration_seconds = nullableFloat(formDurationSeconds);
			}
		}
		return patch;
	}

	const isDirty = $derived.by(() => {
		if (!snapshot) return false;
		return Object.keys(buildPatch()).length > 0;
	});

	const primaryImage = $derived.by(() => {
		if (!snapshot?.images?.length) return null;
		return (
			snapshot.images.find((i) => i.is_primary && i.kind === uploadKind) ??
			snapshot.images.find((i) => i.is_primary) ??
			snapshot.images[0]
		);
	});

	$effect(() => {
		const img = primaryImage;
		if (!img) {
			previewSrc = null;
			return;
		}
		let cancelled = false;
		void withMediaToken(img.url, { width: 400 }).then((resolved) => {
			if (!cancelled) previewSrc = resolved;
		});
		return () => {
			cancelled = true;
		};
	});

	async function fetchBookFolderContents(libraryId: string, folderPath: string): Promise<TreeRow[]> {
		const folderPage = await api.get<LibraryFolderPage>(`/libraries/${libraryId}/folders`, {
			query: { path: folderPath || undefined },
			cache: false
		});

		const folderRows: TreeRow[] = folderPage.folders.map((folder) => ({
			id: `folder:${libraryId}:${folder.path}`,
			library_id: libraryId,
			type: 'folder',
			title: folder.name,
			match_state: 'matched',
			has_children: true,
			is_folder: true,
			folder_path: folder.path,
			item_count: folder.item_count
		}));

		const bookRows: TreeRow[] = [];
		let offset = 0;
		const limit = 200;
		while (true) {
			const page = await api.get<ItemPage>(`/libraries/${libraryId}/items`, {
				query: {
					sort: 'title',
					order: 'asc',
					limit,
					offset,
					folder: folderPath || undefined
				},
				cache: false
			});
			for (const item of page.items) {
				bookRows.push({
					id: item.id,
					library_id: item.library_id ?? libraryId,
					type: item.type,
					title: item.title,
					year: item.year ?? null,
					match_state: item.match_state,
					has_children: false,
					primary_image_id: item.poster?.id ?? null
				});
			}
			if (!page.has_more || page.items.length === 0) break;
			offset += page.items.length;
		}

		return [...folderRows, ...bookRows];
	}

	async function loadTopItems(append = false): Promise<void> {
		loadingList = true;
		listError = null;
		try {
			const useBookFolders =
				!append &&
				selectedLibrary?.type === 'book' &&
				searchQuery.trim() === '' &&
				matchFilter === '';

			if (!append) {
				childrenByParent = {};
			}

			if (useBookFolders && selectedLibrary) {
				const rows = await fetchBookFolderContents(selectedLibrary.id, '');
				topItems = rows;
				totalTop = rows.length;
				hasMoreTop = false;
				return;
			}

			const res = await api.get<MetadataTreeResponse>('/admin/metadata/items', {
				query: {
					library_id: selectedLibraryId || undefined,
					q: searchQuery.trim() || undefined,
					match_state: matchFilter || undefined,
					limit: PAGE_SIZE,
					offset: append ? topItems.length : 0
				},
				cache: false
			});
			topItems = append ? [...topItems, ...res.items] : res.items;
			totalTop = res.total;
			hasMoreTop = res.has_more;
		} catch (e) {
			listError = e instanceof Error ? e.message : String(e);
		} finally {
			loadingList = false;
		}
	}

	async function toggleExpand(item: TreeRow): Promise<void> {
		const next = !expanded[item.id];
		expanded = { ...expanded, [item.id]: next };
		if (next && !childrenByParent[item.id]) {
			loadingChildren = { ...loadingChildren, [item.id]: true };
			try {
				if (item.is_folder && item.folder_path != null) {
					const rows = await fetchBookFolderContents(item.library_id, item.folder_path);
					childrenByParent = { ...childrenByParent, [item.id]: rows };
				} else {
					const res = await api.get<MetadataTreeResponse>('/admin/metadata/items', {
						query: { parent_id: item.id, limit: 200 },
						cache: false
					});
					childrenByParent = { ...childrenByParent, [item.id]: res.items };
				}
			} catch (e) {
				listError = e instanceof Error ? e.message : String(e);
			} finally {
				loadingChildren = { ...loadingChildren, [item.id]: false };
			}
		}
	}

	async function selectItem(itemId: string, skipConfirm = false): Promise<void> {
		if (
			!skipConfirm &&
			itemId !== selectedId &&
			isDirty &&
			!window.confirm('You have unsaved changes. Discard them?')
		) {
			return;
		}
		selectedId = itemId;
		loadingItem = true;
		itemError = null;
		saveMessage = null;
		saveError = null;
		uploadMessage = null;
		uploadError = null;
		try {
			const detail = await api.get<EditableMetadataResponse>(
				`/admin/items/${itemId}/metadata`,
				{ cache: false }
			);
			snapshot = detail;
			populateForm(detail);
		} catch (e) {
			snapshot = null;
			itemError = e instanceof Error ? e.message : String(e);
		} finally {
			loadingItem = false;
		}
	}

	function updateTreeLabel(updated: EditableMetadataResponse): void {
		const patch = (list: TreeRow[]) =>
			list.map((row) =>
				row.id === updated.id
					? {
							...row,
							title: updated.title,
							year: updated.year,
							match_state: updated.match_state
						}
					: row
			);
		topItems = patch(topItems);
		const nextChildren: Record<string, TreeRow[]> = {};
		for (const [k, v] of Object.entries(childrenByParent)) {
			nextChildren[k] = patch(v);
		}
		childrenByParent = nextChildren;
	}

	async function saveChanges(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		if (!snapshot) return;
		const patch = buildPatch();
		if (Object.keys(patch).length === 0) return;
		saving = true;
		saveMessage = null;
		saveError = null;
		try {
			const updated = await api.patch<EditableMetadataResponse>(
				`/admin/items/${snapshot.id}/metadata`,
				{ body: patch }
			);
			snapshot = updated;
			populateForm(updated);
			updateTreeLabel(updated);
			saveMessage = 'Saved metadata changes.';
		} catch (e) {
			saveError = e instanceof Error ? e.message : String(e);
		} finally {
			saving = false;
		}
	}

	function revertChanges(): void {
		if (!snapshot) return;
		populateForm(snapshot);
		saveMessage = null;
		saveError = null;
	}

	async function handleUpload(event: Event): Promise<void> {
		if (!snapshot) return;
		const input = event.currentTarget as HTMLInputElement;
		const file = input.files?.[0];
		if (!file) return;
		uploading = true;
		uploadMessage = null;
		uploadError = null;
		try {
			const uploaded = await api.post<EditableImage>(
				`/admin/items/${snapshot.id}/images`,
				{
					query: { kind: uploadKind },
					body: file,
					headers: { 'Content-Type': file.type || 'image/jpeg' }
				}
			);
			const nextImages = [
				uploaded,
				...(snapshot.images ?? []).map((img) =>
					img.kind === uploaded.kind ? { ...img, is_primary: false } : img
				)
			];
			snapshot = { ...snapshot, images: nextImages };
			uploadMessage = `Uploaded new ${uploaded.kind} artwork.`;
		} catch (e) {
			uploadError = e instanceof Error ? e.message : String(e);
		} finally {
			uploading = false;
			input.value = '';
		}
	}

	function detailHref(item: EditableMetadataResponse): string | null {
		switch (item.type) {
			case 'movie':
				return `/movies/${item.id}`;
			case 'series':
				return `/series/${item.id}`;
			case 'episode':
				return `/episodes/${item.id}`;
			case 'book':
				return `/books/${item.id}`;
			case 'album':
				return `/music/album/${item.id}`;
			case 'artist':
				return `/music/artist/${item.id}`;
			default:
				return null;
		}
	}

	function itemPrefix(item: MetadataTreeItem): string {
		if (item.type === 'episode' && item.season_number != null && item.episode_number != null) {
			return `S${item.season_number}E${item.episode_number} · `;
		}
		if (item.type === 'track' && item.track_number != null) {
			return `${item.track_number}. `;
		}
		return '';
	}

	// Initial load + optional ?item= deep link
	$effect(() => {
		void loadTopItems(false);
		if (data.initialItemId) {
			void selectItem(data.initialItemId, true);
		}
	});
</script>

<svelte:head>
	<title>Metadata editor · Senjya</title>
</svelte:head>

<div class="editor-page">
	<header class="page-head">
		<div>
			<h1>Metadata editor</h1>
			<p class="subtitle">Edit database metadata, fix online matches, and upload custom artwork.</p>
		</div>
	</header>

	<div class="workspace">
		<aside class="browser" aria-label="Library browser">
			<search aria-label="Filter library items">
				<form
					class="filters"
					aria-label="Filter library items"
					onsubmit={(e) => {
						e.preventDefault();
						expanded = {};
						void loadTopItems(false);
					}}
				>
					<select
						name="library_id"
						aria-label="Filter by library"
						bind:value={selectedLibraryId}
						onchange={() => {
							expanded = {};
							void loadTopItems(false);
						}}
					>
						<option value="">All libraries</option>
						{#each data.libraries as lib (lib.id)}
							<option value={lib.id}>{lib.name}</option>
						{/each}
					</select>
					<div class="search-wrap">
						<Search size={14} class="search-icon" />
						<input
							type="search"
							name="q"
							aria-label="Search items"
							placeholder="Search titles…"
							autocorrect="off"
							autocapitalize="none"
							spellcheck="false"
							enterkeyhint="search"
							bind:value={searchQuery}
						/>
					</div>
					<select
						name="match_state"
						aria-label="Filter by match state"
						bind:value={matchFilter}
						onchange={() => {
							expanded = {};
							void loadTopItems(false);
						}}
					>
						<option value="">All states</option>
						<option value="matched">Matched</option>
						<option value="unmatched">Unmatched</option>
						<option value="pending">Pending</option>
					</select>
					<button type="submit" class="filter-btn">Filter</button>
				</form>
			</search>

			{#if listError}
				<p class="err" role="alert">{listError}</p>
			{/if}

			{#snippet treeNodes(items: TreeRow[], depth: number)}
				<ul class="tree" style:--depth={depth}>
					{#each items as item (item.id)}
						<li>
							<div class={["node", { "active": selectedId === item.id }]} >
								{#if item.has_children}
									<button
										type="button"
										class="expand-btn"
										onclick={() => void toggleExpand(item)}
										aria-expanded={Boolean(expanded[item.id])}
										aria-label={expanded[item.id] ? `Collapse ${item.title}` : `Expand ${item.title}`}
									>
										{#if expanded[item.id]}
											<ChevronDown size={14} />
										{:else}
											<ChevronRight size={14} />
										{/if}
									</button>
								{:else}
									<span class="expand-spacer" aria-hidden="true"></span>
								{/if}
								<button
									type="button"
									class="node-btn"
									aria-current={!item.is_folder && selectedId === item.id ? 'true' : undefined}
									aria-expanded={item.is_folder ? Boolean(expanded[item.id]) : undefined}
									onclick={() =>
										item.is_folder ? void toggleExpand(item) : void selectItem(item.id)}
								>
									{#if item.is_folder}
										<Folder size={14} class="folder-icon" />
									{/if}
									<span class="node-title">
										{itemPrefix(item)}{item.title}
									</span>
									{#if item.is_folder && item.item_count != null}
										<span class="node-year">{item.item_count}</span>
									{:else if item.year}
										<span class="node-year">{item.year}</span>
									{/if}
									{#if !item.is_folder && item.match_state !== 'matched'}
										<span class="state-dot {item.match_state}" title={item.match_state}>
											{item.match_state}
										</span>
									{/if}
								</button>
							</div>
							{#if expanded[item.id]}
								{#if loadingChildren[item.id]}
									<p class="tree-muted" style:padding-left={`${(depth + 1) * 0.9 + 1.4}rem`}>Loading…</p>
								{:else if childrenByParent[item.id]?.length}
									{@render treeNodes(childrenByParent[item.id], depth + 1)}
								{:else}
									<p class="tree-muted" style:padding-left={`${(depth + 1) * 0.9 + 1.4}rem`}>Empty</p>
								{/if}
							{/if}
						</li>
					{/each}
				</ul>
			{/snippet}

			<div class="tree-scroll">
				{#if loadingList && topItems.length === 0}
					<p class="tree-muted">Loading items…</p>
				{:else if topItems.length === 0}
					<p class="tree-muted">No items found.</p>
				{:else}
					{@render treeNodes(topItems, 0)}
				{/if}
				{#if hasMoreTop}
					<button
						type="button"
						class="load-more"
						disabled={loadingList}
						onclick={() => void loadTopItems(true)}
					>
						{loadingList ? 'Loading…' : `Load more (${topItems.length}/${totalTop})`}
					</button>
				{/if}
			</div>
		</aside>

		<section class="editor-pane" aria-label="Item metadata form">
			{#if loadingItem}
				<p class="muted">Loading item metadata…</p>
			{:else if itemError}
				<p class="err" role="alert">{itemError}</p>
			{:else if !snapshot}
				<div class="empty">
					<p>Select an item from the library browser to edit its metadata.</p>
				</div>
			{:else}
				{const viewHref = $derived(detailHref(snapshot))}
				<div class="editor-header">
					<div class="editor-title-row">
						<h2>{snapshot.title}</h2>
						<span class="chip">{snapshot.type}</span>
						<span class="chip state-chip {snapshot.match_state}">{snapshot.match_state}</span>
					</div>
					<div class="editor-tools">
						{#if viewHref}
							<a class="tool-link" href={viewHref}>
								<ExternalLink size={14} />
								<span>View page</span>
							</a>
						{/if}
						<FixMatchDialog
							itemId={snapshot.id}
							title={snapshot.title}
							year={snapshot.year}
							onMatched={() => selectItem(snapshot!.id, true)}
						/>
					</div>
				</div>

				{#if snapshot.file_paths?.length}
					<div class="files">
						{#each snapshot.file_paths as fp (fp)}
							<code>{fp}</code>
						{/each}
					</div>
				{/if}

				<div class="artwork-card">
					<div class="artwork-preview">
						{#if previewSrc}
							<img src={previewSrc} alt={`${snapshot.title} artwork`} />
						{:else}
							<div class="artwork-placeholder">No artwork</div>
						{/if}
					</div>
					<div class="artwork-controls">
						<h3>Artwork</h3>
						<p class="muted small">Upload JPEG, PNG, or WebP (max 20 MB). Stored in Senjya's cache.</p>
						<div class="upload-row">
							<select aria-label="Artwork kind" bind:value={uploadKind} disabled={uploading}>
								<option value="poster">Poster / Cover</option>
								<option value="backdrop">Backdrop</option>
								<option value="still">Still</option>
								<option value="thumbnail">Thumbnail</option>
							</select>
							<label class={["upload-btn", { "disabled": uploading }]} >
								<Upload size={14} />
								<span>{uploading ? 'Uploading…' : 'Upload image'}</span>
								<input
									type="file"
									accept="image/jpeg,image/png,image/webp"
									onchange={(e) => void handleUpload(e)}
									disabled={uploading}
								/>
							</label>
						</div>
						{#if uploadMessage}
							<p class="ok small" role="status">{uploadMessage}</p>
						{/if}
						{#if uploadError}
							<p class="err small" role="alert">{uploadError}</p>
						{/if}
					</div>
				</div>

				<form class="meta-form" aria-label="Edit item metadata" onsubmit={(e) => void saveChanges(e)}>
					<fieldset>
						<legend>General</legend>
						<div class="grid">
							<label class="full">
								<span>Title <span aria-hidden="true">*</span></span>
								<input type="text" name="title" required bind:value={formTitle} />
							</label>
							<label class="full">
								<span>Sort title</span>
								<input
									type="text"
									name="sort_title"
									bind:value={formSortTitle}
									oninput={() => (sortTitleTouched = true)}
									placeholder="Auto-computed from title"
								/>
							</label>
							<label>
								<span>Year</span>
								<input type="number" name="year" min="1" max="2200" bind:value={formYear} />
							</label>
							<label>
								<span>Content rating</span>
								<input type="text" name="content_rating" bind:value={formContentRating} placeholder="PG-13, TV-MA…" />
							</label>
							<label>
								<span>Rating (0–10)</span>
								<input type="number" name="rating" min="0" max="10" step="0.1" bind:value={formRating} />
							</label>
							<label>
								<span>Runtime (seconds)</span>
								<input type="number" name="runtime_seconds" min="0" bind:value={formRuntimeSeconds} />
							</label>
							<label class="full">
								<span>Genres (comma-separated)</span>
								<input type="text" name="genres" bind:value={formGenres} placeholder="Drama, Sci-Fi, Thriller" />
							</label>
							<label class="full">
								<span>Overview</span>
								<textarea name="overview" rows="5" bind:value={formOverview}></textarea>
							</label>
						</div>
					</fieldset>

					{#if snapshot.type === 'movie'}
						<fieldset>
							<legend>Movie details</legend>
							<div class="grid">
								<label class="full">
									<span>Original title</span>
									<input type="text" name="original_title" bind:value={formOriginalTitle} />
								</label>
								<label class="full">
									<span>Tagline</span>
									<input type="text" name="tagline" bind:value={formTagline} />
								</label>
								<label>
									<span>Release date (YYYY-MM-DD)</span>
									<input
										type="text"
										name="release_date"
										autocorrect="off"
										autocapitalize="none"
										spellcheck="false"
										bind:value={formReleaseDate}
										placeholder="YYYY-MM-DD"
									/>
								</label>
								<label>
									<span>Edition</span>
									<input type="text" name="edition" bind:value={formEdition} />
								</label>
								<label>
									<span>Part</span>
									<input type="number" name="part" min="0" bind:value={formPart} />
								</label>
							</div>
						</fieldset>
					{:else if snapshot.type === 'series'}
						<fieldset>
							<legend>Series details</legend>
							<div class="grid">
								<label class="full">
									<span>Original title</span>
									<input type="text" name="original_title" bind:value={formOriginalTitle} />
								</label>
								<label>
									<span>Status</span>
									<input type="text" name="status" bind:value={formStatus} placeholder="Returning, Ended…" />
								</label>
								<label>
									<span>First air date (YYYY-MM-DD)</span>
									<input
										type="text"
										name="first_air_date"
										autocorrect="off"
										autocapitalize="none"
										spellcheck="false"
										bind:value={formFirstAirDate}
										placeholder="YYYY-MM-DD"
									/>
								</label>
								<label>
									<span>Network</span>
									<input type="text" name="network" bind:value={formNetwork} />
								</label>
							</div>
						</fieldset>
					{:else if snapshot.type === 'season'}
						<fieldset>
							<legend>Season details</legend>
							<div class="grid">
								<label>
									<span>Season number</span>
									<input type="number" name="season_number" min="0" bind:value={formSeasonNumber} />
								</label>
								<label>
									<span>Air date (YYYY-MM-DD)</span>
									<input
										type="text"
										name="air_date"
										autocorrect="off"
										autocapitalize="none"
										spellcheck="false"
										bind:value={formAirDate}
										placeholder="YYYY-MM-DD"
									/>
								</label>
							</div>
						</fieldset>
					{:else if snapshot.type === 'episode'}
						<fieldset>
							<legend>Episode details</legend>
							<div class="grid">
								<label>
									<span>Season number</span>
									<input type="number" name="season_number" min="0" bind:value={formSeasonNumber} />
								</label>
								<label>
									<span>Episode number</span>
									<input type="number" name="episode_number" min="0" bind:value={formEpisodeNumber} />
								</label>
								<label>
									<span>Absolute number</span>
									<input type="number" name="absolute_number" min="0" bind:value={formAbsoluteNumber} />
								</label>
								<label>
									<span>Air date (YYYY-MM-DD)</span>
									<input
										type="text"
										name="air_date"
										autocorrect="off"
										autocapitalize="none"
										spellcheck="false"
										bind:value={formAirDate}
										placeholder="YYYY-MM-DD"
									/>
								</label>
							</div>
						</fieldset>
					{:else if snapshot.type === 'book'}
						<fieldset>
							<legend>Book details</legend>
							<div class="grid">
								<label>
									<span>Author</span>
									<input type="text" name="author_name" bind:value={formAuthorName} />
								</label>
								<label>
									<span>Language (e.g. en, ja)</span>
									<input
										type="text"
										name="language"
										autocorrect="off"
										autocapitalize="none"
										spellcheck="false"
										bind:value={formLanguage}
										placeholder="en, ja…"
									/>
								</label>
								<label>
									<span>Series</span>
									<input type="text" name="series_name" bind:value={formSeriesName} />
								</label>
								<label>
									<span>Series index / Volume</span>
									<input type="number" name="series_index" step="0.1" min="0" bind:value={formSeriesIndex} />
								</label>
								<label>
									<span>ISBN</span>
									<input
										type="text"
										name="isbn"
										autocorrect="off"
										autocapitalize="none"
										spellcheck="false"
										bind:value={formIsbn}
									/>
								</label>
								<label>
									<span>Publisher</span>
									<input type="text" name="publisher" bind:value={formPublisher} />
								</label>
								<label>
									<span>Published date (YYYY-MM-DD)</span>
									<input
										type="text"
										name="published_date"
										autocorrect="off"
										autocapitalize="none"
										spellcheck="false"
										bind:value={formPublishedDate}
										placeholder="YYYY-MM-DD"
									/>
								</label>
								<label>
									<span>Page count</span>
									<input type="number" name="page_count" min="0" bind:value={formPageCount} />
								</label>
							</div>
						</fieldset>
					{:else if snapshot.type === 'artist'}
						<fieldset>
							<legend>Artist details</legend>
							<div class="grid">
								<label>
									<span>Sort name</span>
									<input type="text" name="sort_name" bind:value={formSortName} />
								</label>
								<label>
									<span>Country</span>
									<input type="text" name="country" bind:value={formCountry} />
								</label>
								<label class="full">
									<span>Disambiguation</span>
									<input type="text" name="disambiguation" bind:value={formDisambiguation} />
								</label>
							</div>
						</fieldset>
					{:else if snapshot.type === 'album'}
						<fieldset>
							<legend>Album details</legend>
							<div class="grid">
								<label>
									<span>Album artist</span>
									<input type="text" name="album_artist" bind:value={formAlbumArtist} />
								</label>
								<label>
									<span>Release date (YYYY-MM-DD)</span>
									<input
										type="text"
										name="release_date"
										autocorrect="off"
										autocapitalize="none"
										spellcheck="false"
										bind:value={formReleaseDate}
										placeholder="YYYY-MM-DD"
									/>
								</label>
								<label>
									<span>Total discs</span>
									<input type="number" name="total_discs" min="0" bind:value={formTotalDiscs} />
								</label>
								<label>
									<span>Total tracks</span>
									<input type="number" name="total_tracks" min="0" bind:value={formTotalTracks} />
								</label>
							</div>
						</fieldset>
					{:else if snapshot.type === 'track'}
						<fieldset>
							<legend>Track details</legend>
							<div class="grid">
								<label>
									<span>Disc number</span>
									<input type="number" name="disc_number" min="0" bind:value={formDiscNumber} />
								</label>
								<label>
									<span>Track number</span>
									<input type="number" name="track_number" min="0" bind:value={formTrackNumber} />
								</label>
								<label>
									<span>Duration (seconds)</span>
									<input type="number" name="duration_seconds" step="0.01" min="0" bind:value={formDurationSeconds} />
								</label>
							</div>
						</fieldset>
					{/if}

					{#if saveMessage}
						<p class="ok" role="status">{saveMessage}</p>
					{/if}
					{#if saveError}
						<p class="err" role="alert">{saveError}</p>
					{/if}

					<div class="save-bar">
						<button type="submit" class="save-btn" disabled={!isDirty || saving}>
							{saving ? 'Saving…' : 'Save changes'}
						</button>
						<button type="button" class="revert-btn" disabled={!isDirty || saving} onclick={revertChanges}>
							Revert
						</button>
					</div>
				</form>
			{/if}
		</section>
	</div>
</div>

<style>
	.editor-page {
		display: flex;
		flex-direction: column;
		gap: 1rem;
	}

	.page-head h1 {
		margin: 0;
		font-size: 1.5rem;
	}

	.subtitle {
		margin: 0.2rem 0 0;
		color: var(--text-muted);
		font-size: 0.9rem;
	}

	.workspace {
		display: grid;
		grid-template-columns: minmax(260px, 340px) 1fr;
		gap: 1.25rem;
		align-items: start;
	}

	@media (max-width: 860px) {
		.workspace {
			grid-template-columns: 1fr;
		}
	}

	.browser,
	.editor-pane {
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 0.85rem;
	}

	.filters {
		display: grid;
		gap: 0.45rem;
		margin-bottom: 0.75rem;
	}

	.filters input,
	.filters select,
	.meta-form input,
	.meta-form textarea,
	.upload-row select {
		background: var(--surface-raised);
		color: var(--text);
		border: 1px solid var(--border-strong);
		border-radius: var(--radius);
		padding: 0.4rem 0.6rem;
		font: inherit;
		font-size: 0.88rem;
	}

	.meta-form input:user-invalid,
	.meta-form textarea:user-invalid {
		border-color: var(--danger);
	}

	@media (pointer: coarse) {
		.expand-btn,
		.expand-spacer {
			width: 2rem;
			height: 2rem;
			flex: 0 0 2rem;
		}
	}

	.search-wrap {
		position: relative;
		display: flex;
		align-items: center;
	}

	.search-wrap :global(.search-icon) {
		position: absolute;
		left: 0.55rem;
		color: var(--text-muted);
		pointer-events: none;
	}

	.search-wrap input {
		width: 100%;
		padding-left: 1.85rem;
	}

	.filter-btn,
	.load-more,
	.revert-btn,
	.tool-link {
		background: var(--surface-raised);
		color: var(--text);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 0.4rem 0.75rem;
		font: inherit;
		font-size: 0.85rem;
		cursor: pointer;
		display: inline-flex;
		align-items: center;
		justify-content: center;
		gap: 0.35rem;
		text-decoration: none;
	}

	.tree-scroll {
		max-height: 70vh;
		overflow-y: auto;
	}

	.tree {
		list-style: none;
		padding: 0;
		margin: 0;
	}

	.node {
		display: flex;
		align-items: center;
		gap: 0.2rem;
		padding-left: calc(var(--depth, 0) * 0.9rem);
		border-radius: 6px;
	}

	.node.active {
		background: var(--surface-raised);
	}

	.expand-btn,
	.expand-spacer {
		width: 1.4rem;
		height: 1.4rem;
		flex: 0 0 1.4rem;
		display: inline-flex;
		align-items: center;
		justify-content: center;
	}

	.expand-btn {
		background: transparent;
		border: 0;
		color: var(--text-muted);
		cursor: pointer;
		padding: 0;
	}

	.node-btn {
		flex: 1;
		min-width: 0;
		display: flex;
		align-items: center;
		gap: 0.4rem;
		background: transparent;
		border: 0;
		color: var(--text);
		text-align: left;
		padding: 0.35rem 0.4rem;
		cursor: pointer;
		font: inherit;
		font-size: 0.86rem;
	}

	.node-title {
		flex: 1;
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.node-btn :global(.folder-icon) {
		flex-shrink: 0;
		color: var(--text-muted);
	}

	.node-year {
		color: var(--text-muted);
		font-size: 0.78rem;
	}

	.state-dot {
		font-size: 0.75rem;
		padding: 0 0.35rem;
		border-radius: 999px;
		border: 1px solid var(--border);
		color: var(--text-muted);
	}

	.state-dot.unmatched {
		border-color: var(--danger);
		color: var(--danger);
	}

	.tree-muted {
		color: var(--text-muted);
		font-size: 0.85rem;
		margin: 0.25rem 0;
	}

	.load-more {
		width: 100%;
		margin-top: 0.5rem;
	}

	.editor-header {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: 0.75rem;
		margin-bottom: 0.6rem;
	}

	.editor-title-row {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 0.45rem;
	}

	.editor-title-row h2 {
		margin: 0;
		font-size: 1.2rem;
	}

	.editor-tools {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 0.5rem;
	}

	.chip {
		font-size: 0.75rem;
		background: var(--surface-raised);
		border: 1px solid var(--border);
		border-radius: 999px;
		padding: 0.05rem 0.5rem;
	}

	.state-chip.unmatched {
		border-color: var(--danger);
		color: var(--danger);
	}

	.files {
		display: grid;
		gap: 0.2rem;
		margin-bottom: 0.9rem;
	}

	.files code {
		font-size: 0.78rem;
		color: var(--text-muted);
		overflow-wrap: anywhere;
	}

	.artwork-card {
		display: flex;
		flex-wrap: wrap;
		gap: 1rem;
		padding: 0.8rem;
		border: 1px solid var(--border);
		border-radius: var(--radius);
		background: var(--surface-raised);
		margin-bottom: 1rem;
	}

	.artwork-preview {
		width: 96px;
		aspect-ratio: 2 / 3;
		border-radius: var(--radius);
		overflow: hidden;
		background: var(--surface);
		flex: 0 0 96px;
	}

	.artwork-preview img {
		width: 100%;
		height: 100%;
		object-fit: cover;
	}

	.artwork-placeholder {
		width: 100%;
		height: 100%;
		display: flex;
		align-items: center;
		justify-content: center;
		font-size: 0.75rem;
		color: var(--text-muted);
		text-align: center;
		padding: 0.25rem;
	}

	.artwork-controls {
		flex: 1;
		min-width: 200px;
	}

	.artwork-controls h3 {
		margin: 0 0 0.2rem;
		font-size: 0.95rem;
	}

	.upload-row {
		display: flex;
		flex-wrap: wrap;
		gap: 0.5rem;
		margin-top: 0.5rem;
	}

	.upload-btn {
		display: inline-flex;
		align-items: center;
		gap: 0.35rem;
		background: var(--surface);
		border: 1px solid var(--border-strong);
		border-radius: var(--radius);
		padding: 0.4rem 0.75rem;
		font-size: 0.85rem;
		cursor: pointer;
	}

	.upload-btn input {
		position: absolute;
		clip-path: inset(50%);
		overflow: hidden;
		width: 1px;
		height: 1px;
		margin: -1px;
		padding: 0;
		border: 0;
		white-space: nowrap;
	}

	.upload-btn:has(input:focus-visible) {
		outline: 3px solid var(--focus);
		outline-offset: 2px;
	}

	.upload-btn.disabled {
		opacity: 0.6;
		cursor: default;
	}

	.meta-form {
		display: grid;
		gap: 1rem;
	}

	fieldset {
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 0.85rem;
		margin: 0;
	}

	legend {
		font-size: 0.85rem;
		font-weight: 600;
		color: var(--text-muted);
		padding: 0 0.35rem;
	}

	.grid {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 0.7rem;
	}

	@media (max-width: 640px) {
		.grid {
			grid-template-columns: 1fr;
		}
	}

	.grid label {
		display: flex;
		flex-direction: column;
		gap: 0.25rem;
		font-size: 0.82rem;
		color: var(--text-muted);
	}

	.grid label.full {
		grid-column: 1 / -1;
	}

	.save-bar {
		display: flex;
		gap: 0.6rem;
		position: sticky;
		bottom: 0;
		background: var(--surface);
		padding: 0.75rem 0 0.25rem;
		border-top: 1px solid var(--border);
	}

	.save-btn {
		background: var(--accent);
		color: var(--on-accent);
		border: 0;
		border-radius: var(--radius);
		padding: 0.5rem 1.1rem;
		font: inherit;
		font-size: 0.9rem;
		font-weight: 600;
		cursor: pointer;
	}

	button:disabled {
		opacity: 0.55;
		cursor: default;
	}

	.empty {
		padding: 2.5rem 1rem;
		text-align: center;
		color: var(--text-muted);
	}

	.muted {
		color: var(--text-muted);
	}

	.small {
		font-size: 0.82rem;
		margin: 0.2rem 0 0;
	}

	.ok {
		color: var(--accent);
		font-size: 0.88rem;
		margin: 0;
	}

	.err {
		color: var(--danger);
		font-size: 0.88rem;
		margin: 0;
	}
</style>
