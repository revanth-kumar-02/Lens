import { DOMAIN_OPTIONS, type LocalPreferences } from '../types';
import type { ApiConfig } from '../../../services/api/client';
import { SaveIndicator, SettingsCard, SettingsRow } from './SettingsPrimitives';

interface ResearchPreferencesFormProps {
  prefs: LocalPreferences;
  config?: ApiConfig;
  saved: boolean;
  onChange: (patch: Partial<LocalPreferences>) => void;
}

export function ResearchPreferencesForm({
  prefs,
  config,
  saved,
  onChange,
}: ResearchPreferencesFormProps) {
  const toggleDomain = (domain: string) => {
    const exists = prefs.preferredDomains.includes(domain);
    onChange({
      preferredDomains: exists
        ? prefs.preferredDomains.filter((d) => d !== domain)
        : [...prefs.preferredDomains, domain],
    });
  };

  return (
    <div className="flex flex-col gap-4">
      <SettingsCard
        title="Default Discovery Profile"
        description="Competition alignment profile returned by the backend configuration."
      >
        <div className="flex flex-col divide-y divide-[rgba(162,178,235,0.1)]">
          <SettingsRow
            label="Competition Profile"
            description="Guides screening and scoring criteria for new research runs."
            control={
              <select
                aria-label="Competition profile"
                value={prefs.defaultProfileId}
                onChange={(e) => onChange({ defaultProfileId: e.target.value })}
                className="h-9 rounded-xl border border-[rgba(162,178,235,0.18)] bg-[rgba(9,12,22,0.9)] px-3 text-[13px] text-[#eef1f8] focus:outline-none"
              >
                {(config?.competition_profiles ?? [
                  { id: 'general_india', name: 'General Indian Hackathon' },
                ]).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            }
          />
          <SettingsRow
            label="Default Deep Research Mode"
            description="Start new sessions with full LangGraph discovery and evidence gathering."
            control={
              <button
                type="button"
                role="switch"
                aria-checked={prefs.defaultDeepResearch}
                onClick={() => onChange({ defaultDeepResearch: !prefs.defaultDeepResearch })}
                className={`relative h-6 w-11 rounded-full transition-colors ${
                  prefs.defaultDeepResearch ? 'bg-[#3b82f6]' : 'bg-[rgba(255,255,255,0.14)]'
                }`}
              >
                <span
                  className={`block h-4 w-4 rounded-full bg-white transition-transform ${
                    prefs.defaultDeepResearch ? 'translate-x-6' : 'translate-x-1'
                  }`}
                />
              </button>
            }
          />
        </div>
      </SettingsCard>

      <SettingsCard
        title="Domain Interests"
        description="Highlight domains you want to prioritize in future research prompts (stored locally)."
      >
        <div className="flex flex-wrap gap-2">
          {DOMAIN_OPTIONS.map((domain) => {
            const active = prefs.preferredDomains.includes(domain);
            return (
              <button
                key={domain}
                type="button"
                onClick={() => toggleDomain(domain)}
                aria-pressed={active}
                className={`rounded-full border px-3 py-1.5 text-[12.5px] transition-colors ${
                  active
                    ? 'border-[rgba(96,126,232,0.5)] bg-[rgba(59,130,246,0.22)] text-[#e5eeff]'
                    : 'border-[rgba(162,178,235,0.15)] bg-[rgba(255,255,255,0.04)] text-[#9da7bb] hover:bg-[rgba(255,255,255,0.08)]'
                }`}
              >
                {domain}
              </button>
            );
          })}
        </div>
        <div className="mt-3 flex min-h-[20px] items-center">
          <SaveIndicator saved={saved} />
        </div>
      </SettingsCard>
    </div>
  );
}
