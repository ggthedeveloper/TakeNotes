import { zodResolver } from '@hookform/resolvers/zod';
import { X } from 'lucide-react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { Alert } from '@/components/ui/Alert';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { useCreateProjectMutation } from '@/hooks/useProjects';
import { ApiClientError } from '@/services/apiClient';

const projectSchema = z.object({
  title: z.string().trim().min(1, 'Project title is required.').max(200),
  description: z.string().trim().max(2000).optional(),
});

type ProjectFormValues = z.infer<typeof projectSchema>;

export function CreateProjectModal({ isOpen, onClose }: { isOpen: boolean; onClose: () => void }) {
  const createMutation = useCreateProjectMutation();
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<ProjectFormValues>({
    resolver: zodResolver(projectSchema),
  });

  if (!isOpen) return null;

  const onSubmit = async (values: ProjectFormValues) => {
    try {
      await createMutation.mutateAsync({
        title: values.title,
        description: values.description || undefined,
      });
      reset();
      onClose();
    } catch {
      // Handled via createMutation.error
    }
  };

  const errorMessage =
    createMutation.error instanceof ApiClientError
      ? createMutation.error.message
      : createMutation.error
        ? 'Failed to create project.'
        : null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="create-project-title"
    >
      <div className="w-full max-w-lg rounded-xl border border-slate-200 bg-white shadow-lg dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4 dark:border-slate-800">
          <h2
            id="create-project-title"
            className="text-lg font-semibold text-slate-900 dark:text-slate-100"
          >
            New Project Workspace
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
            aria-label="Close modal"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4 px-6 py-5" noValidate>
          {errorMessage && <Alert variant="error">{errorMessage}</Alert>}

          <Input
            label="Project Title"
            placeholder="e.g., MIT 18.06 Linear Algebra"
            error={errors.title?.message}
            {...register('title')}
          />

          <div className="space-y-1.5">
            <label
              htmlFor="project-description"
              className="block text-sm font-medium text-slate-700 dark:text-slate-200"
            >
              Description (optional)
            </label>
            <textarea
              id="project-description"
              rows={3}
              placeholder="Notes scope, professor name, or course goals..."
              className="block w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:placeholder:text-slate-500"
              {...register('description')}
            />
            {errors.description && (
              <p className="text-xs font-medium text-rose-600 dark:text-rose-400">
                {errors.description.message}
              </p>
            )}
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" isLoading={createMutation.isPending}>
              Create Project
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
