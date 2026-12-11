/**
 * Favorites: music cards show the parent album's art, the art starts playback,
 * and the title opens the album instead of treating the track id as an album.
 * Posters also carry the hover overlay buttons (play, favourite, played).
 */
import { expect, test } from '@playwright/test';
import { ALBUM_TITLE, MOVIE_TITLE, TRACK_TITLE, seedServer, signIn } from './helpers';

interface TrackSummary {
	id: string;
	album_id: string | null;
	title: string;
}

test('favorite music shows art, plays from the art and links to the album', async ({
	page,
	request
}) => {
	const pair = await seedServer(request);
	const headers = { Authorization: `Bearer ${pair.access_token}` };

	const tracksResponse = await request.get('/api/v1/tracks?query=Midnight', { headers });
	expect(tracksResponse.ok()).toBe(true);
	const { items } = (await tracksResponse.json()) as { items: TrackSummary[] };
	const track = items.find((item) => item.title === TRACK_TITLE);
	expect(track, 'fixture track not found').toBeTruthy();
	expect(track!.album_id).toBeTruthy();

	const favorite = await request.post(`/api/v1/items/${track!.id}/favorite`, {
		headers,
		data: { favorite: true }
	});
	expect(favorite.ok()).toBe(true);

	await signIn(page, pair);
	await page.goto('/favorites');

	const card = page.locator('article.card').filter({ has: page.getByRole('link', { name: TRACK_TITLE }) });
	await expect(card).toBeVisible();
	const art = card.getByRole('button', { name: `Play ${TRACK_TITLE}` });
	await expect(art.locator('img')).toBeVisible();
	await expect(art.locator('img')).toHaveAttribute('src', /\/api\/v1\/images\//);

	// The poster overlay appears on hover and its favourite button toggles.
	const poster = card.locator('.poster-wrap');
	const overlay = poster.locator('.overlay');
	await page.mouse.move(0, 0);
	await expect(overlay).toHaveCSS('opacity', '0');
	await poster.hover();
	await expect(overlay).toHaveCSS('opacity', '1');
	const heart = card.getByRole('button', {
		name: new RegExp(`(Add ${TRACK_TITLE} to favorites|Remove ${TRACK_TITLE} from favorites)`)
	});
	await expect(heart).toHaveAttribute('aria-pressed', 'true');
	await heart.click();
	await expect(heart).toHaveAttribute('aria-pressed', 'false');
	await card.getByRole('button', { name: `Add ${TRACK_TITLE} to favorites` }).click();
	await expect(heart).toHaveAttribute('aria-pressed', 'true');

	// The title navigates to the album, never to /music/album/<track id>.
	await card.getByRole('link', { name: TRACK_TITLE }).click();
	await expect(page).toHaveURL(new RegExp(`/music/album/${track!.album_id}$`));
	await expect(page.getByRole('heading', { level: 1, name: ALBUM_TITLE })).toBeVisible();

	// Clicking the art starts the favorited song without navigating away.
	await page.goto('/favorites');
	const artAgain = page
		.locator('article.card')
		.filter({ has: page.getByRole('link', { name: TRACK_TITLE }) })
		.getByRole('button', { name: `Play ${TRACK_TITLE}` });
	await artAgain.click();
	const bar = page.getByRole('region', { name: 'Now playing' });
	await expect(bar).toBeVisible();
	await expect(bar.getByText(TRACK_TITLE)).toBeVisible();
});

test('favorite movie poster shows play and favourite overlay buttons', async ({ page, request }) => {
	const pair = await seedServer(request);
	const headers = { Authorization: `Bearer ${pair.access_token}` };

	const libraries = (await (await request.get('/api/v1/libraries', { headers })).json()) as {
		id: string;
		name: string;
	}[];
	const moviesId = libraries.find((library) => library.name === 'Movies')!.id;
	const items = (await (
		await request.get(`/api/v1/libraries/${moviesId}/items?limit=50`, { headers })
	).json()) as { items: { id: string; title: string }[] };
	const movie = items.items.find((item) => item.title === MOVIE_TITLE);
	expect(movie, 'fixture movie not found').toBeTruthy();

	const favorite = await request.post(`/api/v1/items/${movie!.id}/favorite`, {
		headers,
		data: { favorite: true }
	});
	expect(favorite.ok()).toBe(true);

	await signIn(page, pair);
	await page.goto('/favorites');

	const card = page
		.locator('article.card')
		.filter({ has: page.getByRole('link', { name: MOVIE_TITLE }) });
	await expect(card).toBeVisible();

	const poster = card.locator('.poster-wrap');
	const overlay = poster.locator('.overlay');
	await page.mouse.move(0, 0);
	await expect(overlay).toHaveCSS('opacity', '0');
	await poster.hover();
	await expect(overlay).toHaveCSS('opacity', '1');

	// The centre play control starts playback; the poster link opens details.
	await expect(card.getByRole('link', { name: `Play ${MOVIE_TITLE}` })).toHaveAttribute(
		'href',
		/\/watch\//
	);
	await expect(card.locator('a.link')).toHaveAttribute('href', /\/movies\//);

	const heart = card.getByRole('button', {
		name: new RegExp(`(Add ${MOVIE_TITLE} to favorites|Remove ${MOVIE_TITLE} from favorites)`)
	});
	await expect(heart).toHaveAttribute('aria-pressed', 'true');
	await heart.click();
	await expect(heart).toHaveAttribute('aria-pressed', 'false');
	await card.getByRole('button', { name: `Add ${MOVIE_TITLE} to favorites` }).click();
	await expect(heart).toHaveAttribute('aria-pressed', 'true');
});
