/**
 * Series browsing: episode cards carry the same playback/state controls as
 * home posters, and episode titles open details instead of starting playback.
 */
import { expect, test } from '@playwright/test';
import {
	EPISODE_TITLE,
	seedSeries,
	seedServer,
	signIn
} from './helpers';

test('episode stills offer play, played and favourite controls', async ({ page, request }) => {
	const pair = await seedServer(request);
	const seriesId = await seedSeries(request, pair);
	await signIn(page, pair);
	await page.goto(`/series/${seriesId}`);

	const row = page
		.locator('li.episode')
		.filter({ has: page.getByRole('link', { name: `Details for ${EPISODE_TITLE}` }) });
	await expect(row).toBeVisible();
	await expect(row.getByRole('link', { name: `Play ${EPISODE_TITLE}` })).toHaveAttribute(
		'href',
		/\/watch\//
	);

	const still = row.locator('.poster-wrap');
	await still.hover();
	const played = row.getByRole('button', {
		name: new RegExp(`Mark ${EPISODE_TITLE} as (played|unwatched)`)
	});
	await expect(played).toHaveAttribute('aria-pressed', 'false');
	await played.click();
	await expect(played).toHaveAttribute('aria-pressed', 'true');
	await expect(row.getByText('Watched')).toBeVisible();

	const favourite = row.getByRole('button', {
		name: new RegExp(`(Add ${EPISODE_TITLE} to favorites|Remove ${EPISODE_TITLE} from favorites)`)
	});
	await expect(favourite).toHaveAttribute('aria-pressed', 'false');
	await favourite.click();
	await expect(favourite).toHaveAttribute('aria-pressed', 'true');
});

test('episode still and title open details, not playback', async ({ page, request }) => {
	const pair = await seedServer(request);
	const seriesId = await seedSeries(request, pair);
	await signIn(page, pair);
	await page.goto(`/series/${seriesId}`);

	const row = page
		.locator('li.episode')
		.filter({ has: page.getByRole('link', { name: `Details for ${EPISODE_TITLE}` }) });
	await expect(row).toBeVisible();
	await expect(row.locator('.still-link')).toHaveAttribute('href', /\/episodes\//);

	const title = row.locator('.episode-title a');
	await expect(title).toHaveAttribute('href', /\/episodes\//);
	await title.click();
	await expect(page).toHaveURL(/\/episodes\//);
	await expect(page.getByRole('heading', { level: 1 })).toContainText(EPISODE_TITLE);
});

test('a late next-episode lookup cannot show the previous episode prompt', async ({
	page,
	request
}) => {
	const pair = await seedServer(request);
	const seriesId = await seedSeries(request, pair);
	await signIn(page, pair);
	await page.goto(`/series/${seriesId}`);

	const first = page.getByRole('link', { name: `Play ${EPISODE_TITLE}` });
	const second = page.getByRole('link', { name: 'Play The Departure' });
	await expect(first).toBeVisible();
	await expect(second).toBeVisible();
	const firstHref = (await first.getAttribute('href'))!;
	const secondHref = (await second.getAttribute('href'))!;

	await page.goto(firstHref);
	const video = page.locator('video');
	await expect(video).toBeVisible();

	// Hold the first episode's lookup so navigation happens before it resolves.
	let releaseLookup: (() => void) | undefined;
	let delayed = false;
	await page.route('**/api/v1/episodes/*', async (route) => {
		if (route.request().method() === 'GET' && !delayed) {
			delayed = true;
			await new Promise<void>((resolve) => {
				releaseLookup = resolve;
			});
		}
		await route.continue();
	});

	await video.evaluate((el: HTMLVideoElement) => el.dispatchEvent(new Event('ended')));
	await expect.poll(() => typeof releaseLookup).toBe('function');

	// An in-app link keeps the watch component mounted, as Play next episode does.
	await page.evaluate((href) => {
		const link = document.createElement('a');
		link.href = href;
		link.id = 'test-next-link';
		link.textContent = 'Next episode';
		document.body.appendChild(link);
	}, secondHref);
	await page.locator('#test-next-link').click();
	await expect(page).toHaveURL(secondHref);

	releaseLookup!();
	await page.waitForTimeout(1_000);
	await expect(page).toHaveURL(secondHref);
	await expect(page.getByRole('dialog', { name: 'Up next' })).toHaveCount(0);
});

test('episode detail preselects or disables subtitles before playback', async ({
	page,
	request
}) => {
	const pair = await seedServer(request);
	const seriesId = await seedSeries(request, pair);
	await signIn(page, pair);
	await page.goto(`/series/${seriesId}`);
	await page
		.locator('li.episode')
		.filter({ has: page.getByRole('link', { name: `Details for ${EPISODE_TITLE}` }) })
		.locator('.episode-title a')
		.click();
	await expect(page).toHaveURL(/\/episodes\//);
	const detailUrl = page.url();

	const picker = page.getByRole('combobox', { name: 'Subtitles' });
	await expect(picker).toBeVisible();
	const options = picker.locator('option');
	await expect(options).toHaveCount(2);
	const track = options.filter({ hasText: 'English' });
	const value = await track.getAttribute('value');
	expect(value, 'the sidecar subtitle should be offered').toMatch(/^ext:/);

	let payload: { subtitle_id?: string | null } | undefined;
	await page.route('**/api/v1/items/*/playback-info', async (route) => {
		payload = route.request().postDataJSON() as typeof payload;
		await route.continue();
	});

	await picker.selectOption(value!);
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();
	await expect(page).toHaveURL(/\/watch\//);
	await expect.poll(() => payload?.subtitle_id).toBe(value!.slice('ext:'.length));

	await page.goto(detailUrl);
	payload = undefined;
	await page.getByRole('combobox', { name: 'Subtitles' }).selectOption('off');
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();
	await expect(page).toHaveURL(/\/watch\//);
	await expect.poll(() => payload?.subtitle_id ?? null).toBeNull();
});
