<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { HTMLButtonAttributes } from 'svelte/elements';

	interface Props extends HTMLButtonAttributes {
		variant?: 'primary' | 'ghost' | 'danger';
		size?: 'md' | 'sm';
		children: Snippet;
	}

	let {
		variant = 'ghost',
		size = 'md',
		type = 'button',
		class: className = '',
		children,
		...rest
	}: Props = $props();
</script>

<button
	{type}
	class={['hearth-btn', `hearth-btn-${variant}`, `hearth-btn-${size}`, className]}
	{...rest}
>
	{@render children()}
</button>

<style>
	.hearth-btn {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		gap: 0.4rem;
		border-radius: var(--radius);
		font-weight: 500;
		cursor: pointer;
		transition:
			background-color 0.15s ease,
			border-color 0.15s ease,
			filter 0.15s ease,
			color 0.15s ease;
	}

	.hearth-btn-md {
		padding: 0.5rem 1.1rem;
		font-size: 0.9rem;
	}

	.hearth-btn-sm {
		padding: 0.35rem 0.85rem;
		font-size: 0.85rem;
	}

	.hearth-btn-primary {
		background: var(--accent);
		color: var(--accent-contrast);
		border: 1px solid transparent;
		font-weight: 600;
	}

	.hearth-btn-primary:hover:not(:disabled) {
		filter: brightness(1.06);
	}

	.hearth-btn-ghost {
		background: var(--surface-2);
		color: var(--text);
		border: 1px solid var(--border);
	}

	.hearth-btn-ghost:hover:not(:disabled) {
		background: var(--surface);
		border-color: var(--border-control);
	}

	.hearth-btn-danger {
		background: transparent;
		color: var(--danger);
		border: 1px solid var(--border);
	}

	.hearth-btn-danger:hover:not(:disabled) {
		background: color-mix(in srgb, var(--danger) 12%, transparent);
		border-color: color-mix(in srgb, var(--danger) 50%, var(--border));
	}

	.hearth-btn:disabled {
		opacity: 0.5;
		cursor: not-allowed;
	}
</style>
