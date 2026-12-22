import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, Check, Loader2 } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { hacklensApi } from '../../services/api/client';

export function SettingsScreen() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [teamName, setTeamName] = useState('');
  const [skillsText, setSkillsText] = useState('');
  const [savedNotice, setSavedNotice] = useState(false);

  const configQuery = useQuery({
    queryKey: ['config'],
    queryFn: ({ signal }) => hacklensApi.getConfig(signal),
  });

  const statsQuery = useQuery({
    queryKey: ['stats'],
    queryFn: ({ signal }) => hacklensApi.getStats(signal),
  });

  const teamQuery = useQuery({
    queryKey: ['team'],
    queryFn: ({ signal }) => hacklensApi.getTeam(signal),
  });

  useEffect(() => {
    if (teamQuery.data) {
      setTeamName(typeof teamQuery.data.name === 'string' ? teamQuery.data.name : '');
      setSkillsText(Array.isArray(teamQuery.data.skills) ? teamQuery.data.skills.join(', ') : '');
    }
  }, [teamQuery.data]);

  const saveTeamMutation = useMutation({
    mutationFn: () =>
      hacklensApi.updateTeam({
        ...(teamQuery.data ?? { team_id: 'default' }),
        name: teamName.trim() || 'HackLens Team',
        skills: skillsText
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
      }),
    onSuccess: () => {
      setSavedNotice(true);
      void queryClient.invalidateQueries({ queryKey: ['team'] });
      setTimeout(() => setSavedNotice(false), 2000);
    },
  });

  return (
    <main className="hl-phone hl-exec-bg">
      <div className="hl-inner">
        <header className="flex h-[60px] items-center justify-between px-4 pt-2">
          <button
            type="button"
            onClick={() => navigate('/')}
            className="flex items-center gap-2 text-[14px] text-[#dce2f0] hover:text-white"
          >
            <ArrowLeft className="h-4 w-4" />
            <span>Settings</span>
          </button>
        </header>

        <div className="hl-scroll flex flex-1 flex-col gap-4 overflow-y-auto px-4 pb-8 pt-2">
          <section className="rounded-2xl border border-[rgba(162,178,235,0.14)] bg-[rgba(34,39,58,0.55)] p-4">
            <h2 className="text-[13.5px] font-medium text-[#eef1f8]">Backend Status</h2>
            {configQuery.isLoading ? (
              <div className="mt-2 flex items-center gap-2 text-[12.5px] text-[#9aa4b8]">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Checking backend...
              </div>
            ) : (
              <div className="mt-2.5 flex flex-col gap-1.5 text-[12.5px] text-[#b2bacb]">
                <div>OpenRouter: {configQuery.data?.has_openrouter ? 'Connected' : 'Not configured'}</div>
                <div>Groq LLM: {configQuery.data?.has_groq ? 'Connected' : 'Not configured'}</div>
                <div>Tavily Search: {configQuery.data?.has_tavily ? 'Connected' : 'Not configured'}</div>
                <div>
                  Models: {(configQuery.data?.models ?? []).map((m) => m.label).join(', ') || 'None'}
                </div>
                {statsQuery.data && (
                  <div className="pt-1 text-[#929bb0]">
                    {statsQuery.data.total_runs} runs · {statsQuery.data.total_problems} problems ·{' '}
                    {statsQuery.data.total_evaluated} evaluated · {statsQuery.data.shortlisted} shortlisted
                  </div>
                )}
              </div>
            )}
          </section>

          <section className="rounded-2xl border border-[rgba(162,178,235,0.14)] bg-[rgba(34,39,58,0.55)] p-4">
            <h2 className="text-[13.5px] font-medium text-[#eef1f8]">Team Profile</h2>
            <p className="mt-0.5 text-[12px] text-[#8f98ac]">
              Used by HackLens to score feasibility and team readiness.
            </p>

            <div className="mt-3 flex flex-col gap-3">
              <label className="flex flex-col gap-1 text-[12px] text-[#b6bfd2]">
                Team Name
                <input
                  value={teamName}
                  onChange={(e) => setTeamName(e.target.value)}
                  className="h-10 rounded-xl border border-[rgba(162,178,235,0.16)] bg-[rgba(14,16,24,0.85)] px-3 text-[13.5px] text-[#f2f4f8] focus:outline-none"
                />
              </label>

              <label className="flex flex-col gap-1 text-[12px] text-[#b6bfd2]">
                Skills (comma-separated)
                <input
                  value={skillsText}
                  onChange={(e) => setSkillsText(e.target.value)}
                  placeholder="Python, React, ML, FastAPI"
                  className="h-10 rounded-xl border border-[rgba(162,178,235,0.16)] bg-[rgba(14,16,24,0.85)] px-3 text-[13.5px] text-[#f2f4f8] focus:outline-none"
                />
              </label>

              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={() => saveTeamMutation.mutate()}
                  disabled={saveTeamMutation.isPending}
                  className="h-9 rounded-xl bg-[#3b82f6] px-4 text-[13px] font-medium text-white transition-colors hover:bg-[#2f73e8] disabled:opacity-60"
                >
                  {saveTeamMutation.isPending ? 'Saving...' : 'Save profile'}
                </button>
                {savedNotice && (
                  <span className="flex items-center gap-1 text-[12.5px] text-[#5fd3a0]">
                    <Check className="h-3.5 w-3.5" />
                    Saved
                  </span>
                )}
              </div>
            </div>
          </section>
        </div>
      </div>
    </main>
  );
}
