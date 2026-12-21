export interface ApiModelOption {
  id: string;
  label: string;
}

export interface ApiConfig {
  models: ApiModelOption[];
  has_groq: boolean;
  has_tavily: boolean;
  competition_profiles: Array<{ id: string; name: string; description: string }>;
}

export interface ApiRunSummary {
  run: {
    run_id: string;
    query: string;
    hackathon_theme: string;
    status: string;
    current_stage?: string;
    created_at?: string;
  };
  metrics?: Record<string, unknown> | null;
}

export interface ApiRunDetail extends ApiRunSummary {
  problems: Array<{
    problem_id: string;
    title: string;
    description?: string;
    domain?: string;
    source_url?: string;
  }>;
  tasks: Array<{
    task_id: string;
    problem_id?: string;
    agent_role?: string;
    objective?: string;
    status?: string;
    summary?: string;
  }>;
  evidence: Array<{
    evidence_id: string;
    problem_id?: string;
    dimension?: string;
    extracted_claim?: string;
    source_url?: string;
  }>;
  evaluations: Array<{
    problem_id: string;
    problem_score?: number;
    team_score?: number;
    competitive_readiness_score?: number;
    recommendation?: string;
  }>;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new Error(body || `Request failed (${res.status})`);
  }
  return (await res.json()) as T;
}

export const hacklensApi = {
  getConfig: () => request<ApiConfig>('/api/config'),
  listRuns: () => request<ApiRunSummary[]>('/api/runs'),
  createRun: (payload: { query: string; deep_research?: boolean; competition_profile?: string }) =>
    request<{ run_id: string; status: string; query: string }>('/api/runs', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getRun: (runId: string) => request<ApiRunDetail>(`/api/runs/${encodeURIComponent(runId)}`),
  askFollowUp: (runId: string, question: string) =>
    request<{ run_id: string; answer: string }>(`/api/runs/${encodeURIComponent(runId)}/ask`, {
      method: 'POST',
      body: JSON.stringify({ question }),
    }),
};
