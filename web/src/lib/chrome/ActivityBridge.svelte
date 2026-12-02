<script lang="ts">
	/**
	 * Forwards every "the user is still there" signal to a single chrome
	 * controller. Mounted near the top of a viewer's template so its window
	 * listeners are registered before lazily loaded readers add their own
	 * page-turn handlers (a page turn must hide the chrome, not reveal it).
	 */
	interface Props {
		onactivity: () => void;
		/** True while a pointer is held down, so the chrome stays visible. */
		onhold?: (held: boolean) => void;
	}

	let { onactivity, onhold }: Props = $props();

	function releaseHold(): void {
		onhold?.(false);
	}
</script>

<svelte:window
	onpointermove={onactivity}
	onpointerdown={() => {
		onactivity();
		onhold?.(true);
	}}
	onpointerup={releaseHold}
	onpointercancel={releaseHold}
	onblur={releaseHold}
	onkeydown={onactivity}
	onfocusin={onactivity}
/>
