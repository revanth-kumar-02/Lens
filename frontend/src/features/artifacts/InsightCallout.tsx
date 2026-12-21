interface InsightCalloutProps {
  text: string;
}

export function InsightCallout({ text }: InsightCalloutProps) {
  return (
    <aside className="rounded-xl border border-[rgba(126,148,224,0.22)] bg-[rgba(38,46,74,0.48)] px-3.5 py-3 text-[12.5px] leading-[1.48] text-[#cdd5e6]">
      {text}
    </aside>
  );
}
