import { Dialog } from '@headlessui/react';
import { X } from 'lucide-react';
import { clsx } from 'clsx';

interface ModalProps {
  title: string;
  /** Small uppercase line above the title. */
  eyebrow?: string;
  onClose: () => void;
  children: React.ReactNode;
  size?: 'md' | 'xl';
}

/**
 * A centred modal on the Headless UI Dialog: Escape, a click on the backdrop
 * and the close button all call `onClose`, and focus stays inside while open.
 * Render it only while it is open.
 */
export function Modal({ title, eyebrow, onClose, children, size = 'md' }: ModalProps) {
  return (
    <Dialog open onClose={onClose} className="relative z-50">
      <div className="fixed inset-0 bg-char/50" aria-hidden="true" />
      <div className="fixed inset-0 flex items-center justify-center p-4">
        <Dialog.Panel
          className={clsx(
            'w-full max-h-[90vh] overflow-y-auto rounded-card border border-line bg-paper',
            size === 'xl' ? 'max-w-xl' : 'max-w-md'
          )}
        >
          <div className="flex items-start justify-between border-b border-line px-[22px] py-4">
            <div>
              {eyebrow && (
                <div className="font-data text-eyebrow font-medium uppercase tracking-eyebrow text-haze">
                  {eyebrow}
                </div>
              )}
              <Dialog.Title className="mt-1 font-display text-heading font-semibold text-char">
                {title}
              </Dialog.Title>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="rounded p-1 text-haze hover:text-char"
              aria-label="Close"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
          {children}
        </Dialog.Panel>
      </div>
    </Dialog>
  );
}
