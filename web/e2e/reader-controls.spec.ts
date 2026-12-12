/**
 * EPUB reader header controls and page tap gestures.
 */
import { expect, test } from '@playwright/test';
import { ALBUM_TITLE, BOOK_TITLE, TRACK_TITLE, seedServer, signIn } from './helpers';

async function openEpub(page: import('@playwright/test').Page): Promise<void> {
	await page.goto('/books');
	await page.getByRole('link', { name: BOOK_TITLE }).first().click();
	await expect(page.getByRole('heading', { level: 1, name: BOOK_TITLE })).toBeVisible();
	// The books spec may have already started this book in the shared server.
	await page.getByRole('link', { name: /^(Read|Resume) EPUB$/ }).first().click();
	await expect(page).toHaveURL(/\/read\?format=epub$/);
	await expect(page.getByRole('button', { name: 'Next page' })).toBeEnabled({ timeout: 30_000 });
}

test('EPUB reader: TOC, settings, header toggle and tap-to-turn', async ({ page, request }) => {
	const pair = await seedServer(request);
	await signIn(page, pair);
	await openEpub(page);

	const percentage = page.locator('.percentage');
	const viewport = page.locator('.reader-viewport');

	// The header is a transparent gradient overlay, like the video player.
	const headerBackground = await page
		.locator('.reader-header')
		.evaluate((el) => getComputedStyle(el).backgroundColor);
	expect(headerBackground).toBe('rgba(0, 0, 0, 0)');
	// No slash divider; the title uses the video player's bold white styling.
	await expect(page.locator('.reader-header .divider')).toHaveCount(0);
	const titleStyle = await page
		.locator('.reader-header .crumbs')
		.evaluate((el) => {
			const style = getComputedStyle(el);
			return { color: style.color, weight: style.fontWeight };
		});
	expect(titleStyle).toEqual({ color: 'rgb(255, 255, 255)', weight: '600' });

	// The format badge is gone.
	await expect(page.getByText('EPUB', { exact: true })).toHaveCount(0);
	// The footer shows the chapter and section progress.
	await expect(page.locator('.chapter')).toBeVisible();
	await expect(page.locator('.counter')).toHaveText(/^[1-9]\d* \/ \d+$/);

	// Tapping the right third advances the page and hides the header.
	const before = Number.parseInt((await percentage.textContent()) ?? '0', 10);
	let box = (await viewport.boundingBox())!;
	await page.mouse.click(box.x + box.width * 0.85, box.y + box.height / 2);
	await expect
		.poll(async () => Number.parseInt((await percentage.textContent()) ?? '0', 10))
		.toBeGreaterThan(before);
	await expect(page.locator('.reader-header')).toBeHidden();

	// Tapping the middle toggles the header without resizing the reading area.
	const viewportHeight = (await viewport.boundingBox())!.height;
	box = (await viewport.boundingBox())!;
	await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
	await expect(page.locator('.reader-header')).toBeVisible();
	await expect(page.locator('.epub-shell .edge-nav.next')).toBeVisible();
	expect((await viewport.boundingBox())!.height).toBe(viewportHeight);
	box = (await viewport.boundingBox())!;
	await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
	await expect(page.locator('.reader-header')).toBeHidden();
	await expect(page.locator('.epub-shell .edge-nav.next')).toBeHidden();
	expect((await viewport.boundingBox())!.height).toBe(viewportHeight);
	box = (await viewport.boundingBox())!;
	await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
	await expect(page.locator('.reader-header')).toBeVisible();

	// The chapter button lists the book's TOC.
	await page.getByRole('button', { name: 'Chapters' }).click();
	const menu = page.getByRole('menu', { name: 'Chapters' });
	await expect(menu).toBeVisible();
	await expect(menu.getByRole('menuitem').first()).toBeVisible();

	// Hiding the header closes any open menu, and a middle tap restores it.
	box = (await viewport.boundingBox())!;
	await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
	await expect(page.locator('.reader-header')).toBeHidden();
	await expect(menu).toBeHidden();
	box = (await viewport.boundingBox())!;
	await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
	await expect(page.locator('.reader-header')).toBeVisible();

	// Settings are applied and persisted.
	await page.getByRole('button', { name: 'Reader settings' }).click();
	const dialog = page.getByRole('dialog', { name: 'Reader settings' });
	await expect(dialog).toBeVisible();
	for (let i = 0; i < 4; i++) await dialog.getByRole('button', { name: 'Increase font size' }).click();
	await expect(dialog.locator('.stepper-value')).toHaveText('22');
	await dialog.getByRole('button', { name: 'Sepia' }).click();
	await dialog.getByRole('button', { name: 'Double' }).click();
	const stored = await page.evaluate(() => localStorage.getItem('hearth:epub-reader-settings'));
	expect(stored).toContain('"fontSize":22');
	expect(stored).toContain('"sepia"');
	expect(stored).toContain('"columns":2');
	await page.keyboard.press('Escape');
	await expect(dialog).toBeHidden();
	await expect(menu).toBeHidden();

	// The header's back arrow returns to the previous page.
	await page.getByRole('link', { name: 'Back' }).click();
	await expect(page).toHaveURL(/\/books\/[^/]+(?:[?#].*)?$/);
});

test('EPUB reader: footer chapter is centered and hides on narrow screens', async ({
	page,
	request
}) => {
	const pair = await seedServer(request);
	await signIn(page, pair);
	await openEpub(page);

	const footer = page.locator('.controls');
	const chapter = footer.locator('.chapter');
	await expect(chapter).toHaveText(/\S/);

	const footerBox = (await footer.boundingBox())!;
	const chapterBox = (await chapter.boundingBox())!;
	const footerCenter = footerBox.x + footerBox.width / 2;
	expect(Math.abs(chapterBox.x + chapterBox.width / 2 - footerCenter)).toBeLessThan(4);

	await page.setViewportSize({ width: 320, height: 640 });
	await expect(chapter).toBeHidden();
});

test('EPUB chrome uses the shared idle timer, focus reveal and popover persist', async ({
	page,
	request
}) => {
	const pair = await seedServer(request);
	await signIn(page, pair);
	await openEpub(page);

	const header = page.locator('.reader-header');
	// The book can take longer than the 2.5s delay to open, so establish a
	// known-visible state instead of assuming the initial bar is still up.
	await page.keyboard.press('Shift');
	await expect(header).toBeVisible();

	// The timer starts with the first activity signal and uses one delay for
	// every viewer. The footer is deliberately outside the auto-hiding chrome.
	// Park the pointer over the reading area, not the header: hovering chrome
	// keeps it visible, exactly as it does in the video player.
	const viewport = (await page.locator('.reader-viewport').boundingBox())!;
	await page.mouse.move(viewport.x + viewport.width / 2, viewport.y + viewport.height / 2);
	await expect(header).toBeHidden({ timeout: 8_000 });
	await expect(page.locator('.epub-shell .edge-nav')).toHaveCount(2);
	await expect(page.locator('.epub-shell .edge-nav.prev')).toBeHidden();
	await expect(page.locator('.epub-shell .edge-nav.next')).toBeHidden();
	await expect(page.locator('.chapter')).toBeVisible();

	await page.keyboard.press('Tab');
	await expect(header).toBeVisible();
	await expect(page.locator('.epub-shell .edge-nav.next')).toBeVisible();

	// An open popover keeps re-arming the timer instead of hiding its own bar.
	await page.getByRole('button', { name: 'Chapters' }).click();
	await page.waitForTimeout(3_000);
	await expect(header).toBeVisible();
});

test('EPUB loading message is centred in the reading area', async ({ page, request }) => {
	const pair = await seedServer(request);
	await signIn(page, pair);
	// Hold the book response so the loading state stays visible.
	await page.route('**/file/epub*', async (route) => {
		await new Promise((resolve) => setTimeout(resolve, 4_000));
		await route.continue();
	});
	await page.goto('/books');
	await page.getByRole('link', { name: BOOK_TITLE }).first().click();
	await page.getByRole('link', { name: /^(Read|Resume) EPUB$/ }).first().click();

	const status = page.locator('.epub .status');
	await expect(status).toBeVisible();
	const box = (await status.boundingBox())!;
	const area = (await page.locator('.epub-shell').boundingBox())!;
	expect(Math.abs(box.x + box.width / 2 - (area.x + area.width / 2))).toBeLessThan(3);
	expect(Math.abs(box.y + box.height / 2 - (area.y + area.height / 2))).toBeLessThan(3);
});

test('music dock sits above the reader status bar instead of covering it', async ({
	page,
	request
}) => {
	const pair = await seedServer(request);
	await signIn(page, pair);

	// Start music, then reach the reader by in-app navigation only: a full
	// page load would drop the player state the dock is showing.
	await page.goto('/music');
	await page.getByRole('link', { name: ALBUM_TITLE }).last().click();
	await page.getByRole('button', { name: TRACK_TITLE, exact: true }).click();
	const dock = page.getByRole('region', { name: 'Now playing' });
	await expect(dock).toBeVisible();

	await page.locator('.topbar nav').getByRole('link', { name: 'Books' }).click();
	await page.getByRole('link', { name: BOOK_TITLE }).first().click();
	await expect(page.getByRole('heading', { level: 1, name: BOOK_TITLE })).toBeVisible();
	await page.getByRole('link', { name: /^(Read|Resume) EPUB$/ }).first().click();
	await expect(page).toHaveURL(/\/read\?format=epub$/);
	await expect(page.getByRole('button', { name: 'Next page' })).toBeEnabled({ timeout: 30_000 });

	// An open chapter menu keeps the chrome (and dock) visible past the idle
	// timer. Reveal first in case it already faded while the book opened.
	await page.keyboard.press('Shift');
	await page.getByRole('button', { name: 'Chapters' }).click();
	await expect(page.getByRole('menu', { name: 'Chapters' })).toBeVisible();
	await expect(dock).toBeVisible();

	const statusBar = page.locator('.reader-viewport .controls');
	await expect(statusBar.locator('.counter')).toHaveText(/^[1-9]\d* \/ \d+$/);
	// The dock rests on the status bar: its bottom edge is at or above the
	// status bar's top edge, and the status bar stays at the viewport bottom.
	await expect
		.poll(async () => {
			const dockBox = await dock.boundingBox();
			const statusBox = await statusBar.boundingBox();
			if (!dockBox || !statusBox) return Number.POSITIVE_INFINITY;
			return dockBox.y + dockBox.height - statusBox.y;
		})
		.toBeLessThanOrEqual(1);
	await expect
		.poll(async () => {
			const statusBox = await statusBar.boundingBox();
			const innerHeight = await page.evaluate(() => window.innerHeight);
			return statusBox ? innerHeight - (statusBox.y + statusBox.height) : Number.POSITIVE_INFINITY;
		})
		.toBeLessThanOrEqual(1);
});
