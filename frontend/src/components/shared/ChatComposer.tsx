import { ArrowUp, FlaskConical, Mic, Plus } from 'lucide-react';
import { type FormEvent, type KeyboardEvent } from 'react';

interface ChatComposerProps {
  value: string;
  onChange: (value: string) => void;
  onSubmit: (value: string) => void;
  placeholder?: string;
  showDeepResearch?: boolean;
  deepResearch?: boolean;
  onToggleDeepResearch?: () => void;
  glow?: boolean;
  onAttach?: () => void;
}

export function ChatComposer({
  value,
  onChange,
  onSubmit,
  placeholder = 'Ask anything...',
  showDeepResearch = true,
  deepResearch = true,
  onToggleDeepResearch,
  glow = false,
  onAttach,
}: ChatComposerProps) {
  const handleFormSubmit = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = value.trim();
    if (!trimmed) return;
    onSubmit(trimmed);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      const trimmed = value.trim();
      if (trimmed) onSubmit(trimmed);
    }
  };

  return (
    <form
      onSubmit={handleFormSubmit}
      className="relative z-20 px-3 pb-[max(14px,env(safe-area-inset-bottom))] pt-2"
    >
      <div className={`hl-composer-ring ${glow ? 'hl-composer-ring--glow' : ''}`}>
        <div className="hl-composer-inner flex flex-col justify-between px-3.5 pb-2.5 pt-3.5 md:min-h-[120px] md:px-4 md:pb-3 md:pt-4">
          <textarea
            rows={1}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={placeholder}
            aria-label={placeholder}
            className="min-h-[42px] w-full resize-none bg-transparent text-[15px] leading-snug text-[#f2f4f8] placeholder:text-[#7f879a] focus:outline-none md:min-h-[54px]"
          />

          <div className="mt-2 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={onAttach}
                aria-label="Attach file"
                className="flex h-8 w-8 items-center justify-center rounded-full text-[#c6cedf] transition-colors duration-150 hover:bg-[rgba(255,255,255,0.08)]"
              >
                <Plus className="h-[18px] w-[18px]" strokeWidth={1.8} />
              </button>

              {showDeepResearch && (
                <button
                  type="button"
                  onClick={onToggleDeepResearch}
                  aria-pressed={deepResearch}
                  className={`flex h-8 items-center gap-1.5 rounded-full border px-3 text-[13px] font-medium transition-colors duration-150 ${
                    deepResearch
                      ? 'border-[rgba(122,148,238,0.38)] bg-[rgba(86,110,196,0.28)] text-[#e5ebff]'
                      : 'border-[rgba(162,178,235,0.16)] bg-[rgba(255,255,255,0.05)] text-[#a8b1c4]'
                  }`}
                >
                  <FlaskConical className="h-3.5 w-3.5" strokeWidth={1.8} />
                  <span>Deep research</span>
                </button>
              )}
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                aria-label="Voice input"
                className="flex h-8 w-8 items-center justify-center rounded-full text-[#c6cedf] transition-colors duration-150 hover:bg-[rgba(255,255,255,0.08)]"
              >
                <Mic className="h-[17px] w-[17px]" strokeWidth={1.75} />
              </button>

              <button
                type="submit"
                aria-label="Send message"
                className="flex h-8 w-8 items-center justify-center rounded-[10px] bg-[#3b82f6] text-white shadow-[0_2px_12px_rgba(59,130,246,0.45)] transition-colors duration-150 hover:bg-[#2f73e8]"
              >
                <ArrowUp className="h-4 w-4" strokeWidth={2.2} />
              </button>
            </div>
          </div>
        </div>
      </div>
    </form>
  );
}
