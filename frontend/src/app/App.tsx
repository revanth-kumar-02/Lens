import { Route, Routes } from 'react-router-dom';
import { ResearchViewer } from '../features/artifacts/ResearchViewer';
import { WelcomeScreen } from '../features/assistant/WelcomeScreen';
import { ExecutionScreen } from '../features/execution/ExecutionScreen';
import { HistoryScreen } from '../features/history/HistoryScreen';
import { SavedScreen } from '../features/saved/SavedScreen';
import { SettingsScreen } from '../features/settings/SettingsScreen';

export function App() {
  return (
    <div className="hl-stage">
      <Routes>
        <Route path="/" element={<WelcomeScreen />} />
        <Route path="/runs/:runId/execution" element={<ExecutionScreen />} />
        <Route path="/runs/:runId/results" element={<ResearchViewer />} />
        <Route path="/history" element={<HistoryScreen />} />
        <Route path="/saved" element={<SavedScreen />} />
        <Route path="/settings" element={<SettingsScreen />} />
        <Route path="*" element={<WelcomeScreen />} />
      </Routes>
    </div>
  );
}
