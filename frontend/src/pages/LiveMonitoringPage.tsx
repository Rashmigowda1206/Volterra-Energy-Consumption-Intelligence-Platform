import React, { useCallback, useEffect, useState } from 'react';
import { Activity, Pause, Play, RefreshCw, Square, Zap } from 'lucide-react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type { LiveEvent } from '../types';
import { FeedbackBanner, ModeBadge, StatusPill, VoltCard } from '../components/common/VoltComponents';

export const LiveMonitoringPage: React.FC<{ latestReadings: LiveEvent[] }> = ({ latestReadings }) => {
  const { hasPermission } = useAuth();
  const canControl = hasPermission('simulator:control');

  const [simStatus, setSimStatus] = useState<any>(null);
  const [feed, setFeed] = useState<LiveEvent[]>([]);
  const [devices, setDevices] = useState<any[]>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState<number | null>(null);
  const [deviceDetail, setDeviceDetail] = useState<any>(null);
  const [categoryFilter, setCategoryFilter] = useState('');
  const [buildingFilter, setBuildingFilter] = useState('');
  const [speed, setSpeed] = useState(1.0);
  const [intervalSec, setIntervalSec] = useState(3.0);
  const [msg, setMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const loadFeed = useCallback(async () => {
    try {
      const params = new URLSearchParams({ origin_type: 'SIMULATED', limit: '80' });
      if (buildingFilter) params.set('building_id', buildingFilter);
      if (categoryFilter) params.set('category', categoryFilter);
      if (selectedDeviceId) params.set('device_id', String(selectedDeviceId));
      const [fRes, sRes] = await Promise.all([
        api.get<{ events: LiveEvent[]; devices: any[] }>(`/api/v1/dashboard/live-feed?${params.toString()}`),
        api.get<any>('/api/v1/simulator/status'),
      ]);
      setFeed(fRes.events || []);
      setDevices(fRes.devices || []);
      setSimStatus(sRes);
      setSpeed(sRes.speed_multiplier || 1.0);
      setIntervalSec(sRes.interval_seconds || 3.0);
    } catch {
      // ignore
    }
  }, [buildingFilter, categoryFilter, selectedDeviceId]);

  useEffect(() => {
    loadFeed();
  }, [loadFeed]);

  // Merge WebSocket real-time frames immediately
  useEffect(() => {
    if (latestReadings.length === 0) return;
    const latest = latestReadings[latestReadings.length - 1];
    if (selectedDeviceId && latest.device_id !== selectedDeviceId) return;
    if (buildingFilter && String(latest.building_id) !== buildingFilter) return;
    if (categoryFilter && latest.category !== categoryFilter) return;
    setFeed((prev) => [...prev.slice(-99), latest]);
  }, [latestReadings, selectedDeviceId, buildingFilter, categoryFilter]);

  const loadDeviceDetail = async (id: number) => {
    setSelectedDeviceId(id);
    try {
      const res = await api.get<any>(`/api/v1/devices/${id}`);
      setDeviceDetail(res);
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const simAction = async (action: 'start' | 'pause' | 'resume' | 'stop' | 'tick') => {
    try {
      const res = await api.post<any>(`/api/v1/simulator/${action}`);
      if (action === 'tick') {
        setSimStatus(res.simulator);
        setMsg({ type: 'success', text: `Emitted ${res.emitted_count} simulated readings (${res.simulator.transport_mode})` });
      } else {
        setSimStatus(res);
      }
      loadFeed();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const updateConfig = async () => {
    try {
      const res = await api.patch<any>('/api/v1/simulator/config', {
        speed_multiplier: speed,
        interval_seconds: intervalSec,
      });
      setSimStatus(res);
      setMsg({ type: 'success', text: 'Simulator speed & interval updated.' });
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const injectFault = async (deviceId: number, faultMode: string) => {
    try {
      await api.post('/api/v1/simulator/fault', { device_id: deviceId, fault_mode: faultMode });
      setMsg({ type: 'success', text: `Applied fault profile '${faultMode}' to device #${deviceId}` });
      loadFeed();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const chartData = feed.slice(-45).map((e) => ({
    time: new Date(e.recorded_at).toLocaleTimeString(),
    power_kw: e.power_kw,
    voltage_v: e.voltage_v,
    current_a: e.current_a,
    pf: e.power_factor,
  }));

  const uniqueBuildings = Array.from(new Map(devices.map((d) => [d.building_id, d.building_name])).entries());

  return (
    <div className="space-y-6">
      {msg && <FeedbackBanner type={msg.type} message={msg.text} onClose={() => setMsg(null)} />}

      {/* Simulation Control Bar */}
      <VoltCard
        title="IoT Simulation Engine Control"
        subtitle="Generates realistic diurnal, weekday/weekend & category-specific telemetry explicitly tagged SIMULATED"
        action={<ModeBadge mode="SIMULATED" size="md" />}
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-2">
            <StatusPill status={simStatus?.state || 'stopped'} />
            <span className="text-xs text-[#94A3B8]">
              Ticks: <strong className="text-[#F8FAFC]">{simStatus?.ticks_emitted ?? 0}</strong> | Readings:{' '}
              <strong className="text-[#F8FAFC]">{simStatus?.readings_generated ?? 0}</strong> | Transport:{' '}
              <code className="text-[#22D3EE]">{simStatus?.transport_mode || 'IDLE'}</code>
            </span>
          </div>

          {canControl && (
            <div className="flex flex-wrap items-center gap-2">
              <button
                onClick={() => simAction('start')}
                className="inline-flex items-center gap-1 rounded-lg bg-[#34D399]/20 px-3 py-1.5 text-xs font-semibold text-[#34D399] hover:bg-[#34D399]/30"
              >
                <Play className="h-3.5 w-3.5" /> Start
              </button>
              <button
                onClick={() => simAction('pause')}
                className="inline-flex items-center gap-1 rounded-lg bg-[#F59E0B]/20 px-3 py-1.5 text-xs font-semibold text-[#F59E0B] hover:bg-[#F59E0B]/30"
              >
                <Pause className="h-3.5 w-3.5" /> Pause
              </button>
              <button
                onClick={() => simAction('resume')}
                className="inline-flex items-center gap-1 rounded-lg bg-[#3B82F6]/20 px-3 py-1.5 text-xs font-semibold text-[#3B82F6] hover:bg-[#3B82F6]/30"
              >
                <RefreshCw className="h-3.5 w-3.5" /> Resume
              </button>
              <button
                onClick={() => simAction('stop')}
                className="inline-flex items-center gap-1 rounded-lg bg-[#F43F5E]/20 px-3 py-1.5 text-xs font-semibold text-[#F43F5E] hover:bg-[#F43F5E]/30"
              >
                <Square className="h-3.5 w-3.5" /> Stop
              </button>
              <button
                onClick={() => simAction('tick')}
                className="inline-flex items-center gap-1 rounded-lg border border-[#252D40] bg-[#191F31] px-3 py-1.5 text-xs font-semibold text-[#F8FAFC] hover:border-[#3B82F6]"
              >
                <Zap className="h-3.5 w-3.5 text-[#22D3EE]" /> Emit 1 Tick
              </button>
            </div>
          )}
        </div>

        <div className="mt-4 flex flex-wrap items-end gap-4 border-t border-[#252D40] pt-4 text-xs">
          <div>
            <label className="mb-1 block text-[#94A3B8]">Speed Multiplier ({speed}x)</label>
            <input
              type="range"
              min="0.5"
              max="20"
              step="0.5"
              value={speed}
              onChange={(e) => setSpeed(Number(e.target.value))}
              className="w-36 accent-[#8B5CF6]"
            />
          </div>
          <div>
            <label className="mb-1 block text-[#94A3B8]">Interval (sec)</label>
            <input
              type="number"
              min={1}
              max={60}
              value={intervalSec}
              onChange={(e) => setIntervalSec(Number(e.target.value))}
              className="w-20 rounded border border-[#252D40] bg-[#0D101B] px-2 py-1 text-[#F8FAFC]"
            />
          </div>
          {canControl && (
            <button
              onClick={updateConfig}
              className="rounded-lg bg-[#8B5CF6] px-3 py-1.5 font-medium text-white hover:bg-[#7C3AED]"
            >
              Apply Timing
            </button>
          )}

          <div className="ml-auto flex flex-wrap gap-2">
            <select
              value={buildingFilter}
              onChange={(e) => setBuildingFilter(e.target.value)}
              className="rounded-lg border border-[#252D40] bg-[#0D101B] px-2.5 py-1.5 text-xs"
            >
              <option value="">All Buildings</option>
              {uniqueBuildings.map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </select>
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="rounded-lg border border-[#252D40] bg-[#0D101B] px-2.5 py-1.5 text-xs"
            >
              <option value="">All Categories</option>
              <option value="smart_meter">Smart Meter</option>
              <option value="industrial_meter">Industrial Meter</option>
              <option value="building_meter">Building Meter</option>
              <option value="hvac_sensor">HVAC Sensor</option>
              <option value="lighting_sensor">Lighting Sensor</option>
              <option value="appliance_sensor">Appliance Sensor</option>
            </select>
          </div>
        </div>
      </VoltCard>

      {/* Live Charts */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <VoltCard title="Real-Time Active Power (kW)" subtitle="Updates automatically via WebSocket stream">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#252D40" />
                <XAxis dataKey="time" stroke="#94A3B8" fontSize={10} />
                <YAxis stroke="#94A3B8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: '#191F31', borderColor: '#252D40', borderRadius: 8, fontSize: 12 }} />
                <Line type="monotone" dataKey="power_kw" name="Power (kW)" stroke="#22D3EE" dot={false} strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </VoltCard>

        <VoltCard title="Voltage (V) & Current (A) Telemetry" subtitle="Electrical grid stability parameters">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#252D40" />
                <XAxis dataKey="time" stroke="#94A3B8" fontSize={10} />
                <YAxis yAxisId="left" stroke="#94A3B8" fontSize={11} />
                <YAxis yAxisId="right" orientation="right" stroke="#94A3B8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: '#191F31', borderColor: '#252D40', borderRadius: 8, fontSize: 12 }} />
                <Line yAxisId="left" type="monotone" dataKey="voltage_v" name="Voltage (V)" stroke="#8B5CF6" dot={false} strokeWidth={2} />
                <Line yAxisId="right" type="monotone" dataKey="current_a" name="Current (A)" stroke="#34D399" dot={false} strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </VoltCard>
      </div>

      {/* Connected Devices + Device Inspector + Live Event Stream */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <VoltCard title="Monitored IoT Devices" subtitle="Click a device to inspect measurements or inject fault patterns">
          <div className="max-h-96 space-y-2 overflow-y-auto">
            {devices.map((d) => (
              <div
                key={d.id}
                onClick={() => loadDeviceDetail(d.id)}
                className={`cursor-pointer rounded-lg border p-3 transition-colors ${
                  selectedDeviceId === d.id
                    ? 'border-[#3B82F6] bg-[#191F31]'
                    : 'border-[#252D40] bg-[#0D101B] hover:border-[#3B82F6]/50'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <div className="text-xs font-semibold text-[#F8FAFC]">{d.device_code}</div>
                    <div className="text-[11px] text-[#94A3B8]">{d.name}</div>
                  </div>
                  <StatusPill status={d.connection_status} />
                </div>
                {canControl && d.data_origin === 'SIMULATED' && (
                  <div className="mt-2 flex flex-wrap gap-1" onClick={(e) => e.stopPropagation()}>
                    {(['none', 'spike', 'night_waste', 'offline'] as const).map((fm) => (
                      <button
                        key={fm}
                        onClick={() => injectFault(d.id, fm)}
                        className={`rounded px-2 py-0.5 text-[10px] font-medium ${
                          d.fault_mode === fm
                            ? 'bg-[#8B5CF6] text-white'
                            : 'bg-[#191F31] text-[#94A3B8] hover:text-[#F8FAFC]'
                        }`}
                      >
                        {fm === 'none' ? 'Normal' : fm.replace('_', ' ')}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </VoltCard>

        <VoltCard title="Live Event Stream" subtitle="Most recent incoming telemetry packets" className="xl:col-span-2">
          {deviceDetail && (
            <div className="mb-4 rounded-lg border border-[#3B82F6]/35 bg-[#191F31] p-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-[#F8FAFC]">
                  Inspector: {deviceDetail.device.name} ({deviceDetail.device.device_code})
                </span>
                <button onClick={() => { setSelectedDeviceId(null); setDeviceDetail(null); }} className="text-[#94A3B8] hover:text-white">
                  Clear Filter
                </button>
              </div>
              <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
                <div>Readings: <strong>{deviceDetail.summary.reading_count}</strong></div>
                <div>Total: <strong>{deviceDetail.summary.total_energy_kwh} kWh</strong></div>
                <div>Avg: <strong>{deviceDetail.summary.avg_power_w} W</strong></div>
                <div>Peak: <strong>{deviceDetail.summary.peak_power_w} W</strong></div>
              </div>
            </div>
          )}

          <div className="max-h-80 overflow-x-auto overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 bg-[#131827] text-[11px] uppercase text-[#94A3B8]">
                <tr className="border-b border-[#252D40]">
                  <th className="py-2 pr-3">Time</th>
                  <th className="py-2 pr-3">Device</th>
                  <th className="py-2 pr-3">Origin</th>
                  <th className="py-2 pr-3">Power</th>
                  <th className="py-2 pr-3">Voltage</th>
                  <th className="py-2 pr-3">Current</th>
                  <th className="py-2 pr-3">PF</th>
                  <th className="py-2">Via</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#252D40]/60">
                {feed
                  .slice()
                  .reverse()
                  .slice(0, 30)
                  .map((ev, idx) => (
                    <tr key={`${ev.device_code}-${ev.recorded_at}-${idx}`} className="hover:bg-[#191F31]/60">
                      <td className="py-2 pr-3 text-[#94A3B8]">{new Date(ev.recorded_at).toLocaleTimeString()}</td>
                      <td className="py-2 pr-3 font-medium text-[#F8FAFC]">{ev.device_code}</td>
                      <td className="py-2 pr-3">
                        <ModeBadge mode={ev.origin_type} />
                      </td>
                      <td className="py-2 pr-3 font-semibold text-[#22D3EE]">{ev.power_kw} kW</td>
                      <td className="py-2 pr-3">{ev.voltage_v} V</td>
                      <td className="py-2 pr-3">{ev.current_a} A</td>
                      <td className="py-2 pr-3">{ev.power_factor}</td>
                      <td className="py-2 text-[11px] text-[#94A3B8]">{ev.ingested_via}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </VoltCard>
      </div>
    </div>
  );
};
