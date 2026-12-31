/**
 * BlurHash canvas renderer using fast-blurhash.
 *
 * Renders a compact decoded BlurHash onto an HTMLCanvasElement with an
 * in-memory cache to eliminate redundant decodes during scrolling or re-renders.
 */
import type { Attachment } from 'svelte/attachments';
import { decodeBlurHash } from 'fast-blurhash';

export interface BlurhashParams {
	hash?: string | null;
	width?: number;
	height?: number;
}

const MAX_CACHE_ENTRIES = 500;
const pixelCache = new Map<string, Uint8ClampedArray>();

/** Decode a BlurHash into pixel data with memory caching. */
function decodeBlurhashPixels(
	hash: string,
	width = 32,
	height = 32
): Uint8ClampedArray | null {
	if (!hash) return null;
	const key = `${hash}:${width}x${height}`;
	const cached = pixelCache.get(key);
	if (cached) {
		// Refresh insertion order for true LRU eviction.
		pixelCache.delete(key);
		pixelCache.set(key, cached);
		return cached;
	}

	try {
		const pixels = decodeBlurHash(hash, width, height);
		if (pixelCache.size >= MAX_CACHE_ENTRIES) {
			const first = pixelCache.keys().next().value;
			if (first) pixelCache.delete(first);
		}
		pixelCache.set(key, pixels);
		return pixels;
	} catch {
		return null;
	}
}

/**
 * Svelte attachment factory to draw BlurHash pixels onto an HTMLCanvasElement.
 *
 * The attachment re-runs whenever reactive values read in the call expression
 * change, so no manual update hook is required.
 */
export function blurhash(params: BlurhashParams): Attachment<HTMLCanvasElement> {
	return (canvas) => {
		if (!params.hash) return;
		const width = params.width ?? 32;
		const height = params.height ?? 32;

		if (canvas.width !== width) canvas.width = width;
		if (canvas.height !== height) canvas.height = height;

		const ctx = canvas.getContext('2d');
		if (!ctx) return;

		const pixels = decodeBlurhashPixels(params.hash, width, height);
		if (!pixels) return;

		const imageData = ctx.createImageData(width, height);
		imageData.data.set(pixels);
		ctx.putImageData(imageData, 0, 0);
	};
}
