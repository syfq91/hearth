<script lang="ts">
	import '../lib/styles/fonts.css';
	import '../app.css';
	import { initTheme } from '../lib/theme.svelte';
	import Logo from '../lib/components/Logo.svelte';
	import { logout, session } from '../lib/auth.svelte';
	import type { LibrarySummary } from '../lib/api/types';
	import { initialHeaderLayout, nextHeaderLayout } from '../lib/header-layout';
	import AudioBar from '../lib/components/AudioBar.svelte';
	import { stop } from '../lib/player.svelte';
	import { closeFullPlayer, playerUi } from '../lib/player/ui.svelte';
	import { rememberPage } from '../lib/player/return-navigation';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import type { LayoutProps } from './$types';
	import {
		Film,
		Tv as TvIcon,
		Music,
		BookOpen,
		Folder,
		Heart,
		Search,
		Shield,
		LogOut,
		User,
		ChevronDown
	} from '@lucide/svelte';

	let { data, children }: LayoutProps = $props();

	let userLibraries = $state<LibrarySummary[]>([]);
	let hasFavorites = $state(false);

	$effect(() => initTheme());

	$effect(() => {
		const pending = data.nav;
		let cancelled = false;
		void pending.then((nav) => {
			if (cancelled) return;
			userLibraries = nav.libraries;
			hasFavorites = nav.hasFavorites;
		});
		return () => {
			cancelled = true;
		};
	});

	function getLibraryIcon(type: string) {
		switch (type) {
			case 'movie':
				return Film;
			case 'tv':
			case 'series':
				return TvIcon;
			case 'music':
				return Music;
			case 'book':
				return BookOpen;
			default:
				return Folder;
		}
	}

	interface LibraryGroup {
		type: string;
		label: string;
		icon: typeof Film;
		libraries: LibrarySummary[];
	}

	const groupedLibraries = $derived.by(() => {
		const groups: Record<string, LibrarySummary[]> = {};
		for (const lib of userLibraries) {
			const t = lib.type === 'series' ? 'tv' : lib.type;
			if (!groups[t]) groups[t] = [];
			groups[t].push(lib);
		}
		const order = [
			{ type: 'movie', label: 'Movies', icon: Film },
			{ type: 'tv', label: 'Shows', icon: TvIcon },
			{ type: 'music', label: 'Music', icon: Music },
			{ type: 'book', label: 'Books', icon: BookOpen }
		];
		const result: LibraryGroup[] = [];
		for (const def of order) {
			if (groups[def.type] && groups[def.type].length > 0) {
				result.push({
					...def,
					libraries: groups[def.type]
				});
			}
		}
		for (const [t, libs] of Object.entries(groups)) {
			if (!order.some((o) => o.type === t)) {
				result.push({
					type: t,
					label: t.charAt(0).toUpperCase() + t.slice(1),
					icon: Folder,
					libraries: libs
				});
			}
		}
		return result;
	});

	// Video and readers both hide the chrome, but only video stops music: the
	// audio dock stays available (and audible) while reading comics/epubs.
	const isVideoPlayer = $derived(page.url.pathname.startsWith('/watch/'));
	const isReader = $derived(/\/books\/[^/]+\/read\/?$/.test(page.url.pathname));
	const isFullscreenMedia = $derived(isVideoPlayer || isReader);

	// Keep the last non-player page so a finished video can leave the player.
	// Player URLs are skipped: autoplaying the next episode must not replace the
	// page the user started from.
	$effect(() => {
		rememberPage(`${page.url.pathname}${page.url.search}${page.url.hash}`);
	});

	$effect(() => {
		if (isVideoPlayer) {
			stop();
			closeFullPlayer();
		}
	});

	let topbarRef = $state<HTMLElement | null>(null);
	let navRef = $state<HTMLElement | null>(null);
	let header = $state(initialHeaderLayout());

	function checkHeaderWidth() {
		if (typeof window === 'undefined' || !topbarRef || !navRef) return;
		const topbar = topbarRef;
		const actionsEl = topbar.querySelector('.topbar-actions') as HTMLElement | null;
		if (!actionsEl) return;

		const items = navRef.querySelectorAll<HTMLElement>(
			':scope > a, :scope > .lib-dropdown-wrapper'
		);
		const lastItem = items[items.length - 1];
		if (!lastItem) return;

		// The nav is a shrinkable flex item with non-shrinkable children, so its
		// own width can be smaller than its content. Compare the painted edges:
		// the last item must never cross into the actions cluster (e.g. the
		// favourites heart). Measuring this way accounts for the brand, the
		// actions and the actual flex gaps without guessing a fixed reserve.
		const overflow =
			lastItem.getBoundingClientRect().right > actionsEl.getBoundingClientRect().left - 8;

		const next = nextHeaderLayout(header, topbar.clientWidth, overflow);
		if (next !== header) header = next;
	}

	// Layout data arrives on every navigation with a fresh array reference.
	// Resetting from that alone made the nav jump back to its widest mode for
	// one frame on narrow screens. Only reset when the nav items change.
	let headerKey = '';
	$effect(() => {
		const key = `${userLibraries.map((lib) => lib.id).join(',')}|${hasFavorites}`;
		if (key === headerKey) return;
		headerKey = key;
		header = initialHeaderLayout();
		if (typeof window !== 'undefined') {
			requestAnimationFrame(() => checkHeaderWidth());
		}
	});

	// Switching modes replaces the nav's DOM; measure again once it settles.
	$effect(() => {
		[header.combined, header.compact];
		if (typeof window !== 'undefined') {
			requestAnimationFrame(() => checkHeaderWidth());
		}
	});

	$effect(() => {
		if (!topbarRef) return;
		const actionsEl = topbarRef.querySelector('.topbar-actions');
		const ro = new ResizeObserver(() => checkHeaderWidth());
		ro.observe(topbarRef);
		// The favourites link is loaded after boot, which widens this cluster
		// without changing the topbar's own width.
		if (actionsEl) ro.observe(actionsEl);
		window.addEventListener('resize', checkHeaderWidth);
		return () => {
			ro.disconnect();
			window.removeEventListener('resize', checkHeaderWidth);
		};
	});

	let userMenuOpen = $state(false);
	let userMenuRef = $state<HTMLElement | null>(null);
	let openLibDropdown = $state<string | null>(null);

	function toggleUserMenu() {
		userMenuOpen = !userMenuOpen;
		if (userMenuOpen) openLibDropdown = null;
	}

	function closeUserMenu() {
		userMenuOpen = false;
	}

	function toggleLibDropdown(type: string) {
		openLibDropdown = openLibDropdown === type ? null : type;
		if (openLibDropdown) userMenuOpen = false;
	}

	$effect(() => {
		// Close menus on route navigation
		page.url.pathname;
		userMenuOpen = false;
		openLibDropdown = null;
	});

	$effect(() => {
		if (!userMenuOpen && !openLibDropdown) return;
		function handleOutside(event: MouseEvent) {
			const target = event.target as Node;
			if (userMenuRef && !userMenuRef.contains(target)) {
				userMenuOpen = false;
			}
			if (navRef && !navRef.contains(target)) {
				openLibDropdown = null;
			}
		}
		function handleKeydown(event: KeyboardEvent) {
			if (event.key === 'Escape') {
				userMenuOpen = false;
				openLibDropdown = null;
			}
		}
		window.addEventListener('click', handleOutside);
		window.addEventListener('keydown', handleKeydown);
		return () => {
			window.removeEventListener('click', handleOutside);
			window.removeEventListener('keydown', handleKeydown);
		};
	});

	function isActive(path: string): boolean {
		return path === '/' ? page.url.pathname === '/' : page.url.pathname.startsWith(path);
	}

	function isGroupActive(group: LibraryGroup): boolean {
		return group.libraries.some((lib) => isActive(`/library/${lib.id}`));
	}

	async function signOut() {
		await logout();
		await goto('/login');
	}
</script>

<svelte:head>
	<title>Senjya</title>
</svelte:head>

<div class={["app", { "fullscreen-app": isFullscreenMedia }]} >
	{#if !isFullscreenMedia}
		<a class="skip-link" href="#main">Skip to content</a>
		<header class={["topbar", { "compact": header.compact }]}  bind:this={topbarRef}>
			<a class="brand" href="/" aria-label="Senjya">
				<Logo variant="horizontal" size={28} />
			</a>
			<nav aria-label="Primary" bind:this={navRef}>
				{#if header.combined}
					{#each groupedLibraries as group (group.type)}
						{const Icon = $derived(group.icon)}
						{const active = $derived(isGroupActive(group))}
						{const open = $derived(openLibDropdown === group.type)}
						{#if group.libraries.length === 1}
							{const lib = $derived(group.libraries[0])}
							<a
								href={`/library/${lib.id}`}
								aria-current={isActive(`/library/${lib.id}`) ? 'page' : undefined}
							>
								<Icon size={16} />
								<span>{lib.name}</span>
							</a>
						{:else}
							<div class="lib-dropdown-wrapper">
								<button
									type="button"
									class={["nav-dropdown-btn", { "active": active }]}

									aria-expanded={open}
									aria-haspopup="menu"
									onclick={(e) => {
										e.stopPropagation();
										toggleLibDropdown(group.type);
									}}
								>
									<Icon size={16} />
									<span>{group.label}</span>
									<span class="chevron"><ChevronDown size={14} /></span>
								</button>
								{#if open}
									<div class="dropdown-menu lib-menu" role="menu">
										{#each group.libraries as lib (lib.id)}
											<a
												class="dropdown-item"
												href={`/library/${lib.id}`}
												role="menuitem"
												aria-current={isActive(`/library/${lib.id}`) ? 'page' : undefined}
												onclick={() => {
													openLibDropdown = null;
												}}
											>
												<span>{lib.name}</span>
											</a>
										{/each}
									</div>
								{/if}
							</div>
						{/if}
					{/each}
				{:else}
					{#each userLibraries as lib (lib.id)}
						{const Icon = $derived(getLibraryIcon(lib.type))}
						<a
							href={`/library/${lib.id}`}
							aria-current={isActive(`/library/${lib.id}`) ? 'page' : undefined}
						>
							<Icon size={16} />
							<span>{lib.name}</span>
						</a>
					{/each}
				{/if}
			</nav>
			<div class="spacer"></div>
			<div class="topbar-actions">
				{#if hasFavorites}
					<a
						href="/favorites"
						class="icon-btn"
						aria-current={isActive('/favorites') ? 'page' : undefined}
						aria-label="Favourites"
						title="Favourites"
					>
						<Heart size={18} />
					</a>
				{/if}
				{#if session.status === 'authenticated'}
					<a
						href="/search"
						class="icon-btn"
						aria-current={isActive('/search') ? 'page' : undefined}
						aria-label="Search"
						title="Search"
					>
						<Search size={18} />
					</a>
				{/if}
				{#if session.status === 'authenticated' && session.user}
					<div class="user-menu-wrapper" bind:this={userMenuRef}>
						<button
							type="button"
							class="icon-btn"
							onclick={toggleUserMenu}
							aria-expanded={userMenuOpen}
							aria-haspopup="menu"
							aria-label={session.user.username}
							title={session.user.username}
						>
							<User size={18} />
						</button>

						{#if userMenuOpen}
							<div class="dropdown-menu" role="menu">
								<div class="user-dropdown-header">
									<img class="user-avatar" src="/placeholders/avatar.svg" alt="" width="32" height="32" aria-hidden="true" />
									<div class="user-dropdown-meta">
										<span class="user-dropdown-name">{session.user.username}</span>
										<span class="user-dropdown-role">{session.user.role}</span>
									</div>
								</div>

								<div class="dropdown-divider"></div>

								<a
									class="dropdown-item"
									href="/profile"
									role="menuitem"
									onclick={closeUserMenu}
								>
									<User size={15} />
									<span>Profile</span>
								</a>

								{#if session.user.role === 'admin'}
									<a
										class="dropdown-item"
										href="/admin"
										role="menuitem"
										aria-current={isActive('/admin') ? 'page' : undefined}
										onclick={closeUserMenu}
									>
										<Shield size={15} />
										<span>Admin</span>
									</a>
								{/if}

								<div class="dropdown-divider"></div>

								<button
									type="button"
									class="dropdown-item danger"
									role="menuitem"
									onclick={() => {
										closeUserMenu();
										void signOut();
									}}
								>
									<LogOut size={15} />
									<span>Sign out</span>
								</button>
							</div>
						{/if}
					</div>
				{/if}
			</div>
		</header>
	{/if}
	<main class={{ "fullscreen-main": isFullscreenMedia }} id="main" tabindex="-1" >
		{@render children()}
	</main>
	{#if !isVideoPlayer}
		<AudioBar readerOverlay={isReader} />
		{#if playerUi.expanded}
			{#await import('../lib/components/FullPlayer.svelte') then { default: FullPlayer }}
				<FullPlayer />
			{/await}
		{/if}
		{#if playerUi.lyricsOpen}
			{#await import('../lib/components/LyricsView.svelte') then { default: LyricsView }}
				<LyricsView />
			{/await}
		{/if}
	{/if}
</div>

<style>
	.app {
		display: flex;
		flex-direction: column;
		min-height: 100vh;
	}

	.app.fullscreen-app {
		height: 100vh;
		min-height: 100vh;
		overflow: hidden;
	}

	.topbar {
		height: 60px;
		box-sizing: border-box;
		display: flex;
		flex-wrap: nowrap;
		align-items: center;
		gap: 1rem;
		padding: 0 1.25rem;
		background: var(--surface);
		border-bottom: 1px solid var(--border);
		position: sticky;
		top: 0;
		z-index: 10;
		min-width: 0;
	}

	.brand {
		flex-shrink: 0;
		display: inline-flex;
		align-items: center;
		text-decoration: none;
		margin-right: 0.5rem;
	}

	.brand:hover {
		text-decoration: none;
		filter: brightness(1.06);
	}

	.spacer {
		flex: 1;
		min-width: 0.5rem;
	}

	/* Skip link: first in the tab order, visible only once focused. */
	.skip-link {
		position: absolute;
		left: 0.75rem;
		top: -4rem;
		background: var(--accent);
		color: var(--on-accent);
		font-weight: 600;
		padding: 0.5rem 1.1rem;
		border-radius: var(--radius);
		z-index: 100;
		transition: top 0.15s ease;
	}

	.skip-link:focus {
		top: 0.75rem;
	}

	nav {
		display: flex;
		flex-wrap: nowrap;
		align-items: center;
		gap: 0.6rem;
		font-size: 0.95rem;
		min-width: 0;
	}

	nav a {
		display: inline-flex;
		align-items: center;
		gap: 0.4rem;
		color: var(--text-muted);
		padding: 0.25rem 0.35rem;
		text-decoration: none;
		font-weight: 500;
		border-radius: var(--radius);
		white-space: nowrap;
		flex-shrink: 0;
		transition:
			color 0.15s ease,
			background 0.15s ease;
	}

	nav a:hover {
		color: var(--text);
	}

	nav a[aria-current='page'] {
		color: var(--text);
		background: var(--surface-raised);
		box-shadow: inset 0 -2px 0 var(--accent);
		font-weight: 600;
	}

	.lib-dropdown-wrapper {
		position: relative;
		display: inline-flex;
		align-items: center;
		flex-shrink: 0;
	}

	.nav-dropdown-btn {
		display: inline-flex;
		align-items: center;
		gap: 0.35rem;
		color: var(--text-muted);
		background: transparent;
		border: 1px solid transparent;
		padding: 0.25rem 0.45rem;
		border-radius: var(--radius);
		font-size: 0.95rem;
		font-weight: 500;
		cursor: pointer;
		white-space: nowrap;
		transition:
			color 0.15s ease,
			background 0.15s ease,
			border-color 0.15s ease;
	}

	.nav-dropdown-btn:hover,
	.nav-dropdown-btn[aria-expanded='true'] {
		color: var(--text);
		background: var(--surface-raised);
		border-color: var(--border);
	}

	.nav-dropdown-btn.active {
		color: var(--text);
		background: var(--surface-raised);
		box-shadow: inset 0 -2px 0 var(--accent);
		font-weight: 600;
	}

	.chevron {
		display: inline-flex;
		align-items: center;
		color: var(--text-muted);
		opacity: 0.7;
	}

	/* Narrowest fallback: grouped nav with icons only, selected when even the
	   grouped labels would overlap the actions cluster. */
	.topbar.compact .brand {
		margin-right: 0;
	}

	.topbar.compact nav a span,
	.topbar.compact .nav-dropdown-btn span,
	.topbar.compact .chevron {
		display: none;
	}

	.topbar.compact nav a,
	.topbar.compact .nav-dropdown-btn {
		padding: 0.35rem;
	}

	.lib-menu {
		min-width: 170px;
		left: 0;
		right: auto;
	}

	.topbar-actions {
		display: flex;
		align-items: center;
		gap: 0.4rem;
		flex-shrink: 0;
		margin-left: auto;
		background: var(--surface);
		position: relative;
		z-index: 5;
	}

	.icon-btn {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 2.25rem;
		height: 2.25rem;
		border-radius: var(--radius);
		color: var(--text-muted);
		background: transparent;
		border: 1px solid transparent;
		cursor: pointer;
		text-decoration: none;
		transition:
			background 0.15s ease,
			color 0.15s ease,
			border-color 0.15s ease;
	}

	.icon-btn:hover,
	.icon-btn[aria-expanded='true'] {
		background: var(--surface-raised);
		color: var(--text);
		border-color: var(--border);
	}

	.icon-btn[aria-current='page'] {
		background: var(--surface-raised);
		color: var(--accent);
		border-color: var(--border);
	}

	.user-menu-wrapper {
		position: relative;
		display: inline-flex;
		align-items: center;
	}

	.dropdown-menu {
		position: absolute;
		top: calc(100% + 0.4rem);
		right: 0;
		min-width: 180px;
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		box-shadow: 0 4px 20px rgba(0, 0, 0, 0.25);
		padding: 0.35rem;
		display: flex;
		flex-direction: column;
		gap: 0.15rem;
		z-index: 100;
	}

	.user-dropdown-header {
		display: flex;
		align-items: center;
		gap: 0.6rem;
		padding: 0.4rem 0.65rem 0.3rem;
	}

	.user-avatar {
		width: 2rem;
		height: 2rem;
		border-radius: var(--radius-full);
		flex-shrink: 0;
		object-fit: cover;
	}

	.user-dropdown-meta {
		display: flex;
		flex-direction: column;
		min-width: 0;
	}

	.user-dropdown-name {
		font-weight: 600;
		font-size: 0.9rem;
		color: var(--text);
	}

	.user-dropdown-role {
		font-size: 0.75rem;
		color: var(--text-muted);
		text-transform: capitalize;
	}

	.dropdown-item {
		display: flex;
		align-items: center;
		gap: 0.6rem;
		width: 100%;
		padding: 0.5rem 0.65rem;
		font-size: 0.85rem;
		color: var(--text);
		background: transparent;
		border: none;
		border-radius: calc(var(--radius) - 2px);
		cursor: pointer;
		text-align: left;
		text-decoration: none;
		box-sizing: border-box;
	}

	.dropdown-item:hover {
		background: var(--surface-raised);
	}

	.dropdown-item[aria-current='page'] {
		color: var(--accent);
		font-weight: 600;
	}

	.dropdown-item.danger {
		color: var(--danger);
	}

	.dropdown-item.danger:hover {
		background: color-mix(in srgb, var(--danger) 12%, transparent);
	}

	.dropdown-divider {
		height: 1px;
		background: var(--border);
		margin: 0.25rem 0;
	}

	main {
		flex: 1;
		padding: 1.25rem;
		max-width: 1400px;
		width: 100%;
		margin: 0 auto;
		box-sizing: border-box;
	}

	main.fullscreen-main {
		padding: 0;
		max-width: none;
		width: 100%;
		height: 100%;
		margin: 0;
		display: flex;
		flex-direction: column;
		overflow: hidden;
	}

	@media (max-width: 720px) {
		.topbar {
			height: 60px;
			padding: 0 0.75rem;
			gap: 0.5rem;
		}

		nav {
			gap: 0.4rem;
			font-size: 0.9rem;
		}

		main {
			padding: 0.75rem;
		}
	}

	@media (max-width: 600px) {
		.topbar {
			height: 60px;
			padding: 0 0.6rem;
			gap: 0.35rem;
		}

		nav {
			gap: 0.25rem;
			font-size: 0.85rem;
		}

		.nav-dropdown-btn span,
		nav a span {
			display: none;
		}

		.chevron {
			display: none;
		}

		.nav-dropdown-btn,
		nav a {
			padding: 0.35rem;
		}
	}

	@media (pointer: coarse) {
		.icon-btn {
			min-width: 2.75rem;
			min-height: 2.75rem;
		}

		.topbar nav a,
		.topbar .nav-dropdown-btn {
			min-height: 2.75rem;
			min-width: 2.75rem;
			justify-content: center;
		}
	}
</style>
