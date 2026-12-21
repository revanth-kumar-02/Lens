import { Disc, SquareArrowOutUpRight, X } from 'lucide-react';

interface BrowserHeaderProps {
  url: string;
  onClose: () => void;
}

export function BrowserHeader({ url, onClose }: BrowserHeaderProps) {
  return (
    <header className="relative z-20 flex h-[54px] shrink-0 items-center gap-2.5 px-3.5 pt-2">
      <div className="flex items-center gap-2 text-[#9ea7bb]">
        <button
          type="button"
          aria-label="Inspect source"
          className="flex h-7 w-7 items-center justify-center rounded-full transition-colors duration-150 hover:bg-[rgba(255,255,255,0.08)]"
        >
          <Disc className="h-[17px] w-[17px]" strokeWidth={1.75} />
        </button>
        <button
          type="button"
          aria-label="Open external link"
          className="flex h-7 w-7 items-center justify-center rounded-full transition-colors duration-150 hover:bg-[rgba(255,255,255,0.08)]"
        >
          <SquareArrowOutUpRight className="h-[15px] w-[15px]" strokeWidth={1.75} />
        </button>
      </div>

      <div className="flex h-8 flex-1 items-center justify-center rounded-full border border-[rgba(162,178,235,0.14)] bg-[rgba(255,255,255,0.07)] px-3 text-[12.5px] text-[#cfd6e6]">
        <span className="truncate">{url}</span>
      </div>

      <button
        type="button"
        onClick={onClose}
        aria-label="Close viewer"
        className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-[#b6bfd2] transition-colors duration-150 hover:bg-[rgba(255,255,255,0.08)] hover:text-white"
      >
        <X className="h-[17px] w-[17px]" strokeWidth={1.9} />
      </button>
    </header>
  );
}
