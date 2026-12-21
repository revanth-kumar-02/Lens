import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate, useParams } from 'react-router-dom';
import { Check, Loader2, RefreshCw } from 'lucide-react';
import { AppHeader } from '../../components/shared/AppHeader';
import { ChatComposer } from '../../components/shared/ChatComposer';
import { useRunEvents } from '../../hooks/useRunEvents';
import { hacklensApi } from '../../services/api/client';
import { AgentActivity, type ActivityChip } from './AgentActivity';
import { ArtifactCard } from './ArtifactCard';
import { ResearchMessage } from './ResearchMessage';
import { TaskProgress, type TaskRowItem } from './TaskProgress';

interface QaTurn {
  question: string;
  answer: string;
}

const STAGE_LABELS: Record<string, string> = {
  initialize_run: 'Initializing research session',
  interpret_theme: 'Analyzing hackathon theme',
  discover_sources: 'Identifying relevant sources',
  collect_problem_statements: 'Collecting problem statements',
  normalize_records: 'Normalizing records',
  deduplicate_records: 'Removing duplicates',
  screen_candidates: 'Screening candidates',
  replan_discovery: 'Expanding discovery queries',
  create_investigation_plan: 'Planning agent investigations',
  dispatch_dynamic_tasks: 'Dispatching parallel agents',
  execute_investigation_task: 'Running investigation tasks',
  aggregate_evidence: 'Aggregating evidence',
  evaluate_evidence: 'Evaluating evidence coverage',
  replan_investigation: 'Replanning evidence gaps',
  score_problem: 'Scoring problem statements',
  validate_solution: 'Validating solution feasibility',
  assess_team_feasibility: 'Assessing team fit',
  rank_candidates: 'Ranking top candidates',
  generate_final_report: 'Preparing research report',
};

export function ExecutionScreen() {
  const { runId = '' } = useParams<{ runId: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [model, setModel] = useState('');
  const [followUp, setFollowUp] = useState('');
  const [qaTurns, setQaTurns] = useState<QaTurn[]>([]);
  const [qaError, setQaError] = useState<string | null>(null);

  const configQuery = useQuery({
    queryKey: ['config'],
    queryFn: ({ signal }) => hacklensApi.getConfig(signal),
  });

  const models = configQuery.data?.models ?? [{ id: 'default', label: 'Loading...' }];

  useEffect(() => {
    if (!model && configQuery.data?.models.length) {
      setModel(configQuery.data.models[0].id);
    }
  }, [model, configQuery.data]);

  const runQuery = useQuery({
    queryKey: ['run', runId],
    queryFn: ({ signal }) => hacklensApi.getRun(runId, signal),
    enabled: Boolean(runId) && runId !== 'demo',
    refetchInterval: (q) => {
      const status = q.state.data?.run.status;
      if (status && ['completed', 'failed', 'cancelled', 'partial'].includes(status)) {
        return false;
      }
      return 4000;
    },
  });

  const { events, latestStage, connectionState, terminalStatus, errorMessage } = useRunEvents(
    runId,
    Boolean(runId) && runId !== 'demo',
  );

  useEffect(() => {
    if (terminalStatus) {
      void queryClient.invalidateQueries({ queryKey: ['run', runId] });
    }
  }, [terminalStatus, runId, queryClient]);

  const askMutation = useMutation({
    mutationFn: (question: string) => hacklensApi.askFollowUp(runId, question),
    onSuccess: (res, question) => {
      setQaError(null);
      setQaTurns((prev) => [...prev, { question, answer: res.answer }]);
      setFollowUp('');
    },
    onError: (err) => {
      setQaError(err instanceof Error ? err.message : 'Unable to answer follow-up question.');
    },
  });

  const resumeMutation = useMutation({
    mutationFn: () => hacklensApi.resumeRun(runId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['run', runId] });
    },
  });

  const runStatus = terminalStatus ?? runQuery.data?.run.status ?? 'running';
  const isCompleted = runStatus === 'completed' || runStatus === 'partial';
  const isFailed = runStatus === 'failed' || runStatus === 'error';
  const currentStage = latestStage ?? runQuery.data?.run.current_stage ?? 'initialize_run';

  const stageChips: ActivityChip[] = [
    ...events
      .filter((ev) => ev.type === 'stage_update' && ev.stage)
      .slice(-3)
      .map((ev, idx) => ({
        id: `ev-${idx}-${ev.stage}`,
        kind: 'command' as const,
        label: STAGE_LABELS[ev.stage!] ?? ev.stage!,
        detail: ev.stage!,
      })),
  ];

  const taskRows: TaskRowItem[] = (runQuery.data?.tasks ?? []).slice(0, 8).map((t) => ({
    id: t.task_id,
    title: t.objective || t.agent_role || 'Investigation task',
    completed: t.status === 'completed' || t.status === 'done',
    details: t.summary || `Status: ${t.status ?? 'pending'}`,
  }));

  const problemCount = runQuery.data?.problems.length ?? 0;
  const evidenceCount = runQuery.data?.evidence.length ?? 0;

  return (
    <main className="hl-phone hl-exec-bg">
      <div className="hl-inner">
        <AppHeader
          models={models}
          selectedModel={model || models[0].id}
          onModelChange={setModel}
          showBack
          onBack={() => navigate('/')}
          onHistoryClick={() => navigate('/history')}
          onProfileClick={() => navigate('/settings')}
        />

        <div className="hl-scroll relative z-10 flex-1 overflow-y-auto px-4 pb-3 pt-1">
          {runQuery.isLoading && (
            <div className="flex items-center gap-2 py-8 text-[13.5px] text-[#9aa4b8]">
              <Loader2 className="h-4 w-4 animate-spin" />
              <span>Loading research session...</span>
            </div>
          )}

          {runQuery.isError && (
            <div className="rounded-xl border border-[rgba(242,155,136,0.3)] bg-[rgba(80,32,32,0.3)] p-3.5 text-[13px] text-[#f5b8a8]">
              Could not load run <code className="font-[var(--hl-font-mono)]">{runId}</code>.{' '}
              Start a new research run from the Home screen.
            </div>
          )}

          {runQuery.data && (
            <div className="flex flex-col gap-3">
              <ResearchMessage>{runQuery.data.run.query}</ResearchMessage>

              <ResearchMessage muted>
                {STAGE_LABELS[currentStage] ?? currentStage} · {problemCount} problems ·{' '}
                {evidenceCount} evidence items · stream {connectionState}
              </ResearchMessage>

              {stageChips.length > 0 && (
                <div className="flex flex-col items-start gap-2 pt-0.5">
                  {stageChips.map((act) => (
                    <AgentActivity key={act.id} activity={act} />
                  ))}
                </div>
              )}

              {taskRows.length > 0 && (
                <div className="flex flex-col gap-0.5 pt-1">
                  {taskRows.map((task) => (
                    <TaskProgress key={task.id} task={task} />
                  ))}
                </div>
              )}

              {problemCount > 0 && (
                <div className="flex flex-col gap-2.5 pt-1 md:grid md:grid-cols-2">
                  <ArtifactCard
                    artifact={{
                      id: 'results-web',
                      kind: 'web',
                      title: `Research Results (${problemCount} problems)`,
                      subtitle: `${evidenceCount} verified evidence items`,
                      route: `/runs/${runId}/results`,
                    }}
                    onOpen={(item) => navigate(item.route)}
                  />
                </div>
              )}

              {isCompleted && (
                <div className="flex items-center gap-2 pt-2 text-[13.5px] font-medium text-[#5fd3a0]">
                  <Check className="h-4 w-4" strokeWidth={2.4} />
                  <span>Task completed</span>
                </div>
              )}

              {!isCompleted && !isFailed && (
                <div className="flex items-center gap-2 pt-2 text-[13px] text-[#8caeff]">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  <span>Running autonomous investigation...</span>
                </div>
              )}

              {isFailed && (
                <div className="flex items-center justify-between gap-3 rounded-xl border border-[rgba(242,155,136,0.3)] bg-[rgba(80,32,32,0.28)] px-3.5 py-2.5 text-[12.5px] text-[#f5b8a8]">
                  <span className="truncate">
                    {errorMessage || runQuery.data.run.error_message || 'Run failed or interrupted.'}
                  </span>
                  <button
                    type="button"
                    onClick={() => resumeMutation.mutate()}
                    disabled={resumeMutation.isPending}
                    className="flex shrink-0 items-center gap-1 rounded-lg bg-[rgba(255,255,255,0.1)] px-2.5 py-1 text-[12px] text-white"
                  >
                    <RefreshCw className="h-3 w-3" />
                    Resume
                  </button>
                </div>
              )}

              {qaTurns.map((turn, idx) => (
                <div key={idx} className="flex flex-col gap-1.5 border-t border-[rgba(162,178,235,0.12)] pt-2.5">
                  <ResearchMessage>{turn.question}</ResearchMessage>
                  <ResearchMessage muted>{turn.answer}</ResearchMessage>
                </div>
              ))}

              {qaError && (
                <p role="alert" className="text-[12.5px] text-[#f29b88]">
                  {qaError}
                </p>
              )}
            </div>
          )}
        </div>

        <ChatComposer
          value={followUp}
          onChange={setFollowUp}
          onSubmit={(q) => {
            if (!runQuery.data || askMutation.isPending) return;
            askMutation.mutate(q);
          }}
          placeholder={askMutation.isPending ? 'Thinking...' : 'Ask a follow-up question...'}
          showDeepResearch={false}
          glow
        />
      </div>
    </main>
  );
}
