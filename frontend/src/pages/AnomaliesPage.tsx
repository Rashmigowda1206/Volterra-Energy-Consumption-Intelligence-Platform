import React, { useCallback, useEffect, useState } from 'react';
import { ShieldAlert, Sparkles } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../api/client';
import { useAppFilters } from '../context/AppFilterContext';
import { useAuth } from '../context/AuthContext';
import { FeedbackBanner, ModeBadge, SeverityBadge, StatusPill, VoltCard } from '../components/common/VoltComponents';

const SEV_COLORS: Record<string, string> = {
  low: '#34D399',
  medium: '#3B82F6',
  high: '#F59E0B',
  critical: '#F43F5E',
};

export const AnomaliesPage: React.FC = () => {
  const { originMode, buildingId } = useAppFilters();
  const { hasPermission } = useAuth();
  const canManage = hasPermission('anomalies:manage');

  const [data, setData] = useState<any>(null);
  const [scanning, setScanning] = useState(false);
  const [msg, setMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const loadAnomalies = useCallback(async () => {
    const params = new URLSearchParams({ origin_type: originMode });
    if (buildingId !== null) params.set('building_id', String(buildingId));
    const res = await api.get<any>(`/api/v1/anomalies/?${params.toString()}`);
    setData(res);
  }, [originMode, buildingId]);

  useEffect(() => {
    loadAnomalies();
  }, [loadAnomalies]);

  const runScan = async () => {
    setScanning(true);
    try {
      const res = await api.post<any>('/api/v1/anomalies/detect', {
        origin_type: originMode,
        building_id: buildingId,
        limit_points: 3000,
      });
      setMsg({
        type: 'success',
        text: `Scanned ${res.scanned_readings} readings; flagged ${res.anomalies_created} evidence-backed anomalies.`,
      });
      loadAnomalies();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    } finally {
      setScanning(false);
    }
  };

  const updateStatus = async (id: number, status: 'acknowledged' | 'resolved') => {
    try {
      await api.patch(`/api/v1/anomalies/${id}`, { status });
      loadAnomalies();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  return (
    <div className="space-y-6">
      {msg && <FeedbackBanner type={msg.type} message={msg.text} onClose={() => setMsg(null)} />}

      <VoltCard
        title="Anomaly Detection & Energy Wastage Intelligence"
        subtitle="Combines Isolation Forest, rolling-window Z-scores, statistical thresholds, and inactive-nighttime baselines"
        action={
          canManage && (
            <button
              onClick={runScan}
              disabled={scanning}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#8B5CF6] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#7C3AED] disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {scanning ? 'Running Scan...' : 'Run Isolation Forest Scan'}
            </button>
          )
        }
      >
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-lg border border-[#252D40] bg-[#0D101B] p-3">
            <div className="text-xs text-[#94A3B8]">Total Detected</div>
            <div className="font-display text-2xl font-bold text-[#F8FAFC]">{data?.summary?.total ?? 0}</div>
          </div>
          <div className="rounded-lg border border-[#252D40] bg-[#0D101B] p-3">
            <div className="text-xs text-[#94A3B8]">Open</div>
            <div className="font-display text-2xl font-bold text-[#F43F5E]">{data?.summary?.open ?? 0}</div>
          </div>
          <div className="rounded-lg border border-[#252D40] bg-[#0D101B] p-3">
            <div className="text-xs text-[#94A3B8]">Acknowledged</div>
            <div className="font-display text-2xl font-bold text-[#F59E0B]">{data?.summary?.acknowledged ?? 0}</div>
          </div>
          <div className="rounded-lg border border-[#252D40] bg-[#0D101B] p-3">
            <div className="text-xs text-[#94A3B8]">Resolved</div>
            <div className="font-display text-2xl font-bold text-[#34D399]">{data?.summary?.resolved ?? 0}</div>
          </div>
        </div>
      </VoltCard>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <VoltCard title="Anomaly Trends" subtitle="Hourly event frequency">
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.trends || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#252D40" />
                <XAxis dataKey="period" stroke="#94A3B8" fontSize={10} />
                <YAxis stroke="#94A3B8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: '#191F31', borderColor: '#252D40', borderRadius: 8 }} />
                <Bar dataKey="count" name="Anomalies" fill="#F43F5E" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </VoltCard>

        <VoltCard title="Severity Distribution" subtitle="Breakdown by criticality">
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={data?.severity_distribution || []} dataKey="count" nameKey="severity" innerRadius={40} outerRadius={70}>
                  {(data?.severity_distribution || []).map((entry: any) => (
                    <Cell key={entry.severity} fill={SEV_COLORS[entry.severity] || '#3B82F6'} />
                  ))}
                </Pie>
                <Tooltip contentStyle={{ backgroundColor: '#191F31', borderColor: '#252D40', borderRadius: 8 }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </VoltCard>

        <VoltCard title="Most Affected Devices & Buildings" subtitle="Highest anomaly counts">
          <div className="space-y-2 text-xs">
            <div className="font-semibold text-[#94A3B8]">Top Devices</div>
            {(data?.most_affected_devices || []).slice(0, 4).map((d: any) => (
              <div key={d.device} className="flex justify-between rounded bg-[#0D101B] px-3 py-1.5">
                <span>{d.device}</span>
                <span className="font-semibold text-[#F59E0B]">{d.count}</span>
              </div>
            ))}
            <div className="pt-2 font-semibold text-[#94A3B8]">Top Buildings</div>
            {(data?.most_affected_buildings || []).slice(0, 3).map((b: any) => (
              <div key={b.building} className="flex justify-between rounded bg-[#0D101B] px-3 py-1.5">
                <span>{b.building}</span>
                <span className="font-semibold text-[#22D3EE]">{b.count}</span>
              </div>
            ))}
          </div>
        </VoltCard>
      </div>

      <VoltCard title="Detected Anomalies Log" subtitle="Includes observed vs baseline values and statistical explanation">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#252D40] text-[11px] uppercase text-[#94A3B8]">
              <tr>
                <th className="py-2 pr-3">Code</th>
                <th className="py-2 pr-3">Device / Building</th>
                <th className="py-2 pr-3">Origin</th>
                <th className="py-2 pr-3">Observed vs Expected</th>
                <th className="py-2 pr-3">Method</th>
                <th className="py-2 pr-3">Severity</th>
                <th className="py-2 pr-3">Explanation</th>
                <th className="py-2 pr-3">Status</th>
                {canManage && <th className="py-2">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#252D40]/60">
              {(data?.items || []).map((a: any) => (
                <tr key={a.id} className="hover:bg-[#191F31]/50">
                  <td className="py-2.5 pr-3 font-mono text-[#22D3EE]">{a.anomaly_code}</td>
                  <td className="py-2.5 pr-3">
                    <div className="font-medium text-[#F8FAFC]">{a.device_code}</div>
                    <div className="text-[11px] text-[#94A3B8]">{a.building_name}</div>
                  </td>
                  <td className="py-2.5 pr-3"><ModeBadge mode={a.origin_type} /></td>
                  <td className="py-2.5 pr-3">
                    <span className="font-semibold text-[#F43F5E]">{a.observed_value} kW</span>{' '}
                    <span className="text-[#94A3B8]">/ {a.expected_value} kW (+{a.deviation_pct}%)</span>
                  </td>
                  <td className="py-2.5 pr-3 text-[#94A3B8]">{a.detection_method.replace(/_/g, ' ')}</td>
                  <td className="py-2.5 pr-3"><SeverityBadge severity={a.severity} /></td>
                  <td className="max-w-xs py-2.5 pr-3 text-[#94A3B8]">{a.explanation}</td>
                  <td className="py-2.5 pr-3"><StatusPill status={a.status} /></td>
                  {canManage && (
                    <td className="py-2.5">
                      <div className="flex gap-1">
                        {a.status === 'open' && (
                          <button
                            onClick={() => updateStatus(a.id, 'acknowledged')}
                            className="rounded bg-[#F59E0B]/20 px-2 py-1 text-[10px] font-medium text-[#F59E0B]"
                          >
                            Ack
                          </button>
                        )}
                        {a.status !== 'resolved' && (
                          <button
                            onClick={() => updateStatus(a.id, 'resolved')}
                            className="rounded bg-[#34D399]/20 px-2 py-1 text-[10px] font-medium text-[#34D399]"
                          >
                            Resolve
                          </button>
                        )}
                      </div>
                    </td>
                  )}
                </tr>
              ))}
              {(data?.items || []).length === 0 && (
                <tr>
                  <td colSpan={9} className="py-8 text-center text-[#94A3B8]">
                    <ShieldAlert className="mx-auto mb-2 h-6 w-6 text-[#34D399]" />
                    No anomalies recorded for the current filter.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </VoltCard>
    </div>
  );
};
