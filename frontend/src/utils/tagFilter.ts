import type { TagFilter } from '@/types/api';

/** The backend's limit on a tag name. */
export const TAG_NAME_MAX_LENGTH = 50;

/**
 * The calendar day of an instant in Europe/Paris, as YYYY-MM-DD: the backend
 * reads tag periods as Paris days (23:30 UTC on 31/07 is 01/08).
 */
export function parisDay(instant: Date): string {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Europe/Paris',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(instant);
}

/** The last `days` Paris days, today included: the end is never in the future. */
export function presetRange(days: number, now = new Date()): { dateFrom: string; dateTo: string } {
  const from = new Date(now.getTime() - (days - 1) * 86_400_000);
  return { dateFrom: parisDay(from), dateTo: parisDay(now) };
}

/**
 * Suggested name: `<org|all-orgs>_<from>_<to>`. Org names are slugged; several
 * orgs are joined with `+`. Cut at the backend limit.
 */
export function suggestTagName(filter: TagFilter): string {
  const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, '-');
  const orgPart = filter.organisation_names.length
    ? filter.organisation_names.map(slug).join('+')
    : 'all-orgs';
  const period =
    filter.recorded_from || filter.recorded_to
      ? `_${filter.recorded_from || 'start'}_${filter.recorded_to || 'now'}`
      : '';
  return `${orgPart}${period}`.slice(0, TAG_NAME_MAX_LENGTH);
}

/** Why a period cannot be used, or null when it can. `today` is a Paris day. */
export function tagPeriodError(filter: TagFilter, today: string): string | null {
  const { recorded_from: from, recorded_to: to } = filter;
  if (from && to && from > to) return 'The start date is after the end date.';
  if ((from && from > today) || (to && to > today)) {
    return 'Dates cannot be in the future: a tag only covers alerts that already exist.';
  }
  return null;
}
