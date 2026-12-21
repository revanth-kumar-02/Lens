import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'motion/react';
import { AppHeader } from '../../components/shared/AppHeader';
import { ChatComposer } from '../../components/shared/ChatComposer';
import { MODEL_OPTIONS, SUGGESTED_PROMPTS } from '../fixtures/mockData';
import { SuggestedPrompt } from './SuggestedPrompt';

export function WelcomeScreen() {
  const navigate = useNavigate();
  const [model, setModel] = useState(MODEL_OPTIONS[0].id);
  const [prompt, setPrompt] = useState('');
  const [deepResearch, setDeepResearch] = useState(true);

  const handleSubmit = (text: string) => {
    navigate('/runs/demo/execution', { state: { prompt: text, deepResearch, model } });
  };

  return (
    <main className="hl-phone hl-atmo-bg">
      <div className="hl-horizon" aria-hidden="true" />

      <div className="relative z-20 w-full md:px-2 md:pt-1">
        <AppHeader
          models={MODEL_OPTIONS}
          selectedModel={model}
          onModelChange={setModel}
          onHistoryClick={() => navigate('/runs/demo/execution')}
          onProfileClick={() => navigate('/runs/demo/results')}
        />
      </div>

      <div className="hl-inner">
        <section className="relative z-10 flex flex-1 flex-col justify-between px-4">
          {/* Centered welcome heading positioned comfortably above the horizon crest */}
          <div className="flex flex-1 items-center justify-center pb-16 md:pb-32">
            <motion.h1
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
              className="text-center text-[36px] font-light tracking-[-0.025em] text-[#eef1f8] md:text-[46px]"
            >
              How can I help?
            </motion.h1>
          </div>

          {/* Two horizontally elongated suggested prompt pills */}
          <div className="flex flex-col gap-2.5 pb-4 md:mx-auto md:w-full md:max-w-[615px]">
            {SUGGESTED_PROMPTS.map((item, idx) => (
              <motion.div
                key={item}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.25, delay: 0.08 + idx * 0.05, ease: [0.22, 1, 0.36, 1] }}
              >
                <SuggestedPrompt text={item} onSelect={handleSubmit} />
              </motion.div>
            ))}
          </div>
        </section>

        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.28, delay: 0.14, ease: [0.22, 1, 0.36, 1] }}
          className="md:mx-auto md:w-full md:max-w-[720px] md:pb-5"
        >
          <ChatComposer
            value={prompt}
            onChange={setPrompt}
            onSubmit={handleSubmit}
            showDeepResearch
            deepResearch={deepResearch}
            onToggleDeepResearch={() => setDeepResearch((prev) => !prev)}
          />
        </motion.div>
      </div>
    </main>
  );
}
