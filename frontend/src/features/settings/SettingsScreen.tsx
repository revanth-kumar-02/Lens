import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, Loader2, RefreshCw, Trash2 } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useSavedDiscoveries } from '../../hooks/useSavedDiscoveries';
import { hacklensApi } from '../../services/api/client';
import {
  ConfirmationDialog,
  ProviderStatus,
  SaveIndicator,
  SettingsCard,
  SettingsCategoryHeader,
  SettingsRow,
} from './components/SettingsPrimitives';
import { ResearchPreferencesForm } from './components/ResearchPreferencesForm';
import { SETTINGS_CATEGORIES, SettingsSidebar } from './components/SettingsSidebar';
import { TeamProfileForm } from './components/TeamProfileForm';
import {
  DEFAULT_PREFS,
  loadLocalPrefs,
  saveLocalPrefs,
  type LocalPreferences,
  type SettingsCategoryId,
} from './types';

function inferProvider(modelId: string): string {
  if (modelId.includes(':free') || modelId === 'openrouter/free') return 'OpenRouter (Free)';
  if (modelId.startsWith('openai/gpt-oss')) return 'Groq';
  return 'Configured Provider';
}

export function SettingsScreen() {
  const navigate = useNavigate();
  const [activeCategory, setActiveCategory] = useState<SettingsCategoryId>('general');
  const [mobileDetailOpen, setMobileDetailOpen] = useState(false);
  const [prefs, setPrefs] = useState<LocalPreferences>(() => loadLocalPrefs());
  const [prefsSaved, setPrefsSaved] = useState(false);
  const [confirmClearSaved, setConfirmClearSaved] = useState(false);
  const [confirmResetPrefs, setConfirmResetPrefs] = useState(false);
  const [lastChecked, setLastChecked] = useState<string>(() => new Date().toLocaleTimeString());

  const { items: savedItems, removeSaved } = useSavedDiscoveries();

  const healthQuery = useQuery({
    queryKey: ['health'],
    queryFn: ({ signal }) => hacklensApi.getHealth(signal),
  });

  const configQuery = useQuery({
    queryKey: ['config'],
    queryFn: ({ signal }) => hacklensApi.getConfig(signal),
  });

  const statsQuery = useQuery({
    queryKey: ['stats'],
    queryFn: ({ signal }) => hacklensApi.getStats(signal),
  });

  const updatePrefs = (patch: Partial<LocalPreferences>) => {
    setPrefs((prev) => {
      const next = { ...prev, ...patch };
      saveLocalPrefs(next);
      return next;
    });
    setPrefsSaved(true);
    setTimeout(() => setPrefsSaved(false), 1800);
  };

  const handleSelectCategory = (id: SettingsCategoryId) => {
    setActiveCategory(id);
    setMobileDetailOpen(true);
  };

  const refreshStatus = async () => {
    await Promise.all([healthQuery.refetch(), configQuery.refetch(), statsQuery.refetch()]);
    setLastChecked(new Date().toLocaleTimeString());
  };

  const activeMeta = SETTINGS_CATEGORIES.find((c) => c.id === activeCategory)!;

  const renderCategoryContent = () => {
    switch (activeCategory) {
      case 'general':
        return (
          <>
            <SettingsCategoryHeader
              title="General"
              description="Control appearance and default startup behavior for HackLens."
              action={<SaveIndicator saved={prefsSaved} />}
            />
            <SettingsCard>
              <div className="flex flex-col divide-y divide-[rgba(162,178,235,0.1)]">
                <SettingsRow
                  label="Theme"
                  description="HackLens uses its calibrated deep-navy research theme."
                  control={
                    <span className="rounded-full border border-[rgba(162,178,235,0.16)] bg-[rgba(255,255,255,0.05)] px-3 py-1 text-[12px] text-[#cfd6e6]">
                      Deep Navy (Dark)
                    </span>
                  }
                />
                <SettingsRow
                  label="Default Landing View"
                  description="Where HackLens opens when you start the app."
                  control={
                    <select
                      aria-label="Default landing view"
                      value={prefs.defaultLanding}
                      onChange={(e) =>
                        updatePrefs({
                          defaultLanding: e.target.value as LocalPreferences['defaultLanding'],
                        })
                      }
                      className="h-9 rounded-xl border border-[rgba(162,178,235,0.18)] bg-[rgba(9,12,22,0.9)] px-3 text-[13px] text-[#eef1f8] focus:outline-none"
                    >
                      <option value="/">AI Assistant (Home)</option>
                      <option value="/history">Research History</option>
                      <option value="/saved">Saved Discoveries</option>
                    </select>
                  }
                />
                <SettingsRow
                  label="Reduce Ambient Motion"
                  description="Prefer calmer transitions across settings and navigation."
                  control={
                    <button
                      type="button"
                      role="switch"
                      aria-checked={prefs.reducedMotion}
                      onClick={() => updatePrefs({ reducedMotion: !prefs.reducedMotion })}
                      className={`relative h-6 w-11 rounded-full transition-colors ${
                        prefs.reducedMotion ? 'bg-[#3b82f6]' : 'bg-[rgba(255,255,255,0.14)]'
                      }`}
                    >
                      <span
                        className={`block h-4 w-4 rounded-full bg-white transition-transform ${
                          prefs.reducedMotion ? 'translate-x-6' : 'translate-x-1'
                        }`}
                      />
                    </button>
                  }
                />
              </div>
            </SettingsCard>
          </>
        );

      case 'models':
        return (
          <>
            <SettingsCategoryHeader
              title="AI & Models"
              description="Inspect live model availability and set your preferred default model."
              action={<SaveIndicator saved={prefsSaved} />}
            />
            <div className="flex flex-col gap-4">
              <SettingsCard title="Providers" description="Live connectivity reported by GET /api/config.">
                {configQuery.isLoading ? (
                  <div className="flex items-center gap-2 py-2 text-[13px] text-[#9aa4b8]">
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Loading providers...
                  </div>
                ) : (
                  <div className="flex flex-col divide-y divide-[rgba(162,178,235,0.1)]">
                    <ProviderStatus
                      name="OpenRouter"
                      connected={Boolean(configQuery.data?.has_openrouter)}
                      detail="Primary multi-model router (key rotation enabled)"
                    />
                    <ProviderStatus
                      name="Groq"
                      connected={Boolean(configQuery.data?.has_groq)}
                      detail="Automatic low-latency fallback"
                    />
                  </div>
                )}
              </SettingsCard>

              <SettingsCard
                title="Available Models"
                description="Select your preferred default model (stored locally; live keys are never exposed)."
              >
                <div className="flex flex-col gap-2">
                  {(configQuery.data?.models ?? []).map((m) => {
                    const selected =
                      (prefs.defaultModelId || configQuery.data?.models[0]?.id) === m.id;
                    return (
                      <button
                        key={m.id}
                        type="button"
                        onClick={() => updatePrefs({ defaultModelId: m.id })}
                        aria-pressed={selected}
                        className={`flex w-full items-center justify-between gap-3 rounded-xl border px-3.5 py-2.5 text-left transition-colors ${
                          selected
                            ? 'border-[rgba(96,126,232,0.5)] bg-[rgba(59,130,246,0.16)]'
                            : 'border-[rgba(162,178,235,0.12)] bg-[rgba(9,12,22,0.45)] hover:border-[rgba(162,178,235,0.24)]'
                        }`}
                      >
                        <div className="min-w-0">
                          <div className="truncate text-[13.5px] font-medium text-[#eef1f8]">
                            {m.label}
                          </div>
                          <div className="truncate text-[11.5px] text-[#8d96aa]">
                            {inferProvider(m.id)}
                          </div>
                        </div>
                        <span
                          className={`shrink-0 text-[11.5px] font-medium ${
                            selected ? 'text-[#6ba2ff]' : 'text-[#5fd3a0]'
                          }`}
                        >
                          {selected ? 'Default' : 'Available'}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </SettingsCard>
            </div>
          </>
        );

      case 'research':
        return (
          <>
            <SettingsCategoryHeader
              title="Research Preferences"
              description="Configure competition profiles, default research depth, and focus domains."
            />
            <ResearchPreferencesForm
              prefs={prefs}
              config={configQuery.data}
              saved={prefsSaved}
              onChange={updatePrefs}
            />
          </>
        );

      case 'team':
        return (
          <>
            <SettingsCategoryHeader
              title="Team Profile"
              description="Keep your team details current so feasibility scores reflect your real strengths."
            />
            <TeamProfileForm />
          </>
        );

      case 'status':
        return (
          <>
            <SettingsCategoryHeader
              title="System Status"
              description={`Live health and SQLite research statistics · Last checked ${lastChecked}`}
              action={
                <button
                  type="button"
                  onClick={() => void refreshStatus()}
                  className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-xl border border-[rgba(162,178,235,0.18)] bg-[rgba(255,255,255,0.05)] px-3 text-[12px] text-[#dce2f0] hover:bg-[rgba(255,255,255,0.1)]"
                >
                  <RefreshCw
                    className={`h-3.5 w-3.5 ${
                      healthQuery.isFetching || configQuery.isFetching ? 'animate-spin' : ''
                    }`}
                  />
                  Refresh
                </button>
              }
            />

            <div className="flex flex-col gap-4">
              <SettingsCard title="Service Connectivity">
                <div className="flex flex-col divide-y divide-[rgba(162,178,235,0.1)]">
                  <ProviderStatus
                    name="FastAPI Backend"
                    connected={healthQuery.data?.status === 'ok'}
                    detail="http://127.0.0.1:8000"
                  />
                  <ProviderStatus
                    name="OpenRouter"
                    connected={Boolean(configQuery.data?.has_openrouter)}
                    detail="Multi-model reasoning & extraction"
                  />
                  <ProviderStatus
                    name="Groq"
                    connected={Boolean(configQuery.data?.has_groq)}
                    detail="Low-latency LLM fallback"
                  />
                  <ProviderStatus
                    name="Tavily Search"
                    connected={Boolean(configQuery.data?.has_tavily)}
                    detail="Web discovery provider"
                  />
                </div>
              </SettingsCard>

              <SettingsCard title="Research Statistics">
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {[
                    { label: 'Total Runs', value: statsQuery.data?.total_runs ?? '—' },
                    { label: 'Problems', value: statsQuery.data?.total_problems ?? '—' },
                    { label: 'Evaluated', value: statsQuery.data?.total_evaluated ?? '—' },
                    { label: 'Shortlisted', value: statsQuery.data?.shortlisted ?? '—' },
                  ].map((stat) => (
                    <div
                      key={stat.label}
                      className="rounded-xl border border-[rgba(162,178,235,0.12)] bg-[rgba(9,12,22,0.5)] px-3.5 py-3"
                    >
                      <div className="text-[20px] font-semibold text-[#f2f4f8]">{stat.value}</div>
                      <div className="mt-0.5 text-[11.5px] text-[#8d96aa]">{stat.label}</div>
                    </div>
                  ))}
                </div>
              </SettingsCard>
            </div>
          </>
        );

      case 'data':
        return (
          <>
            <SettingsCategoryHeader
              title="Data & Storage"
              description="Manage locally stored discoveries and preferences. Backend run deletion is not yet exposed."
            />
            <div className="flex flex-col gap-4">
              <SettingsCard title="Local Browser Data">
                <div className="flex flex-col divide-y divide-[rgba(162,178,235,0.1)]">
                  <SettingsRow
                    label="Saved Discoveries"
                    description={`${savedItems.length} bookmarked item${savedItems.length === 1 ? '' : 's'} stored in this browser.`}
                    control={
                      <button
                        type="button"
                        disabled={savedItems.length === 0}
                        onClick={() => setConfirmClearSaved(true)}
                        className="inline-flex h-8 items-center gap-1.5 rounded-xl border border-[rgba(242,155,136,0.3)] px-3 text-[12px] text-[#f29b88] hover:bg-[rgba(242,155,136,0.12)] disabled:opacity-40"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        Clear saved
                      </button>
                    }
                  />
                  <SettingsRow
                    label="Local Preferences"
                    description="Reset startup view, domain focus, and default model selection."
                    control={
                      <button
                        type="button"
                        onClick={() => setConfirmResetPrefs(true)}
                        className="inline-flex h-8 items-center gap-1.5 rounded-xl border border-[rgba(162,178,235,0.2)] px-3 text-[12px] text-[#dce2f0] hover:bg-[rgba(255,255,255,0.08)]"
                      >
                        Reset defaults
                      </button>
                    }
                  />
                </div>
              </SettingsCard>

              <SettingsCard
                title="Research History (SQLite)"
                description="Research runs and evidence remain safely stored in data/hacklens.db. Bulk deletion requires a new DELETE /api/runs endpoint."
              >
                <button
                  type="button"
                  onClick={() => navigate('/history')}
                  className="text-[13px] text-[#6aa3ff] hover:underline"
                >
                  Open Research History →
                </button>
              </SettingsCard>
            </div>
          </>
        );

      case 'about':
        return (
          <>
            <SettingsCategoryHeader
              title="About HackLens"
              description="Autonomous hackathon intelligence, discovery, and validation platform."
            />
            <SettingsCard>
              <div className="flex flex-col divide-y divide-[rgba(162,178,235,0.1)] text-[13px]">
                <SettingsRow label="Product" control={<span className="text-[#eef1f8]">HackLens AI</span>} />
                <SettingsRow label="Version" control={<span className="text-[#b2bacb]">2.0.0</span>} />
                <SettingsRow
                  label="Frontend"
                  control={<span className="text-[#b2bacb]">React · Vite · TypeScript · Tailwind</span>}
                />
                <SettingsRow
                  label="Backend"
                  control={<span className="text-[#b2bacb]">FastAPI · LangGraph · SQLite</span>}
                />
                <SettingsRow
                  label="Evaluation Notice"
                  control={
                    <span className="text-right text-[12px] text-[#8d96aa]">
                      Internal HackLens framework (not official scoring)
                    </span>
                  }
                />
              </div>
            </SettingsCard>
          </>
        );
    }
  };

  return (
    <main className="hl-phone hl-exec-bg">
      <div className="mx-auto flex min-h-0 w-full max-w-[1000px] flex-1 flex-col px-4 pb-[max(16px,env(safe-area-inset-bottom))] pt-2 md:px-6 md:pt-5">
        {/* Top bar */}
        <header className="mb-4 flex h-[48px] shrink-0 items-center justify-between">
          <button
            type="button"
            onClick={() => {
              if (mobileDetailOpen) {
                setMobileDetailOpen(false);
              } else {
                navigate('/');
              }
            }}
            className="inline-flex items-center gap-2 text-[14px] text-[#dce2f0] transition-colors hover:text-white"
          >
            <ArrowLeft className="h-4 w-4" />
            <span>
              {mobileDetailOpen ? activeMeta.label : 'Back to HackLens'}
            </span>
          </button>
        </header>

        {/* Desktop: two-column layout; Mobile: list -> detail drill-in */}
        <div className="hl-scroll grid min-h-0 flex-1 grid-cols-1 gap-6 overflow-y-auto md:grid-cols-[232px_minmax(0,1fr)] md:gap-8">
          {/* Sidebar (Desktop always visible; Mobile visible when detail closed) */}
          <aside className={mobileDetailOpen ? 'hidden md:block' : 'block'}>
            <h1 className="mb-3 px-1 text-[20px] font-medium tracking-[-0.015em] text-[#f2f4f8]">
              Settings
            </h1>
            <div className="hidden md:block">
              <SettingsSidebar active={activeCategory} onSelect={handleSelectCategory} />
            </div>
            <div className="md:hidden">
              <SettingsSidebar
                active={activeCategory}
                onSelect={handleSelectCategory}
                mobileList
              />
            </div>
          </aside>

          {/* Detail panel (Desktop always visible; Mobile visible when category opened) */}
          <div className={mobileDetailOpen ? 'block pb-6' : 'hidden pb-6 md:block'}>
            {renderCategoryContent()}
          </div>
        </div>
      </div>

      <ConfirmationDialog
        open={confirmClearSaved}
        title="Clear saved discoveries?"
        description="This removes all bookmarked discoveries stored locally in this browser. Your SQLite research history will not be affected."
        confirmLabel="Clear all"
        onCancel={() => setConfirmClearSaved(false)}
        onConfirm={() => {
          savedItems.forEach((item) => removeSaved(item.problem_id));
          setConfirmClearSaved(false);
        }}
      />

      <ConfirmationDialog
        open={confirmResetPrefs}
        title="Reset local preferences?"
        description="This resets your default landing view, domain interests, and default model selection back to defaults."
        confirmLabel="Reset"
        onCancel={() => setConfirmResetPrefs(false)}
        onConfirm={() => {
          saveLocalPrefs(DEFAULT_PREFS);
          setPrefs(DEFAULT_PREFS);
          setConfirmResetPrefs(false);
        }}
      />
    </main>
  );
}
