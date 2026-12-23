import { clsx } from 'clsx';

type ButtonVariant = 'primary' | 'secondary' | 'danger';

/** The button recipes of DESIGN.md, so pages stop copying the class strings. */
const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    'rounded-lg bg-ember px-4 py-2 font-semibold text-white hover:brightness-95 focus:ring-2 focus:ring-char focus:ring-offset-2',
  secondary: 'rounded-lg border border-line bg-paper px-3 py-2 font-medium text-char hover:bg-ash',
  danger:
    'rounded-lg bg-signal px-4 py-2 font-semibold text-white hover:brightness-95 focus:ring-2 focus:ring-char focus:ring-offset-2',
};

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
}

export function Button({ variant = 'primary', type = 'button', className, ...rest }: ButtonProps) {
  return (
    <button
      type={type}
      className={clsx(
        'inline-flex items-center font-body text-sm focus:outline-none disabled:cursor-not-allowed disabled:opacity-50',
        VARIANT_CLASSES[variant],
        className
      )}
      {...rest}
    />
  );
}
