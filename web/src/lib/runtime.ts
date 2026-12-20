/** Human-readable runtime for detail pages: "24m", "2h", "2h 4m". */
export function formatRuntime(seconds: number | null | undefined): string | null {
	if (!seconds || seconds <= 0) return null;
	const minutes = Math.round(seconds / 60);
	const hours = Math.floor(minutes / 60);
	const remainder = minutes % 60;
	if (hours === 0) return `${remainder}m`;
	if (remainder === 0) return `${hours}h`;
	return `${hours}h ${remainder}m`;
}

/**
 * Format an ISO release/air date (`YYYY-MM-DD`) in the user's locale without
 * shifting the calendar day across timezones.
 */
export function formatReleaseDate(value: string | null | undefined, locale?: string): string | null {
	const trimmed = value?.trim();
	if (!trimmed) return null;
	const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(trimmed);
	if (!match) return trimmed;
	const year = Number(match[1]);
	const month = Number(match[2]);
	const day = Number(match[3]);
	const date = new Date(year, month - 1, day);
	if (
		Number.isNaN(date.getTime()) ||
		date.getFullYear() !== year ||
		date.getMonth() !== month - 1 ||
		date.getDate() !== day
	) {
		return trimmed;
	}
	return new Intl.DateTimeFormat(locale, {
		month: 'numeric',
		day: 'numeric',
		year: 'numeric'
	}).format(date);
}

/** Format the wall-clock time playback would finish, e.g. "Ends at 9:29 AM". */
export function formatEndsAt(
	runtimeSeconds: number | null | undefined,
	positionMs: number | null | undefined = 0,
	now: Date = new Date(),
	locale?: string
): string | null {
	if (!runtimeSeconds || runtimeSeconds <= 0) return null;
	const totalMs = runtimeSeconds * 1000;
	const elapsedMs = positionMs && positionMs > 0 ? positionMs : 0;
	const remainingMs = totalMs - elapsedMs;
	if (remainingMs <= 0) return null;
	const endsAt = new Date(now.getTime() + remainingMs);
	const formatted = new Intl.DateTimeFormat(locale, {
		hour: 'numeric',
		minute: '2-digit'
	}).format(endsAt);
	return `Ends at ${formatted}`;
}
