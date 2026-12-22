export interface ApiModelOption {
  id: string;
  label: string;
}

export interface ApiHealth {
  status: string;
  has_openrouter?: boolean;
  has_groq: boolean;
  has_tavily: boolean;
}

export interface ApiStats {
  total_runs: number;
  total_problems: number;
  total_evaluated: number;
  shortlisted: number;
}

export interface ApiConfig {
  models: ApiModelOption[];
  has_openrouter?: boolean;
  has_groq: boolean;
  has_tavily: boolean;
  competition_profiles: Array<{ id: string; name: string; description: string }>;
}

export interface ApiTeamProfile {
  team_id: string;
  name?: string;
  skills?: string[];
  preferred_domains?: string[];
  hours_available?: number;
  [key: string]: unknown;
}

export interface ApiRunSummary {
  run: {
    run_id: string;
    query: string;
    hackathon_theme: string;
    status: string;
    current_stage?: string;
    error_message?: string | null;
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

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

interface RequestOptions extends RequestInit {
  signal?: AbortSignal;
}

async function request<T>(path: string, init?: RequestOptions): Promise<T> {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new ApiError(res.status, body || `Request failed (${res.status})`);
  }
  return (await res.json()) as T;
}

export const hacklensApi = {
  getHealth: (signal?: AbortSignal) => request<ApiHealth>('/api/health', { signal }),
  getStats: (signal?: AbortSignal) => request<ApiStats>('/api/stats', { signal }),
  getConfig: (signal?: AbortSignal) => request<ApiConfig>('/api/config', { signal }),
  getTeam: (signal?: AbortSignal) => request<ApiTeamProfile>('/api/team', { signal }),
  updateTeam: (payload: ApiTeamProfile, signal?: AbortSignal) =>
    request<ApiTeamProfile>('/api/team', {
      method: 'PUT',
      body: JSON.stringify(payload),
      signal,
    }),
  listRuns: (limit = 20, signal?: AbortSignal) =>
    request<ApiRunSummary[]>(`/api/runs?limit=${encodeURIComponent(limit)}`, { signal }),
  createRun: (
    payload: {
      query: string;
      hackathon_theme?: string;
      deep_research?: boolean;
      competition_profile?: string;
      requested_batch_size?: number;
    },
    signal?: AbortSignal,
  ) =>
    request<{ run_id: string; status: string; query: string }>('/api/runs', {
      method: 'POST',
      body: JSON.stringify(payload),
      signal,
    }),
  resumeRun: (runId: string, signal?: AbortSignal) =>
    request<{ run_id: string; status: string }>(`/api/runs/${encodeURIComponent(runId)}/resume`, {
      method: 'POST',
      signal,
    }),
  getRun: (runId: string, signal?: AbortSignal) =>
    request<ApiRunDetail>(`/api/runs/${encodeURIComponent(runId)}`, { signal }),
  askFollowUp: (runId: string, question: string, signal?: AbortSignal) =>
    request<{ run_id: string; answer: string }>(`/api/runs/${encodeURIComponent(runId)}/ask`, {
      method: 'POST',
      body: JSON.stringify({ question }),
      signal,
    }),
};
