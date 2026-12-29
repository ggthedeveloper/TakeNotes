import { BookOpenCheck } from 'lucide-react';
import { Link } from 'react-router-dom';

export function BrandLogo({ to = '/' }: { to?: string }) {
  return (
    <Link to={to} className="inline-flex items-center gap-2.5 focus:outline-none">
      <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-amber-50 shadow-[0_2px_8px_-2px_rgba(15,92,70,0.4)] ring-1 ring-inset ring-white/15 dark:bg-indigo-500">
        <BookOpenCheck className="h-5 w-5" aria-hidden="true" />
      </span>
      <span className="text-base font-bold tracking-tight text-slate-900 dark:text-white">
        Take<span className="text-indigo-600 dark:text-indigo-400">Notes</span>
      </span>
    </Link>
  );
}
