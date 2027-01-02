<script lang="ts">
	import { api } from '../api/client';
	import { Check, CornerDownRight, Ellipsis, Heart, ListPlus, Play } from '@lucide/svelte';

	interface Props {
		itemId: string;
		title: string;
		/** Destination for the centre play control. */
		playHref: string;
		favorite?: boolean;
		watched?: boolean;
		/** Books store completion in reading progress rather than the generic watched flag. */
		bookProgress?: { locator: string; percentage: number; device_name?: string | null } | null;
		/** Hide the played/read toggle (e.g. for music albums). */
		showWatched?: boolean;
		/** Show the play control; disable where the poster itself has no playback action. */
		showPlay?: boolean;
		/** Corner placement keeps the centre of a linked poster clickable. */
		playPlacement?: 'center' | 'corner';
		/** Start media in-page instead of navigating (e.g. queue an album). */
		onPlay?: () => void;
		/** Album queue actions; when supplied, an ellipsis menu appears by the heart. */
		onAddToQueue?: () => void;
		onPlayNext?: () => void;
		/** Lets the parent keep its own watched indicator in sync. */
		onWatchedChange?: (watched: boolean) => void;
	}

	let {
		itemId,
		title,
		playHref,
		favorite = false,
		watched = false,
		bookProgress = null,
		showWatched = true,
		showPlay = true,
		playPlacement = 'center',
		onPlay,
		onAddToQueue,
		onPlayNext,
		onWatchedChange
	}: Props = $props();

	let favoriteOverride = $state<boolean | null>(null);
	let watchedOverride = $state<boolean | null>(null);
	let favoritePending = $state(false);
	let watchedPending = $state(false);
	let menuOpen = $state(false);
	let actionError = $state<string | null>(null);

	const favoriteState = $derived(favoriteOverride ?? favorite);
	const watchedState = $derived(watchedOverride ?? watched);
	const hasQueueMenu = $derived(Boolean(onAddToQueue || onPlayNext));

	$effect(() => {
		if (!menuOpen) return;
		function onOutsideClick(event: MouseEvent): void {
			const target = event.target;
			if (target instanceof Element && target.closest('[data-poster-menu]')) return;
			menuOpen = false;
		}
		function onKeydown(event: KeyboardEvent): void {
			if (event.key === 'Escape') menuOpen = false;
		}
		window.addEventListener('click', onOutsideClick);
		window.addEventListener('keydown', onKeydown);
		return () => {
			window.removeEventListener('click', onOutsideClick);
			window.removeEventListener('keydown', onKeydown);
		};
	});

	function runQueueAction(action?: () => void): void {
		menuOpen = false;
		action?.();
	}

	async function toggleFavorite(): Promise<void> {
		if (favoritePending) return;
		const previous = favoriteState;
		const next = !previous;
		favoriteOverride = next;
		favoritePending = true;
		actionError = null;
		try {
			await api.post(`/items/${itemId}/favorite`, { body: { favorite: next } });
		} catch {
			favoriteOverride = previous;
			actionError = 'Could not update favourite. Try again.';
		} finally {
			favoritePending = false;
		}
	}

	async function toggleWatched(): Promise<void> {
		if (watchedPending) return;
		const previous = watchedState;
		const next = !previous;
		watchedOverride = next;
		onWatchedChange?.(next);
		watchedPending = true;
		actionError = null;
		try {
			if (bookProgress) {
				await api.put(`/books/${itemId}/progress`, {
					body: {
						completed: next,
						percentage: next ? 100 : bookProgress.percentage,
						locator: bookProgress.locator,
						device_name: bookProgress.device_name
					}
				});
			} else {
				await api.post(`/items/${itemId}/watched`, { body: { watched: next } });
			}
		} catch {
			watchedOverride = previous;
			onWatchedChange?.(previous);
			actionError = 'Could not update watched state. Try again.';
		} finally {
			watchedPending = false;
		}
	}
</script>

<div class={["overlay", { "has-error": Boolean(actionError) }]} >
	{#if actionError}
		<p class="action-error" role="alert">{actionError}</p>
	{/if}
	{#if showPlay}
		{#if onPlay}
			<button
				type="button"
				class={['play-button', playPlacement === 'corner' && 'corner']}
				onclick={onPlay}
				aria-label={`Play ${title}`}
				title="Play"
			>
				<Play size={playPlacement === 'corner' ? 18 : 26} fill="currentColor" strokeWidth={1.5} />
			</button>
		{:else}
			<a
				class={['play-button', playPlacement === 'corner' && 'corner']}
				href={playHref}
				aria-label={`Play ${title}`}
				title="Play"
			>
				<Play size={playPlacement === 'corner' ? 18 : 26} fill="currentColor" strokeWidth={1.5} />
			</a>
		{/if}
	{/if}
	<div class="overlay-actions">
		{#if showWatched}
			<button
				type="button"
				class={['round-button', watchedState && 'active']}
				onclick={toggleWatched}
				disabled={watchedPending}
				aria-pressed={watchedState}
				aria-label={watchedState ? `Mark ${title} as unwatched` : `Mark ${title} as played`}
				title={watchedState ? 'Mark as unwatched' : 'Mark played'}
			>
				<Check size={16} strokeWidth={2.8} />
			</button>
		{/if}
		<button
			type="button"
			class={['round-button', 'favorite-button', favoriteState && 'active']}
			onclick={toggleFavorite}
			disabled={favoritePending}
			aria-pressed={favoriteState}
			aria-label={favoriteState ? `Remove ${title} from favorites` : `Add ${title} to favorites`}
			title={favoriteState ? 'Remove from favorites' : 'Favourite'}
		>
			<Heart size={16} fill={favoriteState ? 'currentColor' : 'none'} />
		</button>
		{#if hasQueueMenu}
			<div class="menu-anchor" data-poster-menu>
				<button
					type="button"
					class="round-button"
					onclick={() => (menuOpen = !menuOpen)}
					aria-haspopup="menu"
					aria-expanded={menuOpen}
					aria-label={`More options for ${title}`}
					title="More options"
				>
					<Ellipsis size={16} />
				</button>
				{#if menuOpen}
					<div class="queue-menu" role="menu" aria-label={`Queue options for ${title}`}>
						{#if onAddToQueue}
							<button type="button" role="menuitem" onclick={() => runQueueAction(onAddToQueue)}>
								<ListPlus size={15} />
								<span>Add to queue</span>
							</button>
						{/if}
						{#if onPlayNext}
							<button type="button" role="menuitem" onclick={() => runQueueAction(onPlayNext)}>
								<CornerDownRight size={15} />
								<span>Play next</span>
							</button>
						{/if}
					</div>
				{/if}
			</div>
		{/if}
	</div>
</div>

<style>
	.overlay {
		position: absolute;
		inset: 0;
		z-index: 3;
		display: flex;
		align-items: center;
		justify-content: center;
		pointer-events: none;
		opacity: 0;
		transition: opacity 0.15s ease;
	}

	/* The poster wrapper is the hover target; the overlay itself never catches
	   pointer events so the poster link underneath stays clickable. */
	:global(.poster-wrap:hover) .overlay,
	:global(.poster-wrap:focus-within) .overlay,
	.overlay.has-error {
		opacity: 1;
	}

	.action-error {
		position: absolute;
		top: 0.4rem;
		left: 0.4rem;
		right: 0.4rem;
		margin: 0;
		padding: 0.25rem 0.5rem;
		border-radius: var(--radius-sm);
		background: var(--overlay-menu-bg);
		border: 1px solid var(--danger);
		color: var(--text);
		font-size: 0.75rem;
		line-height: 1.3;
		text-align: center;
		pointer-events: none;
		z-index: 4;
	}

	.overlay::before {
		content: '';
		position: absolute;
		inset: 0;
		background: linear-gradient(to top, rgba(0, 0, 0, 0.5), transparent 45%);
		pointer-events: none;
	}

	:global(.poster-wrap:hover) .play-button,
	:global(.poster-wrap:hover) .round-button,
	:global(.poster-wrap:focus-within) .play-button,
	:global(.poster-wrap:focus-within) .round-button {
		pointer-events: auto;
	}

	.play-button {
		pointer-events: none;
		border: 0;
		cursor: pointer;
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 3rem;
		height: 3rem;
		border-radius: var(--radius-full);
		background: rgba(0, 0, 0, 0.55);
		color: var(--on-media);
		box-shadow: 0 2px 10px rgba(0, 0, 0, 0.5);
		transition:
			background 0.15s ease,
			transform 0.15s ease;
	}

	.play-button:hover {
		background: rgba(0, 0, 0, 0.8);
		text-decoration: none;
	}

	.play-button:active {
		transform: scale(0.96);
	}

	.play-button.corner {
		position: absolute;
		left: 0.4rem;
		bottom: 0.4rem;
		width: 2.4rem;
		height: 2.4rem;
	}

	.overlay-actions {
		position: absolute;
		right: 0.4rem;
		bottom: 0.4rem;
		display: inline-flex;
		gap: 0.35rem;
		pointer-events: none;
	}

	.round-button {
		pointer-events: none;
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 1.85rem;
		height: 1.85rem;
		padding: 0;
		border-radius: var(--radius-full);
		border: 1px solid color-mix(in srgb, var(--on-media) 40%, transparent);
		background: rgba(0, 0, 0, 0.55);
		color: var(--on-media);
		cursor: pointer;
		transition:
			background 0.15s ease,
			transform 0.15s ease,
			color 0.15s ease,
			border-color 0.15s ease;
	}

	.round-button:hover:not(:disabled) {
		background: rgba(0, 0, 0, 0.85);
		border-color: var(--on-media);
	}

	.round-button:active:not(:disabled) {
		transform: scale(0.94);
	}

	@media (pointer: coarse) {
		.round-button {
			width: 2.75rem;
			height: 2.75rem;
		}
	}

	.round-button:disabled {
		opacity: 0.6;
		cursor: default;
	}

	.round-button.active {
		background: var(--accent);
		border-color: var(--accent);
		color: var(--on-accent);
	}

	.favorite-button.active {
		background: rgba(0, 0, 0, 0.75);
		border-color: var(--accent);
		color: var(--accent);
	}

	.menu-anchor {
		position: relative;
		display: inline-flex;
		pointer-events: none;
	}

	/* Open upward: the poster wrapper clips anything below the card. */
	.queue-menu {
		position: absolute;
		right: 0;
		bottom: calc(100% + 0.4rem);
		z-index: 10;
		min-width: 9rem;
		padding: 0.35rem;
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		box-shadow: 0 6px 22px rgba(0, 0, 0, 0.4);
		display: flex;
		flex-direction: column;
		gap: 0.15rem;
		pointer-events: auto;
	}

	.queue-menu button {
		display: flex;
		align-items: center;
		gap: 0.55rem;
		width: 100%;
		padding: 0.4rem 0.55rem;
		background: transparent;
		border: 0;
		border-radius: calc(var(--radius) - 2px);
		color: var(--text);
		font: inherit;
		font-size: 0.875rem;
		text-align: left;
		white-space: nowrap;
		cursor: pointer;
	}

	.queue-menu button:hover {
		background: var(--surface-raised);
		color: var(--accent);
	}

	.queue-menu button:focus-visible {
		outline: 3px solid var(--focus);
		outline-offset: 1px;
	}

	.play-button:focus-visible,
	.round-button:focus-visible {
		outline: 3px solid var(--focus);
		outline-offset: 2px;
	}
</style>
