import { ChevronLeft, History, User } from 'lucide-react';
import { ModelSelector } from './ModelSelector';
import type { ModelOption } from '../../features/fixtures/mockData';

interface AppHeaderProps {
  models: ModelOption[];
  selectedModel: string;
  onModelChange: (id: string) => void;
  showBack?: boolean;
  onBack?: () => void;
  onHistoryClick?: () => void;
  onProfileClick?: () => void;
}

export function AppHeader({
  models,
  selectedModel,
  onModelChange,
  showBack = false,
  onBack,
  onHistoryClick,
  onProfileClick,
}: AppHeaderProps) {
  return (
    <header className="relative z-20 flex h-[60px] shrink-0 items-center justify-between px-4 pt-2">
      <div className="flex items-center gap-1.5">
        {showBack && (
          <button
            type="button"
            onClick={onBack}
            aria-label="Go back"
            className="flex h-8 w-8 items-center justify-center rounded-full text-[#d7dceb] transition-colors duration-150 hover:bg-[rgba(255,255,255,0.08)]"
          >
            <ChevronLeft className="h-5 w-5" />
          </button>
        )}
        <ModelSelector models={models} value={selectedModel} onChange={onModelChange} />
      </div>

      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onHistoryClick}
          aria-label="Research history"
          className="flex h-8 w-8 items-center justify-center rounded-full text-[#c7cfdf] transition-colors duration-150 hover:bg-[rgba(255,255,255,0.08)]"
        >
          <History className="h-[18px] w-[18px]" strokeWidth={1.75} />
        </button>
        <button
          type="button"
          onClick={onProfileClick}
          aria-label="Profile"
          className="flex h-8 w-8 items-center justify-center overflow-hidden rounded-full border border-[rgba(255,255,255,0.18)] bg-gradient-to-br from-[#5a607a] to-[#2e3247] text-[#eef1f8]"
        >
          <User className="h-4 w-4" strokeWidth={1.8} />
        </button>
      </div>
    </header>
  );
}
