import { Loader2 } from 'lucide-react';
import { cn } from '@/utils/cn';

export function Spinner({
  label = 'Loading...',
  className,
}: {
  label?: string;
  className?: string;
}) {
  return (
    <div
      className={cn(
        'flex items-center justify-center gap-2.5 text-sm text-slate-500 dark:text-slate-400',
        className,
      )}
    >
      <Loader2
        className="h-5 w-5 animate-spin text-indigo-600 dark:text-indigo-400"
        aria-hidden="true"
      />
      <span>{label}</span>
    </div>
  );
}
