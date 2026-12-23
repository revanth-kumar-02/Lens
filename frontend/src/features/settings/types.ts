export type SettingsCategoryId =
  | 'general'
  | 'models'
  | 'research'
  | 'team'
  | 'status'
  | 'data'
  | 'about';

export interface SettingsCategoryMeta {
  id: SettingsCategoryId;
  label: string;
  description: string;
}

export interface LocalPreferences {
  defaultLanding: '/' | '/history' | '/saved';
  defaultModelId: string;
  defaultProfileId: string;
  defaultDeepResearch: boolean;
  preferredDomains: string[];
  reducedMotion: boolean;
}

export const PREFS_STORAGE_KEY = 'hacklens_preferences_v1';

export const DEFAULT_PREFS: LocalPreferences = {
  defaultLanding: '/',
  defaultModelId: '',
  defaultProfileId: 'general_india',
  defaultDeepResearch: true,
  preferredDomains: [],
  reducedMotion: false,
};

export const DOMAIN_OPTIONS = [
  'Agriculture',
  'Healthcare',
  'Education',
  'Environment',
  'Cybersecurity',
  'Smart cities',
  'Rural development',
];

export function loadLocalPrefs(): LocalPreferences {
  try {
    const raw = localStorage.getItem(PREFS_STORAGE_KEY);
    if (!raw) return DEFAULT_PREFS;
    return { ...DEFAULT_PREFS, ...(JSON.parse(raw) as Partial<LocalPreferences>) };
  } catch {
    return DEFAULT_PREFS;
  }
}

export function saveLocalPrefs(next: LocalPreferences): void {
  try {
    localStorage.setItem(PREFS_STORAGE_KEY, JSON.stringify(next));
  } catch {
    // Ignore storage quota errors
  }
}
