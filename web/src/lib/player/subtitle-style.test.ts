import assert from 'node:assert/strict';
import test from 'node:test';
import {
	DEFAULT_SUBTITLE_STYLE,
	loadSubtitleStyle,
	normalizeSubtitleStyle,
	saveSubtitleStyle,
	subtitleCueCssVars,
	type SubtitleStorage
} from './subtitle-style.ts';

class FakeStorage implements SubtitleStorage {
	readonly values = new Map<string, string>();
	throwOnGet = false;
	throwOnSet = false;

	getItem(key: string): string | null {
		if (this.throwOnGet) throw new Error('blocked');
		return this.values.get(key) ?? null;
	}

	setItem(key: string, value: string): void {
		if (this.throwOnSet) throw new Error('blocked');
		this.values.set(key, value);
	}
}

const KEY = 'hearth.subtitle_style_v1';

test('missing storage or missing entry yields defaults', () => {
	assert.deepEqual(loadSubtitleStyle(null), DEFAULT_SUBTITLE_STYLE);
	assert.deepEqual(loadSubtitleStyle(new FakeStorage()), DEFAULT_SUBTITLE_STYLE);
});

test('malformed JSON and invalid fields fall back to defaults', () => {
	const bad = new FakeStorage();
	bad.values.set(KEY, '{not-json');
	assert.deepEqual(loadSubtitleStyle(bad), DEFAULT_SUBTITLE_STYLE);

	assert.deepEqual(
		normalizeSubtitleStyle({
			fontSize: 'huge',
			color: 'purple',
			bgOpacity: 0.42,
			edge: 'glow',
			fontFamily: 'comic'
		}),
		DEFAULT_SUBTITLE_STYLE
	);
});

test('partial valid values are preserved and missing fields filled', () => {
	assert.deepEqual(
		normalizeSubtitleStyle({ fontSize: 'large', color: 'yellow', bottomOffset: 12 }),
		{
			...DEFAULT_SUBTITLE_STYLE,
			fontSize: 'large',
			color: 'yellow',
			bottomOffset: 12
		}
	);
	assert.equal(normalizeSubtitleStyle({ bottomOffset: 99 }).bottomOffset, 25);
	assert.equal(normalizeSubtitleStyle({ bottomOffset: 0 }).bottomOffset, 2);
});

test('saving and loading round-trips valid style preferences', () => {
	const storage = new FakeStorage();
	const custom = {
		fontSize: 'xlarge' as const,
		color: 'cyan' as const,
		bgOpacity: 0.25 as const,
		edge: 'outline' as const,
		fontFamily: 'mono' as const,
		bottomOffset: 10
	};
	saveSubtitleStyle(custom, storage);
	assert.deepEqual(loadSubtitleStyle(storage), custom);
});

test('blocked storage never throws', () => {
	const storage = new FakeStorage();
	storage.throwOnGet = true;
	storage.throwOnSet = true;
	assert.deepEqual(loadSubtitleStyle(storage), DEFAULT_SUBTITLE_STYLE);
	assert.doesNotThrow(() => saveSubtitleStyle(DEFAULT_SUBTITLE_STYLE, storage));
});

test('subtitleCueCssVars maps preferences to CSS values', () => {
	const vars = subtitleCueCssVars({
		fontSize: 'large',
		color: 'yellow',
		bgOpacity: 0.5,
		edge: 'none',
		fontFamily: 'serif',
		bottomOffset: null
	});
	assert.equal(vars.fontSize, '250%');
	assert.equal(vars.color, '#fde047');
	assert.equal(vars.background, 'rgba(0, 0, 0, 0.5)');
	assert.equal(vars.textShadow, 'none');
	assert.match(vars.fontFamily, /Georgia/);
});
