<script lang="ts">
	import { X, RotateCcw } from '@lucide/svelte';
	import { clampSubOffset, writeStoredSubOffset } from '../player/sub-offset.ts';

	interface Props {
		itemId: string;
		currentOffset?: number;
		onOffsetChange: (offsetSeconds: number) => void;
		onClose: () => void;
	}

	let { itemId, currentOffset = 0, onOffsetChange, onClose }: Props = $props();

	let offset = $state(0);

	// Sync when prop changes
	$effect(() => {
		offset = currentOffset;
	});

	function updateOffset(newOffset: number) {
		const clamped = clampSubOffset(newOffset);
		offset = clamped;
		onOffsetChange(clamped);
		writeStoredSubOffset(itemId, clamped);
	}

	function step(deltaSeconds: number) {
		updateOffset(offset + deltaSeconds);
	}

	function reset() {
		updateOffset(0);
	}

	function formatOffset(seconds: number): string {
		const ms = Math.round(seconds * 1000);
		const sign = ms > 0 ? '+' : '';
		return `${sign}${seconds.toFixed(2)}s (${sign}${ms}ms)`;
	}
</script>

<div class="sub-sync-panel" role="dialog" aria-label="Subtitle Synchronization" tabindex="-1">
	<div class="header">
		<h2 class="title">Subtitle Timing Offset</h2>
		<button type="button" class="close-btn" onclick={onClose} aria-label="Close subtitle sync">
			<X size={18} />
		</button>
	</div>

	<p class="description">
		Calibrate subtitle synchronization. Negative values display subtitles earlier; positive values delay them.
	</p>

	<div class="current-value" aria-live="polite">
		{formatOffset(offset)}
	</div>

	<div class="slider-row">
		<span class="limit">-5.0s</span>
		<input
			type="range"
			min="-5"
			max="5"
			step="0.05"
			value={offset}
			oninput={(e) => updateOffset(Number.parseFloat(e.currentTarget.value))}
			aria-label="Subtitle offset slider in seconds"
		/>
		<span class="limit">+5.0s</span>
	</div>

	<div class="steppers-grid">
		<div class="stepper-col">
			<span class="col-label">Earlier</span>
			<div class="stepper-buttons">
				<button type="button" class="step-btn" onclick={() => step(-0.05)} title="Earlier by 50ms">
					-50ms
				</button>
				<button type="button" class="step-btn" onclick={() => step(-0.25)} title="Earlier by 250ms">
					-250ms
				</button>
				<button type="button" class="step-btn" onclick={() => step(-1.0)} title="Earlier by 1s">
					-1000ms
				</button>
			</div>
		</div>

		<div class="stepper-col">
			<span class="col-label">Later</span>
			<div class="stepper-buttons">
				<button type="button" class="step-btn" onclick={() => step(0.05)} title="Later by 50ms">
					+50ms
				</button>
				<button type="button" class="step-btn" onclick={() => step(0.25)} title="Later by 250ms">
					+250ms
				</button>
				<button type="button" class="step-btn" onclick={() => step(1.0)} title="Later by 1s">
					+1000ms
				</button>
			</div>
		</div>
	</div>

	<div class="footer">
		<button type="button" class="reset-btn" onclick={reset} disabled={offset === 0}>
			<RotateCcw size={15} />
			<span>Reset to 0ms</span>
		</button>
	</div>
</div>

<style>
	.sub-sync-panel {
		position: absolute;
		bottom: 6.5rem;
		right: 1.5rem;
		z-index: 30;
		width: min(90vw, 22rem);
		background: var(--overlay-menu-bg);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 1rem 1.25rem;
		backdrop-filter: blur(12px);
		box-shadow: 0 8px 32px rgba(0, 0, 0, 0.6);
		color: var(--text);
		display: flex;
		flex-direction: column;
		gap: 0.85rem;
	}

	.header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 0.5rem;
	}

	.title {
		margin: 0;
		font-size: 1rem;
		font-weight: 600;
		color: var(--on-media);
	}

	.close-btn {
		background: transparent;
		border: none;
		color: var(--text-muted);
		cursor: pointer;
		padding: 0.25rem;
		border-radius: var(--radius-xs);
		display: flex;
		align-items: center;
		justify-content: center;
		transition: color 0.15s ease, background 0.15s ease;
	}

	.close-btn:hover {
		color: var(--on-media);
		background: var(--surface-raised);
	}

	.description {
		margin: 0;
		font-size: 0.8rem;
		color: var(--text-muted);
		line-height: 1.4;
	}

	.current-value {
		text-align: center;
		font-size: 1.15rem;
		font-weight: 700;
		font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
		color: var(--accent);
		background: color-mix(in srgb, var(--accent) 10%, transparent);
		border: 1px solid color-mix(in srgb, var(--accent) 30%, transparent);
		padding: 0.4rem;
		border-radius: var(--radius-sm);
	}

	.slider-row {
		display: flex;
		align-items: center;
		gap: 0.5rem;
	}

	.slider-row input[type='range'] {
		flex: 1;
		accent-color: var(--accent);
		cursor: pointer;
	}

	.limit {
		font-size: 0.75rem;
		color: var(--text-muted);
		font-family: ui-monospace, monospace;
	}

	.steppers-grid {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: 0.75rem;
	}

	.stepper-col {
		display: flex;
		flex-direction: column;
		gap: 0.35rem;
	}

	.col-label {
		font-size: 0.75rem;
		font-weight: 600;
		color: var(--text-muted);
		text-transform: uppercase;
		letter-spacing: 0.05em;
	}

	.stepper-buttons {
		display: flex;
		flex-direction: column;
		gap: 0.3rem;
	}

	.step-btn {
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--radius-xs);
		color: var(--text);
		font-size: 0.8rem;
		padding: 0.35rem 0.5rem;
		cursor: pointer;
		transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease;
	}

	.step-btn:hover {
		background: var(--surface-raised);
		border-color: var(--accent);
		color: var(--on-media);
	}

	.step-btn:focus-visible {
		outline: 3px solid var(--focus);
		outline-offset: 1px;
	}

	.footer {
		display: flex;
		justify-content: flex-end;
		margin-top: 0.25rem;
	}

	.reset-btn {
		display: inline-flex;
		align-items: center;
		gap: 0.35rem;
		background: transparent;
		border: 1px solid var(--border);
		border-radius: var(--radius-xs);
		color: var(--text-muted);
		font-size: 0.75rem;
		padding: 0.3rem 0.6rem;
		cursor: pointer;
		transition: color 0.15s ease, border-color 0.15s ease;
	}

	.reset-btn:not(:disabled):hover {
		color: var(--on-media);
		border-color: var(--text-muted);
	}

	.reset-btn:disabled {
		opacity: 0.4;
		cursor: not-allowed;
	}
</style>
