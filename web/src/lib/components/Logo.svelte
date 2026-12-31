<script lang="ts">
	interface Props {
		variant?: 'mark' | 'horizontal' | 'stacked';
		size?: number;
	}

	let { variant = 'horizontal', size = 40 }: Props = $props();
	const uid = $props.id();
</script>

<span
	class={["logo", { "stacked": variant === 'stacked' }]}

	style:--size="{size}px"
	role="img"
	aria-label="Senjya"
>
	<svg width={size} height={size} viewBox="0 0 240 240" aria-hidden="true">
		<defs>
			<linearGradient id="{uid}-k" x1="0" y1="0" x2="0" y2="1">
				<stop stop-color="#2E1F66" />
				<stop offset="1" stop-color="#8A2F6B" />
			</linearGradient>
			<linearGradient id="{uid}-s" gradientUnits="userSpaceOnUse" x1="0" y1="48" x2="0" y2="206">
				<stop stop-color="#FFD166" />
				<stop offset="1" stop-color="#FF5A5F" />
			</linearGradient>
		</defs>
		<rect width="240" height="240" rx="56" fill="url(#{uid}-k)" />
		<path d="M50,146A72,72 0 1 1 190,146Z" fill="url(#{uid}-s)" />
		<path
			d="M104,90L150,116L104,142Z"
			fill="#2E1F66"
			stroke="#2E1F66"
			stroke-width="10"
			stroke-linejoin="round"
		/>
		<path
			d="M52,164H188M76,184H164M102,204H138"
			stroke="url(#{uid}-s)"
			stroke-width="10"
			stroke-linecap="round"
			fill="none"
		/>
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
