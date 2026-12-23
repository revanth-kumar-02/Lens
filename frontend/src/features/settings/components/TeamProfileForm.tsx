import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Loader2 } from 'lucide-react';
import { hacklensApi } from '../../../services/api/client';
import { SaveIndicator, SettingsCard } from './SettingsPrimitives';

export function TeamProfileForm() {
  const queryClient = useQueryClient();
  const [teamName, setTeamName] = useState('');
  const [skillsText, setSkillsText] = useState('');
  const [validationError, setValidationError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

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

  const mutation = useMutation({
    mutationFn: () =>
      hacklensApi.updateTeam({
        ...(teamQuery.data ?? { team_id: 'default' }),
        name: teamName.trim(),
        skills: skillsText
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
      }),
    onSuccess: () => {
      setSaved(true);
      setValidationError(null);
      void queryClient.invalidateQueries({ queryKey: ['team'] });
      setTimeout(() => setSaved(false), 2400);
    },
  });

  const handleSave = () => {
    if (!teamName.trim()) {
      setValidationError('Team name is required.');
      return;
    }
    setValidationError(null);
    mutation.mutate();
  };

  if (teamQuery.isLoading) {
    return (
      <SettingsCard>
        <div className="flex items-center gap-2 py-4 text-[13px] text-[#9aa4b8]">
          <Loader2 className="h-4 w-4 animate-spin" />
          Loading team profile...
        </div>
      </SettingsCard>
    );
  }

  return (
    <SettingsCard
      title="Team Details"
      description="Persisted in SQLite and used during feasibility and team-readiness evaluation."
    >
      <div className="flex flex-col gap-4">
        <label className="flex flex-col gap-1.5 text-[12.5px] text-[#b9c2d6]">
          <span>Team Name</span>
          <input
            id="team-name-input"
            name="teamName"
            value={teamName}
            onChange={(e) => setTeamName(e.target.value)}
            placeholder="e.g. Default Hackathon Team"
            className="h-10 rounded-xl border border-[rgba(162,178,235,0.16)] bg-[rgba(9,12,22,0.85)] px-3.5 text-[13.5px] text-[#f2f4f8] placeholder:text-[#6f788d] focus:border-[rgba(96,126,232,0.55)] focus:outline-none"
          />
        </label>

        <label className="flex flex-col gap-1.5 text-[12.5px] text-[#b9c2d6]">
          <span>Technical Skills</span>
          <input
            id="team-skills-input"
            name="teamSkills"
            value={skillsText}
            onChange={(e) => setSkillsText(e.target.value)}
            placeholder="Python, React, FastAPI, LangGraph, ML"
            className="h-10 rounded-xl border border-[rgba(162,178,235,0.16)] bg-[rgba(9,12,22,0.85)] px-3.5 text-[13.5px] text-[#f2f4f8] placeholder:text-[#6f788d] focus:border-[rgba(96,126,232,0.55)] focus:outline-none"
          />
          <span className="text-[11.5px] text-[#7f889c]">Separate skills with commas.</span>
        </label>

        <div className="flex flex-wrap items-center gap-3 pt-1">
          <button
            type="button"
            onClick={handleSave}
            disabled={mutation.isPending}
            className="h-9 rounded-xl bg-[#3b82f6] px-4 text-[13px] font-medium text-white transition-colors hover:bg-[#2f73e8] disabled:opacity-60"
          >
            {mutation.isPending ? 'Saving...' : 'Save profile'}
          </button>
          <SaveIndicator
            saved={saved}
            error={
              validationError ||
              (mutation.isError
                ? mutation.error instanceof Error
                  ? mutation.error.message
                  : 'Unable to save profile.'
                : null)
            }
          />
        </div>
      </div>
    </SettingsCard>
  );
}
