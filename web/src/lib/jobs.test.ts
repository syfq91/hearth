import assert from 'node:assert/strict';
import test from 'node:test';

import type { JobResponse } from './api/types.ts';
import {
	formatJobType,
	getJobProgressPct,
	getJobTargetLabel,
	isActiveJob,
	mergeJobs,
	upsertJob
} from './jobs.ts';

function makeJob(overrides: Partial<JobResponse> = {}): JobResponse {
	return {
		id: 'job-1',
		type: 'scan.library',
		payload: {},
		status: 'pending',
		progress: 0,
		error: null,
		result: null,
		attempts: 0,
		max_attempts: 3,
		run_after: '2026-12-27T10:00:00Z',
		claimed_by: null,
		cancel_requested: false,
		created_at: '2026-12-27T10:00:00Z',
		updated_at: '2026-12-27T10:00:00Z',
		started_at: null,
		finished_at: null,
		...overrides
	};
}

test('classifies active vs finished jobs', () => {
	assert.equal(isActiveJob(makeJob({ status: 'running' })), true);
	assert.equal(isActiveJob(makeJob({ status: 'pending' })), true);
	assert.equal(isActiveJob(makeJob({ status: 'succeeded' })), false);
	assert.equal(isActiveJob(makeJob({ status: 'failed' })), false);
	assert.equal(isActiveJob(makeJob({ status: 'cancelled' })), false);
});

test('clamps progress percentage between 0 and 100', () => {
	assert.equal(getJobProgressPct(makeJob({ progress: -0.2 })), 0);
	assert.equal(getJobProgressPct(makeJob({ progress: 0.456 })), 46);
	assert.equal(getJobProgressPct(makeJob({ progress: 1.5 })), 100);
});

test('formats known job types and falls back to raw type', () => {
	assert.equal(formatJobType('scan.library'), 'Library scan');
	assert.equal(formatJobType('metadata.refresh'), 'Metadata refresh');
	assert.equal(formatJobType('custom.job'), 'custom.job');
});

test('resolves target library name or short id from payload', () => {
	assert.equal(
		getJobTargetLabel(
			makeJob({ payload: { library_id: '12345678-aaaa-bbbb-cccc-000000000000' } }),
			{ '12345678-aaaa-bbbb-cccc-000000000000': 'Movies' }
		),
		'Movies'
	);
	assert.equal(
		getJobTargetLabel(
			makeJob({ payload: { library_id: '12345678-aaaa-bbbb-cccc-000000000000' } }),
			{}
		),
		'Library 12345678'
	);
	assert.equal(getJobTargetLabel(makeJob({ payload: { plugin_id: 'lastfm' } })), 'lastfm');
	assert.equal(getJobTargetLabel(makeJob({ payload: {} })), null);
});

test('merges and deduplicates keeping newest updated_at and active jobs uncapped', () => {
	const oldRunning = makeJob({
		id: 'run-1',
		status: 'running',
		progress: 0.2,
		created_at: '2026-12-27T09:00:00Z',
		updated_at: '2026-12-27T09:01:00Z'
	});
	const newRunning = makeJob({
		id: 'run-1',
		status: 'running',
		progress: 0.65,
		created_at: '2026-12-27T09:00:00Z',
		updated_at: '2026-12-27T09:02:00Z'
	});
	const pending = makeJob({
		id: 'pend-1',
		status: 'pending',
		created_at: '2026-12-27T10:05:00Z',
		updated_at: '2026-12-27T10:05:00Z'
	});
	const done1 = makeJob({
		id: 'done-1',
		status: 'succeeded',
		created_at: '2026-12-27T10:10:00Z',
		updated_at: '2026-12-27T10:10:00Z'
	});
	const done2 = makeJob({
		id: 'done-2',
		status: 'failed',
		created_at: '2026-12-27T10:08:00Z',
		updated_at: '2026-12-27T10:08:00Z'
	});

	const merged = mergeJobs([[oldRunning, done2], [pending, newRunning, done1]], 1);
	assert.deepEqual(
		merged.map((j) => j.id),
		['run-1', 'pend-1', 'done-1']
	);
	assert.equal(merged[0]?.progress, 0.65);
});

test('upserts an SSE job update and moves finished jobs out of active order', () => {
	const running = makeJob({
		id: 'job-a',
		status: 'running',
		progress: 0.4,
		created_at: '2026-12-27T10:00:00Z',
		updated_at: '2026-12-27T10:01:00Z'
	});
	const updated = makeJob({
		id: 'job-a',
		status: 'succeeded',
		progress: 1,
		created_at: '2026-12-27T10:00:00Z',
		updated_at: '2026-12-27T10:02:00Z'
	});
	const result = upsertJob([running], updated, 10);
	assert.equal(result.length, 1);
	assert.equal(result[0]?.status, 'succeeded');
	assert.equal(result[0]?.progress, 1);
});
