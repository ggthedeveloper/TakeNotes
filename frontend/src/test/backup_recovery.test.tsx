import { QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '@/App';
import { createQueryClient } from '@/services/queryClient';
import { useAuthStore } from '@/stores/authStore';

const QA_USER = {
  id: 'user-p85',
  name: 'Ada Lovelace',
  email: 'ada@example.com',
  is_active: true,
  preferred_language: 'en' as const,
  onboarding_status: 'completed' as const,
  onboarding_step: 4,
  created_at: new Date().toISOString(),
  updated_at: new Date().toISOString(),
};

function renderSettings() {
  const queryClient = createQueryClient();
  queryClient.setDefaultOptions({
    queries: { retry: false },
    mutations: { retry: false },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/settings']}>
        <AppRoutes />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('Phase 8.5 Settings -> Backup & Recovery UI', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useAuthStore.getState().setSession('jwt-p85', QA_USER);
  });

  it('creates, verifies, inspects/cancels/confirms restore, and deletes backups cleanly', async () => {
    const user = userEvent.setup();
    let history: Array<Record<string, unknown>> = [];
    let restored = false;

    const sampleRecord = {
      backup_id: 'bkp-8501',
      filename: 'lecturenote_backup_20261209_203000.zip',
      file_path: '/tmp/qa_backups/lecturenote_backup_20261209_203000.zip',
      directory: '/tmp/qa_backups',
      created_at: new Date().toISOString(),
      size_bytes: 51200,
      sha256: 'a'.repeat(64),
      app_version: '0.1.0',
      alembic_revision: '8c2f41a9e3b0',
      integrity_status: 'verified',
      db_integrity_ok: true,
      foreign_key_violations: 0,
      file_count: 5,
      table_counts: { projects: 2, notes_documents: 3 },
      is_safety_backup: false,
      is_managed_deletable: true,
      error_message: null,
    };

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString();

      if (url.includes('/backups/status')) {
        return new Response(
          JSON.stringify({
            default_backup_dir: '/tmp/qa_backups',
            suggested_destinations: ['/tmp/qa_backups', '~/Backups/takenotes'],
            database_path: '/tmp/qa.db',
            database_size_bytes: 49152,
            storage_file_count: 3,
            storage_size_bytes: 20480,
            total_backups: history.length,
            last_backup: history[0] ?? null,
            included_scope: ['SQLite database snapshot', 'Generated study notes'],
            excluded_scope: ['API keys', 'macOS Keychain contents'],
            keychain_note: 'API credentials remain in macOS Keychain and are never exported.',
            manual_backup_note: 'Backups are manual; store an extra copy on external storage.',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }

      if (url.includes('/backups/verify') && init?.method === 'POST') {
        return new Response(
          JSON.stringify({
            valid: true,
            backup_id: 'bkp-8501',
            filename: sampleRecord.filename,
            file_path: sampleRecord.file_path,
            archive_sha256: sampleRecord.sha256,
            created_at: sampleRecord.created_at,
            app_version: '0.1.0',
            alembic_revision: '8c2f41a9e3b0',
            schema_compatible: true,
            db_integrity_ok: true,
            foreign_key_violations: 0,
            checksums_verified: 5,
            total_manifest_files: 5,
            table_counts: { projects: 2 },
            contents_summary: ['SQLite database (18 tables)', '3 storage assets'],
            excluded_secrets_confirmed: true,
            errors: [],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }

      if (url.includes('/backups/restore') && init?.method === 'POST') {
        restored = true;
        return new Response(
          JSON.stringify({
            restored: true,
            restored_from: sampleRecord.filename,
            safety_backup_filename: 'safety_pre_restore_20261209_203100.zip',
            safety_backup_path: '/tmp/qa_backups/safety_pre_restore_20261209_203100.zip',
            db_integrity_ok: true,
            foreign_key_violations: 0,
            restored_file_count: 3,
            table_counts: { projects: 2 },
            message: 'Restored cleanly via temporary staging.',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }

      if (url.includes('/reveal') && init?.method === 'POST') {
        return new Response(
          JSON.stringify({
            backup_id: 'bkp-8501',
            directory: '/tmp/qa_backups',
            file_path: sampleRecord.file_path,
            opened_in_finder: false,
            message: `Backup location: ${sampleRecord.file_path}`,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }

      if (url.includes('/backups/') && init?.method === 'DELETE') {
        history = [];
        return new Response(
          JSON.stringify({
            deleted: true,
            backup_id: 'bkp-8501',
            filename: sampleRecord.filename,
            message: `Deleted managed backup archive '${sampleRecord.filename}'.`,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }

      if (url.endsWith('/backups') && init?.method === 'POST') {
        history = [sampleRecord];
        return new Response(
          JSON.stringify({
            backup: sampleRecord,
            message: `Verified local backup '${sampleRecord.filename}' created cleanly.`,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }

      if (url.endsWith('/backups')) {
        return new Response(JSON.stringify({ items: history, total: history.length }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }

      if (url.includes('/providers')) {
        return new Response(
          JSON.stringify({
            default_provider: 'mock',
            default_model: 'mock-lecture-v1',
            active_provider: 'mock',
            active_model: 'mock-lecture-v1',
            has_live_ai_provider: false,
            keychain_available: true,
            providers: [],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }

      if (url.includes('/demo')) {
        return new Response(JSON.stringify({ initialized: false, lectures: [] }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }

      if (url.includes('/auth/onboarding')) {
        return new Response(
          JSON.stringify({ status: 'completed', current_step: 4, preferred_language: 'en' }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }

      return new Response(JSON.stringify(QA_USER), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    });

    renderSettings();
    expect(await screen.findByRole('heading', { name: /backup & recovery/i })).toBeInTheDocument();

    // 1. Open Create Backup panel, check scope & destination, then confirm creation
    await user.click(screen.getByRole('button', { name: /^create backup$/i }));
    expect(
      await screen.findByText(/confirm local backup scope & destination/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/strictly excluded \(never backed up\)/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /confirm & create backup/i }));
    expect(await screen.findByText(/backup completed & validated/i)).toBeInTheDocument();
    expect(await screen.findByText(/local backup history \(1\)/i)).toBeInTheDocument();

    // 2. Verify backup
    await user.click(screen.getByRole('button', { name: /^verify$/i }));
    expect(await screen.findByText(/passed all checks/i)).toBeInTheDocument();

    // 3. Cancel restoration cleanly first, then reopen & confirm restoration
    await user.click(screen.getByRole('button', { name: /^restore$/i }));
    expect(
      await screen.findByText(/confirm backup restoration — current data will be replaced/i),
    ).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /cancel restoration/i }));
    expect(
      screen.queryByText(/confirm backup restoration — current data will be replaced/i),
    ).not.toBeInTheDocument();
    expect(restored).toBe(false);

    await user.click(screen.getByRole('button', { name: /^restore$/i }));
    await user.click(await screen.findByRole('button', { name: /confirm & restore backup/i }));
    await waitFor(() => expect(restored).toBe(true));
    expect(await screen.findByText(/safe staged restoration complete/i)).toBeInTheDocument();

    // 4. Delete backup requires confirmation
    await user.click(screen.getByRole('button', { name: `Delete ${sampleRecord.filename}` }));
    await user.click(screen.getByRole('button', { name: /confirm delete/i }));
    expect(await screen.findByText(/local backup history \(0\)/i)).toBeInTheDocument();
  });
});
