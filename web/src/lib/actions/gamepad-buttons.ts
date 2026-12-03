/**
 * Pure d-pad edge detection for the TV gamepad bridge.
 * Kept free of runes and DOM so the repo's plain-Node test runner can use it.
 */

/** Standard Gamepad d-pad button indices. */
export const DPAD_BUTTONS: Record<number, string> = {
	12: 'ArrowUp',
	13: 'ArrowDown',
	14: 'ArrowLeft',
	15: 'ArrowRight'
};

/** Minimal gamepad shape used by the pure helpers. */
export interface GamepadLike {
	connected?: boolean;
	buttons: readonly { pressed: boolean }[];
}

/** Currently held d-pad buttons, as standard button indices. */
export function pressedDpadButtons(pad: GamepadLike | null | undefined): Set<number> {
	const held = new Set<number>();
	if (!pad) return held;
	for (const button of Object.keys(DPAD_BUTTONS)) {
		const index = Number(button);
		if (pad.buttons[index]?.pressed) held.add(index);
	}
	return held;
}

/** Buttons pressed since the previous poll (edge detection). */
export function newlyPressed(previous: ReadonlySet<number>, current: ReadonlySet<number>): number[] {
	return [...current].filter((button) => !previous.has(button));
}
