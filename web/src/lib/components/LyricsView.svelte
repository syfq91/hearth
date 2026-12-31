<script lang="ts">
	/**
	 * Fullscreen lyrics over the mini dock. Opening this minimizes the full-page
	 * player instead of replacing it, so the dock stays visible and usable.
	 */
	import { tick } from 'svelte';
	import { ChevronDown, X } from '@lucide/svelte';
	import { player, seekCommit, stop } from '../player.svelte';
	import { playerUi, closeLyrics } from '../player/ui.svelte';
	import { activeLyricIndex } from '../player/lyrics';

	let overlay = $state<HTMLDivElement | null>(null);
	let closeButton = $state<HTMLButtonElement | null>(null);
	let lyricsList = $state<HTMLDivElement | null>(null);
	let previousFocus: HTMLElement | null = null;

	const activeLine = $derived(
		playerUi.lyrics?.synced
			? activeLyricIndex(playerUi.lyrics.lines, playerUi.currentTime)
			: -1
	);

	$effect(() => {
		if (!playerUi.lyricsOpen || !playerUi.lyrics?.synced || activeLine < 0) return;
		lyricsList
			?.querySelector(`[data-lyric-index="${activeLine}"]`)
			?.scrollIntoView({ block: 'center', behavior: 'smooth' });
	});

	$effect(() => {
		if (!playerUi.lyricsOpen) return;
		previousFocus =
			document.activeElement instanceof HTMLElement ? document.activeElement : null;
		void tick().then(() => {
			if (playerUi.lyricsOpen) closeButton?.focus();
		});
		return () => {
			if (previousFocus?.isConnected) previousFocus.focus();
			previousFocus = null;
		};
	});

	function handleKeydown(event: KeyboardEvent): void {
		if (!playerUi.lyricsOpen) return;
		if (event.key === 'Escape') {
			event.preventDefault();
			closeLyrics();
			return;
		}
		if (event.key !== 'Tab' || !overlay) return;
		const focusable = overlay.querySelectorAll<HTMLElement>(
			'button:not([disabled]), input:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])'
		);
		if (focusable.length === 0) return;
		const first = focusable[0];
		const last = focusable[focusable.length - 1];
		const active = document.activeElement;
		if (event.shiftKey && (active === first || !overlay.contains(active))) {
			event.preventDefault();
			last.focus();
		} else if (!event.shiftKey && (active === last || !overlay.contains(active))) {
			event.preventDefault();
			first.focus();
		}
	}
</script>

<svelte:window onkeydown={handleKeydown} />

{#if playerUi.lyricsOpen && player.track}
	<div
		class="lyrics-view"
		role="dialog"
		aria-modal="true"
		aria-label="Lyrics"
		bind:this={overlay}
	>
		<header class="topbar">
			<button
				type="button"
				class="icon-btn"
				bind:this={closeButton}
				onclick={closeLyrics}
				aria-label="Close lyrics"
				title="Close lyrics (Esc)"
			>
				<ChevronDown size={20} />
			</button>
			<span class="label">Lyrics</span>
			<button
				type="button"
				class="icon-btn close-player"
				onclick={stop}
				aria-label="Stop playback and close player"
				title="Stop playback and close player"
			>
				<X size={20} />
			</button>
		</header>

		<div class="content">
			{#if playerUi.lyrics?.synced}
				<div class="lyrics-list" bind:this={lyricsList}>
					{#each playerUi.lyrics.lines as line, index (`${line.time_seconds}:${index}`)}
						{#if line.text}
							<button
								type="button"
								class="lyric-line"
								class:active={index === activeLine}
								data-lyric-index={index}
								aria-current={index === activeLine || undefined}
								onclick={() => {
									if (line.time_seconds != null) seekCommit(line.time_seconds);
								}}
							>
								{line.text}
							</button>
						{:else}
							<div class="gap" data-lyric-index={index} aria-hidden="true"></div>
						{/if}
					{/each}
				</div>
			{:else if playerUi.lyrics}
				<p class="plain">
					{playerUi.lyrics.lines.map((line) => line.text).join('\n')}
				</p>
			{:else}
				<p class="empty">No lyrics available for this track.</p>
			{/if}
		</div>
	</div>
{/if}

<style>
	.lyrics-view {
		position: fixed;
		inset: 0;
		z-index: 45;
		overflow-y: auto;
		overscroll-behavior: contain;
		background: var(--bg);
	}

	.topbar {
		position: sticky;
		top: 0;
		z-index: 1;
		display: flex;
		align-items: center;
		gap: 0.75rem;
		padding: 0.75rem 1.5rem;
		background: var(--bg);
		border-bottom: 1px solid var(--border);
	}

	.icon-btn {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		flex: 0 0 auto;
		background: transparent;
		border: 1px solid transparent;
		border-radius: var(--radius);
		padding: 0.4rem;
		color: var(--text-muted);
		cursor: pointer;
	}

	.icon-btn:hover,
	.icon-btn:focus-visible {
		color: var(--accent);
	}

	.icon-btn:focus-visible {
		outline: 3px solid var(--focus);
		outline-offset: 2px;
	}

	.label {
		font-weight: 600;
		color: var(--text-muted);
		flex: 0 0 auto;
	}

	.close-player {
		margin-left: auto;
	}

	.content {
		max-width: 48rem;
		margin: 0 auto;
		padding: 2rem 1.5rem calc(9rem + env(safe-area-inset-bottom));
	}

	.lyrics-list {
		display: flex;
		flex-direction: column;
		gap: 0.35rem;
	}

	.lyric-line {
		background: transparent;
		border: 0;
		color: var(--text-muted);
		font: inherit;
		font-size: clamp(1.05rem, 2.4vw, 1.45rem);
		line-height: 1.6;
		text-align: center;
		padding: 0.35rem 0.5rem;
		border-radius: var(--radius);
		cursor: pointer;
		transition: color 0.15s ease;
	}

	.lyric-line:hover {
		color: var(--text);
	}

	.lyric-line.active {
		color: var(--accent);
		font-weight: 600;
	}

	.lyric-line:focus-visible {
		outline: 3px solid var(--focus);
		outline-offset: 2px;
	}

	.gap {
		height: 0.9rem;
	}

	.plain {
		white-space: pre-line;
		text-align: center;
		line-height: 1.9;
		font-size: 1.15rem;
		margin: 0;
	}

	.empty {
		text-align: center;
		color: var(--text-muted);
		margin: 3rem 0;
	}
</style>
