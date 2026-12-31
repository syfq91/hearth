<script lang="ts">
	import type { PageProps } from './$types';
	import type { LibrarySummary } from '../../lib/api/types';
	import { Film, Tv, Music, BookOpen, Folder } from '@lucide/svelte';

	let { data }: PageProps = $props();

	let libraries = $state<LibrarySummary[] | null>(null);
	let error = $state<string | null>(null);

	// The loader returns a promise so navigation is not held up by the request.
	$effect(() => {
		let cancelled = false;
		error = null;
		void data.libraries
			.then((value) => {
				if (!cancelled) libraries = value;
			})
			.catch((e) => {
				if (!cancelled) error = e instanceof Error ? e.message : String(e);
			});
		return () => {
			cancelled = true;
		};
	});

	const typeLabel: Record<string, string> = {
		movie: 'Movies',
		tv: 'Shows',
		series: 'Shows',
		music: 'Music',
		book: 'Books'
	};

	function getIcon(type: string) {
		switch (type) {
			case 'movie':
				return Film;
			case 'tv':
			case 'series':
				return Tv;
			case 'music':
				return Music;
			case 'book':
				return BookOpen;
			default:
				return Folder;
		}
	}
</script>

<svelte:head>
	<title>Libraries · Senjya</title>
</svelte:head>

<h1>Libraries</h1>

{#if error}
	<p class="banner" role="alert">{error}</p>
{:else if libraries === null}
	<p class="empty" role="status">Loading libraries…</p>
{:else if libraries.length === 0}
	<img src="/states/empty-library.svg" alt="" width="180" aria-hidden="true" />
	<p class="empty">No libraries yet. Create one in the admin area.</p>
	<a class="button" href="/admin/libraries">Set up libraries</a>
{:else}
	<ul class="grid">
		{#each libraries as library (library.id)}
			{const Icon = $derived(getIcon(library.type))}
			<li>
				<a class="library" href={`/library/${library.id}`}>
					<div class="icon-wrap" aria-hidden="true">
						<Icon size={24} />
					</div>
					<span class="name">{library.name}</span>
					<span class="kind">{typeLabel[library.type] ?? library.type}</span>
				</a>
			</li>
		{/each}
	</ul>
{/if}

<style>
	.grid {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
		gap: 1rem;
		list-style: none;
		padding: 0;
		margin: 0;
	}

	.library {
		display: flex;
		flex-direction: column;
		gap: 0.5rem;
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 1.25rem;
		height: 100%;
	}

	.library:hover {
		text-decoration: none;
		background: var(--surface-raised);
	}

	.icon-wrap {
		color: var(--accent);
		display: flex;
		align-items: center;
		margin-bottom: 0.25rem;
	}

	.name {
		font-size: 1.1rem;
		font-weight: 600;
	}

	.kind {
		color: var(--text-muted);
		font-size: 0.85rem;
	}

	.banner {
		background: var(--surface);
		border: 1px solid var(--border);
		border-left: 3px solid var(--danger);
		border-radius: var(--radius);
		padding: 0.6rem 1rem;
		color: var(--text-muted);
	}

	.empty {
		color: var(--text-muted);
	}

	.button {
		display: inline-block;
		background: var(--accent);
		color: var(--on-accent);
		font-weight: 600;
		border-radius: var(--radius);
		padding: 0.6rem 1.2rem;
	}
</style>
