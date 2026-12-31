<script lang="ts">
	import { api } from '../../../lib/api/client';
	import Banner from '../../../lib/components/Banner.svelte';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	let audioBitrate = $state<number | null>(null);
	let idleTimeout = $state<number | null>(null);
	let maxHw = $state<number | null>(null);
	let maxSw = $state<number | null>(null);
	let forceSoftware = $state(false);
	let transcodeComplexSubtitles = $state(false);
	let trickplayEnabled = $state(false);
	let trickplayIntervalSeconds = $state<number | null>(null);
	let trickplayMaxFrames = $state<number | null>(null);
	let trickplayDiskBudgetMb = $state<number | null>(null);

	$effect(() => {
		const settings = data.settings;
		if (!settings) return;
		audioBitrate = settings.audio_bitrate_kbps ?? null;
		idleTimeout = settings.idle_timeout_seconds ?? null;
		maxHw = settings.max_hw_sessions ?? null;
		maxSw = settings.max_sw_sessions ?? null;
		forceSoftware = settings.force_software;
		transcodeComplexSubtitles = settings.transcode_complex_subtitles;
		trickplayEnabled = settings.trickplay_enabled;
		trickplayIntervalSeconds = settings.trickplay_interval_seconds ?? null;
		trickplayMaxFrames = settings.trickplay_max_frames ?? null;
		trickplayDiskBudgetMb = settings.trickplay_disk_budget_mb ?? null;
	});

	let saving = $state(false);
	let message = $state<string | null>(null);
	let error = $state<string | null>(null);

	async function save(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		saving = true;
		message = null;
		error = null;
		try {
			await api.put('/admin/transcoding/settings', {
				body: {
					audio_bitrate_kbps: audioBitrate,
					idle_timeout_seconds: idleTimeout,
					max_hw_sessions: maxHw,
					max_sw_sessions: maxSw,
					force_software: forceSoftware,
					transcode_complex_subtitles: transcodeComplexSubtitles,
					trickplay_enabled: trickplayEnabled,
					trickplay_interval_seconds: trickplayIntervalSeconds,
					trickplay_max_frames: trickplayMaxFrames,
					trickplay_disk_budget_mb: trickplayDiskBudgetMb
				}
			});
			message = 'Transcoding and trickplay settings saved.';
		} catch (e) {
			error = e instanceof Error ? e.message : String(e);
		} finally {
			saving = false;
		}
	}

	async function stopSession(sessionId: string): Promise<void> {
		error = null;
		try {
			await api.post(`/admin/transcoding/sessions/${sessionId}/stop`);
			message = 'Stop requested.';
		} catch (e) {
			error = e instanceof Error ? e.message : String(e);
		}
	}
</script>

<svelte:head>
	<title>Transcoding · Admin · Senjya</title>
</svelte:head>

<header class="page-head">
	<h1>Transcoding</h1>
	<p class="page-subtitle">Hardware acceleration capabilities, session limits, and encoder settings.</p>
</header>

{#if data.error}
	<Banner variant="error">Some transcoding data failed to load: {data.error}</Banner>
{/if}

{#if data.capabilities}
	<section class="card" aria-labelledby="caps-heading">
		<h2 id="caps-heading">Capabilities</h2>
		<dl class="facts">
			<div>
				<dt>Available</dt>
				<dd>{data.capabilities.available ? 'yes' : 'no'}</dd>
			</div>
			<div>
				<dt>Render device</dt>
				<dd>{data.capabilities.render_device ?? '—'}</dd>
			</div>
			<div>
				<dt>Driver</dt>
				<dd>{data.capabilities.driver_version ?? '—'}</dd>
			</div>
			<div>
				<dt>Software encoders</dt>
				<dd>{(data.capabilities.software_encoders ?? []).join(', ') || '—'}</dd>
			</div>
			{#if data.capabilities.error}
				<div>
					<dt>Error</dt>
					<dd class="err">{data.capabilities.error}</dd>
				</div>
			{/if}
		</dl>
	</section>
{/if}

{#if data.settings}
	<section class="card" aria-labelledby="settings-heading">
		<h2 id="settings-heading">Settings</h2>
		<form class="grid" onsubmit={save}>
			<label>
				<span>Audio bitrate (kbps)</span>
				<input type="number" min={64} max={512} bind:value={audioBitrate} />
			</label>
			<label>
				<span>Idle timeout (seconds)</span>
				<input type="number" min={10} max={600} bind:value={idleTimeout} />
			</label>
			<label>
				<span>Max hardware sessions</span>
				<input type="number" min={1} max={32} bind:value={maxHw} />
			</label>
			<label>
				<span>Max software sessions</span>
				<input type="number" min={1} max={32} bind:value={maxSw} />
			</label>
			<label class="check">
				<input type="checkbox" bind:checked={forceSoftware} />
				<span>Force software encoding</span>
			</label>
			<label class="check">
				<input type="checkbox" bind:checked={transcodeComplexSubtitles} />
				<span>Transcode complex subtitles (.ass, .ssa, PGS, VobSub)</span>
			</label>
			<label class="check">
				<input type="checkbox" bind:checked={trickplayEnabled} />
				<span>Enable trickplay hover previews</span>
			</label>
			<label>
				<span>Trickplay interval (seconds)</span>
				<input type="number" min={1} max={120} bind:value={trickplayIntervalSeconds} />
			</label>
			<label>
				<span>Trickplay max frames</span>
				<input type="number" min={1} max={1000} bind:value={trickplayMaxFrames} />
			</label>
			<label>
				<span>Trickplay disk budget (MB)</span>
				<input type="number" min={16} max={8192} bind:value={trickplayDiskBudgetMb} />
			</label>
			<button type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save settings'}</button>
		</form>
	</section>
{/if}

{#if error}
	<p class="err" role="alert">{error}</p>
{/if}
{#if message}
	<p class="ok" role="status">{message}</p>
{/if}

<section class="card" aria-labelledby="sessions-heading">
	<h2 id="sessions-heading">Active sessions</h2>
	{#if data.sessions.length === 0}
		<p class="muted">No active transcoding sessions.</p>
	{:else}
		<ul class="list">
			{#each data.sessions as session (session.id)}
				<li class="row">
					<div>
						<strong>{session.mode}</strong>
						{#if session.is_hardware}<span class="chip">hw</span>{/if}
						<p class="muted">
							{session.fps ?? '?'} fps · {session.speed ?? '?'}× ·
							{Math.round((session.uptime_seconds ?? 0) / 60)}m ·
							{session.hwaccel ?? 'sw'}
						</p>
					</div>
					<button type="button" class="ghost danger" onclick={() => stopSession(session.id)}>
						Stop
					</button>
				</li>
			{/each}
		</ul>
	{/if}
</section>

<style>
	.page-head {
		margin-bottom: 1.25rem;
	}

	.page-head h1 {
		font-size: 1.5rem;
		margin: 0 0 0.25rem;
	}

	.page-subtitle {
		color: var(--text-muted);
		font-size: 0.9rem;
		margin: 0;
	}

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
		color: var(--text-muted);
	}

	dd {
		margin: 0;
	}

	.grid {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(14rem, 1fr));
		gap: 0.85rem;
	}

	label {
		display: flex;
		flex-direction: column;
		gap: 0.25rem;
		font-size: 0.85rem;
		color: var(--text-muted);
	}

	.check {
		flex-direction: row;
		align-items: center;
		gap: 0.4rem;
	}

	input {
		background: var(--surface-raised);
		border: 1px solid var(--border-strong);
		border-radius: var(--radius-sm);
		padding: 0.45rem 0.6rem;
		color: var(--text);
		font: inherit;
	}

	button[type='submit'] {
		background: var(--accent);
		color: var(--on-accent);
		font-weight: 600;
		border: 0;
		border-radius: var(--radius);
		padding: 0.5rem 1.1rem;
		cursor: pointer;
		align-self: end;
	}

	.list {
		list-style: none;
		padding: 0;
		margin: 0;
		display: grid;
		gap: 0.6rem;
	}

	.row {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 0.75rem;
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 0.65rem 0.85rem;
	}

	.chip {
		font-size: 0.75rem;
		background: var(--surface-raised);
		border: 1px solid var(--border);
		border-radius: 999px;
		padding: 0 0.5rem;
		margin-left: 0.35rem;
	}

	.ghost {
		background: var(--surface-raised);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 0.4rem 0.9rem;
		cursor: pointer;
		white-space: nowrap;
	}

	.danger {
		border-color: var(--danger);
		color: var(--danger);
	}

	.muted {
		color: var(--text-muted);
		font-size: 0.85rem;
		margin: 0.25rem 0 0;
	}

	.ok {
		color: var(--success);
		font-size: 0.9rem;
	}

	.err {
		color: var(--danger);
		font-size: 0.9rem;
	}
</style>
