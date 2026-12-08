/**
 * Simkl per-user sync settings: the Profile form loads saved values and writes
 * them back through PUT /api/v1/simkl/settings.
 *
 * Simkl endpoints are mocked so the spec runs without an active Simkl plugin
 * or outbound credentials.
 */
import { expect, test } from '@playwright/test';
import { ensureAccount, signIn } from './helpers';

interface SimklSettings {
	scrobble_movies: boolean;
	scrobble_shows: boolean;
	sync_watched_marks: boolean;
	allow_rewatch: boolean;
	min_length_minutes: number;
	auto_import: boolean;
	auto_import_hours: number;
}

test('edit Simkl sync settings from the profile page', async ({ page, request }) => {
	const pair = await ensureAccount(request);
	await signIn(page, pair);

	const initial: SimklSettings = {
		scrobble_movies: false,
		scrobble_shows: true,
		sync_watched_marks: true,
		allow_rewatch: false,
		min_length_minutes: 12,
		auto_import: true,
		auto_import_hours: 8
	};
	let stored = initial;
	let putBody: SimklSettings | null = null;

	await page.route('**/api/v1/simkl/status', (route) =>
		route.fulfill({
			status: 200,
			contentType: 'application/json',
			body: JSON.stringify({ linked: true })
		})
	);
	await page.route('**/api/v1/simkl/settings', async (route) => {
		if (route.request().method() === 'PUT') {
			putBody = route.request().postDataJSON() as SimklSettings;
			stored = putBody;
		}
		await route.fulfill({
			status: 200,
			contentType: 'application/json',
			body: JSON.stringify(stored)
		});
	});

	await page.goto('/profile');

	await expect(page.getByRole('heading', { name: 'Sync settings' })).toBeVisible();
	const movies = page.getByLabel('Scrobble movies');
	const shows = page.getByLabel('Scrobble shows');
	const marks = page.getByLabel('Mirror manual watched marks');
	const auto = page.getByLabel('Auto-import Simkl history');
	await expect(movies).not.toBeChecked();
	await expect(shows).toBeChecked();
	await expect(marks).toBeChecked();
	await expect(auto).toBeChecked();
	await expect(page.getByLabel('Minimum runtime (minutes)')).toHaveValue('12');
	await expect(page.getByLabel('Auto-import interval (hours)')).toHaveValue('8');

	await movies.check();
	await marks.uncheck();
	await page.getByLabel('Minimum runtime (minutes)').fill('20');
	await page.getByRole('button', { name: 'Save sync settings' }).click();

	await expect(page.getByText('Simkl sync settings saved.')).toBeVisible();
	expect(putBody).toEqual({
		scrobble_movies: true,
		scrobble_shows: true,
		sync_watched_marks: false,
		allow_rewatch: false,
		min_length_minutes: 20,
		auto_import: true,
		auto_import_hours: 8
	});
});

test('hide the Simkl section when the plugin is unavailable', async ({ page, request }) => {
	const pair = await ensureAccount(request);
	await signIn(page, pair);

	await page.route('**/api/v1/simkl/status', (route) =>
		route.fulfill({ status: 404, contentType: 'application/json', body: '{}' })
	);

	const status = page.waitForResponse('**/api/v1/simkl/status');
	await page.goto('/profile');
	await status;

	await expect(page.getByRole('heading', { name: 'ListenBrainz' })).toBeVisible();
	await expect(page.getByRole('heading', { name: 'Simkl' })).toHaveCount(0);
});
