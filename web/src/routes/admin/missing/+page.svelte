<script lang="ts">
	import { api } from '../../../lib/api/client';
	import Pagination from '../../../lib/components/Pagination.svelte';
	import Banner from '../../../lib/components/Banner.svelte';
	import type { MissingFilePage, MissingFileResponse } from '../../../lib/api/types';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	let files = $state<MissingFileResponse[]>([]);
	let total = $state<number>(0);
	let limit = $state<number>(50);
	let offset = $state<number>(0);
	let loading = $state<boolean>(false);
	let error = $state<string | null>(null);

	$effect(() => {
		files = data.page.items ?? [];
		total = data.page.total ?? 0;
		limit = data.page.limit ?? 50;
		offset = data.page.offset ?? 0;
	});

	async function fetchPage(nextOffset: number): Promise<void> {
		loading = true;
		error = null;
		try {
			const result = await api.get<MissingFilePage>('/admin/missing-files', {
				query: { limit, offset: nextOffset },
				cache: false
			});
			files = result.items ?? [];
			total = result.total ?? 0;
			limit = result.limit ?? 50;
			offset = result.offset ?? nextOffset;
		} catch (e) {
			error = e instanceof Error ? e.message : String(e);
		} finally {
			loading = false;
		}
	}

	function formatDateTime(iso: string): string {
		try {
			return new Date(iso).toLocaleString([], {
				year: 'numeric',
				month: 'short',
				day: 'numeric',
				hour: '2-digit',
				minute: '2-digit'
			});
		} catch {
			return iso;
		}
	}

	let currentPage = $derived(limit > 0 ? Math.floor(offset / limit) + 1 : 1);
	let totalPages = $derived(Math.max(1, limit > 0 ? Math.ceil(total / limit) : 1));
</script>

<svelte:head>
	<title>Missing media · Admin · Senjya</title>
</svelte:head>

<h1>Missing media</h1>
<p class="intro">
	Files that were removed from disk and soft-deleted by the scanner. They stay in the catalog until
	the grace period passes and a later scan removes them.
</p>

{#if error}
	<Banner variant="error">{error}</Banner>
{/if}

{#if files.length === 0}
	<p class="muted">No missing media files found.</p>
{:else}
	<div class="table-wrap">
		<table>
			<thead>
				<tr>
					<th>Title</th>
					<th>Type</th>
					<th>Library</th>
					<th>Path</th>
					<th>Missing since</th>
				</tr>
			</thead>
			<tbody>
				{#each files as file (file.id)}
					<tr>
						<td>{file.item_title}</td>
						<td><span class="chip">{file.item_type}</span></td>
						<td>{file.library_name}</td>
						<td><code>{file.path}</code></td>
						<td>{formatDateTime(file.missing_since)}</td>
					</tr>
				{/each}
			</tbody>
		</table>
	</div>
{/if}

<Pagination
	page={currentPage}
	{totalPages}
	{total}
	onPage={(p) => void fetchPage((p - 1) * limit)}
	disabled={loading}
	itemLabel="file"
	label="Missing files pagination"
/>

<style>
	.intro {
		color: var(--text-muted);
		margin: 0 0 1.25rem;
	}

	h1 {
		font-size: 1.5rem;
		margin: 0 0 0.25rem;
	}

	.table-wrap {
		overflow-x: auto;
		border: 1px solid var(--border);
		border-radius: var(--radius);
		background: var(--surface);
	}

	table {
		width: 100%;
		border-collapse: collapse;
		font-size: 0.85rem;
	}

	th,
	td {
		text-align: left;
		padding: 0.5rem 0.75rem;
		border-bottom: 1px solid var(--border);
		vertical-align: top;
	}

	th {
		color: var(--text-muted);
		font-weight: 600;
		white-space: nowrap;
	}

	tbody tr:last-child td {
		border-bottom: none;
	}

	.chip {
		display: inline-block;
		font-size: 0.75rem;
		background: var(--surface-raised);
		border: 1px solid var(--border);
		border-radius: 999px;
		padding: 0 0.5rem;
	}

	code {
		font-size: 0.78rem;
		color: var(--text-muted);
		overflow-wrap: anywhere;
	}

	.muted {
		color: var(--text-muted);
	}

	.err {
		color: var(--danger);
		font-size: 0.9rem;
	}
</style>
