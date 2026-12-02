import assert from 'node:assert/strict';
import test from 'node:test';
import { shouldIgnorePlayerShortcut, type KeyboardTargetLike } from './keyboard-guard.ts';

/** Stand-in for `closest()` without a DOM renderer. */
function targetMatching(...selectors: string[]): KeyboardTargetLike {
	return {
		closest(selector: string) {
			const wanted = selector.split(',').map((part) => part.trim());
			return wanted.some((part) => selectors.includes(part)) ? { selectors } : null;
		}
	};
}

test('shortcuts are ignored on buttons, links, dialogs and form controls', () => {
	for (const selector of [
		'button',
		'a[href]',
		'input:not([type="range"])',
		'select',
		'textarea',
		'[role="dialog"]',
		'[role="menuitemradio"]'
	]) {
		assert.equal(shouldIgnorePlayerShortcut(targetMatching(selector)), true, selector);
	}
});

test('a control nested inside a dialog is ignored', () => {
	const nested = targetMatching('button', '[role="dialog"]');
	assert.equal(shouldIgnorePlayerShortcut(nested), true);
});

test('video, range input and plain containers keep the shortcuts', () => {
	for (const selector of ['video', 'input[type="range"]', 'div']) {
		assert.equal(shouldIgnorePlayerShortcut(targetMatching(selector)), false, selector);
	}
});

test('targets without closest() keep the shortcuts', () => {
	assert.equal(shouldIgnorePlayerShortcut(null), false);
	assert.equal(shouldIgnorePlayerShortcut(undefined), false);
	assert.equal(shouldIgnorePlayerShortcut({}), false);
});
