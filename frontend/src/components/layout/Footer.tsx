import { BrandLogo } from '@/components/common/BrandLogo';

export function Footer() {
  return (
    <footer className="border-t border-slate-200 bg-[#EFEAE0]/70 py-10 dark:border-slate-800 dark:bg-[#11100D]">
      <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-6 px-4 sm:flex-row sm:items-center sm:px-6 lg:px-8">
        <div>
          <BrandLogo />
          <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
            Turn Every Lecture Into Better Notes &mdash; teaching-faithful study workspace.
          </p>
        </div>
        <div className="text-xs text-slate-500 dark:text-slate-400 sm:text-right">
          <p>TakeNotes &bull; Local Study Workspace</p>
          <p className="mt-1 font-medium text-slate-600 dark:text-slate-300">
            Made by Gaurav Gautam
          </p>
        </div>
      </div>
    </footer>
  );
}
