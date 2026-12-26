import React, { useCallback, useEffect, useState } from 'react';
import { Brain, Calendar, TrendingUp } from 'lucide-react';
import { Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../api/client';
import { useAppFilters } from '../context/AppFilterContext';
import { useAuth } from '../context/AuthContext';
import { EmptyState, FeedbackBanner, KpiCard, VoltCard } from '../components/common/VoltComponents';

export const ForecastingPage: React.FC = () => {
  const { originMode, buildingId } = useAppFilters();
  const { hasPermission } = useAuth();
  const canTrain = hasPermission('forecasting:train');

  const [horizon, setHorizon] = useState<'1h' | '6h' | '24h' | '7d'>('24h');
  const [trainOrigin, setTrainOrigin] = useState<'HISTORICAL' | 'SIMULATED' | 'ALL'>('HISTORICAL');
  const [data, setData] = useState<any>(null);
  const [training, setTraining] = useState(false);
  const [msg, setMsg] = useState<{ type: 'success' | 'error' | 'info'; text: string } | null>(null);

  const loadForecast = useCallback(async () => {
    try {
      const res = await api.get<any>(`/api/v1/forecasting/predict?horizon=${horizon}&origin_type=${originMode}`);
      setData(res);
    } catch {
      // ignore
    }
  }, [horizon, originMode]);

  useEffect(() => {
    loadForecast();
  }, [loadForecast]);

  const handleTrain = async () => {
    setTraining(true);
    setMsg(null);
    try {
      const res = await api.post<any>('/api/v1/forecasting/train', {
        origin_type: trainOrigin,
        building_id: buildingId,
        horizon,
        models: ['SeasonalNaive', 'RandomForestRegressor', 'XGBRegressor', 'SARIMAX'],
      });
      if (res.status === 'failed') {
        setMsg({ type: 'error', text: res.error || 'Training failed across all models.' });
      } else {
        setMsg({
          type: 'success',
          text: `Trained forecasting suite! Champion model: ${res.champion_model} (horizon ${horizon}).`,
        });
      }
      await loadForecast();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    } finally {
      setTraining(false);
    }
  };

  const combinedChart = [
    ...(data?.historical || []).map((h: any) => ({
      label: new Date(h.timestamp).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit' }),
      actual_kwh: h.actual_kwh,
    })),
    ...(data?.forecast || []).map((f: any) => ({
      label: new Date(f.timestamp).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit' }),
      predicted_kwh: f.predicted_kwh,
      confidence_band: [f.lower_bound_kwh, f.upper_bound_kwh],
      lower_bound_kwh: f.lower_bound_kwh,
      upper_bound_kwh: f.upper_bound_kwh,
    })),
  ];

  return (
    <div className="space-y-6">
      {msg && <FeedbackBanner type={msg.type} message={msg.text} onClose={() => setMsg(null)} />}

      <VoltCard
        title="Time-Series Demand Forecasting"
        subtitle="Chronological train/test split with lag & rolling features across Seasonal Naive, Random Forest, XGBoost, and SARIMAX"
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-[#94A3B8]">Forecast Horizon:</span>
            {(['1h', '6h', '24h', '7d'] as const).map((h) => (
              <button
                key={h}
                onClick={() => setHorizon(h)}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium ${
                  horizon === h
                    ? 'border-[#8B5CF6] bg-[#8B5CF6]/20 text-[#F8FAFC]'
                    : 'border-[#252D40] bg-[#0D101B] text-[#94A3B8]'
                }`}
              >
                Next {h.toUpperCase()}
              </button>
            ))}
          </div>

          {canTrain && (
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={trainOrigin}
                onChange={(e) => setTrainOrigin(e.target.value as any)}
                className="rounded-lg border border-[#252D40] bg-[#0D101B] px-2.5 py-1.5 text-xs"
              >
                <option value="HISTORICAL">Train on Historical Dataset</option>
                <option value="SIMULATED">Train on Simulated Data</option>
                <option value="ALL">Train on Combined Series</option>
              </select>
              <button
                onClick={handleTrain}
                disabled={training}
                className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-[#8B5CF6] to-[#3B82F6] px-4 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
              >
                <Brain className="h-3.5 w-3.5" />
                {training ? 'Training Models...' : 'Train & Forecast'}
              </button>
            </div>
          )}
        </div>
      </VoltCard>

      {!data?.has_model ? (
        <EmptyState
          title="No Trained Forecasting Model"
          description={data?.message || 'Import at least 36 hourly measurements (e.g., via UCI Dataset Import) and click Train & Forecast.'}
        />
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <KpiCard
              label="Active Champion Model"
              value={data.model.model_name}
              icon={<Brain className="h-4 w-4" />}
              accentColor="#8B5CF6"
              trendNote={`RMSE: ${data.model.rmse} | Skill vs Naive: ${data.model.skill_vs_naive_pct}%`}
            />
            <KpiCard
              label="Expected Peak Demand"
              value={String(data.insights?.expected_peak_kwh ?? 'N/A')}
              unit="kWh/h"
              icon={<TrendingUp className="h-4 w-4" />}
              accentColor="#F59E0B"
              trendNote={data.insights?.expected_peak_timestamp ? new Date(data.insights.expected_peak_timestamp).toLocaleString() : ''}
            />
            <KpiCard
              label="Expected Low Demand"
              value={String(data.insights?.expected_low_kwh ?? 'N/A')}
              unit="kWh/h"
              icon={<Calendar className="h-4 w-4" />}
              accentColor="#34D399"
              trendNote={data.insights?.expected_low_timestamp ? new Date(data.insights.expected_low_timestamp).toLocaleString() : ''}
            />
            <KpiCard
              label="Forecast Trend & Total"
              value={String(data.insights?.total_predicted_kwh ?? 'N/A')}
              unit="kWh"
              icon={<TrendingUp className="h-4 w-4" />}
              accentColor="#22D3EE"
              trendNote={`Trajectory: ${(data.insights?.trend || 'stable').toUpperCase()}`}
            />
          </div>

          <VoltCard
            title={`Actual vs Predicted Energy Consumption (${horizon.toUpperCase()})`}
            subtitle="Includes 95% confidence bounds derived from chronological test residuals"
          >
            <div className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={combinedChart}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#252D40" />
                  <XAxis dataKey="label" stroke="#94A3B8" fontSize={10} />
                  <YAxis stroke="#94A3B8" fontSize={11} />
                  <Tooltip contentStyle={{ backgroundColor: '#191F31', borderColor: '#252D40', borderRadius: 8, fontSize: 12 }} />
                  <Area
                    type="monotone"
                    dataKey="upper_bound_kwh"
                    name="Upper Bound (95%)"
                    stroke="none"
                    fill="#8B5CF6"
                    fillOpacity={0.14}
                  />
                  <Line type="monotone" dataKey="actual_kwh" name="Actual (kWh)" stroke="#22D3EE" strokeWidth={2} dot={false} />
                  <Line
                    type="monotone"
                    dataKey="predicted_kwh"
                    name="Predicted (kWh)"
                    stroke="#8B5CF6"
                    strokeDasharray="5 4"
                    strokeWidth={2.5}
                    dot={false}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </VoltCard>
        </>
      )}
    </div>
  );
};
