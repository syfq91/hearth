<script lang="ts">
	import type { Snippet } from 'svelte';

	interface Props {
		variant?: 'error' | 'success' | 'warning' | 'info';
		class?: string;
		children: Snippet;
	}

	let { variant = 'error', class: className = '', children }: Props = $props();

	const role = $derived(variant === 'error' ? 'alert' : 'status');
</script>

<div class={['hearth-banner', `hearth-banner-${variant}`, className]} {role}>
	{@render children()}
</div>

<style>
	.hearth-banner {
		display: flex;
		align-items: center;
		gap: 0.5rem;
		background: var(--surface);
		border: 1px solid var(--border);
		border-left: 3px solid var(--danger);
		border-radius: var(--radius);
		padding: 0.6rem 1rem;
		font-size: 0.9rem;
		color: var(--text);
		margin-bottom: 1rem;
	}

	.hearth-banner-error {
		border-left-color: var(--danger);
	}

	.hearth-banner-success {
		border-left-color: var(--success);
	}

	.hearth-banner-warning {
		border-left-color: var(--warning);
	}

	.hearth-banner-info {
		border-left-color: var(--info);
	}
</style>
