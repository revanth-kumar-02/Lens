import { type ReactNode } from 'react';
import { Check, AlertCircle } from 'lucide-react';

export function SettingsCategoryHeader({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="mb-5 flex items-start justify-between gap-4 border-b border-[rgba(162,178,235,0.12)] pb-4">
      <div>
        <h2 className="text-[19px] font-medium tracking-[-0.01em] text-[#eef1f8]">{title}</h2>
        <p className="mt-1 text-[13px] leading-relaxed text-[#929bb0]">{description}</p>
      </div>
      {action}
    </div>
  );
}

export function SettingsCard({
  title,
  description,
  children,
}: {
  title?: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <section className="rounded-2xl border border-[rgba(162,178,235,0.13)] bg-[rgba(18,22,38,0.68)] p-4 md:p-5">
      {(title || description) && (
        <div className="mb-3.5">
          {title && <h3 className="text-[14px] font-medium text-[#e8ecf6]">{title}</h3>}
          {description && <p className="mt-0.5 text-[12.5px] text-[#8d96aa]">{description}</p>}
        </div>
      )}
      {children}
    </section>
  );
}

export function SettingsRow({
  label,
  description,
  control,
}: {
  label: string;
  description?: string;
  control: ReactNode;
}) {
  return (
    <div className="flex flex-col justify-between gap-2.5 py-3 first:pt-0 last:pb-0 sm:flex-row sm:items-center">
      <div className="min-w-0">
        <div className="text-[13.5px] text-[#e6ebf5]">{label}</div>
        {description && <div className="mt-0.5 text-[12px] text-[#8d96aa]">{description}</div>}
      </div>
      <div className="shrink-0">{control}</div>
    </div>
  );
}

export function ProviderStatus({
  name,
  connected,
  detail,
}: {
  name: string;
  connected: boolean;
  detail?: string;
}) {
  return (
    <div className="flex items-center justify-between gap-3 py-2.5 first:pt-0 last:pb-0">
      <div className="min-w-0">
        <div className="text-[13.5px] font-medium text-[#e8ecf6]">{name}</div>
        {detail && <div className="truncate text-[12px] text-[#8e97ab]">{detail}</div>}
      </div>
      <span
        className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11.5px] font-medium ${
          connected
            ? 'bg-[rgba(95,211,160,0.14)] text-[#5fd3a0]'
            : 'bg-[rgba(242,155,136,0.14)] text-[#f29b88]'
        }`}
      >
        <span
          className={`h-1.5 w-1.5 rounded-full ${
            connected ? 'bg-[#5fd3a0]' : 'bg-[#f29b88]'
          }`}
        />
        {connected ? 'Connected' : 'Not configured'}
      </span>
    </div>
  );
}

export function SaveIndicator({
  saved,
  error,
}: {
  saved?: boolean;
  error?: string | null;
}) {
  if (error) {
    return (
      <span role="alert" className="inline-flex items-center gap-1.5 text-[12.5px] text-[#f29b88]">
        <AlertCircle className="h-3.5 w-3.5 shrink-0" />
        <span>{error}</span>
      </span>
    );
  }
  if (saved) {
    return (
      <span className="inline-flex items-center gap-1 text-[12.5px] text-[#5fd3a0]">
        <Check className="h-3.5 w-3.5" />
        <span>Saved</span>
      </span>
    );
  }
  return null;
}

export function ConfirmationDialog({
  open,
  title,
  description,
  confirmLabel = 'Confirm',
  onCancel,
  onConfirm,
}: {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  if (!open) return null;
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-dialog-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 px-4 backdrop-blur-sm"
    >
      <div className="w-full max-w-[380px] rounded-2xl border border-[rgba(162,178,235,0.2)] bg-[#101424] p-5 shadow-2xl">
        <h3 id="confirm-dialog-title" className="text-[16px] font-medium text-[#f2f4f8]">
          {title}
        </h3>
        <p className="mt-2 text-[13px] leading-relaxed text-[#9ca5b9]">{description}</p>
        <div className="mt-5 flex justify-end gap-2.5">
          <button
            type="button"
            onClick={onCancel}
            className="h-9 rounded-xl border border-[rgba(162,178,235,0.18)] px-3.5 text-[13px] text-[#d5dced] hover:bg-[rgba(255,255,255,0.06)]"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className="h-9 rounded-xl bg-[#d9534f] px-3.5 text-[13px] font-medium text-white hover:bg-[#c64541]"
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
