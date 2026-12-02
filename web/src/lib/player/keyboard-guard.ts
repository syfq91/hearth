/**
 * Guard for the player's window-level keyboard shortcuts.
 *
 * Space and Enter on a focused button, link or dialog control must activate
 * that control, not toggle playback (UI-007). Range inputs stay eligible:
 * the volume slider is driven by the same arrow-key shortcuts.
 */

const INTERACTIVE_SELECTOR = [
	'button',
	'a[href]',
	'input:not([type="range"])',
	'select',
	'textarea',
	'summary',
	'[role="button"]',
	'[role="link"]',
	'[role="menuitem"]',
	'[role="menuitemradio"]',
	'[role="menuitemcheckbox"]',
	'[role="dialog"]',
	'[contenteditable="true"]'
].join(', ');

/** The part of `EventTarget` the guard needs. */
export interface KeyboardTargetLike {
	closest(selector: string): unknown | null;
}

/** True when a key event originated from an interactive control. */
export function shouldIgnorePlayerShortcut(target: unknown): boolean {
	const element = target as KeyboardTargetLike | null;
	if (!element || typeof element.closest !== 'function') return false;
	return element.closest(INTERACTIVE_SELECTOR) !== null;
}
