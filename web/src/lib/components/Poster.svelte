<script lang="ts">
	import { withMediaToken, withMediaTokenSync } from '../media-token.svelte';
	import { blurhash } from '../blurhash';
	import type { S } from '../api/types';

	interface Props {
		image: S['ImageResponse'] | null | undefined;
		/** Width in CSS pixels; drives the API variant width. */
		width?: number;
		alt: string;
		/** CSS aspect ratio for the placeholder box (e.g. `2 / 3`). */
		aspect?: string;
		/** First visible card: load eagerly with high fetch priority. */
		priority?: boolean;
	}

	let { image, width = 300, alt, aspect = '2 / 3', priority = false }: Props = $props();

	let src = $state<string | null>(null);
	let loaded = $state(false);

	const isWide = $derived.by(() => {
		const parts = aspect.split('/').map((s) => parseFloat(s.trim()));
		return parts.length === 2 && parts[0] > 0 && parts[1] > 0 && parts[0] / parts[1] >= 1.2;
	});

	const placeholderSrc = $derived(isWide ? '/placeholders/thumbnail.svg' : '/placeholders/poster.svg');

	const dimensions = $derived.by(() => {
		let ratio = 2 / 3;
		if (image?.width && image?.height && image.width > 0 && image.height > 0) {
			ratio = image.width / image.height;
		} else if (aspect) {
			const parts = aspect.split('/').map((s) => parseFloat(s.trim()));
			if (parts.length === 2 && parts[0] > 0 && parts[1] > 0) {
				ratio = parts[0] / parts[1];
			}
		}

		if (ratio >= 1) {
			return { width: 32, height: Math.max(16, Math.round(32 / ratio)) };
		}
		return { width: Math.max(16, Math.round(48 * ratio)), height: 48 };
	});

	$effect(() => {
		loaded = false;
		if (!image) {
			src = null;
			return;
		}
		const syncSrc = withMediaTokenSync(image.url, { width });
		if (syncSrc) {
			src = syncSrc;
			return;
		}
		let cancelled = false;
		void withMediaToken(image.url, { width }).then((resolved) => {
			if (!cancelled) src = resolved;
		});
		return () => {
			cancelled = true;
		};
	});

	function initImg(el: HTMLImageElement) {
		if (el.complete && el.naturalWidth > 0) {
			loaded = true;
		}
	}
</script>

<div class="poster" style:aspect-ratio={aspect}>
	{#if !loaded}
		{#if image?.blurhash}
			<canvas
				{@attach blurhash({
					hash: image.blurhash,
					width: dimensions.width,
					height: dimensions.height
				})}
				class="placeholder-canvas"
				aria-hidden="true"
			></canvas>
		{:else}
			<img class="placeholder" src={placeholderSrc} alt="" aria-hidden="true" />
		{/if}
	{/if}

	{#if src}
		<img
			class={{ "loaded": loaded }} {src}
			{alt}
			loading={priority ? 'eager' : 'lazy'}
			fetchpriority={priority ? 'high' : 'auto'}
			decoding="async"
			onload={() => (loaded = true)}
			{@attach initImg}
		/>
	{/if}
</div>

<style>
	.poster {
		position: relative;
		width: 100%;
		border-radius: var(--radius);
		overflow: hidden;
		background: var(--surface-raised);
	}

	.placeholder-canvas,
	.placeholder {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
		object-fit: cover;
	}

	.placeholder-canvas {
		image-rendering: auto;
	}

	.placeholder {
		background: linear-gradient(135deg, var(--surface-raised), var(--surface));
	}

	.poster img {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
		object-fit: cover;
		opacity: 0;
		transition: opacity 0.25s ease-in-out;
	}

	.poster img.loaded {
		opacity: 1;
	}
</style>
