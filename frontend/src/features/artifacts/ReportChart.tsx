import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
} from 'recharts';
import { NARROWING_SERIES, PERFORMANCE_SERIES } from '../fixtures/mockData';

export function PerformanceLineChart() {
  return (
    <div className="flex flex-col gap-2.5">
      <div className="h-[168px] w-full rounded-xl bg-[rgba(15,18,30,0.45)] px-1 pt-2">
        <ResponsiveContainer width="100%" height={156}>
          <LineChart data={PERFORMANCE_SERIES} margin={{ top: 6, right: 6, left: 6, bottom: 4 }}>
            <CartesianGrid stroke="rgba(160,174,224,0.08)" vertical={false} />
            <Line
              type="monotone"
              dataKey="msciEm"
              stroke="#6789d4"
              strokeWidth={1.7}
              dot={false}
              isAnimationActive={false}
            />
            <Line
              type="monotone"
              dataKey="msciEafe"
              stroke="#d98d73"
              strokeWidth={1.6}
              dot={false}
              isAnimationActive={false}
            />
            <Line
              type="monotone"
              dataKey="sp500"
              stroke="#907bf0"
              strokeWidth={1.6}
              dot={false}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-[11px] text-[#aeb6c8]">
        <span className="flex items-center gap-1.5">
          <span className="inline-block h-[2px] w-2.5 rounded-full bg-[#6789d4]" />
          MSCI EM (Emerging)
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block h-[2px] w-2.5 rounded-full bg-[#d4a657]" />
          MSCI EAFE
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block h-[2px] w-2.5 rounded-full bg-[#907bf0]" />
          S&amp;P 500
        </span>
      </div>
    </div>
  );
}

export function NarrowingBarChart() {
  return (
    <div className="h-[112px] w-full">
      <ResponsiveContainer width="100%" height={112}>
        <BarChart data={NARROWING_SERIES} margin={{ top: 4, right: 0, left: 0, bottom: 0 }} barGap={0}>
          <ReferenceLine y={0} stroke="rgba(160,174,224,0.22)" />
          <Bar dataKey="cap" fill="#5fd3a0" radius={[2, 2, 0, 0]} isAnimationActive={false} />
          <Bar dataKey="equal" fill="#5f86d4" radius={[0, 0, 2, 2]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
