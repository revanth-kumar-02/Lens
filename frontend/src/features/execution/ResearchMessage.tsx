import type { ReactNode } from 'react';

interface ResearchMessageProps {
  children: ReactNode;
  muted?: boolean;
}

export function ResearchMessage({ children, muted = false }: ResearchMessageProps) {
  return (
    <p
      className={`text-[13.5px] leading-[1.52] ${
        muted ? 'text-[#8e97ab]' : 'text-[#e3e7f2]'
      }`}
    >
      {children}
    </p>
  );
}
