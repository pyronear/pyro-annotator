import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Tag as TagIcon, Trash2, UserX } from 'lucide-react';
import { clsx } from 'clsx';
import { useAuthStore } from '@/store/useAuthStore';
import { useOrganizations } from '@/hooks/useOrganizations';
import { formatDate } from '@/utils/datetime';
import { apiClient } from '@/services/api';
import { QUERY_KEYS } from '@/utils/constants';
import { Button } from '@/components/ui/Button';
import { CreateTagModal } from '@/components/tags/CreateTagModal';
import { DeleteTagModal } from '@/components/tags/DeleteTagModal';
import type { Tag, TagCreate } from '@/types/api';

const TH =
  'px-4 py-3 text-left font-data text-eyebrow font-medium uppercase tracking-eyebrow text-haze';

/** Every cached query whose rows carry the alerts' tag names. */
const QUERIES_SHOWING_TAGS = [
  QUERY_KEYS.TAGS,
  ['classify-queue'],
  ['classify-done'],
  ['localization-queue'],
  ['localize-done-queue'],
  ['alert-detail'],
];

type MutationError = { detail?: string } | null;

export default function TagManagementPage() {
  const { isAdmin } = useAuthStore();
  const queryClient = useQueryClient();
  const { data: organizations = [] } = useOrganizations();
  const [showCreate, setShowCreate] = useState(false);
  const [tagToDelete, setTagToDelete] = useState<Tag | null>(null);

  const { data: tags, isLoading } = useQuery({
    queryKey: QUERY_KEYS.TAGS,
    queryFn: () => apiClient.getTags(),
  });

  const refreshTags = () =>
    QUERIES_SHOWING_TAGS.forEach(queryKey => queryClient.invalidateQueries({ queryKey }));

  const createMutation = useMutation({
    mutationFn: (payload: TagCreate) => apiClient.createTag(payload),
    onSuccess: () => {
      refreshTags();
      setShowCreate(false);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => apiClient.deleteTag(id),
    onSuccess: () => {
      refreshTags();
      setTagToDelete(null);
    },
  });

  // Tags are managed by admins only, like the backend /tags endpoints.
  if (!isAdmin()) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="text-center">
          <UserX className="mx-auto h-12 w-12 text-haze" />
          <h3 className="mt-2 font-body text-sm font-medium text-char">Access denied</h3>
          <p className="mt-1 font-body text-sm text-haze">Only admins can manage tags.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="font-display text-title font-semibold tracking-tight text-char">
            Tag Management
          </h1>
          <p className="mt-1 font-body text-body text-haze">
            Tag alerts by organisation and period to scope what annotators see
          </p>
        </div>
        <Button onClick={() => setShowCreate(true)}>
          <Plus className="w-4 h-4 mr-2" />
          Create Tag
        </Button>
      </div>

      <div className="rounded-card border border-line bg-paper overflow-hidden">
        {isLoading ? (
          <div className="flex items-center justify-center h-40">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-ember" />
          </div>
        ) : !tags?.length ? (
          <div className="py-14 text-center">
            <TagIcon className="mx-auto h-8 w-8 text-haze" />
            <p className="mt-2 font-body text-sm font-medium text-char">No tags yet</p>
            <p className="mt-1 font-body text-detail text-haze">
              Create one to group alerts by organisation and period.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-line">
              <thead className="bg-ash">
                <tr>
                  <th className={TH}>Tag</th>
                  <th className={clsx(TH, 'text-right')}>Alerts</th>
                  <th className={clsx(TH, 'text-right')}>Users</th>
                  <th className={TH}>Created</th>
                  <th className={clsx(TH, 'text-right')}>Actions</th>
                </tr>
              </thead>
              <tbody className="bg-paper divide-y divide-line">
                {tags.map(tag => (
                  <tr key={tag.id} className="hover:bg-ash">
                    <td className="px-4 py-4 whitespace-nowrap">
                      <div
                        className="max-w-[14rem] truncate font-data text-sm font-semibold text-char"
                        title={tag.name}
                      >
                        {tag.name}
                      </div>
                      {tag.description && (
                        <div className="mt-0.5 font-body text-detail text-haze">
                          {tag.description}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-4 whitespace-nowrap text-right font-data text-sm font-semibold text-char">
                      {tag.alert_count}
                    </td>
                    <td className="px-4 py-4 whitespace-nowrap text-right font-data text-sm text-haze">
                      {tag.user_count}
                    </td>
                    <td className="px-4 py-4 whitespace-nowrap font-data text-detail text-haze">
                      {formatDate(tag.created_at)}
                      {tag.created_by_username && (
                        <div className="font-body">by {tag.created_by_username}</div>
                      )}
                    </td>
                    <td className="px-4 py-4 whitespace-nowrap text-right">
                      <button
                        onClick={() => setTagToDelete(tag)}
                        className="text-haze hover:text-signal p-1 rounded"
                        title="Delete tag"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {showCreate && (
        <CreateTagModal
          organisationNames={organizations.map(o => o.name)}
          existingNames={(tags ?? []).map(t => t.name)}
          onClose={() => setShowCreate(false)}
          onSubmit={payload => createMutation.mutate(payload)}
          isLoading={createMutation.isPending}
          errorDetail={
            createMutation.error
              ? (createMutation.error as MutationError)?.detail || 'Failed to create tag'
              : null
          }
        />
      )}

      {tagToDelete && (
        <DeleteTagModal
          tag={tagToDelete}
          onClose={() => setTagToDelete(null)}
          onConfirm={() => deleteMutation.mutate(tagToDelete.id)}
          isLoading={deleteMutation.isPending}
        />
      )}
    </div>
  );
}
