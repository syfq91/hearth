import type { JobResponse } from './api/types';

const JOB_TYPE_LABELS: Record<string, string> = {
	'scan.library': 'Library scan',
	'metadata.refresh': 'Metadata refresh',
	'trickplay.generate': 'Trickplay generation',
	'scrobble.listenbrainz': 'ListenBrainz scrobble',
	'plugin.scrobble': 'Plugin scrobble',
	'plugin.notify': 'Plugin notification',
	'plugin.task': 'Plugin task',
	noop: 'No-op test job'
};

export function isActiveJob(job: Pick<JobResponse, 'status'>): boolean {
	return job.status === 'running' || job.status === 'pending';
}

export function getJobProgressPct(job: Pick<JobResponse, 'progress'>): number {
	const raw = Number.isFinite(job.progress) ? job.progress : 0;
	return Math.round(Math.max(0, Math.min(1, raw)) * 100);
}

export function formatJobType(type: string): string {
	return JOB_TYPE_LABELS[type] ?? type;
}

export function getJobTargetLabel(
	job: Pick<JobResponse, 'payload'>,
	libraryNames: Record<string, string> = {}
): string | null {
	const payload = job.payload;
	if (!payload || typeof payload !== 'object') return null;
	const libraryId = typeof payload.library_id === 'string' ? payload.library_id : null;
	if (libraryId) {
		return libraryNames[libraryId] ?? `Library ${libraryId.slice(0, 8)}`;
	}
	const pluginId = typeof payload.plugin_id === 'string' ? payload.plugin_id : null;
	if (pluginId) {
		return pluginId;
	}
	return null;
}

function compareJobs(a: JobResponse, b: JobResponse): number {
	const rank = (status: string) => {
		if (status === 'running') return 0;
		if (status === 'pending') return 1;
		return 2;
	};
	const rankDiff = rank(a.status) - rank(b.status);
	if (rankDiff !== 0) return rankDiff;
	return Date.parse(b.created_at) - Date.parse(a.created_at);
}

function pickNewer(existing: JobResponse, candidate: JobResponse): JobResponse {
	return Date.parse(candidate.updated_at) >= Date.parse(existing.updated_at) ? candidate : existing;
}

export function mergeJobs(lists: JobResponse[][], maxRecent = 10): JobResponse[] {
	const byId = new Map<string, JobResponse>();
	for (const list of lists) {
		for (const job of list) {
			const prev = byId.get(job.id);
			byId.set(job.id, prev ? pickNewer(prev, job) : job);
		}
	}
	const sorted = Array.from(byId.values()).sort(compareJobs);
	const active = sorted.filter(isActiveJob);
	const recent = sorted.filter((job) => !isActiveJob(job)).slice(0, maxRecent);
	return [...active, ...recent];
}

export function upsertJob(
	jobs: JobResponse[],
	incoming: JobResponse,
	maxRecent = 10
): JobResponse[] {
	return mergeJobs([jobs, [incoming]], maxRecent);
}
