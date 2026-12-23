import { TagPill } from '@/components/ui/TagPill';
import { Tooltip } from '@/components/ui/Tooltip';

/** Pill text: names longer than this are cut and end with "...". */
const TAG_PILL_MAX_CHARS = 5;

function shortTagName(name: string): string {
  return name.length > TAG_PILL_MAX_CHARS ? `${name.slice(0, TAG_PILL_MAX_CHARS)}...` : name;
}

interface AlertTagPillsProps {
  /** Tag names. */
  tags: string[];
  /** 'below' where the pills sit at the top of the screen (the alert page bar). */
  tooltip?: 'above' | 'below';
  /** Rendered when the alert has no tag (nothing by default). */
  empty?: React.ReactNode;
}

/** The tags an alert carries. Long names are cut; hovering a pill shows the full name. */
export function AlertTagPills({ tags, tooltip = 'above', empty = null }: AlertTagPillsProps) {
  if (!tags.length) return <>{empty}</>;
  return (
    <div className="flex flex-wrap gap-1">
      {tags.map(tag => (
        <Tooltip key={tag} tip={tag} placement={tooltip}>
          <TagPill aria-label={tag} tabIndex={0} className="cursor-help">
            {shortTagName(tag)}
          </TagPill>
        </Tooltip>
      ))}
    </div>
  );
}
