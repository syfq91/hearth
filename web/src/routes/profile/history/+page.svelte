<script lang="ts">
	import { api } from '../../../lib/api/client';
	import type { ItemPage, ItemSummary } from '../../../lib/api/types';
	import MediaCard from '../../../lib/components/MediaCard.svelte';
	import { groupItemsByLibraryType } from '../../../lib/history-groups';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	const PAGE_SIZE = 50;

	let extraItems = $state<ItemSummary[]>([]);
	let lastTotal = $state<number | null>(null);
	let lastPageHasMore = $state(true);
	let loading = $state(false);
	let error = $state<string | null>(null);

	const items = $derived([...data.history.items, ...extraItems]);
	const groups = $derived(groupItemsByLibraryType(items));
	const total = $derived(lastTotal ?? data.history.total);
	const hasMore = $derived(data.history.has_more && lastPageHasMore);

	function lastActivity(item: ItemSummary): string {
		const playedAt = item.watch_state.last_played_at;
		if (playedAt) return `Last played ${new Date(playedAt).toLocaleString()}`;
		if (item.watch_state.watched) return 'Marked watched';
		return 'In progress';
	}

	function plays(item: ItemSummary): string {
		const count = item.watch_state.play_count;
		return count > 1 ? ` · ${count} plays` : '';
	}

	async function loadMore(): Promise<void> {
		if (loading || !hasMore) return;
		loading = true;
		error = null;
		try {
			const page = await api.get<ItemPage>('/users/me/history', {
				query: { limit: PAGE_SIZE, offset: items.length },
				cache: false
			});
			extraItems = [...extraItems, ...page.items];
			lastTotal = page.total;
			lastPageHasMore = page.has_more;
		} catch (e) {
			error = e instanceof Error ? e.message : String(e);
		} finally {
			loading = false;
		}
	}
</script>

<svelte:head>
	<title>History · Senjya</title>
</svelte:head>

<a class="back" href="/profile">← Profile</a>
<h1>History</h1>
<p class="hint">Items you have played or marked as watched, most recent activity first.</p>

{#if items.length === 0}
	<p class="empty">Nothing here yet. Played and watched items appear here.</p>
{:else}
	<p class="hint" role="status">{total} {total === 1 ? 'item' : 'items'}</p>
	{#each groups as group (group.key)}
		<section class="group" aria-labelledby={`history-${group.key}`}>
			<div class="group-header">
				<h2 id={`history-${group.key}`}>{group.label}</h2>
				<span class="group-count">{group.items.length}</span>
			</div>
			<ul class="grid">
				{#each group.items as item (item.id)}
					<li>
						<MediaCard {item} />
						<p class="activity">{lastActivity(item)}{plays(item)}</p>
					</li>
				{/each}
			</ul>
		</section>
	{/each}
	{#if hasMore}
		<button type="button" onclick={loadMore} disabled={loading}>
			{loading ? 'Loading…' : 'Load more'}
		</button>
	{/if}
{/if}

{#if error}
	<p class="error" role="alert">{error}</p>
{/if}

<style>
	.back {
		color: var(--text-muted);
		font-size: 0.875rem;
		text-decoration: none;
	}

	.back:hover {
		color: var(--text);
	}

	.hint {
		color: var(--text-muted);
		font-size: 0.875rem;
	}

	.empty {
		color: var(--text-muted);
		padding: 2rem 0;
	}

	.group {
		margin: 1.5rem 0;
	}

	.group-header {
		display: flex;
		align-items: baseline;
		gap: 0.5rem;
		margin-bottom: 0.75rem;
	}

	.group-header h2 {
		font-size: 1.25rem;
		margin: 0;
	}

	.group-count {
		color: var(--text-muted);
		font-size: 0.875rem;
	}

	.grid {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
		gap: 1.25rem 1rem;
		list-style: none;
		padding: 0;
		margin: 0;
	}

	.activity {
		color: var(--text-muted);
		font-size: 0.75rem;
		line-height: 1.35;
		margin: 0.35rem 0 0;
	}

	button {
		background: var(--accent);
		color: var(--on-accent);
		border: 0;
		border-radius: var(--radius);
		padding: 0.55rem 1.2rem;
		cursor: pointer;
	}

	button:disabled {
		opacity: 0.6;
		cursor: default;
	}

	.error {
		color: var(--danger);
		font-size: 0.875rem;
	}
</style>
