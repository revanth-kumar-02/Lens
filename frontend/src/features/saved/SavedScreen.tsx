import { ArrowLeft, ExternalLink, Trash2 } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useSavedDiscoveries } from '../../hooks/useSavedDiscoveries';

export function SavedScreen() {
  const navigate = useNavigate();
  const { items, removeSaved } = useSavedDiscoveries();

  return (
    <main className="hl-phone hl-exec-bg">
      <div className="hl-inner">
        <header className="flex h-[60px] items-center justify-between px-4 pt-2">
          <button
            type="button"
            onClick={() => navigate('/history')}
            className="flex items-center gap-2 text-[14px] text-[#dce2f0] hover:text-white"
          >
            <ArrowLeft className="h-4 w-4" />
            <span>Saved Discoveries</span>
          </button>
        </header>

        <div className="hl-scroll flex-1 overflow-y-auto px-4 pb-6 pt-2">
          {items.length === 0 ? (
            <p className="py-10 text-center text-[13.5px] text-[#8d96aa]">
              No saved problem statements yet. Bookmark discoveries from any research report.
            </p>
          ) : (
            <div className="flex flex-col gap-2.5">
              {items.map((item) => (
                <div
                  key={item.problem_id}
                  className="rounded-2xl border border-[rgba(162,178,235,0.14)] bg-[rgba(34,39,58,0.58)] p-3.5"
                >
                  <div className="flex items-start justify-between gap-2">
                    <button
                      type="button"
                      onClick={() => navigate(`/runs/${item.run_id}/results`)}
                      className="text-left text-[14px] font-medium text-[#eef1f8] hover:underline"
                    >
                      {item.title}
                    </button>
                    <button
                      type="button"
                      onClick={() => removeSaved(item.problem_id)}
                      aria-label="Remove saved discovery"
                      className="rounded-lg p-1 text-[#8f98ac] hover:bg-[rgba(255,255,255,0.08)] hover:text-[#f29b88]"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>

                  <div className="mt-2 flex flex-wrap items-center gap-2 text-[11.5px]">
                    {item.domain && (
                      <span className="rounded-full bg-[rgba(96,126,232,0.18)] px-2 py-0.5 text-[#b9ccff]">
                        {item.domain}
                      </span>
                    )}
                    {typeof item.score === 'number' && (
                      <span className="text-[#5fd3a0]">Score {item.score.toFixed(1)}</span>
                    )}
                    {item.source_url && (
                      <a
                        href={item.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-[#6aa3ff] hover:underline"
                      >
                        <ExternalLink className="h-3 w-3" />
                        Source
                      </a>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </main>
  );
}
