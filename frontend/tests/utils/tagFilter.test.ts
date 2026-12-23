import { describe, expect, it } from 'vitest';
import { parisDay, presetRange, suggestTagName, tagPeriodError } from '@/utils/tagFilter';

describe('tagFilter', () => {
  it('reads an instant as its Paris day', () => {
    expect(parisDay(new Date('2026-07-31T23:30:00Z'))).toBe('2026-08-01');
  });

  it('builds a preset range ending today', () => {
    expect(presetRange(7, new Date('2026-11-26T12:00:00Z'))).toEqual({
      dateFrom: '2026-11-20',
      dateTo: '2026-11-26',
    });
  });

  it('suggests a name from the filter, cut at 50 characters', () => {
    expect(suggestTagName({ organisation_names: [], recorded_from: null, recorded_to: null })).toBe(
      'all-orgs'
    );
    expect(
      suggestTagName({
        organisation_names: ['Org Alpha', 'org-bravo'],
        recorded_from: '2026-01-01',
        recorded_to: null,
      })
    ).toBe('org-alpha+org-bravo_2026-01-01_now');
    expect(
      suggestTagName({
        organisation_names: ['a'.repeat(60)],
        recorded_from: null,
        recorded_to: null,
      })
    ).toHaveLength(50);
  });

  it('rejects reversed and future periods', () => {
    const today = '2026-11-26';
    const f = (from: string | null, to: string | null) => ({
      organisation_names: [],
      recorded_from: from,
      recorded_to: to,
    });
    expect(tagPeriodError(f('2026-11-01', '2026-11-26'), today)).toBeNull();
    expect(tagPeriodError(f('2026-11-20', '2026-11-01'), today)).toMatch(/after the end/);
    expect(tagPeriodError(f(null, '2026-11-27'), today)).toMatch(/future/);
  });
});
