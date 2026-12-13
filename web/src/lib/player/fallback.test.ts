import test from 'node:test';
import assert from 'node:assert';
import {
	audioTranscodeUrl,
	isCodecFailure,
	pickTranscodeFormat
} from './fallback.ts';

test('pickTranscodeFormat prefers Opus when the browser decodes it', () => {
	const format = pickTranscodeFormat(
		(mime) => mime === 'audio/ogg; codecs="opus"' || mime === 'audio/mpeg'
	);
	assert.strictEqual(format, 'opus');
});

test('pickTranscodeFormat falls back to MP3 when Opus is unavailable', () => {
	const format = pickTranscodeFormat((mime) => mime === 'audio/mpeg');
	assert.strictEqual(format, 'mp3');
});

test('pickTranscodeFormat falls back to AAC when nothing is reported', () => {
	assert.strictEqual(pickTranscodeFormat(() => false), 'aac');
});

test('audioTranscodeUrl targets the track transcode endpoint with the chosen format', () => {
	assert.strictEqual(
		audioTranscodeUrl('01a1a749-3e1a-7b96-baf2-4277f45d458b', 'opus'),
		'/api/v1/stream/audio/01a1a749-3e1a-7b96-baf2-4277f45d458b/transcode?format=opus'
	);
});

test('audioTranscodeUrl adds a start offset when seeking a transcode', () => {
	assert.strictEqual(
		audioTranscodeUrl('track', 'mp3', 42.5),
		'/api/v1/stream/audio/track/transcode?format=mp3&start=42.5'
	);
});

test('isCodecFailure accepts decode and unsupported-source errors only', () => {
	assert.strictEqual(isCodecFailure(3), true);
	assert.strictEqual(isCodecFailure(4), true);
	assert.strictEqual(isCodecFailure(1), false);
	assert.strictEqual(isCodecFailure(2), false);
	assert.strictEqual(isCodecFailure(null), false);
	assert.strictEqual(isCodecFailure(undefined), false);
});
