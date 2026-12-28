import test from 'node:test';
import assert from 'node:assert/strict';
import { safeExternalUrl } from './url.ts';

test('safeExternalUrl allows http and https URLs', () => {
	assert.equal(
		safeExternalUrl('https://example.com/path?a=1'),
		'https://example.com/path?a=1'
	);
	assert.equal(safeExternalUrl('http://example.com'), 'http://example.com/');
});

test('safeExternalUrl rejects non-http schemes and invalid inputs', () => {
	assert.equal(safeExternalUrl('javascript:alert(1)'), null);
	assert.equal(safeExternalUrl('data:text/html,<script>alert(1)</script>'), null);
	assert.equal(safeExternalUrl('vbscript:msgbox(1)'), null);
	assert.equal(safeExternalUrl('not a url'), null);
	assert.equal(safeExternalUrl(''), null);
	assert.equal(safeExternalUrl(null), null);
	assert.equal(safeExternalUrl(undefined), null);
});
