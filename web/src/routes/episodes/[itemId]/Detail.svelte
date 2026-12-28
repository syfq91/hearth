<script lang="ts">
	import ItemDetail from '../../../lib/components/ItemDetail.svelte';
	import EpisodeShelf from './EpisodeShelf.svelte';
	import type { PageProps } from './$types';

	let { data }: { data: Awaited<PageProps['data']['detail']> } = $props();
</script>

<svelte:head>
	<title>{data.item.title} · Hearth</title>
</svelte:head>

<ItemDetail item={data.item} />

{#if data.item.series_id}
	<EpisodeShelf seriesId={data.item.series_id} currentEpisodeId={data.item.id} />
{/if}
