import { useState } from 'react';
import { CheckCheck, ChevronDown } from 'lucide-react';

export interface TaskRowItem {
  id: string;
  title: string;
  completed: boolean;
  details: string;
}

interface TaskProgressProps {
  task: TaskRowItem;
}

export function TaskProgress({ task }: TaskProgressProps) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="w-full">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        aria-expanded={expanded}
        className="flex w-full items-center justify-between gap-2 py-1.5 text-left transition-colors duration-150 hover:text-white"
      >
        <span className="flex min-w-0 items-center gap-2.5">
          <CheckCheck
            className={`h-4 w-4 shrink-0 ${
              task.completed ? 'text-[#5fd3a0]' : 'text-[#6c758a]'
            }`}
            strokeWidth={1.85}
          />
          <span className="truncate text-[13.5px] text-[#e1e6f0]">{task.title}</span>
        </span>
        <ChevronDown
          className={`h-4 w-4 shrink-0 text-[#8f98ac] transition-transform duration-150 ${
            expanded ? 'rotate-180' : ''
          }`}
        />
      </button>

      {expanded && (
        <p className="pb-2 pl-6.5 pr-4 text-[12.5px] leading-relaxed text-[#929bb0]">
          {task.details}
        </p>
      )}
    </div>
  );
}
