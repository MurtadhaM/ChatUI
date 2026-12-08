import { useEffect, useState } from 'react';

import {
  Button,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Dropdown,
  Field,
  Input,
  Option,
  type OptionOnSelectData,
} from '@fluentui/react-components';
import { api } from '../api';
import type { SettingsInfo } from '../types';
import type { Notify } from './ConnectorsDialog';

interface SettingsDialogProps {
  open: boolean;
  onClose: () => void;
  settings: SettingsInfo | null;
  notify: Notify;
  onSaved: () => void;
}

const PROVIDER_LABELS: Record<string, string> = {
  offline: 'Local retrieval engine',
  azure_openai: 'Azure OpenAI',
  openai: 'OpenAI',
  anthropic: 'Claude',
  yuxor: 'Yuxor (Claude)',
  ollama: 'Ollama (local)',
};

type ConfigField = { key: string; label: string; type?: 'password' | 'url' };
const PROVIDER_FIELDS: Record<string, ConfigField[]> = {
  offline: [],
  openai: [
    { key: 'openai_model', label: 'Model' },
    { key: 'openai_base_url', label: 'Base URL', type: 'url' },
    { key: 'openai_api_key', label: 'API key', type: 'password' },
  ],
  azure_openai: [
    { key: 'azure_openai_endpoint', label: 'Azure endpoint', type: 'url' },
    { key: 'azure_openai_deployment', label: 'Deployment name' },
    { key: 'azure_openai_api_version', label: 'API version' },
    { key: 'azure_openai_api_key', label: 'API key', type: 'password' },
  ],
  anthropic: [
    { key: 'anthropic_model', label: 'Model' },
    { key: 'anthropic_api_key', label: 'API key', type: 'password' },
  ],
  yuxor: [
    { key: 'yuxor_model', label: 'Model' },
    { key: 'chatui_yuxor_token', label: 'Access token', type: 'password' },
  ],
  ollama: [
    { key: 'ollama_model', label: 'Model' },
    { key: 'ollama_base_url', label: 'Ollama server URL', type: 'url' },
  ],
};

export function SettingsDialog(props: SettingsDialogProps) {
  const [provider, setProvider] = useState('offline');
  const [values, setValues] = useState<Record<string, string>>({});
  const [temperature, setTemperature] = useState('0.3');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const fields = PROVIDER_FIELDS[provider] ?? [];

  useEffect(() => {
    setProvider(props.settings?.llm_provider ?? 'offline');
    setValues(props.open ? { ...props.settings?.provider_config } : {});
    setTemperature(String(props.settings?.llm_temperature ?? 0.3));
    setError('');
  }, [props.open, props.settings]);

  const save = async () => {
    setError('');
    setSaving(true);
    try {
      const config = Object.fromEntries(fields
        .filter(({ key }) => values[key] !== undefined && values[key] !== '')
        .map(({ key }) => [key, values[key]]));
      await api.updateSettings({
        llm_provider: provider,
        provider_config: config,
        llm_temperature: provider === 'offline' ? undefined : Number(temperature),
      });
      props.notify('success', 'Settings saved', 'Provider changes take effect immediately.');
      props.onSaved();
      props.onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save provider settings.');
    } finally {
      setSaving(false);
    }
  };

  const azure = props.settings?.azure;

  return (
    <Dialog open={props.open} onOpenChange={(_, d) => !d.open && props.onClose()}>
      <DialogSurface style={{ maxWidth: 560 }}>
        <form onSubmit={(event) => { event.preventDefault(); void save(); }}>
          <DialogBody>
            <DialogTitle
              action={
                <Button
                  appearance="subtle"
                  icon={<i className="bi bi-x-lg" style={{ fontSize: 17 }} aria-hidden="true" />}
                  type="button"
                  aria-label="Close"
                  onClick={props.onClose}
                />
              }
            >
              Settings
            </DialogTitle>
            <DialogContent style={{ display: 'flex', flexDirection: 'column', gap: 14, paddingTop: 12 }}>
              <div>
                <div style={{ fontWeight: 600, marginBottom: 6 }}>Answer engine</div>
                <Dropdown
                  aria-label="Answer engine"
                  value={PROVIDER_LABELS[provider] ?? provider}
                  selectedOptions={[provider]}
                  onOptionSelect={(_, d: OptionOnSelectData) => {
                    setProvider(d.optionValue ?? 'offline');
                    setError('');
                  }}
                  style={{ width: '100%' }}
                >
                  {(props.settings?.providers ?? ['offline']).map((p) => (
                    <Option key={p} value={p}>
                      {PROVIDER_LABELS[p] ?? p}
                    </Option>
                  ))}
                </Dropdown>
                <div className="dim" style={{ marginTop: 6, lineHeight: 1.5 }}>
                  {provider === 'offline' ? 'Search indexed files locally without an API key.' :
                    'These settings apply to this ChatUI server. Saved credentials stay on the server.'}
                </div>
              </div>

              {fields.map(({ key, label, type }) => {
                const saved = type === 'password' && props.settings?.credential_set?.[key];
                return (
                  <Field key={key} label={label} required={!saved}>
                    <Input
                      type={type ?? 'text'}
                      required={!saved}
                      autoComplete={type === 'password' ? 'new-password' : 'off'}
                      value={values[key] ?? ''}
                      placeholder={saved ? 'Saved credential · enter a replacement' : undefined}
                      onChange={(_, data) => setValues(previous => ({ ...previous, [key]: data.value }))}
                    />
                  </Field>
                );
              })}
              {provider !== 'offline' && (
                <Field label="Temperature" hint="0 is more consistent. 1 allows more variation.">
                  <Input type="number" required min={0} max={1} step="any" value={temperature}
                    onChange={(_, data) => setTemperature(data.value)} />
                </Field>
              )}
              {error && <div className="error-text" role="alert">{error}</div>}
              <div>
                <div style={{ fontWeight: 600, marginBottom: 6 }}>Microsoft 365 service principal</div>
                {azure?.configured ? (
                  <div className="dim" style={{ lineHeight: 1.6 }}>
                    Connected via app-only auth.
                    <div>Tenant: {azure.tenant_id}</div>
                    <div>App: {azure.client_id}</div>
                  </div>
                ) : (
                  <div className="error-text">Not configured — set Azure credentials in backend/.env.</div>
                )}
                <div
                  className="dim"
                  style={{ marginTop: 8, display: 'flex', gap: 6, alignItems: 'flex-start', lineHeight: 1.5 }}
                >
                  <i className="bi bi-info-circle" style={{ fontSize: 13, flex: 'none', marginTop: 2 }} aria-hidden="true" />
                  <span>
                    SharePoint needs <b>Sites.Read.All</b> app permission with admin consent; Power BI
                    needs the tenant setting "Service principals can use Power BI APIs" plus workspace
                    access for the app.
                  </span>
                </div>
              </div>
            </DialogContent>
            <DialogActions>
              <Button type="button" onClick={props.onClose}>Cancel</Button>
              <Button appearance="primary" type="submit" disabled={saving || !props.settings}>
                {saving ? 'Saving...' : 'Save'}
              </Button>
            </DialogActions>
          </DialogBody>
        </form>
      </DialogSurface>
    </Dialog>
  );
}
