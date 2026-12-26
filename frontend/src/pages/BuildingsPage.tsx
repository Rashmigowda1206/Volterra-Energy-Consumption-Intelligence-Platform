import React, { useEffect, useState } from 'react';
import { Building2, Info } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../api/client';
import { useAppFilters } from '../context/AppFilterContext';
import { VoltCard } from '../components/common/VoltComponents';

export const BuildingsPage: React.FC = () => {
  const { originMode } = useAppFilters();
  const [data, setData] = useState<any>(null);

  useEffect(() => {
    api.get<any>(`/api/v1/buildings/compare?origin_type=${originMode}`).then(setData);
  }, [originMode]);

  const buildings = data?.buildings || [];

  return (
    <div className="space-y-6">
      {data?.normalization_note && (
        <div className="flex items-start gap-2.5 rounded-xl border border-[#3B82F6]/35 bg-[#3B82F6]/10 p-3.5 text-xs text-[#93C5FD]">
          <Info className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{data.normalization_note}</span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {buildings.map((b: any) => (
          <VoltCard
            key={b.id}
            title={b.name}
            subtitle={`${b.code} • ${b.building_type.toUpperCase()} • Hours: ${b.operating_hours}`}
            action={<Building2 className="h-5 w-5 text-[#8B5CF6]" />}
          >
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="rounded-lg border border-[#252D40] bg-[#0D101B] p-2.5">
                <div className="text-[#94A3B8]">Total Consumption</div>
                <div className="mt-1 font-display text-lg font-bold text-[#F8FAFC]">{b.total_kwh} kWh</div>
              </div>
              <div className="rounded-lg border border-[#252D40] bg-[#0D101B] p-2.5">
                <div className="text-[#94A3B8]">Energy Intensity</div>
                <div className="mt-1 font-display text-lg font-bold text-[#22D3EE]">
                  {b.energy_intensity_kwh_per_sqm !== null ? `${b.energy_intensity_kwh_per_sqm} kWh/m²` : 'N/A'}
                </div>
              </div>
              <div className="rounded-lg border border-[#252D40] bg-[#0D101B] p-2.5">
                <div className="text-[#94A3B8]">Peak Demand</div>
                <div className="mt-1 font-display text-base font-bold text-[#F59E0B]">{b.peak_demand_kw} kW</div>
              </div>
              <div className="rounded-lg border border-[#252D40] bg-[#0D101B] p-2.5">
                <div className="text-[#94A3B8]">Area / Devices</div>
                <div className="mt-1 font-display text-base font-bold text-[#34D399]">
                  {b.floor_area_sqm ? `${b.floor_area_sqm} m²` : '-'} / {b.device_count}
                </div>
              </div>
            </div>
          </VoltCard>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <VoltCard title="Total vs Avg Daily Consumption (kWh)" subtitle="Facility-level energy volume">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={buildings}>
                <CartesianGrid strokeDasharray="3 3" stroke="#252D40" />
                <XAxis dataKey="name" stroke="#94A3B8" fontSize={11} />
                <YAxis stroke="#94A3B8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: '#191F31', borderColor: '#252D40', borderRadius: 8 }} />
                <Bar dataKey="total_kwh" name="Total kWh" fill="#8B5CF6" radius={[4, 4, 0, 0]} />
                <Bar dataKey="avg_daily_kwh" name="Avg Daily kWh" fill="#3B82F6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </VoltCard>

        <VoltCard title="Normalized Energy Intensity (kWh / m²)" subtitle="Fair efficiency comparison adjusted for floor area">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={buildings}>
                <CartesianGrid strokeDasharray="3 3" stroke="#252D40" />
                <XAxis dataKey="name" stroke="#94A3B8" fontSize={11} />
                <YAxis stroke="#94A3B8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: '#191F31', borderColor: '#252D40', borderRadius: 8 }} />
                <Bar dataKey="energy_intensity_kwh_per_sqm" name="kWh / m²" fill="#34D399" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </VoltCard>
      </div>
    </div>
  );
};
