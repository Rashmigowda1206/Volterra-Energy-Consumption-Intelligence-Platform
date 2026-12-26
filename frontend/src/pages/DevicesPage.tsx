import React, { useCallback, useEffect, useState } from 'react';
import { Building2, Cpu, Layers, Plus, Trash2 } from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type { DeviceItem } from '../types';
import { FeedbackBanner, ModeBadge, StatusPill, VoltCard } from '../components/common/VoltComponents';

export const DevicesPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const canWrite = hasPermission('devices:write');

  const [hierarchy, setHierarchy] = useState<any[]>([]);
  const [devices, setDevices] = useState<DeviceItem[]>([]);
  const [selectedDetail, setSelectedDetail] = useState<any>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [msg, setMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const [form, setForm] = useState({
    device_code: '',
    name: '',
    category: 'smart_meter',
    data_origin: 'SIMULATED',
    building_id: 1,
    nominal_voltage_v: 230,
    rated_power_w: 3500,
    sampling_interval_sec: 3,
  });

  const loadData = useCallback(async () => {
    const [hRes, dRes] = await Promise.all([
      api.get<{ organizations: any[] }>('/api/v1/devices/hierarchy'),
      api.get<DeviceItem[]>('/api/v1/devices/'),
    ]);
    setHierarchy(hRes.organizations || []);
    setDevices(dRes || []);
    const firstBuilding = hRes.organizations?.[0]?.buildings?.[0]?.id;
    if (firstBuilding) setForm((f) => ({ ...f, building_id: f.building_id || firstBuilding }));
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post('/api/v1/devices/', form);
      setMsg({ type: 'success', text: `Device ${form.device_code} added to fleet.` });
      setShowAdd(false);
      setForm({ ...form, device_code: '', name: '' });
      loadData();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const handleDelete = async (id: number, code: string) => {
    try {
      await api.delete(`/api/v1/devices/${id}`);
      setMsg({ type: 'success', text: `Removed device ${code}` });
      if (selectedDetail?.device?.id === id) setSelectedDetail(null);
      loadData();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const inspectDevice = async (id: number) => {
    const res = await api.get<any>(`/api/v1/devices/${id}`);
    setSelectedDetail(res);
  };

  const allBuildings = hierarchy.flatMap((o) => o.buildings || []);

  return (
    <div className="space-y-6">
      {msg && <FeedbackBanner type={msg.type} message={msg.text} onClose={() => setMsg(null)} />}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-display text-base font-semibold text-[#F8FAFC]">IoT Fleet & Spatial Hierarchy</h2>
          <p className="text-xs text-[#94A3B8]">Organization → Building → Floor → Department → Device</p>
        </div>
        {canWrite && (
          <button
            onClick={() => setShowAdd(!showAdd)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#3B82F6] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#2563EB]"
          >
            <Plus className="h-4 w-4" /> Add IoT Device
          </button>
        )}
      </div>

      {showAdd && canWrite && (
        <VoltCard title="Register New Device">
          <form onSubmit={handleCreate} className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
            <input
              required
              placeholder="Device Code (e.g., SIM-MTR-099)"
              value={form.device_code}
              onChange={(e) => setForm({ ...form, device_code: e.target.value })}
              className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-2 text-[#F8FAFC]"
            />
            <input
              required
              placeholder="Device Name"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-2 text-[#F8FAFC]"
            />
            <select
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
              className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-2 text-[#F8FAFC]"
            >
              <option value="smart_meter">Smart Electricity Meter</option>
              <option value="industrial_meter">Industrial Power Meter</option>
              <option value="building_meter">Building Energy Meter</option>
              <option value="hvac_sensor">HVAC Monitoring Sensor</option>
              <option value="lighting_sensor">Lighting Monitoring Sensor</option>
              <option value="appliance_sensor">Appliance Monitoring Sensor</option>
            </select>
            <select
              value={form.building_id}
              onChange={(e) => setForm({ ...form, building_id: Number(e.target.value) })}
              className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-2 text-[#F8FAFC]"
            >
              {allBuildings.map((b: any) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
            <select
              value={form.data_origin}
              onChange={(e) => setForm({ ...form, data_origin: e.target.value })}
              className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-2 text-[#F8FAFC]"
            >
              <option value="SIMULATED">SIMULATED</option>
              <option value="LIVE_HARDWARE">LIVE HARDWARE</option>
            </select>
            <input
              type="number"
              value={form.nominal_voltage_v}
              onChange={(e) => setForm({ ...form, nominal_voltage_v: Number(e.target.value) })}
              placeholder="Voltage (V)"
              className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-2 text-[#F8FAFC]"
            />
            <input
              type="number"
              value={form.rated_power_w}
              onChange={(e) => setForm({ ...form, rated_power_w: Number(e.target.value) })}
              placeholder="Rated Power (W)"
              className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-2 text-[#F8FAFC]"
            />
            <button type="submit" className="rounded-lg bg-[#34D399] px-4 py-2 font-semibold text-[#090B14]">
              Save Device
            </button>
          </form>
        </VoltCard>
      )}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        {/* Spatial Hierarchy Tree */}
        <VoltCard title="Facility Hierarchy" subtitle="Click any device to inspect">
          <div className="max-h-[32rem] space-y-3 overflow-y-auto text-xs">
            {hierarchy.map((org) => (
              <div key={org.id} className="space-y-2">
                <div className="font-semibold text-[#22D3EE]">{org.name} ({org.code})</div>
                {org.buildings.map((b: any) => (
                  <div key={b.id} className="ml-2 rounded-lg border border-[#252D40] bg-[#0D101B] p-2.5">
                    <div className="flex items-center gap-1.5 font-medium text-[#F8FAFC]">
                      <Building2 className="h-3.5 w-3.5 text-[#8B5CF6]" /> {b.name}
                    </div>
                    {b.floors.map((f: any) => (
                      <div key={f.id} className="ml-3 mt-2 border-l border-[#252D40] pl-2.5">
                        <div className="flex items-center gap-1 text-[#94A3B8]">
                          <Layers className="h-3 w-3" /> Floor {f.floor_number}: {f.name}
                        </div>
                        {f.departments.map((dp: any) => (
                          <div key={dp.id} className="ml-2 mt-1.5">
                            <div className="text-[11px] font-medium text-[#CBD5E1]">{dp.name}</div>
                            <div className="mt-1 space-y-1">
                              {dp.devices.map((dv: any) => (
                                <button
                                  key={dv.id}
                                  onClick={() => inspectDevice(dv.id)}
                                  className="flex w-full items-center justify-between rounded bg-[#191F31] px-2 py-1 text-left hover:bg-[#252D40]"
                                >
                                  <span className="flex items-center gap-1.5 truncate">
                                    <Cpu className="h-3 w-3 text-[#3B82F6]" />
                                    {dv.device_code}
                                  </span>
                                  <StatusPill status={dv.connection_status} />
                                </button>
                              ))}
                            </div>
                          </div>
                        ))}
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            ))}
          </div>
        </VoltCard>

        {/* Device Table + Inspector */}
        <div className="space-y-4 xl:col-span-2">
          {selectedDetail && (
            <VoltCard
              title={`Device Telemetry Profile: ${selectedDetail.device.name}`}
              subtitle={`${selectedDetail.device.building_name} • ${selectedDetail.device.floor_name || 'N/A'} • ${selectedDetail.device.department_name || 'N/A'}`}
              action={<StatusPill status={selectedDetail.device.connection_status} />}
            >
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 text-xs">
                <div className="rounded bg-[#0D101B] p-2.5">
                  <div className="text-[#94A3B8]">Total Energy</div>
                  <div className="font-display text-lg font-bold text-[#22D3EE]">{selectedDetail.summary.total_energy_kwh} kWh</div>
                </div>
                <div className="rounded bg-[#0D101B] p-2.5">
                  <div className="text-[#94A3B8]">Avg Power</div>
                  <div className="font-display text-lg font-bold text-[#F8FAFC]">{selectedDetail.summary.avg_power_w} W</div>
                </div>
                <div className="rounded bg-[#0D101B] p-2.5">
                  <div className="text-[#94A3B8]">Peak Power</div>
                  <div className="font-display text-lg font-bold text-[#F59E0B]">{selectedDetail.summary.peak_power_w} W</div>
                </div>
                <div className="rounded bg-[#0D101B] p-2.5">
                  <div className="text-[#94A3B8]">Samples</div>
                  <div className="font-display text-lg font-bold text-[#34D399]">{selectedDetail.summary.reading_count}</div>
                </div>
              </div>
            </VoltCard>
          )}

          <VoltCard title="All Registered Devices" subtitle={`${devices.length} total endpoints`}>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#252D40] text-[11px] uppercase text-[#94A3B8]">
                  <tr>
                    <th className="py-2 pr-3">Code</th>
                    <th className="py-2 pr-3">Name</th>
                    <th className="py-2 pr-3">Category</th>
                    <th className="py-2 pr-3">Building</th>
                    <th className="py-2 pr-3">Origin</th>
                    <th className="py-2 pr-3">Rated</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#252D40]/60">
                  {devices.map((d) => (
                    <tr key={d.id} className="hover:bg-[#191F31]/60">
                      <td className="py-2 pr-3 font-mono text-[#22D3EE]">
                        <button onClick={() => inspectDevice(d.id)} className="hover:underline">
                          {d.device_code}
                        </button>
                      </td>
                      <td className="py-2 pr-3 font-medium text-[#F8FAFC]">{d.name}</td>
                      <td className="py-2 pr-3 text-[#94A3B8]">{d.category.replace(/_/g, ' ')}</td>
                      <td className="py-2 pr-3 text-[#94A3B8]">{d.building_name}</td>
                      <td className="py-2 pr-3"><ModeBadge mode={d.data_origin} /></td>
                      <td className="py-2 pr-3">{d.rated_power_w} W</td>
                      <td className="py-2 pr-3"><StatusPill status={d.connection_status} /></td>
                      <td className="py-2">
                        {canWrite && (
                          <button
                            onClick={() => handleDelete(d.id, d.device_code)}
                            className="rounded p-1 text-[#94A3B8] hover:text-[#F43F5E]"
                            title="Delete device"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </VoltCard>
        </div>
      </div>
    </div>
  );
};
