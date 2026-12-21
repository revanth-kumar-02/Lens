import { useEffect, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { motion } from 'motion/react';
import { AppHeader } from '../../components/shared/AppHeader';
import { ChatComposer } from '../../components/shared/ChatComposer';
import { hacklensApi } from '../../services/api/client';
import { SuggestedPrompt } from './SuggestedPrompt';

const HACKLENS_SUGGESTIONS = [
  'Find innovative AI-powered healthcare problem statements from Indian hackathons',
  'Discover high-impact climate & agri-tech challenges for a 36-hour hackathon',
];

export function WelcomeScreen() {
  const navigate = useNavigate();
  const [model, setModel] = useState('');
  const [prompt, setPrompt] = useState('');
  const [deepResearch, setDeepResearch] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const configQuery = useQuery({
    queryKey: ['config'],
    queryFn: ({ signal }) => hacklensApi.getConfig(signal),
  });

  const models = configQuery.data?.models ?? [{ id: 'default', label: 'Loading...' }];

  useEffect(() => {
    if (!model && configQuery.data?.models.length) {
      setModel(configQuery.data.models[0].id);
    }
  }, [model, configQuery.data]);

  const createRunMutation = useMutation({
    mutationFn: (text: string) =>
      hacklensApi.createRun({
        query: text,
        deep_research: deepResearch,
        competition_profile: 'general_india',
      }),
    onSuccess: (res) => {
      setErrorMessage(null);
      setPrompt('');
      localStorage.setItem('hacklens_last_run_id', res.run_id);
      navigate(`/runs/${res.run_id}/execution`);
    },
    onError: (err) => {
      setErrorMessage(err instanceof Error ? err.message : 'Unable to start research run.');
    },
  });

  const handleSubmit = (text: string) => {
    if (createRunMutation.isPending) return;
    setErrorMessage(null);
    createRunMutation.mutate(text);
  };

  const handleHistoryClick = () => {
    navigate('/history');
  };

  return (
    <main className="hl-phone hl-atmo-bg">
      <div className="hl-horizon" aria-hidden="true" />

      <div className="relative z-20 w-full md:px-2 md:pt-1">
        <AppHeader
          models={models}
          selectedModel={model || models[0].id}
          onModelChange={setModel}
          onHistoryClick={handleHistoryClick}
          onProfileClick={() => navigate('/settings')}
        />
      </div>

      <div className="hl-inner">
        <section className="relative z-10 flex flex-1 flex-col justify-between px-4">
          {/* Centered welcome heading positioned well above the horizon crest */}
          <div className="flex flex-1 items-start justify-center pt-[16vh] md:pt-[11vh]">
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
            {HACKLENS_SUGGESTIONS.map((item, idx) => (
              <motion.div
                key={item}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.25, delay: 0.08 + idx * 0.05, ease: [0.22, 1, 0.36, 1] }}
              >
                <SuggestedPrompt text={item} onSelect={handleSubmit} />
              </motion.div>
            ))}

            {errorMessage && (
              <p role="alert" className="text-center text-[12.5px] text-[#f29b88]">
                {errorMessage}
              </p>
            )}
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
            placeholder={createRunMutation.isPending ? 'Starting research run...' : 'Ask anything...'}
            showDeepResearch
            deepResearch={deepResearch}
            onToggleDeepResearch={() => setDeepResearch((prev) => !prev)}
          />
        </motion.div>
      </div>
    </main>
  );
}
