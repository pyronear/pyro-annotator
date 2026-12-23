import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import TagManagementPage from '@/pages/TagManagementPage';
import type { Tag } from '@/types/api';

vi.mock('@/store/useAuthStore', () => ({
  useAuthStore: () => ({ isAdmin: () => true }),
}));

vi.mock('@/hooks/useOrganizations', () => ({
  useOrganizations: () => ({ data: [] }),
}));

vi.mock('@/services/api', () => ({
  apiClient: {
    getTags: vi.fn(),
    createTag: vi.fn(),
    deleteTag: vi.fn(),
    dryRunTag: vi.fn(),
    getTagImpact: vi.fn(),
  },
}));

import { apiClient } from '@/services/api';

// The Headless UI Dialog needs it; jsdom has none.
vi.stubGlobal(
  'ResizeObserver',
  class {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
);

const tag = {
  id: 1,
  name: 'org-a',
  description: null,
  alert_count: 3,
  user_count: 0,
  created_at: '2026-11-27T00:00:00Z',
} as Tag;

// Keys as the queue and alert pages build them.
const CACHED_ALERT_QUERIES = [
  ['classify-queue', {}, false],
  ['classify-done', {}],
  ['localization-queue', 1, false],
  ['localize-done-queue', {}],
  ['alert-detail', 'pyronear_french', 12],
];

const renderPage = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  });
  CACHED_ALERT_QUERIES.forEach(key => queryClient.setQueryData(key, {}));
  render(
    <QueryClientProvider client={queryClient}>
      <TagManagementPage />
    </QueryClientProvider>
  );
  return () =>
    CACHED_ALERT_QUERIES.filter(key => !queryClient.getQueryState(key)?.isInvalidated).map(
      key => key[0]
    );
};

describe('TagManagementPage: cached alert lists', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(apiClient.getTags).mockResolvedValue([tag]);
    vi.mocked(apiClient.dryRunTag).mockResolvedValue(5);
    vi.mocked(apiClient.createTag).mockResolvedValue({ ...tag, id: 2, name: 'new' });
    vi.mocked(apiClient.deleteTag).mockResolvedValue(undefined);
    vi.mocked(apiClient.getTagImpact).mockResolvedValue({
      alert_count: 3,
      user_count: 0,
      users_losing_all_access: [],
    });
  });

  it('are refreshed once a tag is created', async () => {
    const stillFresh = renderPage();
    fireEvent.click(await screen.findByRole('button', { name: 'Create Tag' }));
    const submit = await screen.findByRole('button', { name: 'Create & tag 5 alerts' });
    await waitFor(() => expect(submit).toBeEnabled());
    expect(stillFresh()).toHaveLength(CACHED_ALERT_QUERIES.length);

    fireEvent.click(submit);
    await waitFor(() => expect(stillFresh()).toEqual([]));
  });

  it('are refreshed once a tag is deleted', async () => {
    const stillFresh = renderPage();
    fireEvent.click(await screen.findByRole('button', { name: 'Delete tag' }));
    const confirm = within(await screen.findByRole('dialog')).getByRole('button', {
      name: 'Delete tag',
    });
    await waitFor(() => expect(confirm).toBeEnabled());

    fireEvent.click(confirm);
    await waitFor(() => expect(stillFresh()).toEqual([]));
  });
});
