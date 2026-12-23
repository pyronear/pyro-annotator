import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, Trash2 } from 'lucide-react';
import { apiClient } from '@/services/api';
import { QUERY_KEYS } from '@/utils/constants';
import { Button } from '@/components/ui/Button';
import { Modal } from '@/components/ui/Modal';
import type { Tag } from '@/types/api';

interface DeleteTagModalProps {
  tag: Tag;
  onClose: () => void;
  onConfirm: () => void;
  isLoading: boolean;
}

/** Confirms a tag delete, showing what it takes away (`GET /tags/{id}/impact`). */
export function DeleteTagModal({ tag, onClose, onConfirm, isLoading }: DeleteTagModalProps) {
  const { data: impact, isLoading: impactLoading } = useQuery({
    queryKey: [...QUERY_KEYS.TAGS, tag.id, 'impact'],
    queryFn: () => apiClient.getTagImpact(tag.id),
    gcTime: 0,
  });
  const lockedOut = impact?.users_losing_all_access ?? [];

  return (
    <Modal eyebrow="Delete tag" title={tag.name} onClose={onClose}>
      <div className="space-y-4 px-[22px] py-5">
        <p className="font-body text-sm text-char">This removes the tag everywhere:</p>
        <ul className="space-y-2 font-body text-sm text-char">
          <li className="flex justify-between rounded-lg bg-ash px-3 py-2">
            <span>Alerts losing the tag</span>
            <ImpactCount value={impact?.alert_count} loading={impactLoading} />
          </li>
          <li className="flex justify-between rounded-lg bg-ash px-3 py-2">
            <span>Users losing access through it</span>
            <ImpactCount value={impact?.user_count} loading={impactLoading} />
          </li>
        </ul>
        <p className="font-body text-detail text-haze">
          Alerts and their annotations are kept; only the tag link goes.
        </p>

        {lockedOut.length > 0 && (
          <div className="space-y-2 rounded-lg bg-signal-soft p-4">
            <div className="flex items-center gap-2 font-body text-sm font-semibold text-signal">
              <AlertTriangle className="h-4 w-4" />
              {lockedOut.length} user{lockedOut.length > 1 ? 's' : ''} will see no alert at all
            </div>
            <p className="font-body text-detail text-signal">
              This is the only tag of <span className="font-data">{lockedOut.join(', ')}</span>.
            </p>
          </div>
        )}
      </div>
      <div className="flex justify-end gap-3 border-t border-line px-[22px] py-4">
        <Button variant="secondary" onClick={onClose}>
          Cancel
        </Button>
        <Button variant="danger" onClick={onConfirm} disabled={isLoading || impactLoading}>
          <Trash2 className="mr-2 h-4 w-4" />
          {isLoading ? 'Deleting…' : 'Delete tag'}
        </Button>
      </div>
    </Modal>
  );
}

function ImpactCount({ value, loading }: { value: number | undefined; loading: boolean }) {
  if (loading) return <span className="inline-block h-4 w-8 animate-pulse rounded bg-line" />;
  return <span className="font-data font-semibold">{value ?? '—'}</span>;
}
