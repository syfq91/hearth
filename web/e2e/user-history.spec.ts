/**
 * User history page: renders the first page from `+page.ts` and appends the
 * next page through Load more. Simkl endpoints are not involved.
 */
import { expect, test } from '@playwright/test';
import { ensureAccount, signIn } from './helpers';

interface Item {
	id: string;
	title: string;
	watch_state: {
		watched: boolean;
		position_ms: number;
		favorite: boolean;
		rating: number | null;
		play_count: number;
		last_played_at: string;
	};
	[key: string]: unknown;
}

const ITEMS: Item[] = [
	{ title: 'First', type: 'movie' },
	{ title: 'Second', type: 'episode' },
	{ title: 'Third', type: 'book' }
].map(({ title, type }, index) => ({
	id: `item-${index + 1}`,
	type,
	title,
	sort_title: title,
	added_at: '2026-01-01T00:00:00Z',
	match_state: 'matched',
	watch_state: {
		watched: true,
		position_ms: 0,
		favorite: false,
		rating: null,
		play_count: 1,
		last_played_at: `2026-01-0${index + 1}T00:00:00Z`
	}
}));

test('history page groups played items by library type and loads more', async ({ page, request }) => {
	const pair = await ensureAccount(request);
	await signIn(page, pair);

	const offsets: number[] = [];
	await page.route('**/api/v1/users/me/history**', async (route) => {
		const url = new URL(route.request().url());
		const offset = Number(url.searchParams.get('offset') ?? 0);
		offsets.push(offset);
		const items = ITEMS.slice(offset, offset + 2);
		await route.fulfill({
			status: 200,
			contentType: 'application/json',
			body: JSON.stringify({
				items,
				next_cursor: null,
				has_more: offset + items.length < ITEMS.length,
				total: ITEMS.length
			})
		});
	});

	await page.goto('/profile/history');

	await expect(page.getByRole('heading', { level: 1, name: 'History' })).toBeVisible();
	await expect(page.getByRole('heading', { level: 2, name: 'Movies' })).toBeVisible();
	await expect(page.getByRole('heading', { level: 2, name: 'TV Shows' })).toBeVisible();
	await expect(page.getByRole('heading', { level: 2, name: 'Books' })).toHaveCount(0);
	await expect(page.getByText('First', { exact: true })).toBeVisible();
	await expect(page.getByText('Second', { exact: true })).toBeVisible();
	await expect(page.getByText(/Last played/).first()).toBeVisible();
	await expect(page.getByText('Third', { exact: true })).toHaveCount(0);

	await page.getByRole('button', { name: 'Load more' }).click();
	await expect(page.getByRole('heading', { level: 2, name: 'Books' })).toBeVisible();
	await expect(page.getByText('Third', { exact: true })).toBeVisible();
	await expect(page.getByRole('button', { name: 'Load more' })).toHaveCount(0);
	expect(offsets).toEqual([0, 2]);
});
