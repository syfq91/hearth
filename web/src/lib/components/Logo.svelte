<script lang="ts">
	interface Props {
		variant?: 'mark' | 'horizontal' | 'stacked';
		size?: number;
	}

	let { variant = 'horizontal', size = 40 }: Props = $props();
</script>

<span
	class={['logo', { stacked: variant === 'stacked' }]}
	style:--size="{size}px"
	role="img"
	aria-label="Senjya"
>
	<svg width={size} height={size} viewBox="0 0 240 240" aria-hidden="true">
		<rect width="240" height="240" rx="56" fill="#8E7299" />
		<g transform="translate(0 -13)">
			<path d="M50,146A72,72 0 1 1 190,146Z" fill="#FFE0A3" />
			<path
				d="M104,90L150,116L104,142Z"
				fill="#8E7299"
				stroke="#8E7299"
				stroke-width="10"
				stroke-linejoin="round"
			/>
			<path
				d="M52,164H188M76,184H164M102,204H138"
				stroke="#FFB3A7"
				stroke-width="10"
				stroke-linecap="round"
				fill="none"
			/>
		</g>
	</svg>
	{#if variant !== 'mark'}<span class="word" aria-hidden="true">senjya</span>{/if}
</span>

<style>
	.logo {
		display: inline-flex;
		align-items: center;
		gap: calc(var(--size) * 0.24);
	}

	.stacked {
		flex-direction: column;
		gap: calc(var(--size) * 0.15);
	}

	.word {
		font:
			600 calc(var(--size) * 0.72) / 1 Outfit,
			system-ui,
			sans-serif;
		letter-spacing: -0.01em;
		color: var(--text);
	}

	.stacked .word {
		font-size: calc(var(--size) * 0.36);
	}
</style>
