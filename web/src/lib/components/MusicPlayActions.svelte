<script lang="ts">
	import { Shuffle } from '@lucide/svelte';
	import type { Snippet } from 'svelte';

	let {
		playLabel = 'Play',
		shuffleLabel = 'Shuffle',
		disabled = false,
		onPlay,
		onShuffle,
		extra
	}: {
		playLabel?: string;
		shuffleLabel?: string;
		disabled?: boolean;
		onPlay: () => void;
		onShuffle: () => void;
		extra?: Snippet;
	} = $props();
</script>

<div class="actions">
	<button type="button" class="play" onclick={onPlay} {disabled}>
		{playLabel}
	</button>
	<button
		type="button"
		class="ghost icon"
		onclick={onShuffle}
		{disabled}
		aria-label={shuffleLabel}
		title={shuffleLabel}
	>
		<Shuffle size={18} />
	</button>
	{#if extra}
		{@render extra()}
	{/if}
</div>

<style>
	.actions {
		display: flex;
		align-items: center;
		gap: 0.5rem;
	}

	.play {
		background: var(--accent);
		color: var(--accent-contrast);
		font-weight: 600;
		border: 0;
		border-radius: var(--radius);
		padding: 0.6rem 1.5rem;
		cursor: pointer;
	}

	.play:hover:not(:disabled) {
		filter: brightness(1.05);
	}

	.play:disabled {
		opacity: 0.6;
		cursor: default;
	}

	.ghost.icon {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		min-width: 2.5rem;
		height: 2.55rem;
		padding: 0.6rem;
		background: var(--surface-2);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		color: inherit;
		cursor: pointer;
	}

	.ghost.icon:hover:not(:disabled) {
		background: var(--surface);
		color: var(--accent);
		border-color: var(--accent);
	}

	.ghost.icon:disabled {
		opacity: 0.6;
		cursor: default;
	}
</style>
