<script lang="ts">
	import VideoPlayer from '../../../lib/components/VideoPlayer.svelte';
	import { findNextEpisodeForItem, type NextEpisode } from '../../../lib/api/next-episode';
	import { getReturnTarget } from '../../../lib/player/return-navigation';
	import { goto } from '$app/navigation';
	import { session } from '../../../lib/auth.svelte';
	import type { PageProps } from './$types';

	let { data }: { data: Awaited<PageProps['data']['detail']> } = $props();

	/** Show the up-next card this many seconds before the end, once per item. */
	const UP_NEXT_LEAD_SECONDS = 30;

	let ended = $state(false);
	let videoEnded = $state(false);
	let next = $state<NextEpisode | null>(null);
	let dismissed = $state(false);
	let lookupStarted = $state(false);
	let dialogEl = $state<HTMLDivElement | null>(null);
	/** Focus before the dialog opened, restored on dismiss. */
	let returnFocus: HTMLElement | null = null;
	/** In-flight next-episode lookup, shared by the pre-roll and end paths. */
	let lookupPromise: Promise<void> | null = null;

	// A new episode (or a reload) clears any previous up-next prompt.
	$effect(() => {
		data.item.id;
		ended = false;
		videoEnded = false;
		next = null;
		dismissed = false;
		lookupStarted = false;
		lookupPromise = null;
	});

	// Move focus into the prompt when it appears, so keyboard users are not
	// left on the finished video.
	$effect(() => {
		if (ended && next && !dismissed) {
			dialogEl?.querySelector<HTMLButtonElement>('button')?.focus({ preventScroll: true });
		}
	});

	/** Leave the fullscreen player for the page that opened it. */
	function leavePlayer(): void {
		void goto(getReturnTarget() ?? '/', { replace: true });
	}

	async function lookupNext(itemId: string): Promise<void> {
		let found: NextEpisode | null = null;
		try {
			found = await findNextEpisodeForItem(itemId, () => data.item.id);
		} catch {
			found = null;
		}
		// The player stays mounted across episode navigation. A stale lookup
		// must not set state or navigate away from the item now on screen.
		if (data.item.id !== itemId) return;
		next = found;
	}

	function startLookup(itemId: string): Promise<void> {
		lookupStarted = true;
		lookupPromise = lookupNext(itemId);
		return lookupPromise;
	}

	async function handleTimeUpdate(currentSeconds: number, durationSeconds: number): Promise<void> {
		if (data.item.type !== 'episode' || lookupStarted || dismissed || ended) return;
		if ((session.user?.auto_play_next ?? 'prompt') === 'no') return;
		if (!Number.isFinite(durationSeconds) || durationSeconds <= 0) return;
		if (currentSeconds < durationSeconds - UP_NEXT_LEAD_SECONDS) return;

		const itemId = data.item.id;
		returnFocus = document.activeElement as HTMLElement | null;
		await startLookup(itemId);
		if (data.item.id === itemId && next) ended = true;
	}

	async function handleEnded(): Promise<void> {
		videoEnded = true;
		const itemId = data.item.id;
		if (data.item.type !== 'episode') {
			leavePlayer();
			return;
		}
		if (dismissed) {
			leavePlayer();
			return;
		}
		const autoPlayMode = session.user?.auto_play_next ?? 'prompt';
		if (autoPlayMode === 'no') {
			next = null;
			leavePlayer();
			return;
		}
		if (!lookupStarted) await startLookup(itemId);
		else if (lookupPromise) await lookupPromise;
		if (data.item.id !== itemId) return;
		if (!next) {
			leavePlayer();
			return;
		}
		returnFocus = document.activeElement as HTMLElement | null;
		ended = true;
		if (autoPlayMode === 'yes') playNext();
	}

	function dismiss(): void {
		dismissed = true;
		ended = false;
		if (videoEnded) {
			leavePlayer();
			return;
		}
		returnFocus?.focus({ preventScroll: true });
	}

	function playNext(): void {
		if (!next) return;
		// Replace the finished episode so leaving returns to the entry page,
		// not to a chain of already-watched episodes.
		void goto(`/watch/${next.id}`, { replace: true });
	}
</script>

<svelte:head>
	<title>{data.item.title} · Senjya</title>
</svelte:head>

<div class="watch" data-theme-scope="dark">
	<VideoPlayer
		itemId={data.item.id}
		startAtMs={data.startAtMs}
		title={data.item.title}
		onEnded={handleEnded}
		onTimeUpdate={handleTimeUpdate}
		onNextTrack={() => {
			if (next) playNext();
		}}
	/>

	{#if ended && next && !dismissed}
		<div class="upnext" role="dialog" aria-label="Up next" bind:this={dialogEl}>
			<p class="kicker">Up next</p>
			<h2>{next.title}</h2>
			{#if next.label}
				<p class="label">{next.label}</p>
			{/if}
			<div class="actions">
				<button type="button" class="play" onclick={playNext}>Play now</button>
				<button type="button" class="ghost" onclick={dismiss}>Dismiss</button>
			</div>
		</div>
	{/if}
</div>

<style>
	.watch {
		position: relative;
		width: 100%;
		height: 100%;
		display: flex;
		flex-direction: column;
		background: var(--player-bg);
		overflow: hidden;
	}

	.upnext {
		position: absolute;
		right: 1rem;
		bottom: 4.5rem;
		width: min(22rem, calc(100% - 2rem));
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 1rem 1.25rem;
		box-shadow: 0 12px 32px color-mix(in srgb, var(--player-bg) 45%, transparent);
		/* Above the shared player chrome (z-index 40) so its buttons are clickable. */
		z-index: 50;
	}

	.kicker {
		margin: 0 0 0.25rem;
		font-size: 0.75rem;
		letter-spacing: 0.08em;
		text-transform: uppercase;
		color: var(--text-muted);
	}

	.upnext h2 {
		margin: 0;
		font-size: 1rem;
	}

	.label {
		margin: 0.25rem 0 0;
		color: var(--text-muted);
		font-size: 0.875rem;
	}

	.actions {
		display: flex;
		gap: 0.6rem;
		margin-top: 0.9rem;
	}

	.play {
		background: var(--accent);
		color: var(--on-accent);
		font-weight: 600;
		border: 0;
		border-radius: var(--radius);
		padding: 0.5rem 1.1rem;
		cursor: pointer;
	}

	.ghost {
		background: var(--surface-raised);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 0.5rem 1.1rem;
		cursor: pointer;
		color: inherit;
	}
</style>
