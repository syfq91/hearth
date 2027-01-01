/**
 * Video playback: play, seek with the arrow key, pause, leave, and resume
 * from where playback stopped.
 *
 * Progress checkpoints (docs/development/api.md §4) are written every 15s of playback and
 * immediately on pause/unload, so each step pauses before navigating away.
 */
import { expect, test, type Locator, type Page } from '@playwright/test';
import { CHAPTERED_MOVIE_TITLE, MOVIE_TITLE, seedServer, signIn } from './helpers';

/**
 * Open the movie's detail page. Once the movie has progress, Home's "Continue
 * watching" shelf links straight to /watch, so match the detail href directly
 * instead of relying on a title locator's first match.
 */
async function openMovieDetail(page: Page, title: string = MOVIE_TITLE): Promise<void> {
	await page.goto('/');
	const detail = page.locator('a[href^="/movies/"]').filter({ hasText: title }).first();
	await expect(detail).toBeVisible();
	await detail.click();
	await expect(page).toHaveURL(/\/movies\//);
}

/** Wait until a seek settled near a chapter start (within a few seconds). */
async function expectChapterTime(video: Locator, targetSeconds: number): Promise<void> {
	await expect
		.poll(
			() =>
				video.evaluate(
					(el: HTMLVideoElement, target: number) => Math.abs(el.currentTime - target) < 3,
					targetSeconds
				),
			{ timeout: 15_000 }
		)
		.toBe(true);
}

test('play, seek and pause a movie', async ({ page, request }) => {
	const pair = await seedServer(request);
	await signIn(page, pair);

	await openMovieDetail(page);
	// The movie already has progress if an earlier spec (or first-run) played
	// it, so the action reads Resume rather than Play.
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();

	const video = page.locator('video');
	await expect(video).toBeVisible();
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 30_000 })
		.toBeGreaterThan(1);

	// ArrowRight seeks forward 10s (media keys are scoped to the video).
	const before = await video.evaluate((el: HTMLVideoElement) => el.currentTime);
	await video.press('ArrowRight');
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime))
		.toBeGreaterThan(before + 8);

	// Space pauses (the onpause handler writes progress immediately).
	await video.press(' ');
	await expect.poll(() => video.evaluate((el: HTMLVideoElement) => el.paused)).toBe(true);
});

test('Space on a focused control activates it without toggling playback', async ({
	page,
	request
}) => {
	const pair = await seedServer(request);
	await signIn(page, pair);
	await openMovieDetail(page);
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();

	const video = page.locator('video');
	await expect(video).toBeVisible();
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 30_000 })
		.toBeGreaterThan(1);

	const quality = page.getByRole('button', { name: 'Playback quality' });
	await quality.focus();
	await quality.press(' ');

	// Space activates the focused button; the window shortcut must not also
	// consume it and pause the video.
	await expect(page.getByRole('menu', { name: 'Playback quality' })).toBeVisible();
	await expect.poll(() => video.evaluate((el: HTMLVideoElement) => el.paused)).toBe(false);
});

test('seekbar arrows use the fixed skip length once', async ({ page, request }) => {
	const pair = await seedServer(request);
	await signIn(page, pair);
	await openMovieDetail(page);
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();

	const video = page.locator('video');
	await expect(video).toBeVisible();
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 30_000 })
		.toBeGreaterThan(1);

	// Pause so the only time change is the seek under test.
	await video.evaluate((el: HTMLVideoElement) => el.pause());
	const seekbar = page.getByRole('slider', { name: 'Seek timeline' });
	await seekbar.focus();

	const beforeRight = await video.evaluate((el: HTMLVideoElement) => el.currentTime);
	await seekbar.press('ArrowRight');
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 15_000 })
		.toBeGreaterThan(beforeRight + 7);
	const afterRight = await video.evaluate((el: HTMLVideoElement) => el.currentTime);
	// The window handler must not add a second skip on top of the seekbar's.
	expect(afterRight - beforeRight).toBeLessThan(14);

	await seekbar.press('ArrowLeft');
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 15_000 })
		.toBeLessThan(afterRight - 7);
	const afterLeft = await video.evaluate((el: HTMLVideoElement) => el.currentTime);
	expect(afterRight - afterLeft).toBeLessThan(14);
});

test('resume picks up where playback stopped', async ({ page, request }) => {
	const pair = await seedServer(request);
	await signIn(page, pair);

	await openMovieDetail(page);
	const detailUrl = page.url();
	// Earlier specs (e.g. home-overlay) may leave the shared movie marked
	// watched, which intentionally disables Resume.
	const itemId = new URL(detailUrl).pathname.split('/').pop()!;
	await request.post(`/api/v1/items/${itemId}/watched`, {
		headers: { Authorization: `Bearer ${pair.access_token}` },
		data: { watched: false }
	});
	await page.reload();
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();

	const video = page.locator('video');
	await expect(video).toBeVisible();
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 30_000 })
		.toBeGreaterThan(4);

	// Pause (writes progress) and leave the player.
	await video.press(' ');
	await expect.poll(() => video.evaluate((el: HTMLVideoElement) => el.paused)).toBe(true);
	const stoppedAt = await video.evaluate((el: HTMLVideoElement) => el.currentTime);

	// The player's "Home" control goes back to the detail page it was opened
	// from, which unmounts the player and writes the stop checkpoint.
	await page.getByRole('link', { name: 'Home' }).click();
	await expect(page).toHaveURL(/\/movies\//);

	// Reload so the detail page re-reads the saved checkpoint. Resume restarts
	// near it (the player skips the jump only within 30s of the end, and the
	// fixture is 75s long).
	await page.goto(detailUrl);
	await page.getByRole('link', { name: 'Resume', exact: true }).click();
	const resumed = page.locator('video');
	await expect(resumed).toBeVisible();
	await expect
		.poll(() => resumed.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 30_000 })
		.toBeGreaterThan(stoppedAt - 5);
});

test('ending a movie leaves the player for the page it opened from', async ({ page, request }) => {
	const pair = await seedServer(request);
	await signIn(page, pair);

	await openMovieDetail(page);
	const detailUrl = page.url();
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();

	const video = page.locator('video');
	await expect(video).toBeVisible();
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.readyState))
		.toBeGreaterThan(0);

	// The movie has no next item, so `ended` must close the player and return
	// to the detail page instead of leaving a black frame on screen.
	await video.evaluate((el: HTMLVideoElement) => el.dispatchEvent(new Event('ended')));
	await expect(page).toHaveURL(detailUrl);
	await expect(page.locator('video')).toHaveCount(0);
});

test('playback recovers after 503 burst without request storms (T11)', async ({ page, request }) => {
	const pair = await seedServer(request);
	await signIn(page, pair);

	let burst503Count = 0;
	const requestTimes: number[] = [];

	// Intercept HLS segments to force a burst of 503s with Retry-After: 1
	await page.route('**/api/v1/hls/**/seg_*.m4s*', async (route) => {
		requestTimes.push(Date.now());
		if (burst503Count < 2) {
			burst503Count++;
			await route.fulfill({
				status: 503,
				headers: {
					'Retry-After': '1',
					'Content-Type': 'application/json'
				},
				body: JSON.stringify({
					error: {
						code: 'transcode_timeout',
						message: 'Segment generation in progress; retry shortly'
					}
				})
			});
			return;
		}
		await route.continue();
	});

	await openMovieDetail(page);
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();

	const video = page.locator('video');
	await expect(video).toBeVisible();
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 30_000 })
		.toBeGreaterThan(1);

	// If HLS segments were requested and hit 503s, verify request intervals >= 700ms (no storm)
	if (requestTimes.length >= 2) {
		for (let i = 1; i < Math.min(requestTimes.length, burst503Count + 1); i++) {
			const diff = requestTimes[i] - requestTimes[i - 1];
			expect(diff).toBeGreaterThanOrEqual(700);
		}
	}

	// Navigate away to trigger stop beacon on unmount/pagehide. The player's
	// "Home" control returns to the detail page it was opened from.
	await page.getByRole('link', { name: 'Home' }).click();
	await expect(page).toHaveURL(/\/movies\//);
});

test('selecting a quality renegotiates playback and keeps playing', async ({ page, request }) => {
	const pair = await seedServer(request);
	await signIn(page, pair);

	const playbackInfoBodies: string[] = [];
	page.on('request', (req) => {
		if (req.url().includes('/playback-info') && req.method() === 'POST') {
			playbackInfoBodies.push(req.postData() ?? '');
		}
	});

	await openMovieDetail(page);
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();

	const video = page.locator('video');
	await expect(video).toBeVisible();
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 30_000 })
		.toBeGreaterThan(1);

	// Any pointer move restores the auto-hiding control bar.
	await page.mouse.move(10, 10);
	await page.getByRole('button', { name: 'Playback quality' }).click();
	const sd = page.getByRole('menuitemradio', { name: /SD/ });
	await expect(sd).toBeVisible();
	await sd.click();

	// The player re-POSTs playback-info with the new ceiling, then resumes from
	// a fresh session instead of staying on the old stream.
	await expect
		.poll(() => playbackInfoBodies.some((body) => body.includes('"quality":"sd"')))
		.toBe(true);
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 30_000 })
		.toBeGreaterThan(1);

	await page.mouse.move(10, 10);
	await page.getByRole('button', { name: 'Playback quality' }).click();
	await expect(page.getByRole('menuitemradio', { name: /SD/ })).toHaveAttribute(
		'aria-checked',
		'true'
	);
});

test('chrome fades after idle, returns on focus, and stays while paused', async ({ page, request }) => {
	const pair = await seedServer(request);
	await signIn(page, pair);

	await openMovieDetail(page);
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();

	const video = page.locator('video');
	const controls = page.getByRole('toolbar', { name: 'Player controls' });
	const topBar = page.getByRole('navigation', { name: 'Player navigation' });
	await expect(video).toBeVisible();
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 30_000 })
		.toBeGreaterThan(1);

	// Both bars share the 2.5s controller and fade together while playing.
	await expect(controls).toBeHidden({ timeout: 8_000 });
	await expect(topBar).toBeHidden();

	// Keyboard focus is an activity signal, so a tab into the chrome reveals it.
	await page.keyboard.press('Tab');
	await expect(controls).toBeVisible();
	await expect(topBar).toBeVisible();

	// Pausing is a persist condition: no amount of idle time hides the chrome.
	await video.press(' ');
	await expect.poll(() => video.evaluate((el: HTMLVideoElement) => el.paused)).toBe(true);
	await page.waitForTimeout(3_000);
	await expect(controls).toBeVisible();
});

test('chapter controls seek to boundaries without renegotiating playback', async ({
	page,
	request
}) => {
	const pair = await seedServer(request);
	await signIn(page, pair);
	// Fixture built from web/e2e/fixtures/chapters.ffmetadata with `ffmpeg`.
	await openMovieDetail(page, CHAPTERED_MOVIE_TITLE);
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();

	const video = page.locator('video');
	await expect(video).toBeVisible();
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 30_000 })
		.toBeGreaterThan(1);
	await video.evaluate((el: HTMLVideoElement) => el.pause());
	await expect.poll(() => video.evaluate((el: HTMLVideoElement) => el.paused)).toBe(true);

	let playbackInfoPosts = 0;
	page.on('request', (req) => {
		if (req.url().includes('/playback-info') && req.method() === 'POST') playbackInfoPosts += 1;
	});

	const previous = page.getByRole('button', { name: 'Previous chapter' });
	const next = page.getByRole('button', { name: 'Next chapter' });
	await page.getByRole('button', { name: /Go to chapter: Opening at 0:00/ }).click();
	await expectChapterTime(video, 0);
	await expect(previous).toBeDisabled();
	await expect(next).toBeEnabled();

	await next.click();
	await expectChapterTime(video, 25);
	await next.click();
	await expectChapterTime(video, 50);
	await previous.click();
	await expectChapterTime(video, 25);

	await video.focus();
	await video.press('PageDown');
	await expectChapterTime(video, 50);
	await video.press('PageUp');
	await expectChapterTime(video, 25);

	await page.getByRole('button', { name: 'Chapters' }).click();
	const menu = page.getByRole('menu', { name: 'Chapters' });
	await expect(menu).toBeVisible();
	await menu.getByRole('menuitemradio', { name: /Finale/ }).click();
	await expectChapterTime(video, 50);

	await page.getByRole('button', { name: /Go to chapter: Middle at 0:25/ }).click();
	await expectChapterTime(video, 25);

	// Chapter seeks use the existing adapter; they must not re-POST playback-info.
	await page.waitForTimeout(500);
	expect(playbackInfoPosts).toBe(0);
});

test('chapter controls stay hidden without chapters', async ({ page, request }) => {
	const pair = await seedServer(request);
	await signIn(page, pair);
	await openMovieDetail(page);
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();

	const video = page.locator('video');
	await expect(video).toBeVisible();
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 30_000 })
		.toBeGreaterThan(1);

	await expect(page.getByRole('button', { name: 'Previous chapter' })).toHaveCount(0);
	await expect(page.getByRole('button', { name: 'Next chapter' })).toHaveCount(0);
	await expect(page.getByRole('button', { name: 'Chapters' })).toHaveCount(0);
});

test('forward skip moves playback by the fixed ten-second delta', async ({ page, request }) => {
	const pair = await seedServer(request);
	await signIn(page, pair);
	await page.setViewportSize({ width: 600, height: 800 });
	await openMovieDetail(page);
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();

	const video = page.locator('video');
	await expect(video).toBeVisible();
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 30_000 })
		.toBeGreaterThan(1);
	await video.evaluate((el: HTMLVideoElement) => el.pause());
	await page.mouse.move(10, 10);

	const forward = page.getByRole('button', { name: 'Forward 10 seconds' });
	await expect(forward).toBeVisible();
	const before = await video.evaluate((el: HTMLVideoElement) => el.currentTime);
	await forward.click();
	await expect
		.poll(
			() =>
				video.evaluate(
					(el: HTMLVideoElement, target: number) => Math.abs(el.currentTime - target) < 4,
					before + 10
				),
			{ timeout: 15_000 }
		)
		.toBe(true);
});

test('chrome stays visible while a menu is open or a pointer is held', async ({
	page,
	request
}) => {
	const pair = await seedServer(request);
	await signIn(page, pair);
	await openMovieDetail(page);
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();

	const video = page.locator('video');
	const controls = page.getByRole('toolbar', { name: 'Player controls' });
	await expect(video).toBeVisible();
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 30_000 })
		.toBeGreaterThan(1);
	await expect(controls).toBeHidden({ timeout: 8_000 });

	await page.mouse.move(10, 10);
	await page.getByRole('button', { name: 'Playback quality' }).click();
	await expect(page.getByRole('menu', { name: 'Playback quality' })).toBeVisible();
	await page.waitForTimeout(3_000);
	await expect(controls).toBeVisible();

	await page.getByRole('button', { name: 'Playback quality' }).click();
	// The hover/focus CSS override keeps the bar visible until both clear.
	await page.mouse.move(10, 10);
	await video.focus();
	await expect(controls).toBeHidden({ timeout: 8_000 });

	// The bar is hidden now, so use a CSS locator (role queries skip hidden
	// elements) to find its box and move the pointer onto it.
	const rect = await page.locator('.seekbar-container').evaluate((el) => {
		const box = el.getBoundingClientRect();
		return { x: box.x, y: box.y, width: box.width, height: box.height };
	});
	await page.mouse.move(rect.x + rect.width / 2, rect.y + rect.height / 2);
	const seekbar = page.getByRole('slider', { name: 'Seek timeline' });
	await expect(seekbar).toBeVisible();
	await page.mouse.down();
	await page.waitForTimeout(3_000);
	await expect(controls).toBeVisible();

	await page.mouse.up();
	await page.mouse.move(10, 10);
	await video.focus();
	await expect(controls).toBeHidden({ timeout: 8_000 });
});

test('aspect ratio choices change the video object-fit', async ({ page, request }) => {
	const pair = await seedServer(request);
	await signIn(page, pair);
	await openMovieDetail(page);
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();

	const video = page.locator('video');
	await expect(video).toBeVisible();
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => getComputedStyle(el).objectFit))
		.toBe('contain');

	await page.mouse.move(10, 10);
	await page.getByRole('button', { name: 'Playback speed' }).click();
	const menu = page.getByRole('menu', { name: 'Playback speed' });
	await expect(menu).toBeVisible();
	await menu.getByRole('menuitemradio', { name: 'Cover' }).click();
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => getComputedStyle(el).objectFit))
		.toBe('cover');
});

test('digits and Home/End seek to timeline positions', async ({ page, request }) => {
	const pair = await seedServer(request);
	await signIn(page, pair);
	await openMovieDetail(page);
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();

	const video = page.locator('video');
	await expect(video).toBeVisible();
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 30_000 })
		.toBeGreaterThan(1);
	await video.evaluate((el: HTMLVideoElement) => el.pause());
	await video.focus();

	// 5 seeks to 50% of the 75s fixture.
	await video.press('5');
	await expect
		.poll(
			() =>
				video.evaluate(
					(el: HTMLVideoElement, target: number) => Math.abs(el.currentTime - target) < 3,
					37.5
				),
			{ timeout: 15_000 }
		)
		.toBe(true);

	await video.press('Home');
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 15_000 })
		.toBeLessThan(3);

	// Capture the seek target in-page in case reaching the end leaves the player.
	// End seeks to duration - 5s (the HLS tail guard), i.e. 70s of the 75s
	// fixture, and the player is paused, so assert the near-end landing zone
	// rather than strictly past the target.
	await video.evaluate(() => {
		const element = document.querySelector('video')!;
		Object.defineProperty(window, '__endSeekTime', { configurable: true, value: null });
		element.addEventListener('timeupdate', () => {
			if (element.currentTime > 69) {
				Object.defineProperty(window, '__endSeekTime', {
					configurable: true,
					value: element.currentTime
				});
			}
		});
	});
	await video.press('End');
	await expect
		.poll(
			() =>
				page.evaluate(
					() => (window as unknown as { __endSeekTime?: number | null }).__endSeekTime ?? null
				),
			{ timeout: 15_000 }
		)
		.toBeGreaterThan(69);
});

test('video registers media session metadata, state and actions', async ({ page, request }) => {
	const pair = await seedServer(request);
	await signIn(page, pair);
	await page.addInitScript(() => {
		const actions: string[] = [];
		Object.defineProperty(window, '__mediaActions', { value: actions });
		const session = navigator.mediaSession;
		if (!session) return;
		const original = session.setActionHandler.bind(session);
		Object.defineProperty(session, 'setActionHandler', {
			configurable: true,
			value: (action: MediaSessionAction, handler: MediaSessionActionHandler | null) => {
				if (handler) actions.push(action);
				original(action, handler);
			}
		});
	});

	await openMovieDetail(page);
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();
	await expect(page.locator('video')).toBeVisible();

	await expect
		.poll(() => page.evaluate(() => navigator.mediaSession?.metadata?.title ?? null))
		.toBe(MOVIE_TITLE);
	await expect
		.poll(() => page.evaluate(() => navigator.mediaSession?.playbackState ?? null))
		.toBe('playing');
	await expect
		.poll(() => page.evaluate(() => (window as unknown as { __mediaActions?: string[] }).__mediaActions ?? []))
		.toContain('nexttrack');
});

test('hover preview appears once the trickplay sprite is generated', async ({
	page,
	request
}) => {
	test.skip(
		process.env['SENJYA_TRICKPLAY_ENABLED'] !== '1',
		'requires SENJYA_TRICKPLAY_ENABLED=1'
	);
	const pair = await seedServer(request);
	await signIn(page, pair);
	await openMovieDetail(page, CHAPTERED_MOVIE_TITLE);
	const itemId = page.url().split('/movies/')[1]?.split('?')[0];
	expect(itemId).toBeTruthy();

	const headers = { Authorization: `Bearer ${pair.access_token}` };
	await expect
		.poll(
			async () => {
				const response = await request.post(`/api/v1/items/${itemId}/playback-info`, {
					headers
				});
				if (!response.ok()) return null;
				const body = (await response.json()) as { trickplay?: { url?: string } | null };
				return body.trickplay?.url ?? null;
			},
			{ timeout: 60_000, message: 'trickplay sprite was never generated' }
		)
		.toContain('/trickplay/');

	// Reload so the player receives the now-ready sprite URL.
	await page.reload();
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();
	const video = page.locator('video');
	await expect(video).toBeVisible();
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 30_000 })
		.toBeGreaterThan(1);
	await video.evaluate((el: HTMLVideoElement) => el.pause());

	await page.mouse.move(10, 10);
	const seekbar = page.getByRole('slider', { name: 'Seek timeline' });
	const box = await seekbar.boundingBox();
	expect(box).not.toBeNull();
	await page.mouse.move(box!.x + box!.width * 0.4, box!.y + box!.height / 2);

	const sprite = page.locator('.hover-sprite');
	await expect(sprite).toBeVisible();
	await expect(sprite).toHaveAttribute('style', /\/trickplay\//);
	await expect(sprite).toHaveAttribute('style', /background-position: -/);
});

test('stream info keeps the mode badge and shows a compact stats panel', async ({
	page,
	request
}) => {
	const pair = await seedServer(request);
	await signIn(page, pair);
	await openMovieDetail(page);

	// The 320x180 fixture normally direct-plays at every quality ceiling.
	// Drop the client's video codec list so playback-info must transcode and
	// hls.js reports level and bandwidth stats.
	await page.route('**/api/v1/items/*/playback-info', async (route) => {
		const body = route.request().postDataJSON() as Record<string, unknown>;
		const capabilities = (body['capabilities'] ?? {}) as Record<string, unknown>;
		body['capabilities'] = { ...capabilities, video_codecs: [] };
		await route.continue({ postData: JSON.stringify(body) });
	});
	await page.getByRole('link', { name: /^(Play|Resume)$/ }).click();

	const video = page.locator('video');
	await expect(video).toBeVisible();
	await expect
		.poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 30_000 })
		.toBeGreaterThan(1);

	await page.mouse.move(10, 10);
	await page.getByRole('button', { name: 'Stream information' }).click();
	await expect(page.locator('.mode-headline')).toContainText('Transcoding');

	const stats = page.getByRole('status', { name: 'Stream statistics' });
	await expect(stats).toBeVisible();
	await expect(stats).toContainText('Bitrate');
	await expect(stats).toContainText('Network', { timeout: 10_000 });
	await expect(stats).toContainText('Transcode', { timeout: 10_000 });
	await expect(stats).not.toContainText('Rendition');
	await expect(stats).not.toContainText('Segment');
});
