import { ArrowUpRight } from 'lucide-react';

interface SuggestedPromptProps {
  text: string;
  onSelect: (text: string) => void;
}

export function SuggestedPrompt({ text, onSelect }: SuggestedPromptProps) {
  return (
    <button
      type="button"
      onClick={() => onSelect(text)}
      className="flex h-[46px] w-full items-center justify-between gap-3 rounded-full border border-[rgba(162,178,235,0.14)] bg-[rgba(38,42,58,0.68)] px-4 text-left text-[13.5px] text-[#c7cfdf] backdrop-blur-md transition-colors duration-150 hover:border-[rgba(162,178,235,0.28)] hover:bg-[rgba(50,56,76,0.78)]"
    >
      <span className="truncate">{text}</span>
      <ArrowUpRight className="h-4 w-4 shrink-0 text-[#5da0ff]" strokeWidth={1.9} />
    </button>
  );
}
