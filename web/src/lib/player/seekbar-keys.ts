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
 * Returns `null` for every other key, leaving the event untouched.
 */
export function seekbarArrowDelta(event: SeekbarKeyEvent): number | null {
	if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return null;
	event.preventDefault();
	event.stopPropagation();
	return event.key === 'ArrowRight' ? 5 : -5;
}
