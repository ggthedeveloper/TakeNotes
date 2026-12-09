import { useState } from 'react';
import { CheckCircle2, Cpu, KeyRound, Mic, PlugZap, ShieldCheck, Trash2 } from 'lucide-react';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Input } from '@/components/ui/Input';
import { Spinner } from '@/components/ui/Spinner';
import {
  useConfigureProviderMutation,
  useDeleteProviderCredentialMutation,
  useMyProvidersQuery,
  useSelectActiveProviderMutation,
  useTestProviderMutation,
  useUpdateProviderModelMutation,
} from '@/hooks/useSystem';
import { ApiClientError } from '@/services/apiClient';
import type { ProviderStatus, ProvidersResponse } from '@/types/api';
import { formatDate } from '@/utils/formatters';

function getCredentialBadge(provider: ProviderStatus) {
  if (!provider.requires_api_key) {
    return <Badge variant="neutral">No API key required</Badge>;
  }
  if (provider.credential_source === 'keychain' || provider.has_api_key) {
    return (
      <Badge variant="emerald">
        API key configured ({provider.credential_source === 'environment' ? 'Env' : 'Keychain'})
      </Badge>
    );
  }
  return <Badge variant="amber">No API key stored</Badge>;
}

function getTestBadge(provider: ProviderStatus) {
  if (provider.last_test_status === 'passed') {
    return <Badge variant="indigo">Last test: Passed</Badge>;
  }
  if (provider.last_test_status === 'failed') {
    return <Badge variant="amber">Last test: Failed</Badge>;
  }
  return <Badge variant="neutral">Not tested</Badge>;
}

function ProviderCard({
  provider,
  onActionSuccess,
  onActionError,
}: {
  provider: ProviderStatus;
  onActionSuccess: (msg: string) => void;
  onActionError: (msg: string) => void;
}) {
  const configureMutation = useConfigureProviderMutation();
  const modelMutation = useUpdateProviderModelMutation();
  const deleteMutation = useDeleteProviderCredentialMutation();
  const selectActiveMutation = useSelectActiveProviderMutation();
  const testMutation = useTestProviderMutation();

  const initialModel = provider.selected_model || provider.default_model;
  const [modelValue, setModelValue] = useState(initialModel);
  const [manualModel, setManualModel] = useState(
    provider.supports_manual_model && !provider.supported_models.includes(initialModel)
      ? initialModel
      : '',
  );
  // Key entry ALWAYS starts empty — never populated with stored credentials.
  const [apiKeyInput, setApiKeyInput] = useState('');
  const [ollamaUrl, setOllamaUrl] = useState(provider.ollama_base_url || 'http://localhost:11434');
  const [allowRemoteUrl, setAllowRemoteUrl] = useState(Boolean(provider.allow_remote_url));
  const [confirmingTest, setConfirmingTest] = useState(false);

  const isBusy =
    configureMutation.isPending ||
    modelMutation.isPending ||
    deleteMutation.isPending ||
    selectActiveMutation.isPending ||
    testMutation.isPending;

  const effectiveModel =
    provider.supports_manual_model && manualModel.trim() ? manualModel.trim() : modelValue;

  const handleSaveModel = async () => {
    onActionError('');
    try {
      await modelMutation.mutateAsync({
        providerName: provider.name,
        selectedModel: effectiveModel,
      });
      onActionSuccess(`Updated ${provider.display_name} model to '${effectiveModel}'.`);
    } catch (err) {
      onActionError(err instanceof ApiClientError ? err.message : 'Failed to update model.');
    }
  };

  const handleSaveKeyOrOllama = async () => {
    onActionError('');
    try {
      await configureMutation.mutateAsync({
        providerName: provider.name,
        payload: {
          api_key: provider.requires_api_key && apiKeyInput.trim() ? apiKeyInput.trim() : undefined,
          selected_model: effectiveModel,
          ollama_base_url: provider.name === 'ollama' ? ollamaUrl.trim() : undefined,
          allow_remote_url: provider.name === 'ollama' ? allowRemoteUrl : false,
        },
      });
      setApiKeyInput('');
      onActionSuccess(
        provider.name === 'ollama'
          ? `Saved Ollama settings (${ollamaUrl.trim()}). No external call or model download was run.`
          : `Saved API credential cleanly into macOS Keychain for ${provider.display_name}.`,
      );
    } catch (err) {
      onActionError(
        err instanceof ApiClientError ? err.message : 'Could not save provider configuration.',
      );
    }
  };

  const handleRemoveKey = async () => {
    onActionError('');
    try {
      await deleteMutation.mutateAsync(provider.name);
      setApiKeyInput('');
      onActionSuccess(`Removed Keychain credential for ${provider.display_name}.`);
    } catch (err) {
      onActionError(err instanceof ApiClientError ? err.message : 'Failed to remove key.');
    }
  };

  const handleActivate = async () => {
    onActionError('');
    try {
      await selectActiveMutation.mutateAsync({
        providerName: provider.name,
        selectedModel: effectiveModel,
      });
      onActionSuccess(`Active AI provider switched to ${provider.display_name}.`);
    } catch (err) {
      onActionError(err instanceof ApiClientError ? err.message : 'Could not activate provider.');
    }
  };

  const handleRunTest = async (confirmExternal: boolean) => {
    onActionError('');
    try {
      const result = await testMutation.mutateAsync({
        providerName: provider.name,
        confirmExternalRequest: confirmExternal,
        model: effectiveModel,
      });
      setConfirmingTest(false);
      if (result.status === 'passed') {
        onActionSuccess(result.message);
      } else {
        onActionError(result.message);
      }
    } catch (err) {
      setConfirmingTest(false);
      onActionError(err instanceof ApiClientError ? err.message : 'Connection test failed.');
    }
  };

  const requiresExternalConfirm = provider.name !== 'mock' && provider.name !== 'local_whisper';
  const canActivate = provider.capabilities.includes('llm');

  return (
    <div
      data-testid={`provider-card-${provider.name}`}
      className={`space-y-3 rounded-xl border p-4 transition ${
        provider.is_active_for_user
          ? 'border-indigo-500 bg-indigo-50/30 dark:border-indigo-500 dark:bg-indigo-950/20'
          : 'border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-950'
      }`}
    >
      <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-start">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-bold text-slate-900 dark:text-white">
              {provider.display_name}
            </h3>
            {provider.is_active_for_user && <Badge variant="indigo">Active Provider</Badge>}
            <Badge variant={provider.is_configured ? 'emerald' : 'amber'}>
              {provider.is_configured ? 'Configured' : 'Not Configured'}
            </Badge>
            {getCredentialBadge(provider)}
            {getTestBadge(provider)}
          </div>
          <p className="text-xs text-slate-600 dark:text-slate-400">{provider.notes}</p>
        </div>

        <div className="flex shrink-0 flex-wrap gap-2">
          {canActivate && !provider.is_active_for_user && (
            <Button
              size="sm"
              variant="secondary"
              disabled={isBusy}
              onClick={() => void handleActivate()}
            >
              Set Active
            </Button>
          )}
          <Button
            size="sm"
            variant="ghost"
            leftIcon={<PlugZap className="h-3.5 w-3.5" />}
            disabled={isBusy}
            onClick={() => {
              if (requiresExternalConfirm) {
                setConfirmingTest(true);
              } else {
                void handleRunTest(false);
              }
            }}
          >
            Test Connection
          </Button>
        </div>
      </div>

      {/* Model Selector */}
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label
            htmlFor={`model-select-${provider.name}`}
            className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300"
          >
            Selected Model (Default: <span className="font-mono">{provider.default_model}</span>)
          </label>
          <div className="flex gap-2">
            <select
              id={`model-select-${provider.name}`}
              value={modelValue}
              onChange={(e) => {
                setModelValue(e.target.value);
                setManualModel('');
              }}
              className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
            >
              {provider.supported_models.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
            <Button
              size="sm"
              variant="secondary"
              disabled={isBusy}
              onClick={() => void handleSaveModel()}
            >
              Save Model
            </Button>
          </div>
        </div>

        {provider.supports_manual_model && (
          <div>
            <label
              htmlFor={`manual-model-${provider.name}`}
              className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300"
            >
              Custom Model Tag (Optional)
            </label>
            <input
              id={`manual-model-${provider.name}`}
              type="text"
              value={manualModel}
              onChange={(e) => setManualModel(e.target.value)}
              placeholder="e.g. llama3.2:latest"
              className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
            />
          </div>
        )}
      </div>

      {/* Keychain Credential Input (never pre-populated) */}
      {provider.requires_api_key && (
        <div className="flex flex-col gap-2 pt-1 sm:flex-row sm:items-end">
          <div className="flex-1">
            <Input
              id={`key-input-${provider.name}`}
              type="password"
              autoComplete="off"
              label={
                provider.has_api_key
                  ? 'Replace Stored API Key (macOS Keychain)'
                  : 'Enter API Key (Stored in macOS Keychain)'
              }
              placeholder={
                provider.has_api_key
                  ? 'API key configured in Keychain (hidden)'
                  : `Paste ${provider.env_var_name || 'API'} key`
              }
              value={apiKeyInput}
              onChange={(e) => setApiKeyInput(e.target.value)}
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              leftIcon={<KeyRound className="h-3.5 w-3.5" />}
              disabled={!apiKeyInput.trim() || isBusy}
              isLoading={configureMutation.isPending}
              onClick={() => void handleSaveKeyOrOllama()}
            >
              Save Key
            </Button>
            {provider.credential_source === 'keychain' && (
              <Button
                size="sm"
                variant="danger"
                leftIcon={<Trash2 className="h-3.5 w-3.5" />}
                disabled={isBusy}
                onClick={() => void handleRemoveKey()}
              >
                Remove Key
              </Button>
            )}
          </div>
        </div>
      )}

      {/* Ollama Local Server URL Configuration */}
      {provider.name === 'ollama' && (
        <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50/70 p-3 dark:border-slate-800 dark:bg-slate-900/40">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
            <div className="flex-1">
              <Input
                id="ollama-url-input"
                type="url"
                label="Already-Running Ollama Server URL"
                value={ollamaUrl}
                onChange={(e) => setOllamaUrl(e.target.value)}
                helperText="Defaults to localhost. TakeNotes never downloads models or installs Ollama."
              />
            </div>
            <Button
              size="sm"
              variant="secondary"
              disabled={isBusy}
              onClick={() => void handleSaveKeyOrOllama()}
            >
              Save Ollama URL
            </Button>
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-400">
            <input
              type="checkbox"
              checked={allowRemoteUrl}
              onChange={(e) => setAllowRemoteUrl(e.target.checked)}
              className="h-3.5 w-3.5 rounded border-slate-300"
            />
            Allow non-localhost remote URL (only enable for trusted servers)
          </label>
        </div>
      )}

      {/* Explicit External Connection Confirmation */}
      {confirmingTest && (
        <Alert variant="warning" title="Confirm External Connection Test">
          <p className="text-xs">
            Testing <strong>{provider.display_name}</strong> sends an outbound request using your
            stored credential. {provider.cost_warning}
          </p>
          <div className="mt-2.5 flex flex-wrap gap-2">
            <Button
              size="sm"
              isLoading={testMutation.isPending}
              onClick={() => void handleRunTest(true)}
            >
              Confirm &amp; Test Connection
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setConfirmingTest(false)}>
              Cancel
            </Button>
          </div>
        </Alert>
      )}

      {/* Last test details & Keychain error */}
      {provider.keychain_status_error && (
        <Alert variant="error">Keychain access issue: {provider.keychain_status_error}</Alert>
      )}
      {provider.last_test_message && (
        <p className="text-xs text-slate-500 dark:text-slate-400">
          {provider.last_test_message}
          {provider.last_tested_at ? ` (${formatDate(provider.last_tested_at)})` : ''}
        </p>
      )}
    </div>
  );
}

export function AIProviderManagerCard() {
  const providersQuery = useMyProvidersQuery();
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const data: ProvidersResponse | undefined = providersQuery.data;
  const llmProviders = (data?.providers ?? []).filter((p) => p.capabilities.includes('llm'));
  const txProviders = (data?.providers ?? []).filter((p) => !p.capabilities.includes('llm'));

  return (
    <Card id="ai-providers">
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="flex items-center gap-2">
              <Cpu className="h-5 w-5 text-indigo-600 dark:text-indigo-400" aria-hidden="true" />
              <CardTitle>AI Providers</CardTitle>
            </div>
            <CardDescription>
              Configure AI providers cleanly with macOS Keychain storage. Offline Mock/Demo remains
              the zero-cost default.
            </CardDescription>
          </div>
          <Badge variant="emerald">
            <ShieldCheck className="mr-1 inline h-3.5 w-3.5" aria-hidden="true" />
            macOS Keychain Protected
          </Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-5">
        {providersQuery.isLoading && <Spinner label="Loading AI provider configuration..." />}

        {providersQuery.error && (
          <Alert variant="error">Could not retrieve provider configuration status.</Alert>
        )}

        {feedback && <Alert variant="success">{feedback}</Alert>}
        {errorMsg && <Alert variant="error">{errorMsg}</Alert>}

        {data && (
          <>
            {data.keychain_available === false && (
              <Alert variant="warning" title="macOS Keychain Unavailable">
                {data.keychain_message ||
                  'Keychain access failed. Providers requiring credentials remain unconfigured rather than falling back to plaintext.'}
              </Alert>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-xs dark:border-slate-800 dark:bg-slate-900/50">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                <span>
                  Active LLM provider:{' '}
                  <strong className="font-mono text-slate-900 dark:text-white">
                    {data.active_provider || data.default_provider}
                  </strong>{' '}
                  ({data.active_model || data.default_model})
                </span>
              </div>
              {!data.has_live_ai_provider && (
                <span className="text-slate-600 dark:text-slate-400">
                  Offline demo mode remains available anytime without an API key.
                </span>
              )}
            </div>

            <div className="space-y-3">
              {llmProviders.map((provider) => (
                <ProviderCard
                  key={provider.name}
                  provider={provider}
                  onActionSuccess={(msg) => {
                    setErrorMsg(null);
                    setFeedback(msg);
                  }}
                  onActionError={(msg) => {
                    if (msg) {
                      setFeedback(null);
                      setErrorMsg(msg);
                    } else {
                      setErrorMsg(null);
                    }
                  }}
                />
              ))}
            </div>

            {/* Transcription Distinction */}
            {txProviders.length > 0 && (
              <div className="space-y-3 pt-2">
                <div className="flex items-center gap-2">
                  <Mic className="h-4 w-4 text-slate-600 dark:text-slate-300" aria-hidden="true" />
                  <h4 className="text-sm font-semibold text-slate-900 dark:text-white">
                    Transcript &amp; Audio Sources
                  </h4>
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-400">
                  Uploaded <code>.srt</code>/<code>.vtt</code> subtitle files always run locally at
                  ₹0. Optional local <code>faster-whisper</code> runs locally only if already
                  installed, while <code>OpenAI Whisper</code> sends external paid API requests only
                  when explicitly enabled.
                </p>
                <div className="space-y-3">
                  {txProviders.map((provider) => (
                    <ProviderCard
                      key={provider.name}
                      provider={provider}
                      onActionSuccess={(msg) => {
                        setErrorMsg(null);
                        setFeedback(msg);
                      }}
                      onActionError={(msg) => {
                        if (msg) {
                          setFeedback(null);
                          setErrorMsg(msg);
                        } else {
                          setErrorMsg(null);
                        }
                      }}
                    />
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}
