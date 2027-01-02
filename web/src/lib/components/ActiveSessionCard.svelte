<script lang="ts">
	import { Monitor, Pause, Play, Square } from '@lucide/svelte';
	import type { ActiveSessionResponse } from '../api/types';
	import { withMediaToken } from '../media-token.svelte';

	interface Props {
		session: ActiveSessionResponse;
		onStopTranscode?: (transcodeSessionId: string) => void | Promise<void>;
	}

	let { session, onStopTranscode }: Props = $props();

	let imageUrl = $state<string | null>(null);
	let stopping = $state(false);

	$effect(() => {
		const id = session.image_id;
		if (!id) {
			imageUrl = null;
			return;
		}
		let cancelled = false;
		void withMediaToken(`/api/v1/images/${id}`, { width: 480 }).then((resolved) => {
			if (!cancelled) imageUrl = resolved;
		});
		return () => {
			cancelled = true;
		};
	});

	let progressPct = $derived.by(() => {
		if (!session.duration_ms || session.duration_ms <= 0) return 0;
		return Math.max(0, Math.min(100, (session.position_ms / session.duration_ms) * 100));
	});

	let playMethodLabel = $derived.by(() => {
		if (session.play_method === 'transcode') return 'Transcode';
		if (session.play_method === 'remux') return 'Remux';
		return 'Direct Play';
	});

	function formatMs(ms: number | null | undefined): string {
		if (ms == null || ms < 0) return '0:00';
		const totalSeconds = Math.floor(ms / 1000);
		const hours = Math.floor(totalSeconds / 3600);
		const minutes = Math.floor((totalSeconds % 3600) / 60);
		const seconds = totalSeconds % 60;
		if (hours > 0) {
			return `${hours}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
		}
		return `${minutes}:${String(seconds).padStart(2, '0')}`;
	}

	async function handleStopTranscode(): Promise<void> {
		if (!session.transcode_session_id || !onStopTranscode || stopping) return;
		stopping = true;
		try {
			await onStopTranscode(session.transcode_session_id);
		} finally {
			stopping = false;
		}
	}
</script>

<article class="session-card" aria-label="{session.title} playing for {session.username}">
	<div
		class="backdrop"
		style:background-image={imageUrl ? `url("${imageUrl}")` : undefined}
	>
		<div class="scrim">
			<div class="top-row">
				<div class="device-meta">
					<Monitor size={16} aria-hidden="true" />
					<div>
						<div class="device-name">{session.device_name}</div>
						<div class="client-name">{session.client_name}</div>
					</div>
				</div>
				<span class={["state-badge", { "paused": session.state === 'paused' }]} >
					{#if session.state === 'paused'}
						<Pause size={12} aria-hidden="true" />
						Paused
					{:else}
						<Play size={12} aria-hidden="true" />
						Playing
					{/if}
				</span>
			</div>

			<div class="bottom-row">
				<div class="media-info">
					{#if session.subtitle}
						<div class="media-subtitle">{session.subtitle}</div>
					{/if}
					<div class="media-title">{session.title}</div>
				</div>
				<div class="time-code">
					{formatMs(session.position_ms)}{#if session.duration_ms} / {formatMs(session.duration_ms)}{/if}
				</div>
			</div>
		</div>
	</div>

	<div
		class="progress-track"
		role="progressbar"
		aria-valuenow={Math.round(progressPct)}
		aria-valuemin={0}
		aria-valuemax={100}
	>
		<div class="progress-fill" style:width="{progressPct}%"></div>
	</div>

	<div class="footer">
		<div class="user-and-method">
			<span class="user-name">{session.username}</span>
			<span class="chip">{playMethodLabel}</span>
			{#if session.is_hardware}
				<span class="chip">hw</span>
			{/if}
			{#if session.play_method === 'transcode' && (session.fps != null || session.speed != null)}
				<span class="transcode-stats">
					{session.fps ?? '?'} fps · {session.speed ?? '?'}×
				</span>
			{/if}
		</div>
		{#if session.transcode_session_id && onStopTranscode}
			<button
				type="button"
				class="stop-btn"
				onclick={handleStopTranscode}
				disabled={stopping}
				title="Stop transcode session"
			>
				<Square size={12} aria-hidden="true" />
				{stopping ? 'Stopping…' : 'Stop'}
			</button>
		{/if}
	</div>
</article>

<style>
	.session-card {
		background: var(--surface-raised, var(--surface));
		border: 1px solid var(--border);
		border-radius: var(--radius);
		overflow: hidden;
		display: flex;
		flex-direction: column;
	}

	.backdrop {
		position: relative;
		min-height: 156px;
		background: linear-gradient(135deg, rgba(45, 55, 72, 0.9), rgba(23, 25, 35, 0.95));
		background-size: cover;
		background-position: center;
		display: flex;
	}

	.scrim {
		flex: 1;
		display: flex;
		flex-direction: column;
		justify-content: space-between;
		gap: 1rem;
		padding: 0.9rem 1rem;
		background: linear-gradient(
			to bottom,
			rgba(0, 0, 0, 0.72) 0%,
			rgba(0, 0, 0, 0.45) 45%,
			rgba(0, 0, 0, 0.85) 100%
		);
		color: var(--on-media);
	}

	.top-row {
		display: flex;
		justify-content: space-between;
		align-items: flex-start;
		gap: 0.75rem;
	}

	.device-meta {
		display: flex;
		align-items: center;
		gap: 0.5rem;
		min-width: 0;
	}

	.device-name {
		font-size: 0.85rem;
		font-weight: 600;
		line-height: 1.2;
	}

	.client-name {
		font-size: 0.75rem;
		color: color-mix(in srgb, var(--on-media) 75%, transparent);
	}

	.state-badge {
		display: inline-flex;
		align-items: center;
		gap: 0.3rem;
		font-size: 0.75rem;
		font-weight: 600;
		padding: 0.15rem 0.5rem;
		border-radius: var(--radius-full);
		background: color-mix(in srgb, var(--success) 22%, transparent);
		border: 1px solid color-mix(in srgb, var(--success) 50%, transparent);
		color: var(--success);
		white-space: nowrap;
	}

	.state-badge.paused {
		background: color-mix(in srgb, var(--rating) 22%, transparent);
		border-color: color-mix(in srgb, var(--rating) 50%, transparent);
		color: var(--rating);
	}

	.bottom-row {
		display: flex;
		justify-content: space-between;
		align-items: flex-end;
		gap: 0.75rem;
	}

	.media-info {
		min-width: 0;
	}

	.media-subtitle {
		font-size: 0.78rem;
		color: color-mix(in srgb, var(--on-media) 80%, transparent);
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}

	.media-title {
		font-size: 0.98rem;
		font-weight: 600;
		line-height: 1.25;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}

	.time-code {
		font-size: 0.75rem;
		font-variant-numeric: tabular-nums;
		color: color-mix(in srgb, var(--on-media) 85%, transparent);
		white-space: nowrap;
	}

	.progress-track {
		height: 4px;
		background: var(--border);
		width: 100%;
	}

	.progress-fill {
		height: 100%;
		background: var(--accent);
		transition: width 0.2s ease-out;
	}

	.footer {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 0.5rem;
		padding: 0.65rem 0.9rem;
		font-size: 0.82rem;
	}

	.user-and-method {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: 0.4rem;
		min-width: 0;
	}

	.user-name {
		font-weight: 600;
	}

	.chip {
		font-size: 0.75rem;
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--radius-full);
		padding: 0.05rem 0.45rem;
	}

	.transcode-stats {
		font-size: 0.75rem;
		color: var(--text-muted);
	}

	.stop-btn {
		display: inline-flex;
		align-items: center;
		gap: 0.3rem;
		font-size: 0.75rem;
		padding: 0.2rem 0.55rem;
		border-radius: var(--radius);
		border: 1px solid var(--border);
		background: transparent;
		color: inherit;
		cursor: pointer;
	}

	.stop-btn:hover:not(:disabled) {
		border-color: var(--danger);
		color: var(--danger);
	}
</style>
