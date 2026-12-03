/**
 * TV-only gamepad d-pad bridge.
 *
 * Polling reuses the existing spatial-focus action: pressing a d-pad button
 * dispatches the matching Arrow key on the app shell, where `spatialFocus`
 * already decides which element receives focus. No second focus algorithm and
 * no backend surface are involved.
 */
import type { ActionReturn } from 'svelte/action';
import { tv } from '../tv.svelte';
import {
	DPAD_BUTTONS,
	newlyPressed,
	pressedDpadButtons,
	type GamepadLike
} from './gamepad-buttons';

/** Attach to the same element as `spatialFocus`. Active only in TV mode. */
export function gamepadFocus(node: HTMLElement): ActionReturn {
	let frameId = 0;
	let previous = new Set<number>();

	function poll(): void {
		if (typeof navigator !== 'undefined' && tv.on && typeof navigator.getGamepads === 'function') {
			const pads = Array.from(navigator.getGamepads());
			const pad = pads.find((candidate) => candidate !== null && candidate.connected) as
				| GamepadLike
				| null;
			const current = pressedDpadButtons(pad);
			for (const button of newlyPressed(previous, current)) {
				const key = DPAD_BUTTONS[button];
				if (key) {
					node.dispatchEvent(
						new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true })
					);
				}
			}
			previous = current;
		} else {
			previous.clear();
		}
		frameId = requestAnimationFrame(poll);
	}

	frameId = requestAnimationFrame(poll);
	return {
		destroy() {
			cancelAnimationFrame(frameId);
		}
	};
}
