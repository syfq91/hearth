/** Decode-failure fallback for audio formats a browser cannot play directly. */

export type AudioTranscodeFormat = 'opus' | 'mp3' | 'aac';

/**
 * Pick the first format the server's transcode endpoint can emit and the
 * browser can decode. Opus is preferred; MP3 and AAC cover browsers without it.
 */
export function pickTranscodeFormat(canPlay: (mime: string) => boolean): AudioTranscodeFormat {
	if (canPlay('audio/ogg; codecs="opus"')) return 'opus';
	if (canPlay('audio/mpeg')) return 'mp3';
	return 'aac';
}

/** API path for a track's transcoded stream; the media token is appended separately. */
export function audioTranscodeUrl(
	trackId: string,
	format: AudioTranscodeFormat,
	start = 0
): string {
	const offset = start > 0 ? `&start=${start}` : '';
	return `/api/v1/stream/audio/${encodeURIComponent(trackId)}/transcode?format=${format}${offset}`;
}

/** MediaError codes that mean the browser will not decode this source. */
export const MEDIA_ERR_DECODE = 3;
export const MEDIA_ERR_SRC_NOT_SUPPORTED = 4;

/** True for decode and unsupported-source failures, not network or abort errors. */
export function isCodecFailure(code: number | null | undefined): boolean {
	return code === MEDIA_ERR_DECODE || code === MEDIA_ERR_SRC_NOT_SUPPORTED;
}
