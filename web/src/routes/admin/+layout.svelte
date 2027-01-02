<script lang="ts">
	import { page } from '$app/state';
	import type { LayoutProps } from './$types';
	import {
		LayoutDashboard,
		FolderTree,
		Users,
		FileQuestion,
		FilePenLine,
		Ghost,
		Cpu,
		Blocks,
		ScrollText
	} from '@lucide/svelte';

	let { children }: LayoutProps = $props();

	function isActive(path: string): boolean {
		return path === '/admin'
			? page.url.pathname === '/admin'
			: page.url.pathname.startsWith(path);
	}
</script>

<nav class="tabs" aria-label="Admin sections">
	<a href="/admin" aria-current={isActive('/admin') ? 'page' : undefined}>
		<LayoutDashboard size={15} /> <span>Overview</span>
	</a>
	<a
		href="/admin/libraries"
		aria-current={isActive('/admin/libraries') ? 'page' : undefined}
	>
		<FolderTree size={15} /> <span>Libraries</span>
	</a>
	<a href="/admin/users" aria-current={isActive('/admin/users') ? 'page' : undefined}>
		<Users size={15} /> <span>Users</span>
	</a>
	<a href="/admin/unmatched" aria-current={isActive('/admin/unmatched') ? 'page' : undefined}>
		<FileQuestion size={15} /> <span>Unmatched</span>
	</a>
	<a href="/admin/missing" aria-current={isActive('/admin/missing') ? 'page' : undefined}>
		<Ghost size={15} /> <span>Missing</span>
	</a>
	<a
		href="/admin/metadata-editor"
		aria-current={isActive('/admin/metadata-editor') ? 'page' : undefined}
	>
		<FilePenLine size={15} /> <span>Metadata editor</span>
	</a>
	<a href="/admin/plugins" aria-current={isActive('/admin/plugins') ? 'page' : undefined}>
		<Blocks size={15} /> <span>Plugins</span>
	</a>
	<a
		href="/admin/transcoding"
		aria-current={isActive('/admin/transcoding') ? 'page' : undefined}
	>
		<Cpu size={15} /> <span>Transcoding</span>
	</a>
	<a
		href="/admin/logs"
		aria-current={isActive('/admin/logs') ? 'page' : undefined}
	>
		<ScrollText size={15} /> <span>Logs</span>
	</a>
</nav>

{@render children()}

<style>
	.tabs {
		position: sticky;
		top: 60px;
		z-index: 9;
		background: var(--bg);
		display: flex;
		flex-wrap: wrap;
		gap: 0.25rem;
		border-bottom: 1px solid var(--border);
		margin-top: -1.25rem;
		padding-top: 1.25rem;
		margin-bottom: 1.5rem;
	}

	.tabs a {
		display: inline-flex;
		align-items: center;
		gap: 0.4rem;
		color: var(--text-muted);
		padding: 0.5rem 0.9rem;
		border-bottom: 2px solid transparent;
		margin-bottom: -1px;
	}

	.tabs a:hover {
		color: var(--text);
		text-decoration: none;
	}

	.tabs a[aria-current='page'] {
		color: var(--text);
		font-weight: 600;
		border-bottom-color: var(--accent);
	}

	@media (max-width: 720px) {
		.tabs {
			flex-wrap: nowrap;
			overflow-x: auto;
			-webkit-overflow-scrolling: touch;
			scrollbar-width: thin;
			margin-top: -0.75rem;
			padding-top: 0.75rem;
		}

		.tabs a {
			flex-shrink: 0;
			white-space: nowrap;
			padding: 0.55rem 0.75rem;
		}
	}
</style>
