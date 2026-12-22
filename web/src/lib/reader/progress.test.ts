import { test } from 'node:test';
import assert from 'node:assert/strict';

function installBrowserStubs(): () => void {
	const prevWindow = (globalThis as Record<string, unknown>).window;
	const prevDocument = (globalThis as Record<string, unknown>).document;
	const prevNavigator = (globalThis as Record<string, unknown>).navigator;

	(globalThis as Record<string, unknown>).window = {
		addEventListener: () => {},
		removeEventListener: () => {},
		location: { origin: 'http://localhost' }
	};
	(globalThis as Record<string, unknown>).document = {
		addEventListener: () => {},
		removeEventListener: () => {}
	};
	if (prevNavigator === undefined) {
		Object.defineProperty(globalThis, 'navigator', {
			value: { userAgent: 'node-test' },
			configurable: true
		});
	}

	return () => {
		if (prevWindow === undefined) delete (globalThis as Record<string, unknown>).window;
		else (globalThis as Record<string, unknown>).window = prevWindow;
		if (prevDocument === undefined) delete (globalThis as Record<string, unknown>).document;
		else (globalThis as Record<string, unknown>).document = prevDocument;
		if (prevNavigator === undefined) delete (globalThis as Record<string, unknown>).navigator;
	};
}

test('ProgressSync.flush sends pending progress and waits for completion', async () => {
	const restoreBrowser = installBrowserStubs();
	const prevFetch = globalThis.fetch;

	let resolveFetch: (() => void) | undefined;
	const bodies: string[] = [];

	globalThis.fetch = (async (_url: string | URL | Request, init?: RequestInit) => {
		bodies.push(String(init?.body ?? ''));
		await new Promise<void>((resolve) => {
			resolveFetch = resolve;
		});
		return new Response(JSON.stringify({}), {
			status: 200,
			headers: { 'Content-Type': 'application/json' }
		});
	}) as typeof fetch;

	try {
		const { ProgressSync } = await import('./progress.ts');
		const sync = new ProgressSync('book-1');
		sync.update({ locator: 'page:10', percentage: 100 });

		let flushed = false;
		const flushPromise = sync.flush().then(() => {
			flushed = true;
		});

		await Promise.resolve();
		assert.equal(bodies.length, 1);
		assert.equal(flushed, false);

		const parsed = JSON.parse(bodies[0]) as { locator: string; percentage: number; completed: boolean };
		assert.equal(parsed.locator, 'page:10');
		assert.equal(parsed.percentage, 100);
		assert.equal(parsed.completed, true);

		assert.ok(resolveFetch);
		(resolveFetch as () => void)();
		await flushPromise;
		assert.equal(flushed, true);

		sync.dispose();
	} finally {
		globalThis.fetch = prevFetch;
		restoreBrowser();
	}
});
