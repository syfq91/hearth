import { api } from '../../lib/api/client';
import type {
	ActiveSessionResponse,
	AdminSystemInfoResponse,
	AuditEntry,
	GeneralSettingsResponse,
	JobResponse,
	ScannerSettingsResponse,
	TranscodeSessionResponse
} from '../../lib/api/types';
import type { PageLoad } from './$types';

export const load: PageLoad = async () => {
	const results = await Promise.allSettled([
		api.get<AdminSystemInfoResponse>('/admin/system/info'),
		api.get<ActiveSessionResponse[]>('/admin/sessions'),
		api.get<TranscodeSessionResponse[]>('/admin/transcoding/sessions'),
		api.get<JobResponse[]>('/admin/jobs', { query: { limit: 10 } }),
		api.get<AuditEntry[]>('/admin/audit', { query: { limit: 10 } }),
		api.get<ScannerSettingsResponse>('/admin/scanner/settings'),
		api.get<GeneralSettingsResponse>('/admin/settings')
	]);
	const [system, activeSessions, sessions, jobs, audit, scannerSettings, generalSettings] = results;
	const firstFailure = results.find((r) => r.status === 'rejected') as
		| PromiseRejectedResult
		| undefined;
	return {
		system: system.status === 'fulfilled' ? system.value : null,
		activeSessions: activeSessions.status === 'fulfilled' ? activeSessions.value : [],
		sessions: sessions.status === 'fulfilled' ? sessions.value : [],
		jobs: jobs.status === 'fulfilled' ? jobs.value : [],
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
