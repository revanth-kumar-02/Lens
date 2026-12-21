import { useNavigate } from 'react-router-dom';
import { BrowserHeader } from './BrowserHeader';
import { InsightCallout } from './InsightCallout';
import { NarrowingBarChart, PerformanceLineChart } from './ReportChart';

export function ResearchViewer() {
  const navigate = useNavigate();

  return (
    <main className="hl-phone hl-viewer-bg">
      <div className="hl-inner hl-inner--wide">
        <BrowserHeader
          url="f74qhe.clair.site"
          onClose={() => navigate('/runs/demo/execution')}
        />

        <article className="hl-scroll flex-1 overflow-y-auto px-4 pb-6 pt-3">
          <h1 className="text-[22px] font-semibold leading-[1.24] tracking-[-0.02em] text-[#f2f4f8] md:text-[30px]">
            Stock Market Trends:
            <br />
            December 2025 Review
          </h1>

          <section className="mt-5">
            <h2 className="mb-2.5 text-[14px] font-medium text-[#d8dfed]">
              Global Equity Performance Comparison (2025)
            </h2>
            <PerformanceLineChart />
          </section>

          <section className="mt-6">
            <h2 className="mb-2.5 text-[14px] font-medium text-[#d8dfed]">
              S&amp;P500 Great Narrowing
            </h2>

            <div className="grid grid-cols-[1.4fr_1fr] items-center gap-3 md:gap-5">
              <NarrowingBarChart />

              <div className="flex flex-col gap-2">
                <div className="rounded-xl border border-[rgba(162,178,235,0.12)] bg-[rgba(38,44,64,0.62)] px-3 py-2">
                  <div className="flex items-center gap-1.5 text-[11px] text-[#a7b0c4]">
                    <span className="inline-block h-[2px] w-2 rounded-full bg-[#5fd3a0]" />
                    Cap-weighted
                  </div>
                  <div className="mt-0.5 text-[15px] font-semibold text-[#f2f4f8]">58%</div>
                </div>

                <div className="rounded-xl border border-[rgba(162,178,235,0.12)] bg-[rgba(38,44,64,0.62)] px-3 py-2">
                  <div className="flex items-center gap-1.5 text-[11px] text-[#a7b0c4]">
                    <span className="inline-block h-[2px] w-2 rounded-full bg-[#5f86d4]" />
                    Equal weight
                  </div>
                  <div className="mt-0.5 text-[15px] font-semibold text-[#f2f4f8]">24%</div>
                </div>
              </div>
            </div>
          </section>

          <p className="mt-4 text-[12.5px] leading-[1.52] text-[#a9b2c5] md:text-[14px]">
            The S&amp;P 500 (cap-weighted) outperformed the S&amp;P Equal Weight Index
            by 6.5% in 2025, contributing to a total 3Y outperformance gap of 34%
            (2023-2025).
          </p>

          <div className="mt-4">
            <InsightCallout text="This gap is nearing historical extremes, market structure highly dependent on a few large players" />
          </div>
        </article>
      </div>
    </main>
  );
}
