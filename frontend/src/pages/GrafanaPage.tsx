import React, { useEffect, useState } from 'react';
import { ExternalLink, RefreshCw } from 'lucide-react';
import { api } from '../api/client';
import { StatusPill, VoltCard } from '../components/common/VoltComponents';

export const GrafanaPage: React.FC = () => {
  const [info, setInfo] = useState<any>(null);
  const [selectedUid, setSelectedUid] = useState<string>('volterra-live-consumption');

  const loadStatus = () => {
    api.get<any>('/api/v1/streaming/grafana-status').then(setInfo);
  };

  useEffect(() => {
    loadStatus();
  }, []);

  const grafanaUp = info?.grafana?.status === 'connected';
  const activeDash = (info?.dashboards || []).find((d: any) => d.uid === selectedUid) || info?.dashboards?.[0];

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <VoltCard
          title="Grafana Monitoring Service"
          subtitle={info?.grafana_url || 'http://localhost:3001'}
          action={<StatusPill status={info?.grafana?.status || 'disconnected'} />}
        >
          <div className="flex items-center justify-between text-xs text-[#94A3B8]">
            <span>{grafanaUp ? 'Provisioned TimescaleDB & Prometheus datasources active.' : info?.grafana?.detail || 'Grafana container offline'}</span>
            <button onClick={loadStatus} className="inline-flex items-center gap-1 text-[#3B82F6] hover:underline">
              <RefreshCw className="h-3.5 w-3.5" /> Recheck
            </button>
          </div>
        </VoltCard>

        <VoltCard
          title="Prometheus Metrics Exporter"
          subtitle="/metrics endpoint & scraper"
          action={<StatusPill status={info?.prometheus?.status || 'disconnected'} />}
        >
          <div className="flex items-center justify-between text-xs text-[#94A3B8]">
            <span>FastAPI exports real-time counters & gauges at <code>/metrics</code>.</span>
            <a href="/metrics" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[#22D3EE] hover:underline">
              Inspect /metrics <ExternalLink className="h-3 w-3" />
            </a>
          </div>
        </VoltCard>
      </div>

      <VoltCard title="Provisioned Grafana Dashboards (6)" subtitle="Stored in infrastructure/grafana/dashboards/ and auto-provisioned via Docker Compose">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {(info?.dashboards || []).map((d: any) => (
            <div
              key={d.uid}
              onClick={() => setSelectedUid(d.uid)}
              className={`cursor-pointer rounded-xl border p-3.5 text-xs transition-colors ${
                selectedUid === d.uid ? 'border-[#8B5CF6] bg-[#191F31]' : 'border-[#252D40] bg-[#0D101B] hover:border-[#3B82F6]/50'
              }`}
            >
              <div className="font-semibold text-[#F8FAFC]">{d.title}</div>
              <div className="mt-1 text-[11px] text-[#94A3B8]">Datasource: {d.datasource}</div>
              <div className="mt-2 flex items-center justify-between">
                <code className="text-[10px] text-[#22D3EE]">{d.file}</code>
                <a
                  href={d.url}
                  target="_blank"
                  rel="noreferrer"
                  onClick={(e) => e.stopPropagation()}
                  className="inline-flex items-center gap-1 text-[11px] text-[#3B82F6] hover:underline"
                >
                  Open <ExternalLink className="h-3 w-3" />
                </a>
              </div>
            </div>
          ))}
        </div>
      </VoltCard>

      {grafanaUp && activeDash ? (
        <VoltCard title={`Live Grafana View: ${activeDash.title}`}>
          <iframe
            title={activeDash.title}
            src={`${activeDash.url}?kiosk&theme=dark`}
            className="h-[520px] w-full rounded-lg border border-[#252D40] bg-[#090B14]"
          />
        </VoltCard>
      ) : (
        <VoltCard title="Grafana Local Setup & Docker Compose Instructions">
          <div className="space-y-2 text-xs text-[#94A3B8]">
            <p>
              Grafana is currently <strong className="text-[#F43F5E]">disconnected</strong> at <code>{info?.grafana_url || 'http://localhost:3001'}</code>.
              VOLTERRA never shows fake embedded screenshots. To run the complete TimescaleDB + Mosquitto + Kafka + Prometheus + Grafana stack:
            </p>
            <pre className="overflow-x-auto rounded-lg border border-[#252D40] bg-[#0D101B] p-3 text-[11px] text-[#22D3EE]">
              docker compose up -d --build
            </pre>
            <p>
              Once started, all 6 provisioned dashboards auto-load against TimescaleDB (<code>volterra-timescaledb</code>) and Prometheus (<code>volterra-prometheus</code>).
            </p>
          </div>
        </VoltCard>
      )}
    </div>
  );
};
