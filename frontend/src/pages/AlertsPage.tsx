import React, { useCallback, useEffect, useState } from 'react';
import { Bell, CheckCircle2 } from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { FeedbackBanner, ModeBadge, SeverityBadge, StatusPill, VoltCard } from '../components/common/VoltComponents';

export const AlertsPage: React.FC<{ liveAlerts: any[] }> = ({ liveAlerts }) => {
  const { hasPermission } = useAuth();
  const canManage = hasPermission('alerts:manage');

  const [alerts, setAlerts] = useState<any[]>([]);
  const [counts, setCounts] = useState<any>({});
  const [statusFilter, setStatusFilter] = useState('');
  const [msg, setMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const loadAlerts = useCallback(async () => {
    const params = new URLSearchParams();
    if (statusFilter) params.set('status', statusFilter);
    const res = await api.get<{ items: any[]; counts: any }>(`/api/v1/alerts/?${params.toString()}`);
    setAlerts(res.items || []);
    setCounts(res.counts || {});
  }, [statusFilter]);

  useEffect(() => {
    loadAlerts();
  }, [loadAlerts, liveAlerts.length]);

  const updateAlert = async (id: number, status: 'acknowledged' | 'resolved') => {
    try {
      await api.patch(`/api/v1/alerts/${id}`, { status });
      setMsg({ type: 'success', text: `Alert #${id} marked ${status}` });
      loadAlerts();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  return (
    <div className="space-y-6">
      {msg && <FeedbackBanner type={msg.type} message={msg.text} onClose={() => setMsg(null)} />}

      <VoltCard
        title="Alerts & Notifications Management"
        subtitle="Real-time WebSocket alert stream with acknowledgement and resolution history"
        action={
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-1.5 text-xs"
          >
            <option value="">All Statuses ({counts.total || 0})</option>
            <option value="active">Active ({counts.active || 0})</option>
            <option value="acknowledged">Acknowledged ({counts.acknowledged || 0})</option>
            <option value="resolved">Resolved ({counts.resolved || 0})</option>
          </select>
        }
      >
        <div className="space-y-2.5">
          {alerts.map((a) => (
            <div key={a.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#252D40] bg-[#0D101B] p-4 text-xs">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Bell className="h-4 w-4 text-[#F59E0B]" />
                  <span className="font-semibold text-[#F8FAFC]">{a.title}</span>
                  <SeverityBadge severity={a.severity} />
                  <StatusPill status={a.status} />
                  <ModeBadge mode={a.origin_type} />
                </div>
                <p className="text-[#94A3B8]">{a.description}</p>
                <div className="text-[11px] text-[#94A3B8]">
                  Code: <code className="text-[#22D3EE]">{a.alert_code}</code> | Building: {a.building_name} | Triggered:{' '}
                  {new Date(a.triggered_at).toLocaleString()}
                </div>
              </div>

              {canManage && a.status !== 'resolved' && (
                <div className="flex gap-2">
                  {a.status === 'active' && (
                    <button
                      onClick={() => updateAlert(a.id, 'acknowledged')}
                      className="rounded-lg border border-[#F59E0B]/40 bg-[#F59E0B]/15 px-3 py-1.5 font-medium text-[#F59E0B]"
                    >
                      Acknowledge
                    </button>
                  )}
                  <button
                    onClick={() => updateAlert(a.id, 'resolved')}
                    className="rounded-lg border border-[#34D399]/40 bg-[#34D399]/15 px-3 py-1.5 font-medium text-[#34D399]"
                  >
                    Resolve
                  </button>
                </div>
              )}
            </div>
          ))}
          {alerts.length === 0 && (
            <div className="py-10 text-center text-xs text-[#94A3B8]">
              <CheckCircle2 className="mx-auto mb-2 h-7 w-7 text-[#34D399]" />
              No alerts in this view.
            </div>
          )}
        </div>
      </VoltCard>
    </div>
  );
};
