import { lazy, Suspense } from 'react';
import { Route, Routes } from 'react-router-dom';
import { WelcomeScreen } from '../features/assistant/WelcomeScreen';

const ExecutionScreen = lazy(() =>
  import('../features/execution/ExecutionScreen').then((m) => ({ default: m.ExecutionScreen })),
);
const ResearchViewer = lazy(() =>
  import('../features/artifacts/ResearchViewer').then((m) => ({ default: m.ResearchViewer })),
);
const HistoryScreen = lazy(() =>
  import('../features/history/HistoryScreen').then((m) => ({ default: m.HistoryScreen })),
);
const SavedScreen = lazy(() =>
  import('../features/saved/SavedScreen').then((m) => ({ default: m.SavedScreen })),
);
const SettingsScreen = lazy(() =>
  import('../features/settings/SettingsScreen').then((m) => ({ default: m.SettingsScreen })),
);

function RouteFallback() {
  return (
    <main className="hl-phone hl-exec-bg items-center justify-center">
      <span className="text-[13.5px] text-[#8d96aa]">Loading...</span>
    </main>
  );
}

export function App() {
  return (
    <div className="hl-stage">
      <Suspense fallback={<RouteFallback />}>
        <Routes>
          <Route path="/" element={<WelcomeScreen />} />
          <Route path="/runs/:runId/execution" element={<ExecutionScreen />} />
          <Route path="/runs/:runId/results" element={<ResearchViewer />} />
          <Route path="/history" element={<HistoryScreen />} />
          <Route path="/saved" element={<SavedScreen />} />
          <Route path="/settings" element={<SettingsScreen />} />
          <Route path="*" element={<WelcomeScreen />} />
        </Routes>
      </Suspense>
    </div>
  );
}
