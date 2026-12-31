import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { parseThemePreference, resolveTheme } from './theme.ts';

describe('theme helpers', () => {
	it('parses valid preferences and falls back to system', () => {
		assert.equal(parseThemePreference('dark'), 'dark');
		assert.equal(parseThemePreference('light'), 'light');
		assert.equal(parseThemePreference('system'), 'system');
		assert.equal(parseThemePreference('invalid'), 'system');
		assert.equal(parseThemePreference(null), 'system');
	});

	it('resolves explicit and system preferences', () => {
		assert.equal(resolveTheme('dark', true), 'dark');
		assert.equal(resolveTheme('light', false), 'light');
		assert.equal(resolveTheme('system', true), 'light');
		assert.equal(resolveTheme('system', false), 'dark');
	});
});
