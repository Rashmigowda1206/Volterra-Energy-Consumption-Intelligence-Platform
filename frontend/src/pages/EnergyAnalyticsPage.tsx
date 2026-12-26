import React, { useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../api/client';
import { useAppFilters } from '../context/AppFilterContext';
import { EmptyState, KpiCard, VoltCard } from '../components/common/VoltComponents';
import { Activity, Clock, Flame, Zap } from 'lucide-react';

export const EnergyAnalyticsPage: React.FC = () => {
  const { originMode, buildingId } = useAppFilters();
  const [data, setData] = useState<any>(null);
  const [granularity, setGranularity] = useState<'daily' | 'weekly' | 'monthly' | 'yearly'>('daily');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      try {
        const params = new URLSearchParams({ origin_type: originMode });
        if (buildingId !== null) params.set('building_id', String(buildingId));
        const res = await api.get<any>(`/api/v1/analytics/?${params.toString()}`);
        if (active) setData(res);
      } finally {
        if (active) setLoading(false);
      }
    };
    load();
    return () => {
      active = false;
    };
  }, [originMode, buildingId]);

  if (loading) return <div className="py-12 text-center text-sm text-[#94A3B8]">Aggregating energy analytics...</div>;
  if (!data?.has_data) {
    return (
      <EmptyState
        title="No Analytics Data Available"
        description="Import a historical dataset (UCI / REFIT / CSV) or generate simulated IoT readings to view consumption trends, peak-hour profiles, and appliance breakdowns."
      />
    );
  }

  const trendSeries = data[granularity] || [];
  const peak = data.peak_analysis;

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Total Analyzed Energy" value={String(data.summary.total_kwh)} unit="kWh" icon={<Zap className="h-4 w-4" />} accentColor="#8B5CF6" />
        <KpiCard label="Average Power" value={String(data.summary.average_kw)} unit="kW" icon={<Activity className="h-4 w-4" />} accentColor="#3B82F6" />
        <KpiCard label="Maximum Demand" value={String(data.summary.max_kw)} unit="kW" icon={<Flame className="h-4 w-4" />} accentColor="#F43F5E" />
        <KpiCard
          label="Weekday vs Weekend Daily Avg"
          value={`${peak.weekday_avg_daily_kwh} / ${peak.weekend_avg_daily_kwh}`}
          unit="kWh"
          icon={<Clock className="h-4 w-4" />}
          accentColor="#34D399"
        />
      </div>

      {/* Consumption Trends */}
      <VoltCard
        title="Consumption Trends Analysis"
        subtitle="Switch between daily, weekly, monthly, and yearly aggregations"
        action={
          <div className="flex gap-1 rounded-lg border border-[#252D40] bg-[#0D101B] p-1 text-xs">
            {(['daily', 'weekly', 'monthly', 'yearly'] as const).map((g) => (
              <button
                key={g}
                onClick={() => setGranularity(g)}
                className={`rounded px-2.5 py-1 capitalize ${
                  granularity === g ? 'bg-[#191F31] text-[#F8FAFC]' : 'text-[#94A3B8]'
                }`}
              >
                {g}
              </button>
            ))}
          </div>
        }
      >
        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={trendSeries}>
              <CartesianGrid strokeDasharray="3 3" stroke="#252D40" />
              <XAxis dataKey="period" stroke="#94A3B8" fontSize={11} />
              <YAxis stroke="#94A3B8" fontSize={11} />
              <Tooltip contentStyle={{ backgroundColor: '#191F31', borderColor: '#252D40', borderRadius: 8 }} />
              <Bar dataKey="kwh" name="Total kWh" fill="#3B82F6" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </VoltCard>

      {/* Peak-Hour Analysis & Morning vs Evening */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <VoltCard title="Hourly Load Curve & Peak Identification" subtitle="Average vs maximum kW by hour of day" className="xl:col-span-2">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={peak.hourly_profile}>
                <CartesianGrid strokeDasharray="3 3" stroke="#252D40" />
                <XAxis dataKey="hour" stroke="#94A3B8" fontSize={10} />
                <YAxis stroke="#94A3B8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: '#191F31', borderColor: '#252D40', borderRadius: 8 }} />
                <Line type="monotone" dataKey="avg_kw" name="Avg kW" stroke="#22D3EE" strokeWidth={2} />
                <Line type="monotone" dataKey="max_kw" name="Peak kW" stroke="#F59E0B" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </VoltCard>

        <VoltCard title="Morning vs Evening & Seasonal Breakdown" subtitle="Time-of-day and seasonal load split">
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-2">
              <div className="rounded-lg border border-[#252D40] bg-[#191F31] p-3">
                <div className="text-[#94A3B8]">Morning (06–12)</div>
                <div className="mt-1 font-display text-lg font-bold text-[#22D3EE]">{peak.morning_kwh} kWh</div>
              </div>
              <div className="rounded-lg border border-[#252D40] bg-[#191F31] p-3">
                <div className="text-[#94A3B8]">Evening (17–23)</div>
                <div className="mt-1 font-display text-lg font-bold text-[#8B5CF6]">{peak.evening_kwh} kWh</div>
              </div>
            </div>

            <div>
              <div className="mb-2 font-semibold text-[#F8FAFC]">Seasonal Totals</div>
              <div className="space-y-1.5">
                {(data.seasonal || []).map((s: any) => (
                  <div key={s.season} className="flex items-center justify-between rounded border border-[#252D40] bg-[#0D101B] px-3 py-1.5">
                    <span className="text-[#94A3B8]">{s.season}</span>
                    <span className="font-medium text-[#F8FAFC]">{s.total_kwh} kWh (avg {s.avg_kw} kW)</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </VoltCard>
      </div>

      {/* Appliance Analysis */}
      <VoltCard title="Appliance & Sub-Metering Analysis" subtitle="Breakdown across UCI sub-metering circuits, REFIT appliances, and IoT sensors">
        {data.appliances.length === 0 ? (
          <p className="py-6 text-center text-xs text-[#94A3B8]">No sub-metering or appliance-level records in current selection.</p>
        ) : (
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.appliances.slice(0, 10)} layout="vertical" margin={{ left: 40 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#252D40" />
                <XAxis type="number" stroke="#94A3B8" fontSize={11} />
                <YAxis type="category" dataKey="appliance" stroke="#94A3B8" fontSize={11} width={190} />
                <Tooltip contentStyle={{ backgroundColor: '#191F31', borderColor: '#252D40', borderRadius: 8 }} />
                <Bar dataKey="total_kwh" name="Energy (kWh)" fill="#34D399" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </VoltCard>
    </div>
  );
};
