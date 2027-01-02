<script lang="ts">
	import { RotateCcw, X } from '@lucide/svelte';
	import {
		DEFAULT_SUBTITLE_STYLE,
		SUBTITLE_BG_OPACITIES,
		SUBTITLE_BOTTOM_MAX,
		SUBTITLE_BOTTOM_MIN,
		SUBTITLE_COLORS,
		SUBTITLE_EDGE_STYLES,
		SUBTITLE_FONT_FAMILIES,
		SUBTITLE_FONT_SIZES,
		saveSubtitleStyle,
		subtitleCueCssVars,
		type SubtitleStylePreferences
	} from '../player/subtitle-style';

	interface Props {
		style: SubtitleStylePreferences;
		onStyleChange: (next: SubtitleStylePreferences) => void;
		onClose: () => void;
	}

	let { style, onStyleChange, onClose }: Props = $props();

	const previewVars = $derived(subtitleCueCssVars(style));

	function update<K extends keyof SubtitleStylePreferences>(
		key: K,
		value: SubtitleStylePreferences[K]
	): void {
		const next = { ...style, [key]: value };
		onStyleChange(next);
		saveSubtitleStyle(next);
	}

	function reset(): void {
		const next = { ...DEFAULT_SUBTITLE_STYLE };
		onStyleChange(next);
		saveSubtitleStyle(next);
	}
</script>

<div class="sub-style-panel" role="dialog" aria-label="Subtitle Appearance" tabindex="-1">
	<div class="header">
		<h2 class="title">Subtitle Appearance</h2>
		<button type="button" class="close-btn" onclick={onClose} aria-label="Close subtitle appearance">
			<X size={18} />
		</button>
	</div>

	<div class="preview" data-theme-scope="dark" aria-hidden="true">
		<span
			class="preview-cue"
			style:font-size={previewVars.fontSize}
			style:color={previewVars.color}
			style:background-color={previewVars.background}
			style:text-shadow={previewVars.textShadow}
			style:font-family={previewVars.fontFamily}
		>
			Sample subtitle text
		</span>
	</div>

	<div class="group">
		<span class="group-label">Size</span>
		<div class="options" role="radiogroup" aria-label="Subtitle font size">
			{#each SUBTITLE_FONT_SIZES as option (option.value)}
				<button
					type="button"
					role="radio"
					aria-checked={style.fontSize === option.value}
					class={["opt-btn", { "selected": style.fontSize === option.value }]}

					onclick={() => update('fontSize', option.value)}
				>
					{option.label}
				</button>
			{/each}
		</div>
	</div>

	<div class="group">
		<span class="group-label">Color</span>
		<div class="options" role="radiogroup" aria-label="Subtitle text color">
			{#each SUBTITLE_COLORS as option (option.value)}
				<button
					type="button"
					role="radio"
					aria-checked={style.color === option.value}
					class={["opt-btn", { "selected": style.color === option.value }]}

					onclick={() => update('color', option.value)}
				>
					<span class="swatch" style:background={option.css}></span>
					{option.label}
				</button>
			{/each}
		</div>
	</div>

	<div class="group">
		<span class="group-label">Background</span>
		<div class="options" role="radiogroup" aria-label="Subtitle background opacity">
			{#each SUBTITLE_BG_OPACITIES as option (option.value)}
				<button
					type="button"
					role="radio"
					aria-checked={style.bgOpacity === option.value}
					class={["opt-btn", { "selected": style.bgOpacity === option.value }]}

					onclick={() => update('bgOpacity', option.value)}
				>
					{option.label}
				</button>
			{/each}
		</div>
	</div>

	<div class="group">
		<span class="group-label">Edge</span>
		<div class="options" role="radiogroup" aria-label="Subtitle edge style">
			{#each SUBTITLE_EDGE_STYLES as option (option.value)}
				<button
					type="button"
					role="radio"
					aria-checked={style.edge === option.value}
					class={["opt-btn", { "selected": style.edge === option.value }]}

					onclick={() => update('edge', option.value)}
				>
					{option.label}
				</button>
			{/each}
		</div>
	</div>

	<div class="group">
		<span class="group-label">Font</span>
		<div class="options" role="radiogroup" aria-label="Subtitle font family">
			{#each SUBTITLE_FONT_FAMILIES as option (option.value)}
				<button
					type="button"
					role="radio"
					aria-checked={style.fontFamily === option.value}
					class={["opt-btn", { "selected": style.fontFamily === option.value }]}

					onclick={() => update('fontFamily', option.value)}
				>
					{option.label}
				</button>
			{/each}
		</div>
	</div>

	<div class="group">
		<div class="group-header">
			<span class="group-label">Position (bottom margin)</span>
			<span class="group-value">
				{style.bottomOffset === null ? 'Auto' : `${style.bottomOffset}%`}
			</span>
		</div>
		<div class="position-row">
			<button
				type="button"
				class={["opt-btn", { "selected": style.bottomOffset === null }]}

				onclick={() => update('bottomOffset', null)}
			>
				Auto
			</button>
			<input
				type="range"
				min={SUBTITLE_BOTTOM_MIN}
				max={SUBTITLE_BOTTOM_MAX}
				step="1"
				value={style.bottomOffset ?? SUBTITLE_BOTTOM_MIN}
				oninput={(e) => update('bottomOffset', Number.parseInt(e.currentTarget.value, 10))}
				aria-label="Subtitle bottom margin percentage"
			/>
		</div>
	</div>

	<div class="footer">
		<button type="button" class="reset-btn" onclick={reset}>
			<RotateCcw size={14} />
			Reset to default
		</button>
	</div>
</div>

<style>
	.sub-style-panel {
		position: absolute;
		bottom: 6.5rem;
		right: 1.5rem;
		z-index: 30;
		width: min(92vw, 24rem);
		max-height: min(75vh, 34rem);
		overflow-y: auto;
		background: var(--overlay-menu-bg);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 1rem 1.25rem;
		backdrop-filter: blur(12px);
		box-shadow: 0 8px 32px rgba(0, 0, 0, 0.6);
		color: var(--text);
		display: flex;
		flex-direction: column;
		gap: 0.75rem;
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

	@media (pointer: coarse) {
		.close-btn {
			min-width: 2.75rem;
			min-height: 2.75rem;
		}
	}

	.preview {
		background: linear-gradient(135deg, var(--surface) 0%, var(--bg) 100%);
		border: 1px solid var(--border);
		border-radius: var(--radius-sm);
		padding: 0.85rem 0.75rem;
		font-size: 0.875rem;
		text-align: center;
		min-height: 3.4rem;
		display: flex;
		align-items: center;
		justify-content: center;
	}

	.preview-cue {
		padding: 0.1em 0.35em;
		border-radius: 2px;
		line-height: 1.3;
	}

	.group {
		display: flex;
		flex-direction: column;
		gap: 0.35rem;
	}

	.group-header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 0.5rem;
	}

	.group-value {
		font-size: 0.75rem;
		color: var(--accent);
		font-variant-numeric: tabular-nums;
	}

	.position-row {
		display: flex;
		align-items: center;
		gap: 0.6rem;
	}

	.position-row input[type='range'] {
		flex: 1;
		accent-color: var(--accent);
		cursor: pointer;
	}

	.group-label {
		font-size: 0.75rem;
		font-weight: 600;
		color: var(--text-muted);
		text-transform: uppercase;
		letter-spacing: 0.05em;
	}

	.options {
		display: flex;
		flex-wrap: wrap;
		gap: 0.35rem;
	}

	.opt-btn {
		display: inline-flex;
		align-items: center;
		gap: 0.35rem;
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--radius-xs);
		color: var(--text);
		font-size: 0.75rem;
		padding: 0.3rem 0.55rem;
		cursor: pointer;
		transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease;
	}

	.opt-btn:hover {
		background: var(--surface-raised);
		border-color: var(--accent);
		color: var(--on-media);
	}

	.opt-btn.selected {
		background: color-mix(in srgb, var(--accent) 15%, transparent);
		border-color: var(--accent);
		color: var(--on-media);
		font-weight: 600;
	}

	.opt-btn:focus-visible {
		outline: 3px solid var(--focus);
		outline-offset: 1px;
	}

	.swatch {
		width: 0.65rem;
		height: 0.65rem;
		border-radius: 50%;
		border: 1px solid color-mix(in srgb, var(--on-media) 35%, transparent);
	}

	.footer {
		display: flex;
		justify-content: flex-end;
		margin-top: 0.15rem;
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
		padding: 0.35rem 0.65rem;
		cursor: pointer;
	}

	.reset-btn:hover {
		color: var(--on-media);
		border-color: var(--text-muted);
	}
</style>
