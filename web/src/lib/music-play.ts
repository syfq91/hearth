/**
 * Start album, artist or single-track playback from anywhere in the app.
 *
 * Shelf cards only carry a small summary, so fetching the detail payload here
 * keeps the cards lightweight while still letting the play control queue the
 * whole album without leaving the page.
 */
import { api } from './api/client';
import type { AlbumDetail, AlbumSummary, ArtistDetail, S, TrackSummary } from './api/types';
import {
	addTracksToQueue,
	playQueue,
	player,
	toggleShuffle,
	type PlayerTrack
} from './player.svelte';

/** Format track duration in `m:ss` (empty string when missing/zero). */
export function formatDuration(seconds: number | null | undefined): string {
	if (!seconds || seconds <= 0) return '';
	const m = Math.floor(seconds / 60);
	const s = Math.floor(seconds % 60);
	return `${m}:${s.toString().padStart(2, '0')}`;
}

export function toPlayerTrack(
	track: TrackSummary | S['TrackDetail'],
	artworkUrl?: string | null,
	fallbackAlbumId?: string | null
): PlayerTrack {
	return {
		id: track.id,
		title: track.title,
		artistName: track.artist_name ?? null,
		albumTitle: track.album_title ?? null,
		streamUrl: track.stream_url,
		artworkUrl,
		albumId: track.album_id ?? fallbackAlbumId ?? null,
		favorite: track.watch_state?.favorite ?? false,
		durationSeconds: track.duration_seconds,
		replayGainTrackGain: track.replaygain_track_gain,
		replayGainTrackPeak: track.replaygain_track_peak,
		replayGainAlbumGain: track.replaygain_album_gain,
		replayGainAlbumPeak: track.replaygain_album_peak
	};
}

/** Queue a whole album, optionally starting at one of its tracks. */
export async function playAlbum(
	albumId: string,
	artworkUrl?: string | null,
	startTrackId?: string | null
): Promise<void> {
	const album = await api.get<AlbumDetail>(`/albums/${albumId}`);
	const queue: PlayerTrack[] = album.discs.flatMap((disc) =>
		disc.tracks.map((track) => toPlayerTrack(track, artworkUrl))
	);
	const start = startTrackId ? queue.findIndex((track) => track.id === startTrackId) : -1;
	await playQueue(queue, Math.max(0, start));
}

/** Add every album track to the queue without starting playback. */
export async function queueAlbum(
	albumId: string,
	artworkUrl?: string | null,
	mode: 'end' | 'next' = 'end'
): Promise<void> {
	const album = await api.get<AlbumDetail>(`/albums/${albumId}`);
	const queue: PlayerTrack[] = album.discs.flatMap((disc) =>
		disc.tracks.map((track) => toPlayerTrack(track, artworkUrl))
	);
	addTracksToQueue(queue, mode);
}

/** Queue an artist's top tracks; each track resolves its own album cover. */
export async function playArtist(artistId: string): Promise<void> {
	const artist = await api.get<ArtistDetail>(`/artists/${artistId}`);
	const queue = artist.top_tracks.map((track) => toPlayerTrack(track));
	await playQueue(queue, 0);
}

/** Start a track queue, optionally enabling shuffle first. */
export async function startTrackQueue(
	tracks: PlayerTrack[],
	shuffle = false,
	startIndex = 0
): Promise<void> {
	if (tracks.length === 0) return;
	if (shuffle && !player.shuffle) toggleShuffle();
	await playQueue(tracks, startIndex);
}

/** Queue a single track (used when it has no album to expand into). */
export async function playTrack(trackId: string, artworkUrl?: string | null): Promise<void> {
	const track = await api.get<S['TrackDetail']>(`/tracks/${trackId}`);
	await playQueue([toPlayerTrack(track, artworkUrl)], 0);
}

/**
 * Expand a list of albums into a single track queue and start playback.
 * Fetches album details in small batches to avoid saturating connections.
 */
export async function playAlbums(albums: AlbumSummary[], shuffle = false): Promise<void> {
	if (albums.length === 0) return;
	const details: AlbumDetail[] = [];
	const batchSize = 6;
	for (let i = 0; i < albums.length; i += batchSize) {
		const batch = albums.slice(i, i + batchSize);
		const loaded = await Promise.all(
			batch.map((album) => api.get<AlbumDetail>(`/albums/${album.id}`))
		);
		details.push(...loaded);
	}
	const queue: PlayerTrack[] = details.flatMap((album) => {
		const artworkUrl = album.poster?.url ?? null;
		return album.discs.flatMap((disc) =>
			disc.tracks.map((track) => toPlayerTrack(track, artworkUrl, album.id))
		);
	});
	await startTrackQueue(queue, shuffle, 0);
}
