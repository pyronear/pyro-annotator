import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { clsx } from 'clsx';
import { apiClient } from '@/services/api';
import { QUERY_KEYS } from '@/utils/constants';
import { useDebounced } from '@/hooks/useDebounced';
import { Button } from '@/components/ui/Button';
import { Modal } from '@/components/ui/Modal';
import {
  parisDay,
  presetRange,
  suggestTagName,
  tagPeriodError,
  TAG_NAME_MAX_LENGTH,
} from '@/utils/tagFilter';
import type { TagCreate, TagFilter } from '@/types/api';

const EYEBROW = 'font-data text-eyebrow font-medium uppercase tracking-eyebrow';
const INPUT =
  'block w-full px-3 py-2 font-body text-sm text-char border border-line rounded-lg focus:outline-none focus:ring-2 focus:ring-ember focus:border-ember transition-colors';

type PeriodPreset = 'all' | '7d' | '30d' | '90d' | 'custom';

const PERIOD_PRESETS: { key: PeriodPreset; label: string; days?: number }[] = [
  { key: 'all', label: 'All time' },
  { key: '7d', label: '7d', days: 7 },
  { key: '30d', label: '30d', days: 30 },
  { key: '90d', label: '90d', days: 90 },
  { key: 'custom', label: 'Custom' },
];

interface CreateTagModalProps {
  organisationNames: string[];
  existingNames: string[];
  onClose: () => void;
  onSubmit: (payload: TagCreate) => void;
  isLoading: boolean;
  errorDetail: string | null;
}

/**
 * Create a tag from a filter (organisations + period), with the live count of
 * matching alerts from the backend dry run, then name it.
 */
export function CreateTagModal({
  organisationNames,
  existingNames,
  onClose,
  onSubmit,
  isLoading,
  errorDetail,
}: CreateTagModalProps) {
  const [organisations, setOrganisations] = useState<string[]>([]);
  const [preset, setPreset] = useState<PeriodPreset>('30d');
  const [range, setRange] = useState(() => presetRange(30));
  const [customName, setCustomName] = useState<string | null>(null);
  const [description, setDescription] = useState('');

  const filter: TagFilter = useMemo(
    () => ({
      organisation_names: organisations,
      recorded_from: preset === 'all' ? null : range.dateFrom || null,
      recorded_to: preset === 'all' ? null : range.dateTo || null,
    }),
    [organisations, preset, range]
  );

  const today = parisDay(new Date());
  const suggested = suggestTagName(filter);
  const name = customName ?? suggested;
  // Names are unique whatever their case: "Org-A" collides with "org-a".
  const nameTaken = existingNames.some(n => n.toLowerCase() === name.trim().toLowerCase());
  const rangeError = tagPeriodError(filter, today);

  // Live count from the backend dry run, once the filter settles.
  const settledFilter = useDebounced(filter, 300);
  const { data: matching, isFetching: counting } = useQuery({
    queryKey: [...QUERY_KEYS.TAGS, 'dry-run', settledFilter],
    queryFn: () => apiClient.dryRunTag(settledFilter),
    enabled: !rangeError,
    placeholderData: previous => previous,
  });
  const countReady = !rangeError && !counting && settledFilter === filter;
  const canSubmit = !!name.trim() && !nameTaken && !rangeError && countReady && (matching ?? 0) > 0;

  const toggleOrg = (org: string) =>
    setOrganisations(prev => (prev.includes(org) ? prev.filter(o => o !== org) : [...prev, org]));

  const choosePreset = (p: (typeof PERIOD_PRESETS)[number]) => {
    setPreset(p.key);
    if (p.days) setRange(presetRange(p.days));
  };

  const setDate = (field: 'dateFrom' | 'dateTo', value: string) => {
    setPreset('custom');
    setRange(r => ({ ...r, [field]: value }));
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    onSubmit({ name: name.trim(), description: description.trim() || null, filter });
  };

  return (
    <Modal eyebrow="New tag" title="Create a tag from a filter" onClose={onClose} size="xl">
      <form onSubmit={handleSubmit}>
        <div className="space-y-6 px-[22px] py-5">
          {errorDetail && (
            <div className="rounded-lg bg-signal-soft p-3 font-body text-sm text-signal">
              {errorDetail}
            </div>
          )}

          <section className="space-y-4 border-l-2 border-ember pl-3.5">
            <div className={clsx(EYEBROW, 'text-ember')}>1 · Which alerts</div>

            <div>
              <div className="mb-2 flex items-baseline justify-between">
                <span className="font-body text-sm font-medium text-char">Organisation</span>
                <button
                  type="button"
                  onClick={() => setOrganisations([])}
                  className="font-body text-detail text-haze hover:text-char"
                >
                  All organisations
                </button>
              </div>
              <div className="flex flex-wrap gap-2">
                {organisationNames.length === 0 && (
                  <span className="font-body text-detail text-haze">No organisation found</span>
                )}
                {organisationNames.map(org => (
                  <FilterChip
                    key={org}
                    selected={organisations.includes(org)}
                    onClick={() => toggleOrg(org)}
                  >
                    {org}
                  </FilterChip>
                ))}
              </div>
              {organisations.length === 0 && (
                <p className="mt-1.5 font-body text-detail text-haze">
                  None selected: every organisation.
                </p>
              )}
            </div>

            <div>
              <span className="mb-2 block font-body text-sm font-medium text-char">
                Period (alert recorded date, Paris time)
              </span>
              <div className="flex flex-wrap gap-2">
                {PERIOD_PRESETS.map(p => (
                  <FilterChip
                    key={p.key}
                    selected={preset === p.key}
                    onClick={() => choosePreset(p)}
                  >
                    {p.label}
                  </FilterChip>
                ))}
              </div>
              {preset !== 'all' && (
                <div className="mt-3 grid grid-cols-2 gap-3">
                  <label className="block">
                    <span className={clsx(EYEBROW, 'text-haze')}>From</span>
                    <input
                      type="date"
                      value={range.dateFrom}
                      max={today}
                      onChange={e => setDate('dateFrom', e.target.value)}
                      className={clsx(INPUT, 'mt-1 font-data')}
                    />
                  </label>
                  <label className="block">
                    <span className={clsx(EYEBROW, 'text-haze')}>To</span>
                    <input
                      type="date"
                      value={range.dateTo}
                      max={today}
                      onChange={e => setDate('dateTo', e.target.value)}
                      className={clsx(INPUT, 'mt-1 font-data')}
                    />
                  </label>
                </div>
              )}
              {rangeError && (
                <p className="mt-1.5 font-body text-detail text-signal">{rangeError}</p>
              )}
            </div>

            <div className="flex items-center justify-between rounded-lg bg-ash px-4 py-3">
              <span className="font-body text-sm text-haze">Matching alerts right now</span>
              <span
                className={clsx(
                  'font-data text-[22px] font-semibold text-char transition-opacity',
                  !countReady && 'opacity-40'
                )}
              >
                {rangeError ? '—' : (matching ?? '…')}
              </span>
            </div>
            <p className="font-body text-detail text-haze">
              Snapshot: alerts imported later that match this filter are{' '}
              <span className="font-medium text-char">not</span> tagged automatically.
            </p>
          </section>

          <section className="space-y-4 border-l-2 border-char pl-3.5">
            <div className={clsx(EYEBROW, 'text-char')}>2 · Name it</div>
            <label className="block">
              <span className="mb-1 flex items-baseline justify-between">
                <span className="font-body text-sm font-medium text-char">Tag name</span>
                {customName !== null && customName !== suggested && (
                  <button
                    type="button"
                    onClick={() => setCustomName(null)}
                    className="font-body text-detail text-haze hover:text-char"
                  >
                    Use suggestion →
                  </button>
                )}
              </span>
              <input
                type="text"
                maxLength={TAG_NAME_MAX_LENGTH}
                value={name}
                onChange={e => setCustomName(e.target.value)}
                className={clsx(INPUT, 'font-data', nameTaken && 'border-signal')}
              />
              <span className="mt-1 flex justify-between font-body text-detail text-haze">
                <span className={clsx(nameTaken && 'text-signal')}>
                  {nameTaken
                    ? 'A tag with this name already exists.'
                    : customName !== null
                      ? 'Custom name'
                      : 'Suggested from the filter'}
                </span>
                <span className="font-data">
                  {name.length}/{TAG_NAME_MAX_LENGTH}
                </span>
              </span>
            </label>
            <label className="block">
              <span className="mb-1 block font-body text-sm font-medium text-char">
                Description <span className="font-normal text-haze">(optional)</span>
              </span>
              <textarea
                rows={2}
                value={description}
                onChange={e => setDescription(e.target.value)}
                className={INPUT}
              />
            </label>
          </section>
        </div>

        <div className="flex justify-end gap-3 border-t border-line px-[22px] py-4">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" disabled={!canSubmit || isLoading}>
            {isLoading ? 'Creating…' : `Create & tag ${matching ?? 0} alerts`}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

/** DESIGN.md filter chip. */
function FilterChip({
  selected,
  onClick,
  children,
}: {
  selected: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={selected}
      className={clsx(
        'inline-flex items-center rounded-full px-3 py-1 font-body text-xs font-medium transition-colors',
        selected ? 'bg-pine-soft text-pine' : 'bg-ash text-haze hover:text-char'
      )}
    >
      {children}
    </button>
  );
}
