<script lang="ts">
	import { api } from '../../lib/api/client';
	import { invalidateAll } from '$app/navigation';
	import { RefreshCw } from '@lucide/svelte';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	let scanningAll = $state(false);
	let actionMessage = $state<string | null>(null);
	let actionError = $state<string | null>(null);

	let watchedThreshold = $state<number>(0.9);
	let metadataMatchThreshold = $state<number>(0.8);
	let listenbrainzEnabled = $state<boolean>(true);
	let savingGeneral = $state(false);

	$effect(() => {
		const g = data.generalSettings;
		if (!g) return;
		watchedThreshold = g.watched_threshold;
		metadataMatchThreshold = g.metadata_match_threshold;
		listenbrainzEnabled = g.listenbrainz_enabled;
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
					listenbrainz_enabled: listenbrainzEnabled
				}
			});
			watchedThreshold = res.watched_threshold;
			metadataMatchThreshold = res.metadata_match_threshold;
			listenbrainzEnabled = res.listenbrainz_enabled;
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
			<button type="submit" disabled={savingGeneral}>
				{savingGeneral ? 'Saving…' : 'Save settings'}
			</button>
		</form>
	</section>
{/if}

<section class="card" aria-labelledby="sessions-heading">
	<h2 id="sessions-heading">Active transcodes</h2>
	{#if data.sessions.length === 0}
		<p class="muted">No active transcoding sessions.</p>
	{:else}
		<ul class="list">
			{#each data.sessions as session (session.id)}
				<li>
					<strong>{session.mode}</strong>
					{#if session.is_hardware}<span class="chip">hw</span>{/if}
					<span class="muted">
						· {session.fps ?? '?'} fps · speed {session.speed ?? '?'}× ·
						{Math.round((session.uptime_seconds ?? 0) / 60)}m
					</span>
				</li>
			{/each}
		</ul>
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
		border: 1px solid var(--border);
		border-radius: 6px;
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
		border-left-color: var(--accent, #4caf50);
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
