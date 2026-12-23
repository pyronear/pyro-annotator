import { clsx } from 'clsx';

interface TagPillProps {
  /** Text shown in the pill (the tag name, or a cut version of it). */
  children: React.ReactNode;
  /** Trailing control inside the pill, e.g. a remove button. */
  action?: React.ReactNode;
  title?: string;
  className?: string;
  'aria-label'?: string;
  'aria-describedby'?: string;
  tabIndex?: number;
}

/**
 * A tag, wherever one is shown (on an alert, on a user). Every tag has the
 * same neutral look: tags are labels, not statuses.
 */
export function TagPill({ children, action, className, ...rest }: TagPillProps) {
  return (
    <span
      {...rest}
      className={clsx(
        'inline-flex items-center gap-1 whitespace-nowrap rounded-full border border-line bg-ash py-0.5 pl-2.5 font-body text-xs font-medium text-char',
        action ? 'pr-1' : 'pr-2.5',
        className
      )}
    >
      {children}
      {action}
    </span>
  );
}
