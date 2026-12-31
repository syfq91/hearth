type LogLevel = 'debug' | 'warn' | 'error';

function write(level: LogLevel, scope: string, ...args: unknown[]): void {
	console[level](`[${scope}]`, ...args);
}

/** Minimal scoped logger used by player and media engine modules. */
export const logger = {
	debug(scope: string, ...args: unknown[]): void {
		write('debug', scope, ...args);
	},
	warn(scope: string, ...args: unknown[]): void {
		write('warn', scope, ...args);
	},
	error(scope: string, ...args: unknown[]): void {
		write('error', scope, ...args);
	}
};
