<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import { api } from '../api/client';
	import { session } from '../auth.svelte';
	import type { SearchResultResponse } from '../api/types';
	import { safeExternalUrl } from '../url';
	import { Search, X } from '@lucide/svelte';

	interface Props {
		itemId: string;
		title: string;
		year?: number | null;
		onMatched?: () => void | Promise<void>;
	}

	let { itemId, title, year = null, onMatched }: Props = $props();

	let dialogEl = $state<HTMLDialogElement | null>(null);
	let query = $state('');
	let selectedProvider = $state('');
	let providers = $state<string[]>([]);
	let providersLoaded = $state(false);
	let candidates = $state<SearchResultResponse[] | null>(null);
	let searching = $state(false);
	let applying = $state(false);
	let error = $state<string | null>(null);
	let message = $state<string | null>(null);

	const isAdmin = $derived(session.user?.role === 'admin');

	function isProviderUrl(value: string): boolean {
		return /^https?:\/\/\S+$/i.test(value);
	}

	async function openDialog(): Promise<void> {
		query = title;
		selectedProvider = '';
		candidates = null;
		error = null;
		message = null;
		dialogEl?.showModal();
		if (!providersLoaded) {
			try {
				providers = await api.get<string[]>('/metadata/providers');
				providersLoaded = true;
			} catch {
				// Leave the dropdown with "All providers" if the list fails to load.
			}
		}
	}

	function closeDialog(): void {
		dialogEl?.close();
	}

	async function searchCandidates(event?: SubmitEvent): Promise<void> {
		event?.preventDefault();
		const trimmed = query.trim();
		if (!trimmed) {
			error = 'Enter a search query or a provider URL.';
			return;
		}
		searching = true;
		error = null;
		message = null;
		try {
			const results = isProviderUrl(trimmed)
				? await api.post<SearchResultResponse[]>('/metadata/resolve', {
						body: { item_id: itemId, url: trimmed },
						cache: false
					})
				: await api.get<SearchResultResponse[]>('/metadata/search', {
						query: {
							query: trimmed,
							year: year ?? undefined,
							provider: selectedProvider || undefined,
							item_id: itemId
						}
					});
			candidates = results;
			if (isProviderUrl(trimmed) && results.length > 0) {
				message = 'Fetched metadata from the pasted URL. Review it before applying.';
			}
		} catch (e) {
			error = e instanceof Error ? e.message : String(e);
		} finally {
			searching = false;
		}
	}

	async function applyMatch(candidate: SearchResultResponse): Promise<void> {
		applying = true;
		error = null;
		try {
			await api.post(`/items/${itemId}/match`, {
				body: {
					provider: candidate.provider,
					provider_id: candidate.provider_id,
					...(candidate.season_number != null
						? { season_number: candidate.season_number }
						: {}),
					...(candidate.episode_number != null
						? { episode_number: candidate.episode_number }
						: {})
				}
			});
			closeDialog();
			if (onMatched) {
				await onMatched();
			} else {
				await invalidateAll();
			}
		} catch (e) {
			error = e instanceof Error ? e.message : String(e);
		} finally {
			applying = false;
		}
	}
</script>

{#if isAdmin}
	<button
		type="button"
		class="trigger"
		onclick={() => void openDialog()}
		title="Fix match"
		aria-label="Fix match"
	>
		<Search size={15} />
		<span>Fix match</span>
	</button>

	<dialog
		class="dialog"
		bind:this={dialogEl}
		aria-labelledby={`fix-match-title-${itemId}`}
		onclick={(event) => {
			if (event.target === dialogEl) closeDialog();
		}}
	>
		<div class="panel">
			<header class="head">
				<h2 id={`fix-match-title-${itemId}`}>Fix match</h2>
				<button
					type="button"
					class="icon-btn"
					onclick={closeDialog}
					aria-label="Close dialog"
				>
					<X size={18} />
				</button>
			</header>

			<p class="intro">
				Search metadata providers, or paste a direct provider URL (TMDB, Google Books, or Open
				Library) to replace the current match for <strong>{title}</strong>.
			</p>

			<form class="search-form" onsubmit={(event) => void searchCandidates(event)}>
				<input
					type="text"
					aria-label={`Search text or provider URL for ${title}`}
					placeholder="Search text or paste provider URL"
					bind:value={query}
					disabled={searching || applying}
				/>
				<select
					aria-label={`Metadata provider for ${title}`}
					bind:value={selectedProvider}
					disabled={searching || applying}
				>
					<option value="">All providers</option>
					{#each providers as provider (provider)}
						<option value={provider}>{provider}</option>
					{/each}
				</select>
				<button type="submit" class="search-btn" disabled={searching || applying}>
					{searching ? 'Fetching…' : isProviderUrl(query.trim()) ? 'Fetch URL' : 'Search'}
				</button>
			</form>

			{#if message}
				<p class="ok" role="status">{message}</p>
			{/if}
			{#if error}
				<p class="err" role="alert">{error}</p>
			{/if}

			{#if candidates !== null}
				{#if candidates.length === 0}
					<p class="muted">No candidates found.</p>
				{:else}
					<ul class="candidates">
						{#each candidates as candidate (`${candidate.provider}:${candidate.provider_id}`)}
							<li class="candidate">
								<div class="candidate-info">
									<div class="candidate-title">
										{#if safeExternalUrl(candidate.source_url)}
											<a
												class="title-link"
												href={safeExternalUrl(candidate.source_url)}
												target="_blank"
												rel="noopener noreferrer"
												title={`Open ${candidate.title} on ${candidate.provider}`}
											>
												<strong>{candidate.title}</strong>
											</a>
										{:else}
											<strong>{candidate.title}</strong>
										{/if}
										{#if candidate.year}
											<span class="muted">({candidate.year})</span>
										{/if}
										{#if safeExternalUrl(candidate.source_url)}
											<a
												class="source-link"
												href={safeExternalUrl(candidate.source_url)}
												target="_blank"
												rel="noopener noreferrer"
											>
												View source ↗
											</a>
										{/if}
									</div>
									<p class="provider">{candidate.provider} · {candidate.provider_id}</p>
								</div>
								<button
									type="button"
									class="apply"
									onclick={() => void applyMatch(candidate)}
									disabled={applying}
								>
									{applying ? 'Applying…' : 'Use this match'}
								</button>
							</li>
						{/each}
					</ul>
				{/if}
			{/if}
		</div>
	</dialog>
{/if}

<style>
	.trigger {
		display: inline-flex;
		align-items: center;
		gap: 0.4rem;
		background: var(--surface-raised);
		color: var(--text);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 0.55rem 0.9rem;
		font: inherit;
		font-size: 0.9rem;
		font-weight: 500;
		cursor: pointer;
	}

	.trigger:hover {
		background: var(--surface);
		border-color: var(--border-strong);
	}

	.trigger:focus-visible,
	.icon-btn:focus-visible,
	.search-btn:focus-visible,
	.apply:focus-visible,
	.source-link:focus-visible,
	.title-link:focus-visible {
		outline: 3px solid var(--focus);
		outline-offset: 2px;
	}

	.dialog {
		padding: 0;
		border: 1px solid var(--border);
		border-radius: var(--radius);
		background: var(--surface);
		color: var(--text);
		width: min(42rem, calc(100vw - 2rem));
		max-height: calc(100vh - 3rem);
		overflow: auto;
	}

	.dialog::backdrop {
		background: rgba(0, 0, 0, 0.65);
	}

	.panel {
		padding: 1.25rem;
	}

	.head {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 1rem;
		margin-bottom: 0.5rem;
	}

	.head h2 {
		margin: 0;
		font-size: 1.15rem;
	}

	.icon-btn {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		background: transparent;
		border: 1px solid transparent;
		border-radius: var(--radius);
		color: var(--text-muted);
		padding: 0.25rem;
		cursor: pointer;
	}

	.icon-btn:hover {
		color: var(--text);
		background: var(--surface-raised);
	}

	.intro {
		color: var(--text-muted);
		font-size: 0.9rem;
		margin: 0 0 0.9rem;
	}

	.search-form {
		display: flex;
		flex-wrap: wrap;
		gap: 0.5rem;
		margin-bottom: 0.75rem;
	}

	.search-form input,
	.search-form select {
		background: var(--surface-raised);
		color: inherit;
		border: 1px solid var(--border-strong);
		border-radius: var(--radius);
		padding: 0.45rem 0.65rem;
		font: inherit;
		font-size: 0.9rem;
	}

	.search-form input {
		flex: 1 1 14rem;
		min-width: 0;
	}

	.search-form select {
		flex: 0 1 10rem;
	}

	.search-btn {
		background: var(--surface-raised);
		color: var(--text);
		border: 1px solid var(--border-strong);
		border-radius: var(--radius);
		padding: 0.45rem 0.9rem;
		font: inherit;
		font-size: 0.9rem;
		font-weight: 500;
		cursor: pointer;
		white-space: nowrap;
	}

	.search-btn:hover:not(:disabled) {
		background: var(--surface);
	}

	.candidates {
		list-style: none;
		padding: 0;
		margin: 0.75rem 0 0;
		display: grid;
		gap: 0.5rem;
	}

	.candidate {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 0.75rem;
		padding: 0.6rem 0.75rem;
		border: 1px solid var(--border);
		border-radius: var(--radius);
		background: var(--surface-raised);
	}

	.candidate-info {
		min-width: 0;
	}

	.candidate-title {
		display: flex;
		align-items: baseline;
		flex-wrap: wrap;
		gap: 0.35rem;
	}

	.title-link {
		color: inherit;
		text-decoration: none;
	}

	.title-link:hover strong,
	.source-link:hover {
		text-decoration: underline;
	}

	.source-link {
		color: var(--accent);
		font-size: 0.78rem;
		white-space: nowrap;
	}

	.provider {
		color: var(--text-muted);
		font-size: 0.78rem;
		margin: 0.15rem 0 0;
		font-family: ui-monospace, monospace;
	}

	.apply {
		background: var(--accent);
		color: var(--on-accent);
		border: 0;
		border-radius: var(--radius);
		padding: 0.45rem 0.85rem;
		font: inherit;
		font-size: 0.85rem;
		font-weight: 600;
		cursor: pointer;
		white-space: nowrap;
	}

	button:disabled {
		opacity: 0.6;
		cursor: default;
	}

	.muted {
		color: var(--text-muted);
		font-size: 0.9rem;
	}

	.ok {
		color: var(--accent);
		font-size: 0.88rem;
		margin: 0.4rem 0;
	}

	.err {
		color: var(--danger);
		font-size: 0.88rem;
		margin: 0.4rem 0;
	}
</style>
