import { Code2, Lightbulb } from 'lucide-react';

export interface ActivityChip {
  id: string;
  kind: 'file' | 'command';
  label: string;
  detail: string;
}

interface AgentActivityProps {
  activity: ActivityChip;
}

export function AgentActivity({ activity }: AgentActivityProps) {
  return (
    <div className="inline-flex max-w-full items-center gap-2 rounded-lg border border-[rgba(162,178,235,0.14)] bg-[rgba(255,255,255,0.06)] px-2.5 py-1 text-[12px] text-[#cfd5e3]">
      {activity.kind === 'file' ? (
        <Lightbulb className="h-3.5 w-3.5 shrink-0 text-[#c9d2e6]" strokeWidth={1.8} />
      ) : (
        <Code2 className="h-3.5 w-3.5 shrink-0 text-[#c9d2e6]" strokeWidth={1.8} />
      )}
      <span className="shrink-0 font-medium text-[#dde3f0]">{activity.label}</span>
      <code className="truncate font-[var(--hl-font-mono)] text-[11.5px] text-[#8d96aa]">
        {activity.detail}
      </code>
    </div>
  );
}
