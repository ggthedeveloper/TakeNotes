import { BookOpenCheck } from 'lucide-react';
import { Link } from 'react-router-dom';

export function BrandLogo({ to = '/' }: { to?: string }) {
  return (
    <Link to={to} className="inline-flex items-center gap-2.5 focus:outline-none">
      <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-xs dark:bg-indigo-500">
        <BookOpenCheck className="h-5 w-5" aria-hidden="true" />
      </span>
      <span className="text-base font-bold tracking-tight text-slate-900 dark:text-white">
        Take<span className="text-indigo-600 dark:text-indigo-400">Notes</span>
      </span>
    </Link>
  );
}
