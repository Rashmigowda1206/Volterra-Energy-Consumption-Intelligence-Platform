import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  Cpu,
  Flame,
  Gauge,
  Play,
  TrendingUp,
  Zap,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api/client';
import { useAppFilters } from '../context/AppFilterContext';
import type { LiveEvent } from '../types';
import { EmptyState, KpiCard, ModeBadge, SeverityBadge, StatusPill, VoltCard } from '../components/common/VoltComponents';

const PIE_COLORS = ['#8B5CF6', '#3B82F6', '#22D3EE', '#34D399', '#F59E0B'];

export const OverviewPage: React.FC<{ latestReadings: LiveEvent[] }> = ({ latestReadings }) => {
  const { originMode, buildingId, dateRange } = useAppFilters();
  const [data, setData] = useState<any>(null);
  const [distTab, setDistTab] = useState<'building' | 'floor' | 'department' | 'category'>('building');
  const [loading, setLoading] = useState(true);

  const loadOverview = useCallback(async () => {
    try {
      const params = new URLSearchParams({ origin_type: originMode, date_range: dateRange });
      if (buildingId !== null) params.set('building_id', String(buildingId));
      const res = await api.get<any>(`/api/v1/dashboard/overview?${params.toString()}`);
      setData(res);
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  }, [originMode, buildingId, dateRange]);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  // Refresh KPIs gracefully when new WebSocket readings stream in
  useEffect(() => {
    if (latestReadings.length > 0 && latestReadings.length % 5 === 0) {
      loadOverview();
    }
  }, [latestReadings.length, loadOverview]);

  if (loading && !data) {
    return <div className="py-12 text-center text-sm text-[#94A3B8]">Loading Command Centre telemetry...</div>;
  }

  const kpis = data?.kpis || {
    total_kwh: 0,
    current_demand_kw: 0,
    avg_daily_kwh: 0,
    peak_demand_kw: 0,
    efficiency_score: null,
    active_devices: 0,
    total_devices: 0,
    trend_available: false,
    kwh_trend_pct: null,
    trend_note: 'No prior baseline',
  };

  const distMap: Record<string, Array<{ name: string; kwh: number }>> = {
    building: data?.distribution_by_building || [],
    floor: data?.distribution_by_floor || [],
    department: data?.distribution_by_department || [],
    category: data?.distribution_by_category || [],
  };
  const activeDist = distMap[distTab] || [];

  return (
    <div className="space-y-6">
      {/* Command Centre Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-[#252D40] bg-[#131827] px-5 py-4">
        <div>
          <div className="flex items-center gap-3">
            <h2 className="font-display text-lg font-bold tracking-wide text-[#F8FAFC]">
              VOLTERRA – ENERGY INTELLIGENCE
            </h2>
            <ModeBadge mode={originMode} size="md" />
          </div>
          <p className="mt-1 text-xs text-[#94A3B8]">Real-time energy monitoring and predictive analytics.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            to="/live"
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#3B82F6]/40 bg-[#3B82F6]/15 px-3 py-1.5 text-xs font-medium text-[#93C5FD] hover:bg-[#3B82F6]/25"
          >
            <Play className="h-3.5 w-3.5" /> IoT Simulator & Live Feed
          </Link>
          <Link
            to="/datasets"
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#8B5CF6]/40 bg-[#8B5CF6]/15 px-3 py-1.5 text-xs font-medium text-[#C4B5FD] hover:bg-[#8B5CF6]/25"
          >
            Import UCI / REFIT Data
          </Link>
        </div>
      </div>

      {/* 6 KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-6">
        <KpiCard
          label="Total Energy Consumption"
          value={kpis.total_kwh.toLocaleString(undefined, { maximumFractionDigits: 2 })}
          unit="kWh"
          icon={<Zap className="h-4 w-4" />}
          accentColor="#8B5CF6"
          trendPct={kpis.trend_available ? kpis.kwh_trend_pct : null}
          trendNote={kpis.trend_note}
        />
        <KpiCard
          label="Current Power Demand"
          value={kpis.current_demand_kw.toFixed(2)}
          unit="kW"
          icon={<Activity className="h-4 w-4" />}
          accentColor="#22D3EE"
          trendNote={latestReadings.length > 0 ? 'Live WS updating' : 'Latest stored demand'}
        />
        <KpiCard
          label="Avg Daily Consumption"
          value={kpis.avg_daily_kwh.toFixed(2)}
          unit="kWh/d"
          icon={<TrendingUp className="h-4 w-4" />}
          accentColor="#3B82F6"
          trendNote="Distinct days average"
        />
        <KpiCard
          label="Peak Power Demand"
          value={kpis.peak_demand_kw.toFixed(2)}
          unit="kW"
          icon={<Flame className="h-4 w-4" />}
          accentColor="#F59E0B"
          trendNote="Maximum observed load"
        />
        <KpiCard
          label="Energy Efficiency Score"
          value={kpis.efficiency_score !== null ? String(kpis.efficiency_score) : 'N/A'}
          unit={kpis.efficiency_score !== null ? '/ 100' : ''}
          icon={<Gauge className="h-4 w-4" />}
          accentColor="#34D399"
          trendNote={kpis.avg_power_factor ? `PF ${kpis.avg_power_factor} | Night ${kpis.night_share_pct}%` : 'Awaiting readings'}
        />
        <KpiCard
          label="Active IoT Devices"
          value={`${kpis.active_devices} / ${kpis.total_devices}`}
          icon={<Cpu className="h-4 w-4" />}
          accentColor="#34D399"
          trendNote={`${data?.device_status?.disconnected || 0} offline`}
        />
      </div>

      {!data?.has_data ? (
        <EmptyState
          title="No Energy Measurements in Selected Scope"
          description="Import the authentic UCI Household Power dataset, upload a CSV/Excel dataset, or start the IoT Simulation Engine in Live Monitoring to populate real-time analytics."
          action={
            <div className="flex gap-3">
              <Link to="/datasets" className="rounded-lg bg-[#8B5CF6] px-4 py-2 text-xs font-semibold text-white">
                Manage Datasets
              </Link>
              <Link to="/live" className="rounded-lg border border-[#252D40] bg-[#191F31] px-4 py-2 text-xs font-semibold text-[#F8FAFC]">
                Launch Simulator
              </Link>
            </div>
          }
        />
      ) : (
        <>
          {/* Row 2: Live/Historical Power Chart + Distribution */}
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
            <VoltCard
              title="Energy Consumption & Power Demand"
              subtitle="Chronological power curve (kW) across selected data mode"
              className="xl:col-span-2"
              action={
                <span className="inline-flex items-center gap-1.5 text-[11px] text-[#34D399]">
                  <span className="h-2 w-2 rounded-full bg-[#34D399]" />
                  {latestReadings.length > 0 ? 'Streaming Updates' : 'Stored Telemetry'}
                </span>
              }
            >
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={data.time_series}>
                    <defs>
                      <linearGradient id="powerGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#3B82F6" stopOpacity={0.35} />
                        <stop offset="95%" stopColor="#3B82F6" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#252D40" />
                    <XAxis dataKey="label" stroke="#94A3B8" fontSize={11} />
                    <YAxis stroke="#94A3B8" fontSize={11} />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#191F31', borderColor: '#252D40', borderRadius: 8, fontSize: 12 }}
                    />
                    <Area type="monotone" dataKey="power_kw" name="Power (kW)" stroke="#22D3EE" fill="url(#powerGrad)" strokeWidth={2} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </VoltCard>

            <VoltCard
              title="Consumption Distribution"
              subtitle="Breakdown by facility hierarchy & category"
              action={
                <div className="flex gap-1 rounded-lg border border-[#252D40] bg-[#0D101B] p-0.5 text-[10px]">
                  {(['building', 'floor', 'department', 'category'] as const).map((tab) => (
                    <button
                      key={tab}
                      onClick={() => setDistTab(tab)}
                      className={`rounded px-2 py-1 capitalize ${
                        distTab === tab ? 'bg-[#191F31] text-[#F8FAFC]' : 'text-[#94A3B8]'
                      }`}
                    >
                      {tab}
                    </button>
                  ))}
                </div>
              }
            >
              {activeDist.length === 0 ? (
                <div className="flex h-72 items-center justify-center text-xs text-[#94A3B8]">
                  No {distTab}-level tags in current slice
                </div>
              ) : (
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie data={activeDist} dataKey="kwh" nameKey="name" innerRadius={52} outerRadius={82} paddingAngle={3}>
                        {activeDist.map((_, idx) => (
                          <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip
                        contentStyle={{ backgroundColor: '#191F31', borderColor: '#252D40', borderRadius: 8, fontSize: 12 }}
                      />
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="-mt-6 space-y-1">
                    {activeDist.slice(0, 4).map((d, i) => (
                      <div key={d.name} className="flex items-center justify-between text-[11px]">
                        <span className="flex items-center gap-1.5 text-[#94A3B8]">
                          <span className="h-2 w-2 rounded-full" style={{ backgroundColor: PIE_COLORS[i % PIE_COLORS.length] }} />
                          {d.name}
                        </span>
                        <span className="font-medium text-[#F8FAFC]">{d.kwh} kWh</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </VoltCard>
          </div>

          {/* Row 3: Hourly Pattern + Peak Demand Periods + Device Health & Alerts */}
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
            <VoltCard title="Hourly Consumption Pattern" subtitle="Average & peak demand across 24 hours">
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.hourly_pattern}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#252D40" />
                    <XAxis dataKey="hour" stroke="#94A3B8" fontSize={10} />
                    <YAxis stroke="#94A3B8" fontSize={11} />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#191F31', borderColor: '#252D40', borderRadius: 8, fontSize: 12 }}
                    />
                    <Bar dataKey="avg_kw" name="Avg kW" fill="#8B5CF6" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="peak_kw" name="Peak kW" fill="#22D3EE" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </VoltCard>

            <VoltCard title="Peak Demand & Efficiency Insights" subtitle="Highest load windows & wastage indicators">
              <div className="space-y-3">
                <div className="rounded-lg border border-[#252D40] bg-[#191F31] p-3">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-[#94A3B8]">Efficiency Score</span>
                    <span className="font-display text-base font-bold text-[#34D399]">
                      {kpis.efficiency_score ?? 'N/A'} / 100
                    </span>
                  </div>
                  <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-[#090B14]">
                    <div
                      className="h-full rounded-full bg-[#34D399]"
                      style={{ width: `${Math.min(100, kpis.efficiency_score || 0)}%` }}
                    />
                  </div>
                  <div className="mt-2 flex justify-between text-[11px] text-[#94A3B8]">
                    <span>Avg PF: {kpis.avg_power_factor}</span>
                    <span>Night Share: {kpis.night_share_pct}%</span>
                  </div>
                </div>

                <div className="text-xs font-semibold text-[#F8FAFC]">Top Peak Hours</div>
                <div className="space-y-1.5">
                  {(data.peak_demand_periods || []).slice(0, 4).map((p: any) => (
                    <div
                      key={p.hour}
                      className="flex items-center justify-between rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-1.5 text-xs"
                    >
                      <span className="text-[#94A3B8]">{p.hour}</span>
                      <span className="font-medium text-[#F59E0B]">{p.peak_kw} kW peak</span>
                    </div>
                  ))}
                </div>
              </div>
            </VoltCard>

            <VoltCard
              title="Device Status & Recent Alerts"
              subtitle="Fleet connectivity & live anomalies"
              action={
                <Link to="/alerts" className="text-xs text-[#3B82F6] hover:underline">
                  Manage Alerts
                </Link>
              }
            >
              <div className="mb-3 grid grid-cols-3 gap-2 text-center">
                <div className="rounded-lg border border-[#34D399]/30 bg-[#34D399]/10 p-2">
                  <div className="font-display text-lg font-bold text-[#34D399]">{data.device_status.connected}</div>
                  <div className="text-[10px] text-[#94A3B8]">Connected</div>
                </div>
                <div className="rounded-lg border border-[#F59E0B]/30 bg-[#F59E0B]/10 p-2">
                  <div className="font-display text-lg font-bold text-[#F59E0B]">{data.device_status.warning}</div>
                  <div className="text-[10px] text-[#94A3B8]">Warning</div>
                </div>
                <div className="rounded-lg border border-[#F43F5E]/30 bg-[#F43F5E]/10 p-2">
                  <div className="font-display text-lg font-bold text-[#F43F5E]">{data.device_status.disconnected}</div>
                  <div className="text-[10px] text-[#94A3B8]">Offline</div>
                </div>
              </div>

              <div className="max-h-44 space-y-2 overflow-y-auto">
                {(data.recent_alerts || []).length === 0 ? (
                  <div className="py-6 text-center text-xs text-[#94A3B8]">No alerts triggered</div>
                ) : (
                  data.recent_alerts.slice(0, 5).map((al: any) => (
                    <div key={al.id} className="rounded-lg border border-[#252D40] bg-[#0D101B] p-2.5 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="flex items-center gap-1.5 font-medium text-[#F8FAFC]">
                          <AlertTriangle className="h-3.5 w-3.5 text-[#F59E0B]" />
                          <span className="truncate">{al.title}</span>
                        </span>
                        <SeverityBadge severity={al.severity} />
                      </div>
                      <div className="mt-1 flex items-center justify-between text-[10px] text-[#94A3B8]">
                        <span>{new Date(al.triggered_at).toLocaleTimeString()}</span>
                        <StatusPill status={al.status} />
                      </div>
                    </div>
                  ))
                )}
              </div>
            </VoltCard>
          </div>
        </>
      )}
    </div>
  );
};
