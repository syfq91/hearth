import { api } from '../../lib/api/client';
import { mergeJobs } from '../../lib/jobs';
import type {
	ActiveSessionResponse,
	AdminSystemInfoResponse,
	AuditEntry,
	GeneralSettingsResponse,
	JobResponse,
	LibrarySummary,
	ScannerSettingsResponse,
	TranscodeSessionResponse
} from '../../lib/api/types';
import type { PageLoad } from './$types';

export const load: PageLoad = async () => {
	const results = await Promise.allSettled([
		api.get<AdminSystemInfoResponse>('/admin/system/info'),
		api.get<ActiveSessionResponse[]>('/admin/sessions'),
		api.get<TranscodeSessionResponse[]>('/admin/transcoding/sessions'),
		api.get<JobResponse[]>('/admin/jobs', { query: { status: 'running', limit: 50 }, cache: false }),
		api.get<JobResponse[]>('/admin/jobs', { query: { status: 'pending', limit: 50 }, cache: false }),
		api.get<JobResponse[]>('/admin/jobs', { query: { limit: 15 }, cache: false }),
		api.get<LibrarySummary[]>('/libraries', { cache: false }),
		api.get<AuditEntry[]>('/admin/audit', { query: { limit: 10 } }),
		api.get<ScannerSettingsResponse>('/admin/scanner/settings'),
		api.get<GeneralSettingsResponse>('/admin/settings')
	]);
	const [
		system,
		activeSessions,
		sessions,
		runningJobs,
		pendingJobs,
		recentJobs,
		libraries,
		audit,
		scannerSettings,
		generalSettings
	] = results;
	const firstFailure = results.find((r) => r.status === 'rejected') as
		| PromiseRejectedResult
		| undefined;
	const libraryNames: Record<string, string> = {};
	if (libraries.status === 'fulfilled') {
		for (const lib of libraries.value) {
			libraryNames[lib.id] = lib.name;
		}
	}
	const jobs = mergeJobs(
		[
			runningJobs.status === 'fulfilled' ? runningJobs.value : [],
			pendingJobs.status === 'fulfilled' ? pendingJobs.value : [],
			recentJobs.status === 'fulfilled' ? recentJobs.value : []
		],
		10
	);
	return {
		system: system.status === 'fulfilled' ? system.value : null,
		activeSessions: activeSessions.status === 'fulfilled' ? activeSessions.value : [],
		sessions: sessions.status === 'fulfilled' ? sessions.value : [],
		jobs,
		libraryNames,
		audit: audit.status === 'fulfilled' ? audit.value : [],
		scannerSettings: scannerSettings.status === 'fulfilled' ? scannerSettings.value : null,
		generalSettings: generalSettings.status === 'fulfilled' ? generalSettings.value : null,
		error: firstFailure
			? firstFailure.reason instanceof Error
				? firstFailure.reason.message
				: String(firstFailure.reason)
			: null
	};
};
