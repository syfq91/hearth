/**
 * Reading-progress sync for the EPUB/PDF/comic readers.
 *
 * Contract (docs/development/reader-integration.md §5): debounce `PUT /books/{id}/progress`
 * by 1500ms, and flush immediately on `visibilitychange`/`pagehide` using a
 * keepalive request so a closed tab still lands its last locator.
 */
import { api, getAccessToken } from '../api/client.ts';

const DEBOUNCE_MS = 1500;

export interface ProgressState {
	locator: string;
	percentage: number;
	completed?: boolean;
}

export class ProgressSync {
	#bookId: string;
	#timer: ReturnType<typeof setTimeout> | null = null;
	#pending: ProgressState | null = null;
	#inFlight: Promise<void> | null = null;
	#flushHandler = () => this.#flush(true);
	#deviceName: string;

	constructor(bookId: string) {
		this.#bookId = bookId;
		this.#deviceName = detectDevice();
		window.addEventListener('pagehide', this.#flushHandler);
		document.addEventListener('visibilitychange', this.#flushHandler);
	}

	/** Queue a locator; the request fires after the debounce window. */
	update(state: ProgressState): void {
		this.#pending = state;
		if (this.#timer) clearTimeout(this.#timer);
		this.#timer = setTimeout(() => this.#flush(false), DEBOUNCE_MS);
	}

	/**
	 * Flush any pending or in-flight progress update and wait for it to settle.
	 * Call before navigating away so the destination shelf sees the final state.
	 */
	async flush(): Promise<void> {
		const request = this.#flush(false);
		if (request) {
			await request;
		}
	}

	#flush(immediate: boolean): Promise<void> | null {
		const state = this.#pending;
		if (!state) return this.#inFlight;
		this.#pending = null;
		if (this.#timer) {
			clearTimeout(this.#timer);
			this.#timer = null;
		}
		const payload = {
			locator: state.locator,
			percentage: state.percentage,
			completed: state.completed ?? state.percentage >= 99,
			device_name: this.#deviceName
		};
		if (immediate) {
			// A closing page cannot await a request: use keepalive fetch so the
			// final locator still lands (sendBeacon cannot attach headers).
			// Token comes from the API client's in-memory holder, the single
			// source of truth also used by the normal (non-immediate) path.
			const token = getAccessToken();
			const headers: Record<string, string> = { 'Content-Type': 'application/json' };
			if (token) {
				headers.Authorization = `Bearer ${token}`;
			}
			void fetch(`/api/v1/books/${this.#bookId}/progress`, {
				method: 'PUT',
				headers,
				body: JSON.stringify(payload),
				keepalive: true
			}).catch(() => {});
			return this.#inFlight;
		}
		const current = api
			.put(`/books/${this.#bookId}/progress`, {
				body: payload
			})
			.then(() => {})
			.catch(() => {
				/* progress is best-effort */
			})
			.finally(() => {
				if (this.#inFlight === current) {
					this.#inFlight = null;
				}
			});
		this.#inFlight = current;
		return current;
	}

	dispose(): void {
		this.#flush(true);
		window.removeEventListener('pagehide', this.#flushHandler);
		document.removeEventListener('visibilitychange', this.#flushHandler);
	}
}

function detectDevice(): string {
	const ua = navigator.userAgent;
	if (/Tizen|SmartTV|NetCast|Web0S|WebOS/i.test(ua)) return 'TV';
	if (/iPad|Tablet/i.test(ua)) return 'Tablet';
	if (/Android/i.test(ua)) return 'Mobile';
	return 'Web';
}
