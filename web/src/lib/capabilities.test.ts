import test from 'node:test';
import assert from 'node:assert';
import {
	detectBrowserCapabilities,
	getCapabilitiesWithBurnInFallback,
	clearCapabilitiesCache,
	normalizeVideoCodec,
	suppressVideoCodec
} from './capabilities.ts';

test('detectBrowserCapabilities emits H.264-only profile when MediaSource only supports H.264', () => {
	clearCapabilitiesCache();

	// Mock window.MediaSource
	const origWindow = (globalThis as any).window;
	(globalThis as any).window = {
		MediaSource: {
			isTypeSupported: (type: string) => {
				const t = type.toLowerCase();
				if (t.includes('avc1') || t.includes('mp4a.40.2') || t === 'video/mp4') {
					return true;
				}
				return false;
			}
		}
	};

	try {
		const caps = detectBrowserCapabilities();
		assert.ok(caps.video_codecs && caps.video_codecs.includes('h264'), 'Should include h264');
		assert.strictEqual(caps.video_codecs?.includes('hevc'), false, 'Should not include hevc');
		assert.strictEqual(caps.video_codecs?.includes('vp9'), false, 'Should not include vp9');
		assert.strictEqual(caps.video_codecs?.includes('av1'), false, 'Should not include av1');
		assert.ok(caps.audio_codecs && caps.audio_codecs.includes('aac'), 'Should include aac');
		assert.deepStrictEqual(caps.video_transcode_codecs, ['h264']);
		assert.deepStrictEqual(caps.audio_transcode_codecs, ['aac']);
		assert.strictEqual(caps.transcode_targets?.length, 1);
		assert.strictEqual(caps.transcode_targets?.[0].container, 'mp4');
	} finally {
		(globalThis as any).window = origWindow;
		clearCapabilitiesCache();
	}
});

test('detectBrowserCapabilities emits H.264+HEVC profile when MediaSource supports both', () => {
	clearCapabilitiesCache();

	const origWindow = (globalThis as any).window;
	(globalThis as any).window = {
		MediaSource: {
			isTypeSupported: (type: string) => {
				const t = type.toLowerCase();
				if (
					t.includes('avc1') ||
					t.includes('hvc1') ||
					t.includes('hev1') ||
					t.includes('mp4a.40.2') ||
					t === 'video/mp4'
				) {
					return true;
				}
				return false;
			}
		}
	};

	try {
		const caps = detectBrowserCapabilities();
		assert.ok(caps.video_codecs && caps.video_codecs.includes('h264'), 'Should include h264');
		assert.ok(caps.video_codecs && caps.video_codecs.includes('hevc'), 'Should include hevc');
		assert.ok(caps.video_profiles && caps.video_profiles.includes('main 10'), 'Should include main 10 for HEVC');
		assert.strictEqual(caps.video_codecs?.includes('vp9'), false, 'Should not include vp9');
	} finally {
		(globalThis as any).window = origWindow;
		clearCapabilitiesCache();
	}
});

test('detectBrowserCapabilities guards against missing MediaSource (e.g. iOS Safari)', () => {
	clearCapabilitiesCache();

	const origWindow = (globalThis as any).window;
	const origDocument = (globalThis as any).document;

	// No MediaSource on window
	(globalThis as any).window = {};
	(globalThis as any).document = {
		createElement: (tag: string) => {
			if (tag === 'video') {
				return {
					canPlayType: (type: string) => {
						const t = type.toLowerCase();
						if (t.includes('application/vnd.apple.mpegurl')) return 'probably';
						if (t.includes('avc1') || t.includes('mp4a.40.2') || t === 'video/mp4') return 'probably';
						return '';
					}
				};
			}
			return {};
		}
	};

	try {
		const caps = detectBrowserCapabilities();
		assert.ok(caps.video_codecs && caps.video_codecs.includes('h264'), 'Should include h264');
		assert.strictEqual(caps.video_codecs?.includes('hevc'), false, 'Should not include hevc');
	} finally {
		(globalThis as any).window = origWindow;
		(globalThis as any).document = origDocument;
		clearCapabilitiesCache();
	}
});

test('detectBrowserCapabilities refreshes the cache when the display changes', () => {
	clearCapabilitiesCache();
	const origWindow = (globalThis as any).window;
	const captured: { onChange?: () => void } = {};
	(globalThis as any).window = {
		MediaSource: { isTypeSupported: () => true },
		matchMedia: () => ({
			addEventListener: (_type: string, listener: () => void) => {
				captured.onChange = listener;
			}
		}),
		addEventListener: () => undefined
	};

	try {
		const first = detectBrowserCapabilities();
		assert.strictEqual(detectBrowserCapabilities(), first, 'cached within the page session');
		assert.ok(captured.onChange, 'display change listener installed');
		captured.onChange!();
		assert.notStrictEqual(detectBrowserCapabilities(), first, 'cache invalidated on display change');
	} finally {
		(globalThis as any).window = origWindow;
		clearCapabilitiesCache();
	}
});

test('detectBrowserCapabilities caches result per page load', () => {
	clearCapabilitiesCache();

	let callCount = 0;
	const origWindow = (globalThis as any).window;
	(globalThis as any).window = {
		MediaSource: {
			isTypeSupported: (_type: string) => {
				callCount++;
				return true;
			}
		}
	};

	try {
		const caps1 = detectBrowserCapabilities();
		const countAfterFirst = callCount;
		assert.ok(countAfterFirst > 0, 'Should probe on first call');

		const caps2 = detectBrowserCapabilities();
		assert.strictEqual(callCount, countAfterFirst, 'Second call must use cached result without re-probing');
		assert.strictEqual(caps1, caps2, 'Cached instance should be returned');
	} finally {
		(globalThis as any).window = origWindow;
		clearCapabilitiesCache();
	}
});

test('normalizeVideoCodec canonicalizes browser and probe aliases', () => {
	assert.strictEqual(normalizeVideoCodec('hvc1'), 'hevc');
	assert.strictEqual(normalizeVideoCodec('HEV1'), 'hevc');
	assert.strictEqual(normalizeVideoCodec('h265'), 'hevc');
	assert.strictEqual(normalizeVideoCodec('hevc'), 'hevc');
	assert.strictEqual(normalizeVideoCodec('avc1'), 'h264');
	assert.strictEqual(normalizeVideoCodec('av01'), 'av1');
	assert.strictEqual(normalizeVideoCodec('vp9'), 'vp9');
});

test('suppressVideoCodec drops a codec from pass-through, encoder prefs and targets', () => {
	clearCapabilitiesCache();

	const origWindow = (globalThis as any).window;
	(globalThis as any).window = {
		MediaSource: {
			isTypeSupported: (type: string) => {
				const t = type.toLowerCase();
				return t.includes('avc1') || t.includes('hvc1') || t.includes('mp4a.40.2') || t === 'video/mp4';
			}
		}
	};

	try {
		const caps = detectBrowserCapabilities();
		assert.deepStrictEqual(caps.video_codecs, ['h264', 'hevc']);
		assert.deepStrictEqual(caps.video_transcode_codecs, ['h264', 'hevc']);
		assert.deepStrictEqual(caps.transcode_targets?.[0].video_codecs, ['h264', 'hevc']);

		// A failed decode reports the probe name; the alias still matches.
		assert.strictEqual(suppressVideoCodec('hvc1'), true);
		assert.deepStrictEqual(caps.video_codecs, ['h264']);
		assert.deepStrictEqual(caps.video_transcode_codecs, ['h264']);
		assert.deepStrictEqual(caps.transcode_targets?.[0].video_codecs, ['h264']);

		// Suppressing again reports no change so the controller cannot loop.
		assert.strictEqual(suppressVideoCodec('hevc'), false);
	} finally {
		(globalThis as any).window = origWindow;
		clearCapabilitiesCache();
	}
});

test('detectBrowserCapabilities emits rich subtitle profiles and fallback generator works', () => {
	clearCapabilitiesCache();
	const origWindow = (globalThis as any).window;
	(globalThis as any).window = {
		MediaSource: {
			isTypeSupported: () => true
		}
	};

	try {
		const caps = detectBrowserCapabilities();
		assert.deepStrictEqual(caps.subtitle_formats, ['vtt', 'ass', 'ssa']);
		assert.deepStrictEqual(caps.subtitle_profiles, [
			{ format: 'vtt', method: 'external' },
			{ format: 'ass', method: 'external' },
			{ format: 'ssa', method: 'external' }
		]);

		const fallback = getCapabilitiesWithBurnInFallback();
		assert.deepStrictEqual(fallback.subtitle_profiles, [
			{ format: 'vtt', method: 'external' },
			{ format: 'ass', method: 'encode' },
			{ format: 'ssa', method: 'encode' }
		]);
	} finally {
		(globalThis as any).window = origWindow;
		clearCapabilitiesCache();
	}
});
