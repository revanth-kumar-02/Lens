import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Check, Star } from 'lucide-react';
import { AppHeader } from '../../components/shared/AppHeader';
import { ChatComposer } from '../../components/shared/ChatComposer';
import {
  EXECUTION_ACTIVITIES,
  EXECUTION_ARTIFACTS,
  EXECUTION_TASKS,
  MODEL_OPTIONS,
} from '../fixtures/mockData';
import { AgentActivity } from './AgentActivity';
import { ArtifactCard } from './ArtifactCard';
import { ResearchMessage } from './ResearchMessage';
import { TaskProgress } from './TaskProgress';

export function ExecutionScreen() {
  const navigate = useNavigate();
  const [model, setModel] = useState(MODEL_OPTIONS[0].id);
  const [followUp, setFollowUp] = useState('');
  const [rating, setRating] = useState(0);

  return (
    <main className="hl-phone hl-exec-bg">
      <div className="hl-inner">
        <AppHeader
          models={MODEL_OPTIONS}
          selectedModel={model}
          onModelChange={setModel}
          showBack
          onBack={() => navigate('/')}
          onHistoryClick={() => navigate('/')}
          onProfileClick={() => navigate('/runs/demo/results')}
        />

        <div className="hl-scroll relative z-10 flex-1 overflow-y-auto px-4 pb-3 pt-1">
          <div className="flex flex-col gap-3">
            <ResearchMessage muted>
              Great Narrowing in the S&amp;P 500, and international outperformance
              driven by a weaker dollar; next, I will analyze detailed index data.
            </ResearchMessage>

            <div className="flex flex-col items-start gap-2 pt-0.5">
              {EXECUTION_ACTIVITIES.map((act) => (
                <AgentActivity key={act.id} activity={act} />
              ))}
            </div>

            <div className="flex flex-col gap-0.5 pt-1">
              {EXECUTION_TASKS.map((task) => (
                <TaskProgress key={task.id} task={task} />
              ))}
            </div>

            <div className="pt-1">
              <ResearchMessage>
                I have completed the summary of key stock market trends from
                December 2025.
              </ResearchMessage>
            </div>

            <div className="flex flex-col gap-2.5 pt-0.5 md:grid md:grid-cols-2">
              {EXECUTION_ARTIFACTS.map((art) => (
                <ArtifactCard
                  key={art.id}
                  artifact={art}
                  onOpen={(item) => navigate(item.route)}
                />
              ))}
            </div>

            <div className="flex items-center gap-2 pt-2 text-[13.5px] font-medium text-[#5fd3a0]">
              <Check className="h-4 w-4" strokeWidth={2.4} />
              <span>Task completed</span>
            </div>

            <div className="flex items-center justify-between rounded-xl border border-[rgba(162,178,235,0.12)] bg-[rgba(255,255,255,0.04)] px-3.5 py-2.5">
              <span className="text-[13px] text-[#cfd6e4]">How was the results?</span>
              <div className="flex items-center gap-1" role="group" aria-label="Rate results">
                {[1, 2, 3, 4, 5].map((star) => (
                  <button
                    key={star}
                    type="button"
                    onClick={() => setRating(star)}
                    aria-label={`Rate ${star} out of 5`}
                    className="p-0.5 transition-colors duration-150"
                  >
                    <Star
                      className={`h-4 w-4 ${
                        star <= rating
                          ? 'fill-[#f0c666] text-[#f0c666]'
                          : 'fill-[#485066] text-[#485066]'
                      }`}
                    />
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>

        <ChatComposer
          value={followUp}
          onChange={setFollowUp}
          onSubmit={() => setFollowUp('')}
          showDeepResearch={false}
          glow
        />
      </div>
    </main>
  );
}
