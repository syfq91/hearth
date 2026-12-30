import type { PageLoad } from './$types';

export const load: PageLoad = ({ url }) => {
	const q = url.searchParams.get('q') ?? '';
	const type = url.searchParams.get('type') ?? 'all';
	return { q, type };
};
