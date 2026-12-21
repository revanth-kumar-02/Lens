import { useState, useRef, useEffect } from 'react';
import { ChevronDown, Moon } from 'lucide-react';
import type { ModelOption } from '../../features/fixtures/mockData';

interface ModelSelectorProps {
  models: ModelOption[];
  value: string;
  onChange: (id: string) => void;
}

export function ModelSelector({ models, value, onChange }: ModelSelectorProps) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const current = models.find((m) => m.id === value) ?? models[0];

  useEffect(() => {
    const handleClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, []);

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="flex h-9 items-center gap-2 rounded-full border border-[rgba(162,178,235,0.16)] bg-[rgba(255,255,255,0.06)] px-3.5 text-[14px] font-medium text-[#e9edf5] backdrop-blur-md transition-colors duration-150 hover:bg-[rgba(255,255,255,0.1)]"
        aria-haspopup="listbox"
        aria-expanded={open}
      >
        <span className="flex h-4 w-4 items-center justify-center rounded-full bg-[rgba(196,208,255,0.16)] text-[#c8d2f0]">
          <Moon className="h-2.5 w-2.5 fill-current" />
        </span>
        <span className="leading-none">{current.label}</span>
        <ChevronDown className="h-3.5 w-3.5 text-[#9ca5b8]" />
      </button>

      {open && (
        <ul
          role="listbox"
          className="absolute left-0 top-11 z-40 min-w-[168px] overflow-hidden rounded-2xl border border-[rgba(162,178,235,0.16)] bg-[#141827]/95 p-1 shadow-2xl backdrop-blur-xl"
        >
          {models.map((m) => (
            <li key={m.id}>
              <button
                type="button"
                role="option"
                aria-selected={m.id === value}
                onClick={() => {
                  onChange(m.id);
                  setOpen(false);
                }}
                className={`flex w-full items-center justify-between rounded-xl px-3 py-2 text-left text-[13px] transition-colors duration-150 ${
                  m.id === value
                    ? 'bg-[rgba(96,126,232,0.18)] text-[#f2f4f8]'
                    : 'text-[#a6aec0] hover:bg-[rgba(255,255,255,0.06)] hover:text-[#f2f4f8]'
                }`}
              >
                <span>{m.label}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
