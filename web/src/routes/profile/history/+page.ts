import { api } from '../../../lib/api/client';
import type { ItemPage } from '../../../lib/api/types';
import type { PageLoad } from './$types';

export const load: PageLoad = async () => ({
	history: await api.get<ItemPage>('/users/me/history', {
		query: { limit: 50, offset: 0 }
	})
});
