/**
 * Arrow keys owned by the seekbar.
 *
 * The seekbar handles +/-5s; the window handler handles +/-10s. When the
 * seekbar does not consume its arrow key both handlers run and the seek
 * becomes +/-15s (UI-008).
 */

/** The subset of `KeyboardEvent` this handler needs. */
export interface SeekbarKeyEvent {
	key: string;
	preventDefault(): void;
	stopPropagation(): void;
}

/**
 * Consume a seekbar arrow key and return its content-time delta in seconds.
 * Defaults to the legacy +/-5s; callers pass configured skip lengths. Returns
 * `null` for every other key, leaving the event untouched.
 */
export function seekbarArrowDelta(
	event: SeekbarKeyEvent,
	forwardSeconds = 5,
	backSeconds = 5
): number | null {
	if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return null;
	event.preventDefault();
	event.stopPropagation();
	return event.key === 'ArrowRight' ? forwardSeconds : -backSeconds;
}
