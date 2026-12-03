/**
 * Pure keyboard resolver for the video player.
 *
 * Window-level shortcuts are decided here so component code only dispatches
 * an action. Focus context comes from the Phase 0 guard: Space/Enter on a
 * focused control must activate that control, not playback.
 */
import { shouldIgnorePlayerShortcut } from './keyboard-guard.ts';

/** The parts of a keyboard event the resolver needs. */
export interface PlayerKeyInput {
	key: string;
	shiftKey: boolean;
	target: unknown;
}

/** Player state that changes which keys apply. */
export interface PlayerBindingContext {
	skipForwardSeconds: number;
	skipBackSeconds: number;
	hasOpenMenu: boolean;
	burnInSubtitles: boolean;
}

export type PlayerAction =
	| { type: 'togglePlay' }
	| { type: 'seekBy'; seconds: number }
	| { type: 'seekToPercent'; percent: number }
	| { type: 'seekToStart' }
	| { type: 'seekToEnd' }
	| { type: 'chapter'; direction: -1 | 1 }
	| { type: 'frameStep'; frames: -1 | 1 }
	| { type: 'rateStep'; direction: -1 | 1 }
	| { type: 'volume'; delta: number }
	| { type: 'mute' }
	| { type: 'fullscreen' }
	| { type: 'pip' }
	| { type: 'subtitleSync' }
	| { type: 'stats' }
	| { type: 'closeMenu' };

/** Resolve a key press to one player action, or `null` when it is not ours. */
export function resolvePlayerAction(
	input: PlayerKeyInput,
	context: PlayerBindingContext
): PlayerAction | null {
	if (shouldIgnorePlayerShortcut(input.target)) return null;

	if (/^[0-9]$/.test(input.key)) {
		return { type: 'seekToPercent', percent: Number(input.key) * 10 };
	}

	switch (input.key) {
		case ' ':
		case 'k':
			return { type: 'togglePlay' };
		case 'ArrowRight':
		case 'l':
			return { type: 'seekBy', seconds: context.skipForwardSeconds };
		case 'ArrowLeft':
		case 'j':
			return { type: 'seekBy', seconds: -context.skipBackSeconds };
		case 'PageUp':
			return { type: 'chapter', direction: -1 };
		case 'PageDown':
			return { type: 'chapter', direction: 1 };
		case 'ArrowUp':
			return { type: 'volume', delta: 0.05 };
		case 'ArrowDown':
			return { type: 'volume', delta: -0.05 };
		case 'Home':
			return { type: 'seekToStart' };
		case 'End':
			return { type: 'seekToEnd' };
		case ',':
			return input.shiftKey
				? { type: 'rateStep', direction: -1 }
				: { type: 'frameStep', frames: -1 };
		case '<':
			return { type: 'rateStep', direction: -1 };
		case '.':
			return input.shiftKey
				? { type: 'rateStep', direction: 1 }
				: { type: 'frameStep', frames: 1 };
		case '>':
			return { type: 'rateStep', direction: 1 };
		case 'm':
			return { type: 'mute' };
		case 'f':
			return { type: 'fullscreen' };
		case 'p':
			return { type: 'pip' };
		case 's':
			return context.burnInSubtitles ? null : { type: 'subtitleSync' };
		case 'i':
			return { type: 'stats' };
		case 'Escape':
			return context.hasOpenMenu ? { type: 'closeMenu' } : null;
		default:
			return null;
	}
}
