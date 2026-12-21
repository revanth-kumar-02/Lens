import { useEffect, useState } from 'react';

export interface SavedDiscovery {
  problem_id: string;
  run_id: string;
  title: string;
  domain?: string;
  source_url?: string;
  score?: number;
  saved_at: string;
}

const STORAGE_KEY = 'hacklens_saved_discoveries';

function readSaved(): SavedDiscovery[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    return Array.isArray(parsed) ? (parsed as SavedDiscovery[]) : [];
  } catch {
    return [];
  }
}

export function useSavedDiscoveries() {
  const [items, setItems] = useState<SavedDiscovery[]>(() => readSaved());

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
    } catch {
      // Ignore storage quota errors
    }
  }, [items]);

  const isSaved = (problemId: string) => items.some((i) => i.problem_id === problemId);

  const toggleSave = (item: Omit<SavedDiscovery, 'saved_at'>) => {
    setItems((prev) => {
      if (prev.some((i) => i.problem_id === item.problem_id)) {
        return prev.filter((i) => i.problem_id !== item.problem_id);
      }
      return [{ ...item, saved_at: new Date().toISOString() }, ...prev];
    });
  };

  const removeSaved = (problemId: string) => {
    setItems((prev) => prev.filter((i) => i.problem_id !== problemId));
  };

  return { items, isSaved, toggleSave, removeSaved };
}
