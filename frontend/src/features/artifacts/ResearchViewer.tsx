import { useQuery } from '@tanstack/react-query';
import { Bookmark, ExternalLink, Loader2 } from 'lucide-react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useSavedDiscoveries } from '../../hooks/useSavedDiscoveries';
import { hacklensApi } from '../../services/api/client';
import { BrowserHeader } from './BrowserHeader';
import { InsightCallout } from './InsightCallout';

export function ResearchViewer() {
  const { runId = '' } = useParams<{ runId: string }>();
  const navigate = useNavigate();
  const { isSaved, toggleSave } = useSavedDiscoveries();

  const runQuery = useQuery({
    queryKey: ['run', runId],
    queryFn: ({ signal }) => hacklensApi.getRun(runId, signal),
    enabled: Boolean(runId) && runId !== 'demo',
  });

  const data = runQuery.data;
  const evalByProblem = new Map(
    (data?.evaluations ?? []).map((ev) => [ev.problem_id, ev]),
  );

  const chartData = (data?.problems ?? [])
    .slice(0, 6)
    .map((p, idx) => {
      const ev = evalByProblem.get(p.problem_id);
      return {
        label: `P${idx + 1}`,
        readiness: Math.round((ev?.competitive_readiness_score ?? 0) * 10) / 10,
        problem: Math.round((ev?.problem_score ?? 0) * 10) / 10,
        team: Math.round((ev?.team_score ?? 0) * 10) / 10,
      };
    })
    .filter((d) => d.readiness > 0 || d.problem > 0 || d.team > 0);

  return (
    <main className="hl-phone hl-viewer-bg">
      <div className="hl-inner hl-inner--wide">
        <BrowserHeader
          url={runId ? `hacklens.local/runs/${runId.slice(0, 8)}` : 'hacklens.local'}
          onClose={() => navigate(runId ? `/runs/${runId}/execution` : '/')}
        />

        <article className="hl-scroll flex-1 overflow-y-auto px-4 pb-8 pt-3">
          {runQuery.isLoading && (
            <div className="flex items-center gap-2 py-10 text-[13.5px] text-[#9aa4b8]">
              <Loader2 className="h-4 w-4 animate-spin" />
              <span>Loading research report...</span>
            </div>
          )}

          {runQuery.isError && (
            <div className="rounded-xl border border-[rgba(242,155,136,0.3)] bg-[rgba(80,32,32,0.3)] p-4 text-[13px] text-[#f5b8a8]">
              Could not load results for run <code className="font-[var(--hl-font-mono)]">{runId}</code>.
            </div>
          )}

          {data && (
            <>
              <h1 className="text-[22px] font-semibold leading-[1.24] tracking-[-0.02em] text-[#f2f4f8] md:text-[28px]">
                {data.run.hackathon_theme || data.run.query}
              </h1>

              <p className="mt-1.5 text-[12.5px] text-[#929bb0]">
                {data.problems.length} problem statements · {data.evidence.length} evidence items ·
                status: {data.run.status}
              </p>

              {chartData.length > 0 && (
                <section className="mt-5">
                  <h2 className="mb-2.5 text-[14px] font-medium text-[#d8dfed]">
                    Readiness Score Comparison
                  </h2>
                  <div className="h-[180px] w-full rounded-xl border border-[rgba(162,178,235,0.12)] bg-[rgba(15,18,30,0.5)] px-2 pt-3">
                    <ResponsiveContainer width="100%" height={160}>
                      <BarChart data={chartData} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
                        <CartesianGrid stroke="rgba(160,174,224,0.08)" vertical={false} />
                        <XAxis dataKey="label" tick={{ fill: '#8e97ab', fontSize: 11 }} axisLine={false} tickLine={false} />
                        <YAxis domain={[0, 100]} tick={{ fill: '#8e97ab', fontSize: 11 }} axisLine={false} tickLine={false} />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: '#141827',
                            border: '1px solid rgba(162,178,235,0.2)',
                            borderRadius: 10,
                            fontSize: 12,
                            color: '#eef1f8',
                          }}
                        />
                        <Bar dataKey="readiness" name="Readiness" fill="#3b82f6" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                        <Bar dataKey="problem" name="Problem" fill="#5fd3a0" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </section>
              )}

              {data.problems.length === 0 ? (
                <div className="mt-6">
                  <InsightCallout text="No problem statements have been persisted for this run yet. Return to the execution view to monitor progress." />
                </div>
              ) : (
                <section className="mt-6 flex flex-col gap-3">
                  <h2 className="text-[14px] font-medium text-[#d8dfed]">
                    Discovered Problem Statements
                  </h2>

                  {data.problems.map((problem) => {
                    const ev = evalByProblem.get(problem.problem_id);
                    const saved = isSaved(problem.problem_id);
                    const snippets = data.evidence
                      .filter((e) => e.problem_id === problem.problem_id)
                      .slice(0, 2);

                    return (
                      <div
                        key={problem.problem_id}
                        className="rounded-2xl border border-[rgba(162,178,235,0.14)] bg-[rgba(26,31,50,0.62)] p-4"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <h3 className="text-[15px] font-medium leading-snug text-[#eef1f8]">
                            {problem.title}
                          </h3>
                          <button
                            type="button"
                            onClick={() =>
                              toggleSave({
                                problem_id: problem.problem_id,
                                run_id: runId,
                                title: problem.title,
                                domain: problem.domain,
                                source_url: problem.source_url,
                                score: ev?.competitive_readiness_score,
                              })
                            }
                            aria-label={saved ? 'Remove bookmark' : 'Save discovery'}
                            className="shrink-0 rounded-lg p-1.5 text-[#a4aec4] transition-colors hover:bg-[rgba(255,255,255,0.08)] hover:text-white"
                          >
                            <Bookmark
                              className={`h-4 w-4 ${saved ? 'fill-[#5fd3a0] text-[#5fd3a0]' : ''}`}
                            />
                          </button>
                        </div>

                        <div className="mt-2 flex flex-wrap items-center gap-2 text-[11.5px]">
                          {problem.domain && (
                            <span className="rounded-full bg-[rgba(96,126,232,0.18)] px-2.5 py-0.5 text-[#b9ccff]">
                              {problem.domain}
                            </span>
                          )}
                          {typeof ev?.competitive_readiness_score === 'number' && (
                            <span className="rounded-full bg-[rgba(95,211,160,0.16)] px-2.5 py-0.5 text-[#5fd3a0]">
                              Readiness {ev.competitive_readiness_score.toFixed(1)}
                            </span>
                          )}
                          {ev?.recommendation && (
                            <span className="text-[#9aa4b8]">{ev.recommendation}</span>
                          )}
                        </div>

                        {problem.description && (
                          <p className="mt-2.5 text-[13px] leading-relaxed text-[#b2bacb]">
                            {problem.description}
                          </p>
                        )}

                        {snippets.length > 0 && (
                          <div className="mt-3 flex flex-col gap-1.5 border-t border-[rgba(162,178,235,0.1)] pt-2.5">
                            {snippets.map((snip) => (
                              <p key={snip.evidence_id} className="text-[12px] text-[#929bb0]">
                                • {snip.extracted_claim}
                              </p>
                            ))}
                          </div>
                        )}

                        {problem.source_url && (
                          <a
                            href={problem.source_url}
                            target="_blank"
                            rel="noreferrer"
                            className="mt-3 inline-flex items-center gap-1.5 text-[12px] text-[#6aa3ff] hover:underline"
                          >
                            <ExternalLink className="h-3.5 w-3.5" />
                            <span>View source</span>
                          </a>
                        )}
                      </div>
                    );
                  })}
                </section>
              )}
            </>
          )}
        </article>
      </div>
    </main>
  );
}
