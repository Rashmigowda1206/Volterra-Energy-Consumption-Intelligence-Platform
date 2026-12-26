import React from 'react';
import { AlertCircle, CheckCircle2, Radio, TrendingDown, TrendingUp } from 'lucide-react';

export const ModeBadge: React.FC<{ mode: string; size?: 'sm' | 'md' }> = ({ mode, size = 'sm' }) => {
  const norm = mode.toUpperCase();
  const styles: Record<string, string> = {
    HISTORICAL: 'bg-[#8B5CF6]/15 text-[#C4B5FD] border-[#8B5CF6]/40',
    SIMULATED: 'bg-[#F59E0B]/15 text-[#FCD34D] border-[#F59E0B]/40',
    LIVE_HARDWARE: 'bg-[#34D399]/15 text-[#6EE7B7] border-[#34D399]/40',
    ALL: 'bg-[#3B82F6]/15 text-[#93C5FD] border-[#3B82F6]/40',
    COMBINED: 'bg-[#3B82F6]/15 text-[#93C5FD] border-[#3B82F6]/40',
  };
  const cls = styles[norm] || 'bg-[#191F31] text-[#94A3B8] border-[#252D40]';
  const sz = size === 'sm' ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs';
  return (
    <span className={`inline-flex items-center gap-1 rounded-md border font-medium tracking-wide ${cls} ${sz}`}>
      <Radio className="h-3 w-3" />
      {norm.replace('_', ' ')}
    </span>
  );
};

export const SeverityBadge: React.FC<{ severity: string }> = ({ severity }) => {
  const s = severity.toLowerCase();
  const map: Record<string, string> = {
    critical: 'bg-[#F43F5E]/15 text-[#FDA4AF] border-[#F43F5E]/40',
    high: 'bg-[#F59E0B]/15 text-[#FCD34D] border-[#F59E0B]/40',
    medium: 'bg-[#3B82F6]/15 text-[#93C5FD] border-[#3B82F6]/40',
    low: 'bg-[#34D399]/15 text-[#6EE7B7] border-[#34D399]/40',
  };
  return (
    <span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-semibold uppercase ${map[s] || 'bg-[#191F31] text-[#94A3B8] border-[#252D40]'}`}>
      {s}
    </span>
  );
};

export const StatusPill: React.FC<{ status: string }> = ({ status }) => {
  const s = status.toLowerCase();
  const isOk = ['connected', 'active', 'trained', 'ingested', 'resolved', 'implemented', 'success'].includes(s);
  const isWarn = ['warning', 'paused', 'acknowledged', 'in_progress', 'reachable_not_bound'].includes(s);
  const cls = isOk
    ? 'bg-[#34D399]/15 text-[#34D399] border-[#34D399]/35'
    : isWarn
      ? 'bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/35'
      : 'bg-[#F43F5E]/15 text-[#F43F5E] border-[#F43F5E]/35';

  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium capitalize ${cls}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${isOk ? 'bg-[#34D399]' : isWarn ? 'bg-[#F59E0B]' : 'bg-[#F43F5E]'}`} />
      {status.replace(/_/g, ' ')}
    </span>
  );
};

export const VoltCard: React.FC<{
  title?: string;
  subtitle?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}> = ({ title, subtitle, action, children, className = '' }) => (
  <div className={`rounded-xl border border-[#252D40] bg-[#131827] p-5 shadow-lg shadow-black/20 ${className}`}>
    {(title || action) && (
      <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
        <div>
          {title && <h3 className="font-display text-sm font-semibold tracking-tight text-[#F8FAFC]">{title}</h3>}
          {subtitle && <p className="mt-0.5 text-xs text-[#94A3B8]">{subtitle}</p>}
        </div>
        {action && <div>{action}</div>}
      </div>
    )}
    {children}
  </div>
);

export const KpiCard: React.FC<{
  label: string;
  value: string;
  unit?: string;
  icon: React.ReactNode;
  accentColor?: string;
  trendPct?: number | null;
  trendNote?: string;
}> = ({ label, value, unit, icon, accentColor = '#3B82F6', trendPct, trendNote }) => (
  <div className="flex h-full flex-col justify-between rounded-xl border border-[#252D40] bg-[#131827] p-4 shadow-lg shadow-black/20 transition-colors hover:border-[#3B82F6]/45">
    <div className="flex items-center justify-between">
      <span className="text-xs font-medium text-[#94A3B8]">{label}</span>
      <div
        className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#252D40] bg-[#191F31]"
        style={{ color: accentColor }}
      >
        {icon}
      </div>
    </div>
    <div className="mt-3 flex items-baseline gap-1.5">
      <span className="font-display text-2xl font-bold tracking-tight text-[#F8FAFC]">{value}</span>
      {unit && <span className="text-xs font-medium text-[#94A3B8]">{unit}</span>}
    </div>
    <div className="mt-2.5 flex items-center gap-1.5 text-[11px]">
      {trendPct !== undefined && trendPct !== null ? (
        <>
          {trendPct >= 0 ? (
            <TrendingUp className="h-3.5 w-3.5 text-[#F59E0B]" />
          ) : (
            <TrendingDown className="h-3.5 w-3.5 text-[#34D399]" />
          )}
          <span className={trendPct >= 0 ? 'text-[#F59E0B]' : 'text-[#34D399]'}>{trendNote}</span>
        </>
      ) : (
        <span className="text-[#94A3B8]">{trendNote || 'Measured from stored readings'}</span>
      )}
    </div>
  </div>
);

export const EmptyState: React.FC<{
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ title, description, action }) => (
  <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[#252D40] bg-[#0D101B]/60 px-6 py-12 text-center">
    <AlertCircle className="h-9 w-9 text-[#3B82F6]" />
    <h4 className="mt-3 font-display text-base font-semibold text-[#F8FAFC]">{title}</h4>
    <p className="mt-1 max-w-md text-xs leading-relaxed text-[#94A3B8]">{description}</p>
    {action && <div className="mt-4">{action}</div>}
  </div>
);

export const FeedbackBanner: React.FC<{ type: 'error' | 'success' | 'info'; message: string; onClose?: () => void }> = ({
  type,
  message,
  onClose,
}) => {
  const styles = {
    error: 'border-[#F43F5E]/40 bg-[#F43F5E]/10 text-[#FDA4AF]',
    success: 'border-[#34D399]/40 bg-[#34D399]/10 text-[#6EE7B7]',
    info: 'border-[#3B82F6]/40 bg-[#3B82F6]/10 text-[#93C5FD]',
  }[type];
  return (
    <div className={`flex items-center justify-between gap-3 rounded-lg border px-4 py-2.5 text-xs ${styles}`}>
      <div className="flex items-center gap-2">
        {type === 'success' ? <CheckCircle2 className="h-4 w-4 shrink-0" /> : <AlertCircle className="h-4 w-4 shrink-0" />}
        <span>{message}</span>
      </div>
      {onClose && (
        <button onClick={onClose} className="text-xs underline opacity-80 hover:opacity-100">
          Dismiss
        </button>
      )}
    </div>
  );
};
