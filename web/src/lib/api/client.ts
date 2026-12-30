/**
 * Typed fetch layer for the Hearth API.
 *
 * - Same-origin `/api/v1` base URL (FastAPI serves the SPA at `/`).
 * - Bearer access token with proactive refresh: a 401 caused by an expired or
 *   revoked access token triggers a single-flight refresh and one retry.
 * - The server's unified error envelope (`{"error": {code, message, details}}`)
 *   is surfaced as {@link ApiError}.
 * - Refresh tokens rotate on every use (see docs/development/api.md §2.3), so the stored
 *   refresh token is replaced on each successful refresh.
 */
import type { MediaTokenResponse, TokenPair } from './types';

const BASE = '/api/v1';
const ACCESS_KEY = 'hearth.access';
const REFRESH_KEY = 'hearth.refresh';

// Short-lived GET cache with single-flight deduplication (§7.17.5).
const GET_CACHE_TTL_MS = 30_000;
const MAX_GET_CACHE_ENTRIES = 200;
interface CacheEntry {
	value: unknown;
	etag?: string;
	expiresAt: number;
}
const getCache = new Map<string, CacheEntry>();
const inFlight = new Map<string, Promise<unknown>>();

function setCacheEntry(key: string, entry: CacheEntry): void {
	if (getCache.has(key)) {
		getCache.delete(key);
	} else if (getCache.size >= MAX_GET_CACHE_ENTRIES) {
		const now = Date.now();
		for (const [k, v] of getCache) {
			if (v.expiresAt <= now) getCache.delete(k);
		}
		while (getCache.size >= MAX_GET_CACHE_ENTRIES) {
			const oldest = getCache.keys().next().value;
			if (oldest === undefined) break;
			getCache.delete(oldest);
		}
	}
	getCache.set(key, entry);
}

/** Drop cached API responses (called when the authenticated user changes). */
export function clearApiCache(): void {
	getCache.clear();
	inFlight.clear();
}

/** Error raised for any non-2xx API response. */
export class ApiError extends Error {
	readonly status: number;
	readonly code: string;
	readonly details: Record<string, unknown>;

	constructor(
		status: number,
		code: string,
		message: string,
		details: Record<string, unknown> = {}
	) {
		super(message);
		this.name = 'ApiError';
		this.status = status;
		this.code = code;
		this.details = details;
	}
}

type QueryValue = string | number | boolean | undefined | null;

export interface RequestOptions {
	query?: Record<string, QueryValue>;
	body?: unknown;
	/** Attach the bearer token and refresh on 401 (default true). */
	auth?: boolean;
	signal?: AbortSignal;
	headers?: Record<string, string>;
	/** Skip the short-lived GET cache (default false). */
	cache?: boolean;
}

let accessToken: string | null = null;
let refreshInFlight: Promise<boolean> | null = null;

/**
 * Where token writes go: `localStorage` when the login asked to be remembered,
 * `sessionStorage` otherwise so closing the browser ends the session.
 */
let persistentStorage = true;

function readFrom(storage: 'local' | 'session', key: string): string | null {
	try {
		const store = storage === 'local' ? localStorage : sessionStorage;
		return store.getItem(key);
	} catch {
		return null;
	}
}

function writeTo(storage: 'local' | 'session', key: string, value: string | null): void {
	try {
		const store = storage === 'local' ? localStorage : sessionStorage;
		if (value === null) {
			store.removeItem(key);
		} else {
			store.setItem(key, value);
		}
	} catch {
		/* storage unavailable (private mode): tokens stay in memory */
	}
}

function readStored(key: string): string | null {
	return readFrom('local', key) ?? readFrom('session', key);
}

function writeStored(key: string, value: string | null): void {
	const active = persistentStorage ? 'local' : 'session';
	const inactive = persistentStorage ? 'session' : 'local';
	writeTo(active, key, value);
	writeTo(inactive, key, null);
}

/**
 * Choose whether tokens survive the browser session (the login page's
 * "Remember me" control). Tokens already stored are dropped.
 */
export function setTokenPersistence(persistent: boolean): void {
	if (persistent === persistentStorage) return;
	persistentStorage = persistent;
	clearTokens();
}

/** Load the persisted access token into memory (call once at app start). */
export function hydrateTokens(): void {
	// A sessionStorage refresh token means the last login was not remembered.
	persistentStorage =
		readFrom('local', REFRESH_KEY) !== null || readFrom('session', REFRESH_KEY) === null;
	accessToken = readStored(ACCESS_KEY);
}

export function getAccessToken(): string | null {
	return accessToken;
}

export function getRefreshToken(): string | null {
	return readStored(REFRESH_KEY);
}

export function setAccessToken(token: string | null): void {
	if (accessToken !== token) clearApiCache();
	accessToken = token;
	writeStored(ACCESS_KEY, token);
}

function setRefreshToken(token: string | null): void {
	writeStored(REFRESH_KEY, token);
}

export function clearTokens(): void {
	setAccessToken(null);
	setRefreshToken(null);
}

/** Store a fresh token pair returned by login/setup/refresh. */
export function applyTokenPair(pair: TokenPair): void {
	setAccessToken(pair.access_token);
	setRefreshToken(pair.refresh_token);
}

/**
 * Exchange the stored refresh token for a new pair (single-flight).
 * Returns false when no refresh token exists or the exchange fails, in which
 * case any stored tokens are cleared.
 */
export async function ensureFreshTokens(): Promise<boolean> {
	if (refreshInFlight) return refreshInFlight;
	const refresh_token = getRefreshToken();
	if (!refresh_token) return false;
	refreshInFlight = (async () => {
		try {
			const response = await fetch(`${BASE}/auth/refresh`, {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ refresh_token })
			});
			if (!response.ok) {
				clearTokens();
				return false;
			}
			const pair = (await response.json()) as TokenPair;
			applyTokenPair(pair);
			return true;
		} catch {
			return false;
		} finally {
			refreshInFlight = null;
		}
	})();
	return refreshInFlight;
}

function buildUrl(path: string, query?: Record<string, QueryValue>): string {
	const url = new URL(BASE + path, window.location.origin);
	for (const [key, value] of Object.entries(query ?? {})) {
		if (value !== undefined && value !== null && value !== '') {
			url.searchParams.set(key, String(value));
		}
	}
	return url.pathname + url.search;
}

async function toApiError(response: Response): Promise<ApiError> {
	let code = 'http_error';
	let message = `Request failed with status ${response.status}`;
	let details: Record<string, unknown> = {};
	try {
		const data = (await response.json()) as {
			error?: { code?: unknown; message?: unknown; details?: unknown };
		};
		const envelope = data?.error;
		if (envelope && typeof envelope === 'object') {
			if (typeof envelope.code === 'string') code = envelope.code;
			if (typeof envelope.message === 'string') message = envelope.message;
			if (envelope.details && typeof envelope.details === 'object') {
				details = envelope.details as Record<string, unknown>;
			}
		}
	} catch {
		/* non-JSON body (proxy error page etc.) */
	}
	return new ApiError(response.status, code, message, details);
}

async function doFetch(method: string, url: string, opts: RequestOptions): Promise<Response> {
	const headers: Record<string, string> = { ...(opts.headers ?? {}) };
	const hasBody = opts.body !== undefined;
	const isBinary =
		typeof Blob !== 'undefined' && opts.body instanceof Blob;
	if (hasBody && !isBinary && !headers['Content-Type']) {
		headers['Content-Type'] = 'application/json';
	}
	if (opts.auth !== false && accessToken) {
		headers['Authorization'] = `Bearer ${accessToken}`;
	}
	return fetch(url, {
		method,
		headers,
		body: hasBody ? (isBinary ? (opts.body as Blob) : JSON.stringify(opts.body)) : undefined,
		signal: opts.signal
	});
}

/** Perform a typed API request against `/api/v1`. */
function request<T>(method: string, path: string, opts: RequestOptions = {}): Promise<T> {
	const url = buildUrl(path, opts.query);
	// Aborted requests are never shared: one caller's signal must not cancel
	// another caller's request.
	const cacheable = method === 'GET' && opts.cache !== false && !opts.signal;

	if (cacheable) {
		const cached = getCache.get(url);
		if (cached && cached.expiresAt > Date.now()) {
			// Refresh insertion order for LRU eviction.
			getCache.delete(url);
			getCache.set(url, cached);
			return Promise.resolve(cached.value as T);
		}
		const pending = inFlight.get(url);
		if (pending) return pending as Promise<T>;
	}

	const promise = (async (): Promise<T> => {
		const headers: Record<string, string> = { ...(opts.headers ?? {}) };
		const cached = cacheable ? getCache.get(url) : undefined;
		// The unexpired case returned above, so an entry here is expired: send
		// its ETag so the server can answer 304 and we can reuse the body.
		if (cached?.etag) {
			headers['If-None-Match'] = cached.etag;
		}
		const fetchOpts: RequestOptions = { ...opts, headers };
		let response = await doFetch(method, url, fetchOpts);

		if (response.status === 304 && cached) {
			cached.expiresAt = Date.now() + GET_CACHE_TTL_MS;
			return cached.value as T;
		}
		if (response.status === 401 && opts.auth !== false) {
			const error = await toApiError(response);
			if (error.code === 'invalid_token' || error.code === 'token_revoked') {
				if (!(await ensureFreshTokens())) throw error;
				response = await doFetch(method, url, fetchOpts);
			} else {
				throw error;
			}
		}
		if (!response.ok) throw await toApiError(response);
		if (response.status === 204) return undefined as T;

		const value = (await response.json()) as T;
		if (cacheable) {
			setCacheEntry(url, {
				value,
				etag: response.headers.get('etag') ?? undefined,
				expiresAt: Date.now() + GET_CACHE_TTL_MS
			});
		}
		return value;
	})();

	if (cacheable) {
		inFlight.set(url, promise);
		// Callers handle the rejection (e.g. the watch loader's next-up call).
		// finally() creates a second promise, so swallow it to avoid an
		// unhandled rejection for every failed cacheable GET.
		void promise
			.finally(() => {
				if (inFlight.get(url) === promise) inFlight.delete(url);
			})
			.catch(() => {});
	}
	return promise;
}

/** Verb helpers with the response type supplied by the caller. */
export const api = {
	get: <T>(path: string, opts?: RequestOptions): Promise<T> => request<T>('GET', path, opts),
	post: <T>(path: string, opts?: RequestOptions): Promise<T> => request<T>('POST', path, opts),
	put: <T>(path: string, opts?: RequestOptions): Promise<T> => request<T>('PUT', path, opts),
	patch: <T>(path: string, opts?: RequestOptions): Promise<T> => request<T>('PATCH', path, opts),
	del: <T>(path: string, opts?: RequestOptions): Promise<T> => request<T>('DELETE', path, opts)
};

export interface ServerEvent {
	event: string;
	data: string;
}

/**
 * Open an authenticated Server-Sent Events stream.
 *
 * `EventSource` cannot attach the bearer token, and access tokens must not go
 * in query strings (ADR 014), so the stream is read from a normal fetch
 * response. The caller owns reconnection and passes an abort signal for
 * cleanup.
 */
export async function streamEvents(
	path: string,
	onEvent: (event: ServerEvent) => void,
	signal: AbortSignal
): Promise<void> {
	const url = buildUrl(path);
	const headers: Record<string, string> = { Accept: 'text/event-stream' };
	if (accessToken) headers['Authorization'] = `Bearer ${accessToken}`;

	const response = await fetch(url, { headers, signal });
	if (!response.ok) throw await toApiError(response);
	if (!response.body) {
		throw new ApiError(502, 'stream_unavailable', 'Event stream unavailable');
	}

	const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
	let buffer = '';
	let event = 'message';
	let data: string[] = [];
	try {
		while (true) {
			const { value, done } = await reader.read();
			if (done) break;
			buffer += value;

			let newline: number;
			while ((newline = buffer.indexOf('\n')) !== -1) {
				let line = buffer.slice(0, newline);
				buffer = buffer.slice(newline + 1);
				if (line.endsWith('\r')) line = line.slice(0, -1);

				if (line === '') {
					if (data.length > 0) onEvent({ event, data: data.join('\n') });
					event = 'message';
					data = [];
					continue;
				}
				if (line.startsWith(':')) continue;

				const colon = line.indexOf(':');
				const field = colon === -1 ? line : line.slice(0, colon);
				let fieldValue = colon === -1 ? '' : line.slice(colon + 1);
				if (fieldValue.startsWith(' ')) fieldValue = fieldValue.slice(1);
				if (field === 'event') event = fieldValue;
				else if (field === 'data') data.push(fieldValue);
			}
		}
	} finally {
		reader.releaseLock();
	}
}

/** Mint a media token for `<video>`/`<img>`/`<audio>` query strings. */
export async function mintMediaToken(itemId?: string | null): Promise<MediaTokenResponse> {
	return api.post<MediaTokenResponse>('/auth/media-tokens', {
		body: { item_id: itemId ?? null }
	});
}
