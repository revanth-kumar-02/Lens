import { FileText, Globe } from 'lucide-react';

export interface ArtifactItem {
  id: string;
  kind: 'web' | 'document';
  title: string;
  subtitle: string;
  route: string;
}

interface ArtifactCardProps {
  artifact: ArtifactItem;
  onOpen: (artifact: ArtifactItem) => void;
}

export function ArtifactCard({ artifact, onOpen }: ArtifactCardProps) {
  return (
    <button
      type="button"
      onClick={() => onOpen(artifact)}
      className="flex w-full items-center gap-3.5 rounded-[16px] border border-[rgba(162,178,235,0.12)] bg-[rgba(42,47,68,0.52)] p-3 text-left transition-colors duration-150 hover:border-[rgba(162,178,235,0.24)] hover:bg-[rgba(50,56,82,0.68)]"
    >
      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[rgba(255,255,255,0.09)] text-[#d9e0ef]">
        {artifact.kind === 'web' ? (
          <Globe className="h-[19px] w-[19px]" strokeWidth={1.7} />
        ) : (
          <FileText className="h-[19px] w-[19px]" strokeWidth={1.7} />
        )}
      </span>

      <span className="min-w-0 flex-1">
        <span className="block truncate text-[13.5px] font-medium leading-snug text-[#eef1f8]">
          {artifact.title}
        </span>
        <span className="mt-0.5 block truncate text-[12px] text-[#8f98ac]">
          {artifact.subtitle}
        </span>
      </span>
    </button>
  );
}
