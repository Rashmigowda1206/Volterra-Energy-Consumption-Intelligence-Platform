import React, { useEffect, useState } from 'react';
import { Save } from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { FeedbackBanner, VoltCard } from '../components/common/VoltComponents';

export const SettingsPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const canManage = hasPermission('settings:manage');

  const [settings, setSettings] = useState<any[]>([]);
  const [msg, setMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  useEffect(() => {
    api.get<any[]>('/api/v1/settings/').then(setSettings);
  }, []);

  const updateLocal = (key: string, value: string) => {
    setSettings((prev) => prev.map((s) => (s.setting_key === key ? { ...s, setting_value: value } : s)));
  };

  const handleSave = async () => {
    try {
      await api.put(
        '/api/v1/settings/',
        settings.map((s) => ({ setting_key: s.setting_key, setting_value: s.setting_value }))
      );
      setMsg({ type: 'success', text: 'Application settings persisted.' });
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  return (
    <div className="space-y-6">
      {msg && <FeedbackBanner type={msg.type} message={msg.text} onClose={() => setMsg(null)} />}

      <VoltCard
        title="Platform Configuration & Thresholds"
        subtitle="Tariff assumptions, anomaly thresholds, simulator defaults, and hardware security flags"
        action={
          canManage && (
            <button
              onClick={handleSave}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#34D399] px-4 py-2 text-xs font-semibold text-[#090B14]"
            >
              <Save className="h-3.5 w-3.5" /> Save Changes
            </button>
          )
        }
      >
        <div className="divide-y divide-[#252D40]">
          {settings.map((s) => (
            <div key={s.setting_key} className="flex flex-wrap items-center justify-between gap-4 py-3 text-xs">
              <div className="max-w-lg">
                <div className="font-mono font-semibold text-[#22D3EE]">{s.setting_key}</div>
                <div className="mt-0.5 text-[#94A3B8]">{s.description}</div>
              </div>
              <input
                disabled={!canManage}
                value={s.setting_value}
                onChange={(e) => updateLocal(s.setting_key, e.target.value)}
                className="w-56 rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-1.5 text-[#F8FAFC] disabled:opacity-60"
              />
            </div>
          ))}
        </div>
      </VoltCard>
    </div>
  );
};
