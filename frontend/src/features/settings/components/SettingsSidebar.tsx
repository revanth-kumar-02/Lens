import {
  Activity,
  ChevronRight,
  Cpu,
  Database,
  Info,
  SlidersHorizontal,
  Sparkles,
  Users,
} from 'lucide-react';
import type { SettingsCategoryId, SettingsCategoryMeta } from '../types';

export const SETTINGS_CATEGORIES: SettingsCategoryMeta[] = [
  { id: 'general', label: 'General', description: 'Startup route and interface preferences' },
  { id: 'models', label: 'AI & Models', description: 'Available providers and default model' },
  { id: 'research', label: 'Research Preferences', description: 'Profiles, depth, and domain focus' },
  { id: 'team', label: 'Team Profile', description: 'Name and skills for feasibility scoring' },
  { id: 'status', label: 'System Status', description: 'Live backend connectivity and metrics' },
  { id: 'data', label: 'Data & Storage', description: 'Local discoveries and retention details' },
  { id: 'about', label: 'About HackLens', description: 'Version, stack, and project info' },
];

const ICONS: Record<SettingsCategoryId, typeof SlidersHorizontal> = {
  general: SlidersHorizontal,
  models: Cpu,
  research: Sparkles,
  team: Users,
  status: Activity,
  data: Database,
  about: Info,
};

export function SettingsSidebar({
  active,
  onSelect,
  mobileList = false,
}: {
  active: SettingsCategoryId;
  onSelect: (id: SettingsCategoryId) => void;
  mobileList?: boolean;
}) {
  return (
    <nav aria-label="Settings categories" className="flex flex-col gap-1">
      {SETTINGS_CATEGORIES.map((cat) => {
        const Icon = ICONS[cat.id];
        const selected = cat.id === active;
        return (
          <button
            key={cat.id}
            type="button"
            onClick={() => onSelect(cat.id)}
            aria-current={selected && !mobileList ? 'page' : undefined}
            className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left transition-colors ${
              mobileList
                ? 'border border-[rgba(162,178,235,0.12)] bg-[rgba(18,22,38,0.62)] py-3.5 hover:border-[rgba(162,178,235,0.24)]'
                : selected
                  ? 'bg-[rgba(59,130,246,0.16)] text-[#eef2ff]'
                  : 'text-[#a3acc0] hover:bg-[rgba(255,255,255,0.05)] hover:text-[#e6ebf5]'
            }`}
          >
            <Icon
              className={`h-4 w-4 shrink-0 ${
                selected && !mobileList ? 'text-[#6ba2ff]' : 'text-[#8e98ad]'
              }`}
              strokeWidth={1.8}
            />
            <span className="min-w-0 flex-1">
              <span className="block truncate text-[13.5px] font-medium">{cat.label}</span>
              {mobileList && (
                <span className="mt-0.5 block truncate text-[12px] text-[#8d96aa]">
                  {cat.description}
                </span>
              )}
            </span>
            {mobileList && <ChevronRight className="h-4 w-4 shrink-0 text-[#727c92]" />}
          </button>
        );
      })}
    </nav>
  );
}
