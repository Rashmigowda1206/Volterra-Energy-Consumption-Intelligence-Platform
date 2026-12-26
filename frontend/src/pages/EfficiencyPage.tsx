import React, { useCallback, useEffect, useState } from 'react';
import { Lightbulb, Sparkles } from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { FeedbackBanner, KpiCard, SeverityBadge, StatusPill, VoltCard } from '../components/common/VoltComponents';

export const EfficiencyPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const canManage = hasPermission('recommendations:manage');

  const [data, setData] = useState<any>(null);
  const [running, setRunning] = useState(false);
  const [msg, setMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const loadRecs = useCallback(async () => {
    const res = await api.get<any>('/api/v1/recommendations/');
    setData(res);
  }, []);

  useEffect(() => {
    loadRecs();
  }, [loadRecs]);

  const handleGenerate = async () => {
    setRunning(true);
    try {
      const res = await api.post<any>('/api/v1/recommendations/generate');
      setMsg({
        type: 'success',
        text: `Recommendation engine completed: ${res.generated} new recommendations derived (assumed tariff $${res.tariff_assumed_per_kwh}/kWh).`,
      });
      loadRecs();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    } finally {
      setRunning(false);
    }
  };

  const updateStatus = async (id: number, status: 'in_progress' | 'implemented' | 'dismissed') => {
    try {
      await api.patch(`/api/v1/recommendations/${id}`, { status });
      loadRecs();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  return (
    <div className="space-y-6">
      {msg && <FeedbackBanner type={msg.type} message={msg.text} onClose={() => setMsg(null)} />}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <KpiCard
          label="Active Recommendations"
          value={String(data?.summary?.open_count ?? 0)}
          icon={<Lightbulb className="h-4 w-4" />}
          accentColor="#34D399"
          trendNote={`${data?.summary?.total_recommendations ?? 0} total generated`}
        />
        <KpiCard
          label="Estimated Monthly Energy Savings"
          value={String(data?.summary?.estimated_monthly_kwh_savings ?? 0)}
          unit="kWh / mo"
          icon={<Sparkles className="h-4 w-4" />}
          accentColor="#22D3EE"
          trendNote="Estimated (not guaranteed)"
        />
        <KpiCard
          label="Estimated Monthly Cost Savings"
          value={`$${data?.summary?.estimated_monthly_cost_savings ?? 0}`}
          unit="/ mo"
          icon={<Sparkles className="h-4 w-4" />}
          accentColor="#8B5CF6"
          trendNote="Based on configured tariff assumption"
        />
      </div>

      <VoltCard
        title="Energy Saving Recommendation Engine"
        subtitle={data?.summary?.disclaimer || 'Transparent estimates computed from observed load patterns and anomalies.'}
        action={
          canManage && (
            <button
              onClick={handleGenerate}
              disabled={running}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#34D399] px-4 py-2 text-xs font-semibold text-[#090B14] hover:bg-[#10B981] disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {running ? 'Analyzing Patterns...' : 'Generate Recommendations'}
            </button>
          )
        }
      >
        <div className="space-y-3">
          {(data?.items || []).map((rec: any) => (
            <div key={rec.id} className="rounded-xl border border-[#252D40] bg-[#0D101B] p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h4 className="font-display text-sm font-semibold text-[#F8FAFC]">{rec.title}</h4>
                    <SeverityBadge severity={rec.priority} />
                    <StatusPill status={rec.status} />
                  </div>
                  <p className="mt-1 text-xs text-[#94A3B8]">{rec.reason}</p>
                </div>
                <div className="text-right">
                  <div className="font-display text-base font-bold text-[#34D399]">
                    ~{rec.estimated_kwh_savings_monthly} kWh/mo (Estimated)
                  </div>
                  <div className="text-xs text-[#22D3EE]">
                    ~${rec.estimated_cost_savings_monthly}/mo @ ${rec.tariff_assumed_per_kwh}/kWh
                  </div>
                </div>
              </div>

              <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-[#252D40] pt-3 text-[11px] text-[#94A3B8]">
                <div>
                  <span className="font-semibold text-[#F8FAFC]">Scope:</span> {rec.building_name} ({rec.device_code}) |{' '}
                  <span className="font-semibold text-[#F8FAFC]">Assumptions:</span> {rec.calculation_assumptions}
                </div>
                {canManage && rec.status !== 'implemented' && (
                  <div className="flex gap-1.5">
                    <button
                      onClick={() => updateStatus(rec.id, 'in_progress')}
                      className="rounded border border-[#3B82F6]/40 bg-[#3B82F6]/15 px-2.5 py-1 text-[#93C5FD]"
                    >
                      In Progress
                    </button>
                    <button
                      onClick={() => updateStatus(rec.id, 'implemented')}
                      className="rounded border border-[#34D399]/40 bg-[#34D399]/15 px-2.5 py-1 text-[#34D399]"
                    >
                      Mark Implemented
                    </button>
                    <button
                      onClick={() => updateStatus(rec.id, 'dismissed')}
                      className="rounded border border-[#252D40] bg-[#191F31] px-2.5 py-1 text-[#94A3B8]"
                    >
                      Dismiss
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}
          {(data?.items || []).length === 0 && (
            <div className="py-8 text-center text-xs text-[#94A3B8]">
              No recommendations generated yet. Import data or run the simulator, then click Generate Recommendations.
            </div>
          )}
        </div>
      </VoltCard>
    </div>
  );
};
