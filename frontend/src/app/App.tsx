import { Route, Routes } from 'react-router-dom';
import { ResearchViewer } from '../features/artifacts/ResearchViewer';
import { WelcomeScreen } from '../features/assistant/WelcomeScreen';
import { ExecutionScreen } from '../features/execution/ExecutionScreen';

export function App() {
  return (
    <div className="hl-stage">
      <Routes>
        <Route path="/" element={<WelcomeScreen />} />
        <Route path="/runs/:runId/execution" element={<ExecutionScreen />} />
        <Route path="/runs/:runId/results" element={<ResearchViewer />} />
        <Route path="*" element={<WelcomeScreen />} />
      </Routes>
    </div>
  );
}
