/**
 * Remembers the page the user was on before opening the video player.
 *
 * The root layout records every non-player URL. The watch route reads it when
 * playback ends with no next item so the player can leave. Player-to-player
 * navigation is ignored, so a chain of episodes still returns to the original
 * page rather than to the previous episode.
 */
let returnTarget: string | null = null;

/** Record a path (`pathname` plus `search` plus `hash`) unless it is a player. */
export function rememberPage(path: string): void {
	if (path === '/watch' || path.startsWith('/watch/')) return;
	returnTarget = path;
}

/** Path to return to after playback, or `null` for a direct player load. */
export function getReturnTarget(): string | null {
	return returnTarget;
}

/** Clear the remembered path. Used by tests and full sign-outs. */
export function resetReturnTarget(): void {
	returnTarget = null;
}
