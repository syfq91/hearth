<script lang="ts">
	// Readers are loaded on demand: opening an EPUB must not download pdf.js or
	// the comic viewer (§7.17.2 of the performance audit).
	import { untrack } from 'svelte';
	import type ComicReaderType from '../../../../lib/components/ComicReader.svelte';
	import type EpubReaderType from '../../../../lib/components/EpubReader.svelte';
	import type PdfReaderType from '../../../../lib/components/PdfReader.svelte';
	import { ProgressSync } from '../../../../lib/reader/progress';
	import { playerUi } from '../../../../lib/player/ui.svelte';
	import { withMediaToken } from '../../../../lib/media-token.svelte';
	import ActivityBridge from '../../../../lib/chrome/ActivityBridge.svelte';
	import { createAutoHideChrome } from '../../../../lib/chrome/auto-hide.ts';
	import '../../../../lib/chrome/chrome.css';
	import { goto } from '$app/navigation';
	import { ArrowLeft, Maximize, Minimize, List, Settings2 } from '@lucide/svelte';
	import {
		FONT_FAMILIES,
		FONT_SIZE_STEP,
		MAX_FONT_SIZE,
		MIN_FONT_SIZE,
		THEMES,
		loadReaderSettings,
		saveReaderSettings,
		type ReaderSettings
	} from '../../../../lib/reader/settings';
	import type { TocItem } from '../../../../lib/reader/toc';
	import {
		loadComicSettings,
		saveComicSettings,
		type ComicSettings
	} from '../../../../lib/reader/comic-settings';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	const bookId = $derived(data.book.id);
	const format = $derived(data.format);
	const progress = $derived(data.progress);

	let isNativeFullscreen = $state(false);
	let chromeVisible = $state(true);

	// The audio dock lives in the root layout; on reader pages it follows the
	// header so both fade away together and the page keeps its full height.
	$effect(() => {
		playerUi.readerChromeVisible = chromeVisible;
	});

	let readerViewportEl = $state<HTMLElement | null>(null);

	// Keep the dock above the reader status bar (the EPUB/comic footer, or the
	// PDF toolbar) instead of covering it: report how far the status bar's top
	// sits from the viewport bottom and let the overlay dock rest on it. The
	// status bar differs per reader and the PDF one appears after load and
	// moves with scroll, so re-measure on size/mutation/scroll changes.
	$effect(() => {
		const host = readerViewportEl;
		if (!host) return;

		let statusBar: Element | null = null;
		let resizeObserver: ResizeObserver;
		const findStatusBar = () => host.querySelector('.controls, .toolbar');
		const measure = (): void =>
			untrack(() => {
				const el = findStatusBar();
				if (el !== statusBar) {
					if (statusBar) resizeObserver.unobserve(statusBar);
					statusBar = el;
					if (statusBar) resizeObserver.observe(statusBar);
				}
				playerUi.readerStatusBarOffset = el
					? Math.max(0, Math.ceil(window.innerHeight - el.getBoundingClientRect().top))
					: 0;
			});
		// Only re-measure on mutations when the status bar itself appeared,
		// vanished, or was replaced (reader bodies mutate as pages render).
		const onMutations = (): void => {
			if (findStatusBar() !== statusBar) measure();
		};
		resizeObserver = new ResizeObserver(measure);
		const mutations = new MutationObserver(onMutations);
		mutations.observe(host, { childList: true, subtree: true });
		window.addEventListener('resize', measure);
		host.addEventListener('scroll', measure, { capture: true, passive: true });
		measure();
		return () => {
			mutations.disconnect();
			resizeObserver.disconnect();
			window.removeEventListener('resize', measure);
			host.removeEventListener('scroll', measure, { capture: true });
			playerUi.readerStatusBarOffset = 0;
		};
	});

	// EPUB header controls: table of contents and display settings.
	let epubToc = $state<TocItem[]>([]);
	let tocOpen = $state(false);
	let settingsOpen = $state(false);
	let comicSettingsOpen = $state(false);
	let comicBookmarksOpen = $state(false);
	let epubGoToChapter = $state<((href: string) => void) | undefined>(undefined);
	let comicGoToPage = $state<((page: number) => void) | undefined>(undefined);
	const comicBookmarks = $derived(data.book.comic_bookmarks ?? []);
	let readerSettings = $state<ReaderSettings>(loadReaderSettings());
	let comicSettings = $state<ComicSettings>(loadComicSettings());

	$effect(() => {
		void data.book.id;
		comicSettings = loadComicSettings(data.book.reading_direction);
	});

	const chrome = createAutoHideChrome({
		persist: () => tocOpen || settingsOpen || comicSettingsOpen || comicBookmarksOpen,
		onChange: (visible) => {
			chromeVisible = visible;
		}
	});
	$effect(() => () => chrome.dispose());

	function updateSettings(patch: Partial<ReaderSettings>): void {
		readerSettings = { ...readerSettings, ...patch };
		saveReaderSettings(readerSettings);
	}

	function updateComicSettings(patch: Partial<ComicSettings>): void {
		comicSettings = { ...comicSettings, ...patch };
		saveComicSettings(comicSettings);
	}

	function adjustFontSize(delta: number): void {
		const next = Math.min(
			Math.max(readerSettings.fontSize + delta, MIN_FONT_SIZE),
			MAX_FONT_SIZE
		);
		updateSettings({ fontSize: next });
	}

	function closeHeaderMenus(): void {
		tocOpen = false;
		settingsOpen = false;
		comicSettingsOpen = false;
		comicBookmarksOpen = false;
	}

	function hideChrome(): void {
		chrome.hide();
		closeHeaderMenus();
	}

	function toggleChrome(): void {
		if (chrome.visible) hideChrome();
		else chrome.reveal();
	}

	function selectChapter(item: TocItem): void {
		epubGoToChapter?.(item.href);
		hideChrome();
	}

	function selectComicBookmark(targetPage: number): void {
		comicGoToPage?.(targetPage);
		hideChrome();
	}

	// One syncer per mounted reader; cleanly disposed when switching books or unmounting.
	let sync = $state<ProgressSync | null>(null);
	$effect(() => {
		const currentSync = new ProgressSync(bookId);
		sync = currentSync;
		return () => {
			currentSync.dispose();
		};
	});

	/** Comic locator is `page:<n>`; EPUB locator is an EPUB CFI. */
	function parsePage(locator: string | null | undefined): number {
		const match = /^page:(\d+)$/.exec(locator ?? '');
		return match ? Number.parseInt(match[1], 10) : 1;
	}

	const isComic = $derived(format === 'cbz' || format === 'cbr');
	const isPdf = $derived(format === 'pdf');
	const isEpub = $derived(format === 'epub');

	let EpubReader: typeof EpubReaderType | null = $state(null);
	let PdfReader: typeof PdfReaderType | null = $state(null);
	let ComicReader: typeof ComicReaderType | null = $state(null);
	let readerLoadError = $state<string | null>(null);

	$effect(() => {
		const target = format;
		let cancelled = false;
		EpubReader = null;
		PdfReader = null;
		ComicReader = null;
		readerLoadError = null;

		const handleError = (err: unknown) => {
			if (!cancelled) {
				readerLoadError = err instanceof Error ? err.message : 'Failed to load reader module.';
			}
		};

		if (target === 'epub') {
			void import('../../../../lib/components/EpubReader.svelte')
				.then((m) => {
					if (!cancelled) EpubReader = m.default;
				})
				.catch(handleError);
		} else if (target === 'pdf') {
			void import('../../../../lib/components/PdfReader.svelte')
				.then((m) => {
					if (!cancelled) PdfReader = m.default;
				})
				.catch(handleError);
		} else if (target === 'cbz' || target === 'cbr') {
			void import('../../../../lib/components/ComicReader.svelte')
				.then((m) => {
					if (!cancelled) ComicReader = m.default;
				})
				.catch(handleError);
		}

		return () => {
			cancelled = true;
		};
	});

	// File URL only needed for epub and pdf (ComicReader resolves per-page).
	let fileUrl = $state<string | null>(null);
	$effect(() => {
		if (!format || isComic) return;
		let cancelled = false;
		void withMediaToken(`/api/v1/books/${bookId}/file/${format}`)
			.then((resolved) => {
				if (!cancelled) fileUrl = resolved;
			})
			.catch((err: unknown) => {
				if (!cancelled) {
					readerLoadError =
						err instanceof Error ? err.message : 'Failed to authorize book file.';
				}
			});
		return () => {
			cancelled = true;
		};
	});

	function handleEpubRelocate(locator: string, percentage: number): void {
		sync?.update({ locator, percentage });
	}

	function handleComicPage(page: number): void {
		const total = data.book.page_count ?? 0;
		const percentage = total > 0 ? Math.round((page / total) * 10000) / 100 : 0;
		sync?.update({ locator: `page:${page}`, percentage });
	}

	function handlePdfPage(page: number, total: number): void {
		const percentage = total > 0 ? Math.round((page / total) * 10000) / 100 : 0;
		sync?.update({ locator: `page:${page}`, percentage });
	}

	async function toggleNativeFullscreen(): Promise<void> {
		try {
			if (!document.fullscreenElement) {
				await document.documentElement.requestFullscreen();
				isNativeFullscreen = true;
			} else {
				await document.exitFullscreen();
				isNativeFullscreen = false;
			}
		} catch {
			/* fullscreen might be restricted by browser policy */
		}
	}

	async function leaveReader(fallbackHref?: string): Promise<void> {
		await sync?.flush();
		if (fallbackHref) {
			await goto(fallbackHref);
		} else if (typeof window !== 'undefined' && window.history.length > 1) {
			window.history.back();
		} else {
			await goto(`/books/${data.book.id}`);
		}
	}

	$effect(() => {
		const onFsChange = () => {
			isNativeFullscreen = Boolean(document.fullscreenElement);
		};
		const onKeydown = (event: KeyboardEvent) => {
			if (event.key !== 'Escape') return;
			if (tocOpen || settingsOpen || comicSettingsOpen || comicBookmarksOpen) {
				closeHeaderMenus();
			} else if (!document.fullscreenElement) {
				void leaveReader(`/books/${data.book.id}`);
			}
		};
		// ActivityBridge owns reveal/re-arm; this only closes popovers on an
		// outside click, which the shared bridge deliberately knows nothing about.
		const onPointerDown = (event: PointerEvent) => {
			if (!(event.target as HTMLElement | null)?.closest('.popover-anchor')) {
				closeHeaderMenus();
			}
		};
		document.addEventListener('fullscreenchange', onFsChange);
		window.addEventListener('keydown', onKeydown);
		window.addEventListener('pointerdown', onPointerDown);
		return () => {
			document.removeEventListener('fullscreenchange', onFsChange);
			window.removeEventListener('keydown', onKeydown);
			window.removeEventListener('pointerdown', onPointerDown);
		};
	});
</script>

<svelte:head>
	<title>{data.book.title} · Reading · Senjya</title>
</svelte:head>

<ActivityBridge onactivity={chrome.reveal} />

<div class="book-reader-container media-chrome-host" data-chrome-hidden={!chromeVisible}>
	<header class={['reader-header', 'media-chrome', 'media-chrome--top']} data-hidden={!chromeVisible}>
		<div class="reader-header-left">
			<a
				href={`/books/${data.book.id}`}
				class="back-btn"
				onclick={(event) => {
					event.preventDefault();
					void leaveReader();
				}}
				aria-label="Back"
				title="Back"
			>
				<ArrowLeft size={22} />
				<span class="visually-hidden">Back</span>
			</a>
			<a href={`/books/${data.book.id}`} class="crumbs" aria-label={data.book.title}>
				{data.book.title}
			</a>
		</div>

		<div class="reader-header-right">
			{#if isEpub}
				<div class="popover-anchor">
					<button
						type="button"
						class="fs-button"
						onclick={() => {
							tocOpen = !tocOpen;
							settingsOpen = false;
						}}
						aria-label="Chapters"
						aria-expanded={tocOpen}
						title="Chapters"
					>
						<List size={18} />
					</button>
					{#if tocOpen}
						<div class="popover toc-popover" role="menu" aria-label="Chapters">
							<div class="popover-heading">Chapters</div>
							<div class="popover-scroll">
								{#each epubToc as item (item.href + (item.id ?? ''))}
									<button
										type="button"
										role="menuitem"
										class="popover-item"
										onclick={() => selectChapter(item)}
									>
										{item.label}
									</button>
								{:else}
									<p class="popover-empty">No chapters</p>
								{/each}
							</div>
						</div>
					{/if}
				</div>

				<div class="popover-anchor">
					<button
						type="button"
						class="fs-button"
						onclick={() => {
							settingsOpen = !settingsOpen;
							tocOpen = false;
						}}
						aria-label="Reader settings"
						aria-expanded={settingsOpen}
						title="Reader settings"
					>
						<Settings2 size={18} />
					</button>
					{#if settingsOpen}
						<div class="popover settings-popover" role="dialog" aria-label="Reader settings">
							<div class="popover-heading">Reader settings</div>

							<div class="setting-row">
								<span class="setting-label">Font size</span>
								<div class="stepper">
									<button
										type="button"
										class="step"
										aria-label="Decrease font size"
										disabled={readerSettings.fontSize <= MIN_FONT_SIZE}
										onclick={() => adjustFontSize(-FONT_SIZE_STEP)}
									>
										−
									</button>
									<span class="stepper-value" aria-live="polite">
										{readerSettings.fontSize}
									</span>
									<button
										type="button"
										class="step"
										aria-label="Increase font size"
										disabled={readerSettings.fontSize >= MAX_FONT_SIZE}
										onclick={() => adjustFontSize(FONT_SIZE_STEP)}
									>
										+
									</button>
								</div>
							</div>

							<div class="setting-row">
								<span class="setting-label">Font style</span>
								<div class="segmented">
									{#each FONT_FAMILIES as family (family)}
										<button
											type="button"
											class={['segment', readerSettings.fontFamily === family && 'active']}
											aria-pressed={readerSettings.fontFamily === family}
											onclick={() => updateSettings({ fontFamily: family })}
										>
											{family === 'serif' ? 'Serif' : family === 'sans' ? 'Sans' : 'Mono'}
										</button>
									{/each}
								</div>
							</div>

							<div class="setting-row">
								<span class="setting-label">Background</span>
								<div class="segmented">
									{#each THEMES as theme (theme)}
										<button
											type="button"
											class={['segment theme', theme, readerSettings.theme === theme && 'active']}
											aria-pressed={readerSettings.theme === theme}
											onclick={() => updateSettings({ theme })}
										>
											{theme === 'sepia' ? 'Sepia' : theme === 'dark' ? 'Dark' : 'Light'}
										</button>
									{/each}
								</div>
							</div>

							<div class="setting-row">
								<span class="setting-label">Columns</span>
								<div class="segmented">
									<button
										type="button"
										class={['segment', readerSettings.columns === 1 && 'active']}
										aria-pressed={readerSettings.columns === 1}
										onclick={() => updateSettings({ columns: 1 })}
									>
										Single
									</button>
									<button
										type="button"
										class={['segment', readerSettings.columns === 2 && 'active']}
										aria-pressed={readerSettings.columns === 2}
										onclick={() => updateSettings({ columns: 2 })}
									>
										Double
									</button>
								</div>
							</div>
						</div>
					{/if}
				</div>
			{/if}

			{#if isComic}
				{#if comicBookmarks.length > 0}
					<div class="popover-anchor">
						<button
							type="button"
							class="fs-button"
							onclick={() => {
								comicBookmarksOpen = !comicBookmarksOpen;
								comicSettingsOpen = false;
								settingsOpen = false;
								tocOpen = false;
							}}
							aria-label="Bookmarks"
							aria-expanded={comicBookmarksOpen}
							title="Bookmarks"
						>
							<List size={18} />
						</button>
						{#if comicBookmarksOpen}
							<div class="popover toc-popover" role="menu" aria-label="Bookmarks">
								<div class="popover-heading">Bookmarks</div>
								<div class="popover-scroll">
									{#each comicBookmarks as bookmark (`${bookmark.page}:${bookmark.label}`)}
										<button
											type="button"
											role="menuitem"
											class="popover-item comic-bookmark-item"
											onclick={() => selectComicBookmark(bookmark.page)}
										>
											<span class="bookmark-label">{bookmark.label}</span>
											<span class="bookmark-page">p. {bookmark.page}</span>
										</button>
									{/each}
								</div>
							</div>
						{/if}
					</div>
				{/if}

				<div class="popover-anchor">
					<button
						type="button"
						class="fs-button"
						onclick={() => {
							comicSettingsOpen = !comicSettingsOpen;
							comicBookmarksOpen = false;
							settingsOpen = false;
							tocOpen = false;
						}}
						aria-label="Comic settings"
						aria-expanded={comicSettingsOpen}
						title="Comic settings"
					>
						<Settings2 size={18} />
					</button>
					{#if comicSettingsOpen}
						<div class="popover settings-popover" role="dialog" aria-label="Comic settings">
							<div class="popover-heading">Comic settings</div>
							<div class="setting-row">
								<span class="setting-label">Direction</span>
								<div class="segmented">
									<button
										type="button"
										class={['segment', comicSettings.direction === 'ltr' && 'active']}
										aria-pressed={comicSettings.direction === 'ltr'}
										onclick={() => updateComicSettings({ direction: 'ltr' })}
									>
										L → R
									</button>
									<button
										type="button"
										class={['segment', comicSettings.direction === 'rtl' && 'active']}
										aria-pressed={comicSettings.direction === 'rtl'}
										onclick={() => updateComicSettings({ direction: 'rtl' })}
									>
										R → L
									</button>
								</div>
							</div>
							<div class="setting-row">
								<span class="setting-label">Pages</span>
								<div class="segmented">
									<button
										type="button"
										class={['segment', comicSettings.pageMode === 'single' && 'active']}
										aria-pressed={comicSettings.pageMode === 'single'}
										onclick={() => updateComicSettings({ pageMode: 'single' })}
									>
										Single
									</button>
									<button
										type="button"
										class={['segment', comicSettings.pageMode === 'double' && 'active']}
										aria-pressed={comicSettings.pageMode === 'double'}
										onclick={() => updateComicSettings({ pageMode: 'double' })}
									>
										Double
									</button>
								</div>
							</div>
						</div>
					{/if}
				</div>
			{/if}

			<button
				type="button"
				class="fs-button"
				onclick={toggleNativeFullscreen}
				aria-label={isNativeFullscreen ? 'Exit fullscreen' : 'Enter fullscreen'}
				title={isNativeFullscreen ? 'Exit fullscreen' : 'Enter fullscreen'}
			>
				{#if isNativeFullscreen}
					<Minimize size={18} />
				{:else}
					<Maximize size={18} />
				{/if}
			</button>
		</div>
	</header>

	<div class="reader-viewport" bind:this={readerViewportEl}>
		{#if !format}
			<p class="muted">This book has no readable format.</p>
		{:else if isEpub && fileUrl && EpubReader}
			<EpubReader
				bookUrl={fileUrl}
				bookTitle={data.book.title}
				initialCfi={progress && !progress.completed ? progress.locator : null}
				onRelocate={handleEpubRelocate}
				onToggleHeader={toggleChrome}
				onPageTurned={hideChrome}
				chromeVisible={chromeVisible}
				settings={readerSettings}
				onToc={(toc) => (epubToc = toc)}
				bind:goToChapter={epubGoToChapter}
			/>
		{:else if isComic && ComicReader}
			<ComicReader
				bookId={bookId}
				pageCount={data.book.page_count ?? 0}
				title={data.book.title}
				startPage={parsePage(progress?.locator)}
				onPageChange={handleComicPage}
				onToggleHeader={toggleChrome}
				onPageTurned={hideChrome}
				chromeVisible={chromeVisible}
				settings={comicSettings}
				doublePages={data.book.double_pages ?? []}
				bind:goToPage={comicGoToPage}
			/>
		{:else if isPdf && fileUrl && PdfReader}
			<PdfReader
				fileUrl={fileUrl}
				initialLocator={progress?.locator ?? null}
				onPageChange={handlePdfPage}
			/>
		{:else if readerLoadError}
			<p class="muted" role="alert">Could not open book: {readerLoadError}</p>
		{:else}
			<p class="muted">Preparing reader…</p>
		{/if}
	</div>
</div>

<style>
	.book-reader-container {
		position: relative;
		display: flex;
		flex-direction: column;
		height: 100%;
		width: 100%;
		background: var(--bg);
		overflow: hidden;
	}

	/* Positioning and fade live in the shared chrome stylesheet. Like the video
	   player, the header drops the gradient in favour of frosted pills. It floats
	   above the reader so the viewport never resizes and EPUB text never reflows. */
	.reader-header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 1rem;
		padding: 1rem 1.5rem;
		background: none;
	}

	.reader-header-left {
		display: flex;
		align-items: center;
		gap: 0.75rem;
		min-width: 0;
	}

	.back-btn,
	.fs-button {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 2.5rem;
		height: 2.5rem;
		border-radius: 50%;
		background: var(--overlay-bg);
		border: none;
		color: var(--on-media);
		cursor: pointer;
		text-decoration: none;
		flex-shrink: 0;
		backdrop-filter: blur(8px);
		transition:
			background 0.15s ease,
			color 0.15s ease;
	}

	.back-btn:hover,
	.fs-button:hover {
		background: color-mix(in srgb, var(--on-media) 20%, transparent);
		color: var(--accent);
		text-decoration: none;
	}

	.crumbs {
		font-size: 1rem;
		font-weight: 600;
		color: var(--on-media);
		margin: 0;
		padding: 0.4rem 0.9rem;
		border-radius: var(--radius-full);
		background: var(--overlay-bg);
		backdrop-filter: blur(8px);
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}

	.reader-header-right {
		display: flex;
		align-items: center;
		gap: 0.75rem;
		flex-shrink: 0;
	}

	.popover-anchor {
		position: relative;
		display: inline-flex;
	}

	.popover {
		position: absolute;
		top: calc(100% + 0.5rem);
		right: 0;
		z-index: 30;
		width: max-content;
		max-width: min(22rem, 85vw);
		padding: 0.4rem;
		background: var(--overlay-menu-bg);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		box-shadow: 0 8px 24px rgba(0, 0, 0, 0.55);
		backdrop-filter: blur(10px);
	}

	.popover-heading {
		padding: 0.25rem 0.5rem 0.5rem;
		font-size: 0.75rem;
		font-weight: 700;
		letter-spacing: 0.05em;
		text-transform: uppercase;
		color: var(--text-muted);
	}

	.popover-scroll {
		max-height: 60vh;
		overflow-y: auto;
	}

	.popover-item,
	.popover-empty {
		display: block;
		width: 100%;
		padding: 0.45rem 0.6rem;
		border-radius: calc(var(--radius) * 0.6);
		text-align: left;
		color: var(--text);
		font-size: 0.875rem;
	}

	.popover-item {
		background: transparent;
		border: 0;
		cursor: pointer;
	}

	.popover-item:hover {
		background: var(--surface-raised);
	}

	.popover-empty {
		margin: 0;
		color: var(--text-muted);
	}

	.settings-popover {
		width: 17rem;
	}

	.setting-row {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 0.75rem;
		padding: 0.35rem 0.5rem;
	}

	.setting-label {
		font-size: 0.875rem;
		color: var(--text-muted);
	}

	.segmented {
		display: inline-flex;
		gap: 0.25rem;
	}

	.stepper {
		display: inline-flex;
		align-items: center;
		gap: 0.25rem;
	}

	.step {
		width: 2rem;
		height: 1.9rem;
		padding: 0;
		background: var(--surface-raised);
		border: 1px solid var(--border);
		border-radius: calc(var(--radius) * 0.6);
		color: var(--text);
		font-size: 1rem;
		line-height: 1;
		cursor: pointer;
	}

	.step:hover:not(:disabled) {
		border-color: var(--text-muted);
	}

	.step:disabled {
		opacity: 0.4;
		cursor: default;
	}

	.stepper-value {
		min-width: 2.5ch;
		text-align: center;
		font-size: 0.875rem;
		font-variant-numeric: tabular-nums;
	}

	.segment {
		min-width: 2.4rem;
		padding: 0.3rem 0.5rem;
		background: var(--surface-raised);
		border: 1px solid var(--border);
		border-radius: calc(var(--radius) * 0.6);
		color: var(--text-muted);
		font-size: 0.75rem;
		cursor: pointer;
	}

	.segment:hover {
		color: var(--text);
	}

	.segment.active {
		background: var(--accent);
		border-color: var(--accent);
		color: var(--on-accent);
	}

	.segment.theme.light {
		background: var(--reader-light-bg);
		color: var(--reader-light-text);
	}

	.segment.theme.sepia {
		background: var(--reader-sepia-bg);
		color: var(--reader-sepia-text);
	}

	.segment.theme.dark {
		background: var(--reader-dark-bg);
		color: var(--reader-dark-text);
	}

	.reader-viewport {
		flex: 1;
		min-height: 0;
		width: 100%;
		display: flex;
		flex-direction: column;
		overflow: hidden;
		position: relative;
	}

	.muted {
		color: var(--text-muted);
		padding: 2rem;
		text-align: center;
	}

	.comic-bookmark-item {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 0.75rem;
	}

	.bookmark-label {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.bookmark-page {
		flex-shrink: 0;
		font-size: 0.75rem;
		color: var(--text-muted);
		font-variant-numeric: tabular-nums;
	}
</style>
