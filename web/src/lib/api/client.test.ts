import assert from 'node:assert/strict';
import test, { type TestContext } from 'node:test';

import {
	api,
	applyTokenPair,
	clearApiCache,
	getAccessToken,
	getRefreshToken,
	hydrateTokens,
	setAccessToken,
	setTokenPersistence
} from './client.ts';
import type { TokenPair } from './types';

interface FetchCall {
	url: string;
	init?: RequestInit;
}

function setup(t: TestContext, handler: (call: FetchCall) => Response): FetchCall[] {
	const calls: FetchCall[] = [];
	const originalWindow = (globalThis as { window?: unknown }).window;
	const originalFetch = globalThis.fetch;

	(globalThis as { window?: unknown }).window = { location: { origin: 'http://localhost' } };
	globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
		const call = { url: String(input), init };
		calls.push(call);
		return handler(call);
	};
	clearApiCache();
	setAccessToken(null);

	t.after(() => {
		(globalThis as { window?: unknown }).window = originalWindow;
		globalThis.fetch = originalFetch;
		clearApiCache();
	});
	return calls;
}

function jsonResponse(body: unknown, headers: Record<string, string> = {}): Response {
	return new Response(JSON.stringify(body), {
		status: 200,
		headers: { 'content-type': 'application/json', ...headers }
	});
}

class MemoryStorage implements Storage {
	private readonly data = new Map<string, string>();

	get length(): number {
		return this.data.size;
	}

	clear(): void {
		this.data.clear();
	}

	getItem(key: string): string | null {
		return this.data.get(key) ?? null;
	}

	key(index: number): string | null {
		return [...this.data.keys()][index] ?? null;
	}

	removeItem(key: string): void {
		this.data.delete(key);
	}

	setItem(key: string, value: string): void {
		this.data.set(key, String(value));
	}
}

function setupStorage(t: TestContext): { local: Storage; session: Storage } {
	const scope = globalThis as { localStorage?: Storage; sessionStorage?: Storage };
	const originalLocal = scope.localStorage;
	const originalSession = scope.sessionStorage;
	const local = new MemoryStorage();
	const session = new MemoryStorage();
	scope.localStorage = local;
	scope.sessionStorage = session;
	t.after(() => {
		setTokenPersistence(true);
		scope.localStorage = originalLocal;
		scope.sessionStorage = originalSession;
	});
	return { local, session };
}

function pair(access: string, refresh: string): TokenPair {
	return {
		access_token: access,
		refresh_token: refresh,
		token_type: 'bearer',
		expires_in: 900,
		refresh_expires_in: 3600
	};
}

test('a remembered login persists tokens in localStorage', (t) => {
	const { local, session } = setupStorage(t);
	setTokenPersistence(true);

	applyTokenPair(pair('access', 'refresh'));

	assert.equal(local.getItem('hearth.access'), 'access');
	assert.equal(local.getItem('hearth.refresh'), 'refresh');
	assert.equal(session.getItem('hearth.access'), null);
	assert.equal(session.getItem('hearth.refresh'), null);
});

test('an unremembered login keeps tokens in sessionStorage only', (t) => {
	const { local, session } = setupStorage(t);
	setTokenPersistence(true);
	applyTokenPair(pair('old-access', 'old-refresh'));

	setTokenPersistence(false);
	applyTokenPair(pair('access', 'refresh'));

	assert.equal(local.getItem('hearth.access'), null);
	assert.equal(local.getItem('hearth.refresh'), null);
	assert.equal(session.getItem('hearth.access'), 'access');
	assert.equal(session.getItem('hearth.refresh'), 'refresh');
});

test('hydrateTokens restores session-only storage', (t) => {
	const { local, session } = setupStorage(t);
	session.setItem('hearth.access', 'session-access');
	session.setItem('hearth.refresh', 'session-refresh');

	hydrateTokens();
	assert.equal(getAccessToken(), 'session-access');
	assert.equal(getRefreshToken(), 'session-refresh');

	applyTokenPair(pair('rotated-access', 'rotated-refresh'));

	assert.equal(session.getItem('hearth.access'), 'rotated-access');
	assert.equal(session.getItem('hearth.refresh'), 'rotated-refresh');
	assert.equal(local.getItem('hearth.refresh'), null);
});

test('sequential GETs reuse the cached response', async (t) => {
	const calls = setup(t, () => jsonResponse({ value: 1 }));

	const first = await api.get<{ value: number }>('/items');
	const second = await api.get<{ value: number }>('/items');

	assert.deepEqual(first, second);
	assert.equal(calls.length, 1);
});

test('concurrent identical GETs share one in-flight request', async (t) => {
	const calls = setup(t, () => jsonResponse({ value: 2 }));

	const [first, second] = await Promise.all([
		api.get<{ value: number }>('/items'),
		api.get<{ value: number }>('/items')
	]);

	assert.deepEqual(first, { value: 2 });
	assert.deepEqual(second, { value: 2 });
	assert.equal(calls.length, 1);
});

test('cache: false bypasses the GET cache', async (t) => {
	const calls = setup(t, () => jsonResponse({ value: 3 }));

	await api.get('/items', { cache: false });
	await api.get('/items', { cache: false });

	assert.equal(calls.length, 2);
});

test('changing the access token drops cached responses', async (t) => {
	const calls = setup(t, () => jsonResponse({ value: 4 }));

	await api.get('/items');
	setAccessToken('new-token');
	await api.get('/items');

	assert.equal(calls.length, 2);
	const headers = calls[1].init?.headers as Record<string, string> | undefined;
	assert.equal(headers?.['Authorization'], 'Bearer new-token');
});

test('expired cache entry sends If-None-Match and reuses the body on 304', async (t) => {
	let now = 1_000_000;
	t.mock.method(Date, 'now', () => now);
	const calls = setup(t, (call) => {
		const headers = call.init?.headers as Record<string, string> | undefined;
		if (headers?.['If-None-Match'] === '"v1"') {
			return new Response(null, { status: 304 });
		}
		return jsonResponse({ value: 'fresh' }, { ETag: '"v1"' });
	});

	assert.deepEqual(await api.get<{ value: string }>('/items'), { value: 'fresh' });
	// Let the 30s cache entry expire.
	now += 31_000;
	assert.deepEqual(await api.get<{ value: string }>('/items'), { value: 'fresh' });

	assert.equal(calls.length, 2);
	const secondHeaders = calls[1].init?.headers as Record<string, string> | undefined;
	assert.equal(secondHeaders?.['If-None-Match'], '"v1"');
});

test('a failed cached GET rejects for the caller without an unhandled rejection', async (t) => {
	setup(t, () => new Response(JSON.stringify({ error: { code: 'series_not_found' } }), { status: 404 }));

	await assert.rejects(() => api.get('/series/movie/next-up'), (error: Error) => {
		assert.equal((error as { code?: string }).code, 'series_not_found');
		return true;
	});
});

test('GET cache caps size and evicts oldest entries', async (t) => {
	const calls = setup(t, (call) => jsonResponse({ url: call.url }));

	for (let i = 0; i < 201; i++) {
		await api.get(`/items/${i}`);
	}
	assert.equal(calls.length, 201);

	// Oldest entry (/items/0) should be evicted; requesting it refetches.
	await api.get('/items/0');
	assert.equal(calls.length, 202);

	// Most recent entry (/items/200) should still be cached.
	await api.get('/items/200');
	assert.equal(calls.length, 202);
});
