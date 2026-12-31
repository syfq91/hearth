<script lang="ts">
	import Poster from './Poster.svelte';
	import FixMatchDialog from './FixMatchDialog.svelte';
	import { api } from '../api/client';
	import { session } from '../auth.svelte';
	import type { ItemDetail } from '../api/types';
	import { formatEndsAt, formatReleaseDate, formatRuntime } from '../runtime';
	import { buildMediaInfo, type MediaTrack } from '../media-info';
	import { matchesLanguage, resolveAutoSubtitle } from '../languages';
	import { safeExternalUrl } from '../url';
	import {
		readStoredSubtitleChoice,
		SUBTITLE_OFF,
		writeStoredSubtitleChoice
	} from '../player/subtitle-choice';
	import { Play, RotateCcw, Heart, Check, Star } from '@lucide/svelte';

	interface Props {
		item: ItemDetail;
	}

	let { item }: Props = $props();

	interface ExternalUrl {
		name: string;
		url: string;
	}

	let externalUrls = $state<ExternalUrl[]>([]);

	$effect(() => {
		const id = item.id;
		const controller = new AbortController();
		externalUrls = [];
		void api
			.get<{ urls: ExternalUrl[] }>(`/items/${id}/external-urls`, { signal: controller.signal })
			.then((result) => {
				if (!controller.signal.aborted) externalUrls = result.urls ?? [];
			})
			.catch(() => {
				// Older servers may not expose external URLs.
			});
		return () => controller.abort();
	});

	// Local overrides layered on top of the server-provided watch state so a
	// toggle is instant; the next navigation refetches the authoritative value.
	let favoriteOverride = $state<boolean | null>(null);
	let watchedOverride = $state<boolean | null>(null);
	$effect(() => {
		void item.id;
		favoriteOverride = null;
		watchedOverride = null;
	});
	let favorite = $derived(favoriteOverride ?? item.watch_state?.favorite ?? false);
	let watched = $derived(watchedOverride ?? item.watch_state?.watched ?? false);
	let canResume = $derived(!watched && Boolean(item.watch_state?.position_ms));
	let toggling = $state(false);

	async function setFavorite(): Promise<void> {
		toggling = true;
		try {
			await api.post(`/items/${item.id}/favorite`, { body: { favorite: !favorite } });
			favoriteOverride = !favorite;
		} finally {
			toggling = false;
		}
	}

	async function setWatched(): Promise<void> {
		toggling = true;
		try {
			await api.post(`/items/${item.id}/watched`, { body: { watched: !watched } });
			watchedOverride = !watched;
		} finally {
			toggling = false;
		}
	}

	const isEpisode = $derived(item.type === 'episode');

	const detailImage = $derived(isEpisode ? item.poster : (item.backdrop ?? item.poster));

	const episodeSubtitle = $derived.by(() => {
		if (!isEpisode) return null;
		const title = item.title?.trim();
		if (item.season_number != null && item.episode_number != null) {
			const prefix = `Season ${item.season_number} - ${item.episode_number}.`;
			return title ? `${prefix} ${title}` : `Season ${item.season_number} - Episode ${item.episode_number}`;
		}
		if (item.episode_number != null) {
			return title ? `Episode ${item.episode_number}. ${title}` : `Episode ${item.episode_number}`;
		}
		return title || null;
	});

	const releaseLabel = $derived(formatReleaseDate(item.release_date) ?? (item.year ? String(item.year) : null));
	const runtimeLabel = $derived(formatRuntime(item.runtime_seconds));
	const endsAtLabel = $derived(
		formatEndsAt(item.runtime_seconds, watched ? 0 : item.watch_state?.position_ms)
	);

	const meta = $derived(
		[
			releaseLabel,
			runtimeLabel,
			item.content_rating,
			endsAtLabel
		].filter(Boolean)
	);

	// Show the first usable file; multi-version items share the same streams.
	const mediaFile = $derived(
		(item.files ?? []).find(
			(file) => !file.missing && ((file.streams?.length ?? 0) > 0 || (file.subtitles?.length ?? 0) > 0)
		) ?? item.files?.[0]
	);
	const media = $derived(buildMediaInfo(mediaFile));

	/** Audio stream matching the server playback planner's preference rule. */
	const preferredAudioStream = $derived.by(() => {
		const audioStreams = (mediaFile?.streams ?? []).filter((s) => s.codec_type === 'audio');
		if (audioStreams.length === 0) return null;
		const pref = session.user?.preferred_audio_language;
		if (pref) {
			const match = audioStreams.find((s) => matchesLanguage(s.language, s.title, pref));
			if (match) return match;
		}
		return audioStreams.find((s) => s.is_default) ?? audioStreams[0];
	});

	let selectedAudio = $state('');
	$effect(() => {
		selectedAudio = preferredAudioStream ? `stream:${preferredAudioStream.index}` : '';
	});

	/** Player choice keys are `emb:<index>` / `ext:<id>`; detail rows use `stream:` / `external:`. */
	const subtitleOptions = $derived(
		media.subtitles.map((track) => ({
			value: track.value
				.replace(/^stream:/, 'emb:')
				.replace(/^external:/, 'ext:'),
			label: track.label
		}))
	);

	const preferredSubtitleChoice = $derived.by(() => {
		const embeddedSubtitles = (mediaFile?.streams ?? []).filter(
			(s) => s.codec_type === 'subtitle'
		);
		return resolveAutoSubtitle({
			subtitles: mediaFile?.subtitles,
			embeddedSubtitles,
			activeAudio: preferredAudioStream,
			preferredAudioLanguage: session.user?.preferred_audio_language,
			preferredSubtitleLanguage: session.user?.preferred_subtitle_language,
			subtitleMode: session.user?.subtitle_mode
		});
	});

	let selectedSubtitle = $state<string>(SUBTITLE_OFF);

	// Restore any saved choice for the item; otherwise show the user's preferred
	// subtitle track from their profile settings.
	$effect(() => {
		const id = item.id;
		const values = subtitleOptions.map((option) => option.value);
		const saved = readStoredSubtitleChoice(id);
		if (saved === '') {
			selectedSubtitle = SUBTITLE_OFF;
		} else if (saved && values.includes(saved)) {
			selectedSubtitle = saved;
		} else {
			selectedSubtitle =
				preferredSubtitleChoice && values.includes(preferredSubtitleChoice)
					? preferredSubtitleChoice
					: SUBTITLE_OFF;
		}
	});

	function saveSubtitleChoice(): void {
		writeStoredSubtitleChoice(item.id, selectedSubtitle);
	}

	const cast = $derived(
		(item.people ?? [])
			.filter((credit) => credit.role === 'actor')
			.sort((a, b) => a.ordering - b.ordering)
			.slice(0, 8)
	);
</script>

{#snippet trackRow(label: string, tracks: MediaTrack[])}
	{#if tracks.length > 0}
		<div class="media-row">
			<dt>{label}</dt>
			<dd>
				{#if tracks.length > 1}
					<select
						aria-label={`${label} track`}
						title={`${label} tracks`}
						bind:value={selectedAudio}
					>
						{#each tracks as track (track.value)}
							<option value={track.value}>{track.label}</option>
						{/each}
					</select>
				{:else}
					{tracks[0].label}
				{/if}
			</dd>
		</div>
	{/if}
{/snippet}

<article class="detail">
	<div class="art">
		<Poster image={detailImage} alt="" aspect="16 / 9" width={640} />
	</div>

	<div class="info">
		{#if isEpisode && item.series_title}
			<h1>
				{#if item.series_id}
					<a class="series-link" href={`/series/${item.series_id}`}>{item.series_title}</a>
				{:else}
					{item.series_title}
				{/if}
			</h1>
			{#if episodeSubtitle}
				<p class="subtitle">{episodeSubtitle}</p>
			{/if}
		{:else}
			<h1>{item.title}</h1>
			{#if item.tagline}
				<p class="tagline">{item.tagline}</p>
			{/if}
		{/if}
		{#if meta.length > 0 || item.rating}
			<p class="meta">
				{#if meta.length > 0}
					<span>{meta.join(' · ')}</span>
				{/if}
				{#if item.rating}
					{#if meta.length > 0}<span class="dot">·</span>{/if}
					<span class="rating"><Star size={14} class="star-icon" fill="currentColor" /> {item.rating.toFixed(1)}</span>
				{/if}
			</p>
		{/if}

		{#if externalUrls.length > 0}
			<div class="external-links" aria-label="External links">
				{#each externalUrls as link (`${link.name}:${link.url}`)}
					{#if safeExternalUrl(link.url)}
						<a href={safeExternalUrl(link.url)} target="_blank" rel="noopener">{link.name}</a>
					{/if}
				{/each}
			</div>
		{/if}

		<div class="actions">
			<a
				class="play"
				href={!canResume && item.watch_state?.position_ms
					? `/watch/${item.id}?start=0`
					: `/watch/${item.id}`}
			>
				<Play size={16} />
				<span>{canResume ? 'Resume' : 'Play'}</span>
			</a>
			{#if canResume}
				<a
					class="ghost icon"
					href={`/watch/${item.id}?start=0`}
					title="Play from start"
					aria-label="Play from start"
				>
					<RotateCcw size={16} />
				</a>
			{/if}
			<button
				type="button"
				class="ghost icon"
				onclick={setFavorite}
				disabled={toggling}
				title={favorite ? 'Remove from favorites' : 'Add to favorites'}
				aria-label={favorite ? 'Remove from favorites' : 'Add to favorites'}
			>
				<Heart size={16} fill={favorite ? 'currentColor' : 'none'} color={favorite ? 'var(--accent)' : 'currentColor'} />
			</button>
			<button
				type="button"
				class="ghost icon"
				onclick={setWatched}
				disabled={toggling}
				title={watched ? 'Mark as unwatched' : 'Mark as watched'}
				aria-label={watched ? 'Mark as unwatched' : 'Mark as watched'}
			>
				<Check size={16} color={watched ? 'var(--accent)' : 'currentColor'} />
			</button>
			<FixMatchDialog itemId={item.id} title={item.title} year={item.year} />
		</div>

		{#if media.video || media.audio.length > 0 || media.subtitles.length > 0}
			<dl class="media-info" aria-label="Media information">
				{#if media.video}
					<div class="media-row"><dt>Video</dt><dd>{media.video}</dd></div>
				{/if}
				{@render trackRow('Audio', media.audio)}
				{#if subtitleOptions.length > 0}
					<div class="media-row">
						<dt>Subtitles</dt>
						<dd>
							<select
								aria-label="Subtitles"
								title="Choose subtitles before playing"
								bind:value={selectedSubtitle}
								onchange={saveSubtitleChoice}
							>
								<option value={SUBTITLE_OFF}>Off</option>
								{#each subtitleOptions as option (option.value)}
									<option value={option.value}>{option.label}</option>
								{/each}
							</select>
						</dd>
					</div>
				{/if}
			</dl>
		{/if}

		{#if item.genres.length > 0}
			<p class="genres">{item.genres.join(' · ')}</p>
		{/if}

		{#if item.overview}
			<p class="overview">{item.overview}</p>
		{/if}

		{#if cast.length > 0}
			<section class="cast" aria-label="Cast">
				<h2>Cast</h2>
				<ul>
					{#each cast as credit (`${credit.name}:${credit.character}`)}
						<li><strong>{credit.name}</strong>{#if credit.character}<span class="muted"> as {credit.character}</span>{/if}</li>
					{/each}
				</ul>
			</section>
		{/if}
	</div>
</article>

<style>
	.detail {
		display: grid;
		grid-template-columns: minmax(280px, 440px) 1fr;
		gap: 2rem;
		align-items: start;
	}

	.art {
		border-radius: var(--radius);
		overflow: hidden;
	}

	.info h1 {
		font-size: 1.8rem;
		margin: 0 0 0.25rem;
	}

	.series-link {
		color: inherit;
		text-decoration: none;
	}

	.series-link:hover {
		text-decoration: underline;
	}

	.subtitle {
		font-size: 1.05rem;
		font-weight: 600;
		margin: 0 0 0.4rem;
	}

	.tagline {
		color: var(--text-muted);
		font-style: italic;
		margin: 0 0 0.5rem;
	}

	.meta {
		display: inline-flex;
		align-items: center;
		flex-wrap: wrap;
		gap: 0.35rem;
		color: var(--text-muted);
		margin: 0 0 1rem;
	}

	.external-links {
		display: flex;
		flex-wrap: wrap;
		gap: 0.5rem 1rem;
		margin: 0 0 1rem;
		font-size: 0.85rem;
	}

	.external-links a {
		color: var(--accent);
	}

	.rating {
		display: inline-flex;
		align-items: center;
		gap: 0.25rem;
		color: var(--rating);
		font-weight: 600;
	}

	.actions {
		display: flex;
		flex-wrap: wrap;
		gap: 0.75rem;
		margin-bottom: 1.25rem;
	}

	.play {
		display: inline-flex;
		align-items: center;
		gap: 0.4rem;
		background: var(--accent);
		color: var(--on-accent);
		font-weight: 600;
		border-radius: var(--radius);
		padding: 0.6rem 1.6rem;
	}

	.play:hover {
		text-decoration: none;
		filter: brightness(1.05);
	}

	.ghost {
		display: inline-flex;
		align-items: center;
		gap: 0.4rem;
		background: var(--surface-raised);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		padding: 0.6rem 1.1rem;
		cursor: pointer;
	}

	.ghost:hover:not(:disabled) {
		background: var(--surface);
	}

	.ghost:disabled {
		opacity: 0.6;
	}

	.ghost.icon {
		justify-content: center;
		padding: 0.6rem;
		min-width: 2.5rem;
		color: inherit;
	}

	.media-info {
		display: grid;
		gap: 0.35rem;
		margin: 0 0 1.25rem;
		font-size: 0.95rem;
	}

	.media-row {
		display: grid;
		grid-template-columns: 6.5rem minmax(0, 1fr);
		align-items: center;
		gap: 0.5rem;
	}

	.media-row dt {
		color: var(--text-muted);
	}

	.media-row dd {
		margin: 0;
		min-width: 0;
		overflow-wrap: anywhere;
	}

	.media-row select {
		width: min(28rem, 100%);
		background: var(--surface-raised);
		border: 1px solid var(--border-strong);
		border-radius: var(--radius);
		padding: 0.4rem 0.6rem;
		cursor: pointer;
	}

	.genres {
		color: var(--text-muted);
		font-size: 0.9rem;
	}

	.overview {
		max-width: 60ch;
		margin: 1rem 0;
	}

	.cast h2 {
		font-size: 1rem;
		margin-bottom: 0.5rem;
	}

	.cast ul {
		list-style: none;
		padding: 0;
		margin: 0;
		display: grid;
		gap: 0.25rem;
		font-size: 0.9rem;
	}

	.muted {
		color: var(--text-muted);
	}

	@media (max-width: 720px) {
		.detail {
			grid-template-columns: 1fr;
		}

		.art {
			max-width: 440px;
		}
	}
</style>
