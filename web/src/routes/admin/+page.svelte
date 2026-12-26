<script lang="ts">
	import {
		ApiError,
		api,
		ensureFreshTokens,
		getAccessToken,
		streamEvents,
		type ServerEvent
	} from '../../lib/api/client';
	import type { ActiveSessionResponse } from '../../lib/api/types';
	import ActiveSessionCard from '../../lib/components/ActiveSessionCard.svelte';
	import { invalidateAll } from '$app/navigation';
	import { RefreshCw } from '@lucide/svelte';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	let scanningAll = $state(false);
	let actionMessage = $state<string | null>(null);
	let actionError = $state<string | null>(null);

	let activeSessions = $state<ActiveSessionResponse[]>([]);

	$effect(() => {
		activeSessions = data.activeSessions ?? [];
	});

	$effect(() => {
		const token = getAccessToken();
		if (!token) return;

		const controller = new AbortController();
		let cancelled = false;

		const handleUpsert = (raw: string) => {
			try {
				const payload = JSON.parse(raw) as Partial<ActiveSessionResponse> & {
					session_key?: string;
				};
				if (!payload.session_key || !payload.item_id || !payload.user_id) return;
				const next: ActiveSessionResponse = {
					session_key: payload.session_key,
					user_id: payload.user_id,
					username: payload.username ?? 'user',
					item_id: payload.item_id,
					library_id: payload.library_id ?? '',
					item_type: payload.item_type ?? 'movie',
					title: payload.title ?? 'Unknown',
					subtitle: payload.subtitle ?? null,
					image_id: payload.image_id ?? null,
					position_ms: payload.position_ms ?? 0,
					duration_ms: payload.duration_ms ?? null,
					state: payload.state === 'paused' ? 'paused' : 'playing',
					play_method: payload.play_method ?? 'direct_play',
					device_id: payload.device_id ?? 'default',
					device_name: payload.device_name ?? 'Unknown Device',
					client_name: payload.client_name ?? 'Web Client',
					started_at: payload.started_at ?? new Date().toISOString(),
					last_activity_at: payload.last_activity_at ?? new Date().toISOString(),
					transcode_session_id: payload.transcode_session_id ?? null,
					transcode_mode: payload.transcode_mode ?? null,
					is_hardware: payload.is_hardware ?? false,
					fps: payload.fps ?? null,
					speed: payload.speed ?? null
				};
				const idx = activeSessions.findIndex((s) => s.session_key === next.session_key);
				if (idx === -1) {
					activeSessions = [next, ...activeSessions];
				} else {
					activeSessions = activeSessions.map((s, i) => (i === idx ? next : s));
				}
			} catch {
				/* ignore malformed SSE frame */
			}
		};

		const handleStopped = (raw: string) => {
			try {
				const payload = JSON.parse(raw) as {
					session_key?: string;
					user_id?: string;
					item_id?: string;
				};
				if (payload.session_key) {
					activeSessions = activeSessions.filter(
						(s) => s.session_key !== payload.session_key
					);
				} else if (payload.user_id && payload.item_id) {
					activeSessions = activeSessions.filter(
						(s) => !(s.user_id === payload.user_id && s.item_id === payload.item_id)
					);
				}
			} catch {
				/* ignore malformed SSE frame */
			}
		};

		const handle = (event: ServerEvent) => {
			if (event.event === 'playback.stopped') {
				handleStopped(event.data);
			} else if (
				event.event === 'playback.active' ||
				event.event === 'playback.paused' ||
				event.event === 'playback.progress'
			) {
				handleUpsert(event.data);
			}
		};

		const run = async () => {
			while (!cancelled) {
				try {
					await streamEvents('/events', handle, controller.signal);
				} catch (error) {
					if (cancelled || controller.signal.aborted) return;
					if (error instanceof ApiError && error.status === 401) {
						if (!(await ensureFreshTokens())) return;
						continue;
					}
				}
				if (cancelled) return;
				await new Promise((resolve) => setTimeout(resolve, 3000));
			}
		};
		void run();

		return () => {
			cancelled = true;
			controller.abort();
		};
	});

	async function stopTranscode(transcodeSessionId: string): Promise<void> {
		actionMessage = null;
		actionError = null;
		try {
			await api.post(`/admin/transcoding/sessions/${transcodeSessionId}/stop`);
			actionMessage = 'Transcode session stopped.';
			await invalidateAll();
		} catch (e) {
			actionError = e instanceof Error ? e.message : String(e);
		}
	}

	let watchedThreshold = $state<number>(0.9);
	let metadataMatchThreshold = $state<number>(0.8);
	let listenbrainzEnabled = $state<boolean>(true);
	let musicGenreSource = $state<'provider' | 'file' | 'prefer_file'>('prefer_file');
	let savingGeneral = $state(false);

	$effect(() => {
		const g = data.generalSettings;
		if (!g) return;
		watchedThreshold = g.watched_threshold;
		metadataMatchThreshold = g.metadata_match_threshold;
		listenbrainzEnabled = g.listenbrainz_enabled;
		musicGenreSource = g.music_genre_source;
	});

	async function saveGeneralSettings(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		savingGeneral = true;
		actionMessage = null;
		actionError = null;
		try {
			const res = await api.put<NonNullable<typeof data.generalSettings>>('/admin/settings', {
				body: {
					watched_threshold: Number(watchedThreshold),
					metadata_match_threshold: Number(metadataMatchThreshold),
					listenbrainz_enabled: listenbrainzEnabled,
					music_genre_source: musicGenreSource
				}
			});
			watchedThreshold = res.watched_threshold;
			metadataMatchThreshold = res.metadata_match_threshold;
			listenbrainzEnabled = res.listenbrainz_enabled;
			musicGenreSource = res.music_genre_source;
			actionMessage = 'General & metadata settings saved.';
		} catch (e) {
			actionError = e instanceof Error ? e.message : String(e);
		} finally {
			savingGeneral = false;
		}
	}

	async function scanAllLibraries(): Promise<void> {
		scanningAll = true;
		actionMessage = null;
		actionError = null;
		try {
			await api.post('/admin/libraries/scan');
			actionMessage = 'Scans queued for all libraries.';
			await invalidateAll();
		} catch (e) {
			actionError = e instanceof Error ? e.message : String(e);
		} finally {
			scanningAll = false;
		}
	}

	function formatBytes(bytes: number | null | undefined): string {
		if (!bytes) return '—';
		const units = ['B', 'KB', 'MB', 'GB', 'TB'];
		let value = bytes;
		let unit = 0;
		while (value >= 1024 && unit < units.length - 1) {
			value /= 1024;
			unit += 1;
		}
		return `${value.toFixed(1)} ${units[unit]}`;
	}

	function formatTime(value: string | null | undefined): string {
		return value ? new Date(value).toLocaleString() : '—';
	}
</script>

<svelte:head>
	<title>Admin · Hearth</title>
</svelte:head>

{#if data.error}
	<p class="banner" role="alert">Some admin data failed to load: {data.error}</p>
{/if}

{#if actionMessage}
	<p class="banner ok-banner" role="status">{actionMessage}</p>
{/if}
{#if actionError}
	<p class="banner" role="alert">{actionError}</p>
{/if}

{#if data.system}
	<section class="card" aria-labelledby="system-heading">
		<h2 id="system-heading">System</h2>
		<dl class="facts">
			<div>
				<dt>Platform</dt>
				<dd>{data.system.os_platform} {data.system.os_release}</dd>
			</div>
			<div>
				<dt>Python</dt>
				<dd>{data.system.python_version}</dd>
			</div>
			<div>
				<dt>CPU cores</dt>
				<dd>{data.system.cpu_count}</dd>
			</div>
			<div>
				<dt>Memory (RSS)</dt>
				<dd>{formatBytes(data.system.memory_rss_bytes)}</dd>
			</div>
			<div>
				<dt>Transcode capabilities</dt>
				<dd>
					{data.system.transcode_capabilities?.available
						? `available (${data.system.transcode_capabilities.render_device ?? 'device n/a'})`
						: 'unavailable'}
				</dd>
			</div>
			{#if data.scannerSettings}
				<div>
					<dt>Scan interval</dt>
					<dd>Every {data.scannerSettings.scan_interval_hours}h (<a href="/admin/libraries#scan-settings-heading">change</a>)</dd>
				</div>
			{/if}
		</dl>
	</section>
{/if}

{#if data.generalSettings}
	<section class="card" aria-labelledby="general-settings-heading">
		<h2 id="general-settings-heading">General &amp; Metadata</h2>
		<form class="settings-grid" onsubmit={saveGeneralSettings}>
			<label>
				<span>Watched threshold (0.5–1.0)</span>
				<input
					type="number"
					step="0.05"
					min="0.5"
					max="1.0"
					bind:value={watchedThreshold}
					required
				/>
			</label>
			<label>
				<span>Metadata match threshold (0.1–1.0)</span>
				<input
					type="number"
					step="0.05"
					min="0.1"
					max="1.0"
					bind:value={metadataMatchThreshold}
					required
				/>
			</label>
			<label class="check">
				<input type="checkbox" bind:checked={listenbrainzEnabled} />
				<span>Enable ListenBrainz scrobbling</span>
			</label>
			<label>
				<span>Music genres</span>
				<select bind:value={musicGenreSource}>
					<option value="prefer_file">File tags, provider fallback</option>
					<option value="file">File tags only</option>
					<option value="provider">Metadata provider only</option>
				</select>
			</label>
			<button type="submit" disabled={savingGeneral}>
				{savingGeneral ? 'Saving…' : 'Save settings'}
			</button>
		</form>
	</section>
{/if}

<section class="card" aria-labelledby="sessions-heading">
	<h2 id="sessions-heading">Now Playing</h2>
	{#if activeSessions.length === 0}
		<p class="muted">No active playback sessions.</p>
	{:else}
		<div class="sessions-grid">
			{#each activeSessions as activeSession (activeSession.session_key)}
				<ActiveSessionCard
					session={activeSession}
					onStopTranscode={stopTranscode}
				/>
			{/each}
		</div>
	{/if}
</section>

<section class="card" aria-labelledby="jobs-heading">
	<div class="card-header-row">
		<h2 id="jobs-heading">Recent jobs</h2>
		<button
			type="button"
			class="ghost inline-action"
			onclick={scanAllLibraries}
			disabled={scanningAll}
		>
			<RefreshCw size={14} class={scanningAll ? 'spin' : ''} />
			{scanningAll ? 'Queuing scans…' : 'Scan all libraries'}
		</button>
	</div>
	{#if data.jobs.length === 0}
		<p class="muted">No jobs recorded.</p>
	{:else}
		<ul class="list">
			{#each data.jobs as job (job.id)}
				<li>
					<strong>{job.type}</strong>
					<span class="chip">{job.status}</span>
					<span class="muted">· {Math.round((job.progress ?? 0) * 100)}% · {formatTime(job.created_at)}</span>
				</li>
			{/each}
		</ul>
	{/if}
</section>

<section class="card" aria-labelledby="audit-heading">
	<h2 id="audit-heading">Recent activity</h2>
	{#if data.audit.length === 0}
		<p class="muted">No audit entries.</p>
	{:else}
		<ul class="list">
			{#each data.audit as entry (entry.id)}
				<li>
					<strong>{entry.action}</strong>
					<span class="muted">
						· {entry.target_type ?? '—'} · {formatTime(entry.created_at)}
					</span>
				</li>
			{/each}
		</ul>
	{/if}
</section>

<style>
	.card {
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 1.25rem;
		margin-bottom: 1.25rem;
	}

	.card h2 {
		font-size: 1.05rem;
		margin-bottom: 0.75rem;
	}

	.facts {
		display: grid;
		grid-template-columns: auto 1fr;
		gap: 0.35rem 1rem;
		margin: 0;
	}

	.facts > div {
		display: contents;
	}

	dt {
		color: var(--muted);
	}

	dd {
		margin: 0;
	}

	.sessions-grid {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
		gap: 0.9rem;
	}

	.list {
		list-style: none;
		padding: 0;
		margin: 0;
		display: grid;
		gap: 0.4rem;
		font-size: 0.9rem;
	}

	.chip {
		font-size: 0.75rem;
		background: var(--surface-2);
		border: 1px solid var(--border);
		border-radius: 999px;
		padding: 0 0.5rem;
		margin-left: 0.35rem;
	}

	.muted {
		color: var(--muted);
	}

	.settings-grid {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
		gap: 0.75rem;
		align-items: end;
	}

	.settings-grid label {
		display: grid;
		gap: 0.3rem;
		font-size: 0.9rem;
	}

	.settings-grid label.check {
		display: flex;
		align-items: center;
		gap: 0.5rem;
		grid-column: 1 / -1;
	}

	.settings-grid button {
		justify-self: start;
	}

	input {
		background: var(--surface-2);
		border: 1px solid var(--border-control);
		border-radius: var(--radius-sm);
		padding: 0.45rem 0.6rem;
		color: var(--text);
		font: inherit;
	}

	select {
		background: var(--surface-2);
		border: 1px solid var(--border-control);
		border-radius: var(--radius-sm);
		padding: 0.45rem 0.6rem;
		color: var(--text);
		font: inherit;
	}

	input[type='checkbox'] {
		width: 1rem;
		height: 1rem;
		margin: 0;
		padding: 0;
		border: 0;
		background: transparent;
		accent-color: var(--accent);
	}

	button[type='submit'] {
		background: var(--accent);
		color: var(--accent-contrast);
		font-weight: 600;
		border: 0;
		border-radius: var(--radius);
		padding: 0.5rem 1.1rem;
		cursor: pointer;
	}

	.ghost {
		background: var(--surface-2);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 0.4rem 0.85rem;
		cursor: pointer;
	}

	.ghost:hover:not(:disabled) {
		background: var(--surface);
	}

	button:disabled {
		opacity: 0.6;
		cursor: default;
	}

	.banner {
		background: var(--surface);
		border: 1px solid var(--border);
		border-left: 3px solid var(--danger);
		border-radius: var(--radius);
		padding: 0.6rem 1rem;
		color: var(--muted);
		margin-bottom: 1rem;
	}

	.ok-banner {
		border-left-color: var(--accent);
		color: var(--text);
	}

	.card-header-row {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 1rem;
		margin-bottom: 0.75rem;
	}

	.card-header-row h2 {
		margin-bottom: 0;
	}

	.inline-action {
		display: inline-flex;
		align-items: center;
		gap: 0.35rem;
		font-size: 0.85rem;
		padding: 0.35rem 0.65rem;
	}

	:global(.spin) {
		animation: spin 1s linear infinite;
	}

	@keyframes spin {
		from {
			transform: rotate(0deg);
		}
		to {
			transform: rotate(360deg);
		}
	}
</style>
