import test, { type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import Hls from 'hls.js';
import { HlsAdapter, type HlsAdapterOptions } from './hls-adapter.ts';
import type { HlsEngine } from './hls-engine.ts';

if (typeof (globalThis as any).self === 'undefined') {
	(globalThis as any).self = globalThis;
}
if (!(globalThis as any).self.location) {
	(globalThis as any).self.location = { href: 'http://localhost/' };
}

interface FakeVideo {
	paused: boolean;
	currentTime: number;
	buffered: {
		length: number;
		start(index: number): number;
		end(index: number): number;
	};
	load(): void;
	play(): Promise<void>;
	pause(): void;
	addEventListener(): void;
	removeEventListener(): void;
	canPlayType(): string;
}

function makeVideo(playImpl?: () => Promise<void>): FakeVideo {
	const video = {
		paused: false,
		currentTime: 0,
		buffered: { length: 0, start: () => 0, end: () => 0 },
		canPlayType: () => '',
		addEventListener: () => {},
		removeEventListener: () => {},
		load: () => {
			video.paused = true;
		},
		play: playImpl ?? (() => {
			video.paused = false;
			return Promise.resolve();
		}),
		pause: () => {
			video.paused = true;
		}
	} as unknown as FakeVideo;
	return video;
}

function setup(t: TestContext): void {
	const originalWindow = (globalThis as { window?: unknown }).window;
	const originalFetch = globalThis.fetch;
	const originalSupported = Hls.isSupported;

	(globalThis as { window?: unknown }).window = { location: { origin: 'http://localhost' } };
	globalThis.fetch = async () =>
		new Response('{}', { status: 200, headers: { 'content-type': 'application/json' } });
	Hls.isSupported = () => true;

	t.after(() => {
		(globalThis as { window?: unknown }).window = originalWindow;
		globalThis.fetch = originalFetch;
		Hls.isSupported = originalSupported;
	});
}

function makeAdapter(
	video: FakeVideo,
	onPlayStateChange: (paused: boolean) => void
): { adapter: HlsAdapter; engines: FakeEngine[] } {
	const engines: FakeEngine[] = [];
	class TestAdapter extends HlsAdapter {
		protected override createEngine(): HlsEngine {
			const engine = new FakeEngine(video);
			engines.push(engine);
			return engine as unknown as HlsEngine;
		}
	}

	const options: HlsAdapterOptions = {
		url: 'http://localhost/stream.m3u8',
		sessionId: 'session_1',
		isRemux: true,
		callbacks: { onPlayStateChange }
	};
	const adapter = new TestAdapter(options);
	adapter.attach(video as unknown as HTMLVideoElement);
	return { adapter, engines };
}

class FakeEngine {
	private readonly video: FakeVideo;

	constructor(video: FakeVideo) {
		this.video = video;
	}

	destroy(): void {
		// hls.js detaches its MediaSource with video.load(), which sets
		// paused = true without firing a `pause` event.
		this.video.load();
	}

	setQualityLevel(): void {}
}

test('remux seek resumes playback and keeps the play/pause icon in sync', async (t) => {
	setup(t);
	const video = makeVideo();
	const states: boolean[] = [];
	const { adapter, engines } = makeAdapter(video, (paused) => states.push(paused));

	await adapter.seek(30);

	assert.equal(engines.length, 2);
	assert.equal(video.paused, false);
	assert.deepEqual(states, []);
});

test('remux seek reports paused when resuming playback fails', async (t) => {
	setup(t);
	const video = makeVideo(() => Promise.reject(new Error('autoplay blocked')));
	const states: boolean[] = [];
	const { adapter } = makeAdapter(video, (paused) => states.push(paused));

	await adapter.seek(30);
	// The play() rejection is handled in a later microtask.
	await new Promise((resolve) => setImmediate(resolve));

	assert.equal(video.paused, true);
	assert.deepEqual(states, [true]);
});

test('remux seek on a paused video keeps it paused and reports the state', async (t) => {
	setup(t);
	const video = makeVideo();
	video.paused = true;
	let playCalls = 0;
	video.play = () => {
		playCalls += 1;
		video.paused = false;
		return Promise.resolve();
	};
	const states: boolean[] = [];
	const { adapter } = makeAdapter(video, (paused) => states.push(paused));

	await adapter.seek(30);

	assert.equal(playCalls, 0);
	assert.equal(video.paused, true);
	assert.deepEqual(states, [true]);
});
