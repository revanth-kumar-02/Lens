import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, Bookmark, Loader2, Search } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { hacklensApi } from '../../services/api/client';

export function HistoryScreen() {
  const navigate = useNavigate();
  const [search, setSearch] = useState('');

  const runsQuery = useQuery({
    queryKey: ['runs'],
    queryFn: ({ signal }) => hacklensApi.listRuns(40, signal),
  });

  const filtered = (runsQuery.data ?? []).filter((item) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      item.run.query.toLowerCase().includes(q) ||
      item.run.hackathon_theme.toLowerCase().includes(q) ||
      item.run.status.toLowerCase().includes(q)
    );
  });

  return (
    <main className="hl-phone hl-exec-bg">
      <div className="hl-inner">
        <header className="flex h-[60px] items-center justify-between px-4 pt-2">
          <button
            type="button"
            onClick={() => navigate('/')}
            aria-label="Back to home"
            className="flex items-center gap-2 text-[14px] text-[#dce2f0] hover:text-white"
          >
            <ArrowLeft className="h-4 w-4" />
            <span>Research History</span>
          </button>

          <button
            type="button"
            onClick={() => navigate('/saved')}
            className="flex items-center gap-1.5 rounded-full border border-[rgba(162,178,235,0.16)] bg-[rgba(255,255,255,0.06)] px-3 py-1.5 text-[12px] text-[#cfd6e6] hover:bg-[rgba(255,255,255,0.1)]"
          >
            <Bookmark className="h-3.5 w-3.5" />
            <span>Saved</span>
          </button>
        </header>

        <div className="px-4 pb-3 pt-1">
          <label className="flex h-10 items-center gap-2 rounded-full border border-[rgba(162,178,235,0.16)] bg-[rgba(255,255,255,0.05)] px-3.5">
            <Search className="h-4 w-4 text-[#8c95a8]" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search runs or themes..."
              className="w-full bg-transparent text-[13.5px] text-[#f2f4f8] placeholder:text-[#7e879b] focus:outline-none"
            />
          </label>
        </div>

        <div className="hl-scroll flex-1 overflow-y-auto px-4 pb-6">
          {runsQuery.isLoading && (
            <div className="flex items-center gap-2 py-8 text-[13px] text-[#9aa4b8]">
              <Loader2 className="h-4 w-4 animate-spin" />
              <span>Loading history...</span>
            </div>
          )}

          {runsQuery.isError && (
            <p className="py-6 text-[13px] text-[#f29b88]">
              Unable to load run history from backend.
            </p>
          )}

          {!runsQuery.isLoading && filtered.length === 0 && (
            <p className="py-8 text-center text-[13.5px] text-[#8d96aa]">
              No research runs found yet.
            </p>
          )}

          <div className="flex flex-col gap-2.5">
            {filtered.map(({ run }) => (
              <button
                key={run.run_id}
                type="button"
                onClick={() => navigate(`/runs/${run.run_id}/execution`)}
                className="flex w-full flex-col gap-1 rounded-2xl border border-[rgba(162,178,235,0.14)] bg-[rgba(34,39,58,0.58)] p-3.5 text-left transition-colors hover:border-[rgba(162,178,235,0.28)] hover:bg-[rgba(44,50,74,0.72)]"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-[14px] font-medium text-[#eef1f8]">
                    {run.hackathon_theme || run.query}
                  </span>
                  <span
                    className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] ${
                      run.status === 'completed'
                        ? 'bg-[rgba(95,211,160,0.16)] text-[#5fd3a0]'
                        : run.status === 'failed'
                          ? 'bg-[rgba(242,155,136,0.18)] text-[#f29b88]'
                          : 'bg-[rgba(96,126,232,0.18)] text-[#9dbaff]'
                    }`}
                  >
                    {run.status}
                  </span>
                </div>
                <span className="truncate text-[12px] text-[#929bb0]">{run.query}</span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </main>
  );
}
