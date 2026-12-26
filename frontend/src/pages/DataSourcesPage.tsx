import React, { useCallback, useEffect, useState } from 'react';
import { Activity, Cpu, Database, Radio, RefreshCw, Server } from 'lucide-react';
import { api } from '../api/client';
import type { StreamingStatus } from '../types';
import { ModeBadge, StatusPill, VoltCard } from '../components/common/VoltComponents';

export const DataSourcesPage: React.FC = () => {
  const [streaming, setStreaming] = useState<StreamingStatus | null>(null);
  const [hardware, setHardware] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const [sRes, hRes] = await Promise.all([
        api.get<StreamingStatus>('/api/v1/streaming/status'),
        api.get<any>('/api/v1/hardware/status'),
      ]);
      setStreaming(sRes);
      setHardware(hRes);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    const timer = window.setInterval(refresh, 8000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="font-display text-base font-semibold text-[#F8FAFC]">Data Modes & Streaming Infrastructure</h2>
          <p className="text-xs text-[#94A3B8]">
            Authentic separation of Historical Datasets, Simulated IoT Telemetry, and Live Physical Hardware
          </p>
        </div>
        <button
          onClick={refresh}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#252D40] bg-[#131827] px-3 py-1.5 text-xs text-[#F8FAFC] hover:border-[#3B82F6] disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> {loading ? 'Probing...' : 'Probe Services'}
        </button>
      </div>

      {!streaming && loading ? (
        <VoltCard title="Probing Live Services">
          <div className="py-8 text-center text-xs text-[#94A3B8]">
            Running real-time TCP and protocol health probes against Mosquitto MQTT, Apache Kafka, Database, Redis, and WebSocket gateway...
          </div>
        </VoltCard>
      ) : (
        <>

      {/* Three Distinct Data Modes */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <VoltCard title="1. HISTORICAL DATA" subtitle="Imported public & uploaded datasets" action={<ModeBadge mode="HISTORICAL" />}>
          <p className="text-xs leading-relaxed text-[#94A3B8]">
            Ingested from UCI Household Power Consumption, REFIT Electrical Load, or user CSV/Excel uploads. Never disguised as live sensor streams.
          </p>
        </VoltCard>
        <VoltCard title="2. SIMULATED IOT STREAM" subtitle="Configurable physics-based generator" action={<ModeBadge mode="SIMULATED" />}>
          <p className="text-xs leading-relaxed text-[#94A3B8]">
            State: <strong className="text-[#F8FAFC]">{streaming?.simulator.state || 'stopped'}</strong> | Transport:{' '}
            <code className="text-[#22D3EE]">{streaming?.simulator.transport_mode || 'IDLE'}</code> | Emitted:{' '}
            <strong className="text-[#F8FAFC]">{streaming?.simulator.readings_generated ?? 0}</strong> readings.
          </p>
        </VoltCard>
        <VoltCard
          title="3. LIVE HARDWARE"
          subtitle="Physical smart meters & gateways"
          action={<StatusPill status={hardware?.configured ? 'connected' : 'not_configured'} />}
        >
          <div className="space-y-1.5 text-xs">
            <div className="font-display text-sm font-bold text-[#F59E0B]">{hardware?.status || 'NOT CONFIGURED'}</div>
            <p className="text-[#94A3B8]">{hardware?.detail}</p>
            <div className="text-[11px] text-[#94A3B8]">
              Webhook: <code className="text-[#22D3EE]">{hardware?.endpoint || '/api/v1/hardware/ingest'}</code>
            </div>
          </div>
        </VoltCard>
      </div>

      {/* Real Infrastructure Health Checks */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <VoltCard
          title="Mosquitto MQTT Broker"
          subtitle={`${streaming?.mqtt.host || 'localhost'}:${streaming?.mqtt.port || 1883}`}
          action={<StatusPill status={streaming?.mqtt.status || 'disconnected'} />}
        >
          <div className="space-y-2 text-xs">
            <div className="flex justify-between rounded bg-[#0D101B] px-3 py-2">
              <span className="text-[#94A3B8]">Messages Published / Received</span>
              <span className="font-semibold text-[#F8FAFC]">
                {streaming?.mqtt.messages_published ?? 0} / {streaming?.mqtt.messages_received ?? 0}
              </span>
            </div>
            {streaming?.mqtt.last_error && (
              <div className="rounded border border-[#F43F5E]/35 bg-[#F43F5E]/10 p-2.5 text-[11px] text-[#FDA4AF]">
                {streaming.mqtt.last_error}
              </div>
            )}
          </div>
        </VoltCard>

        <VoltCard
          title="Apache Kafka Cluster"
          subtitle={`${streaming?.kafka.bootstrap_servers || 'localhost:9092'} • Group: ${streaming?.kafka.consumer_group || 'volterra'}`}
          action={<StatusPill status={streaming?.kafka.status || 'disconnected'} />}
        >
          <div className="space-y-2 text-xs">
            <div className="grid grid-cols-3 gap-2 text-center">
              <div className="rounded bg-[#0D101B] p-2">
                <div className="text-[#94A3B8]">Received</div>
                <div className="font-display text-base font-bold text-[#22D3EE]">{streaming?.kafka.messages_received ?? 0}</div>
              </div>
              <div className="rounded bg-[#0D101B] p-2">
                <div className="text-[#94A3B8]">Processed</div>
                <div className="font-display text-base font-bold text-[#34D399]">{streaming?.kafka.messages_processed ?? 0}</div>
              </div>
              <div className="rounded bg-[#0D101B] p-2">
                <div className="text-[#94A3B8]">Errors</div>
                <div className="font-display text-base font-bold text-[#F43F5E]">{streaming?.kafka.processing_errors ?? 0}</div>
              </div>
            </div>
            {streaming?.kafka.last_error && (
              <div className="rounded border border-[#F43F5E]/35 bg-[#F43F5E]/10 p-2.5 text-[11px] text-[#FDA4AF]">
                {streaming.kafka.last_error}
              </div>
            )}
          </div>
        </VoltCard>
      </div>

      {/* Kafka Topics + Storage Health */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <VoltCard title="Kafka Streaming Topics" subtitle="Configured event topics and message counts">
          <div className="space-y-2 text-xs">
            {(streaming?.kafka.configured_topics || []).map((topic) => (
              <div key={topic} className="flex items-center justify-between rounded border border-[#252D40] bg-[#0D101B] px-3 py-2">
                <span className="flex items-center gap-2 font-mono text-[#22D3EE]">
                  <Radio className="h-3.5 w-3.5 text-[#8B5CF6]" /> {topic}
                </span>
                <span className="text-[#94A3B8]">
                  Events: <strong className="text-[#F8FAFC]">{streaming?.kafka.topic_message_counts?.[topic] ?? 0}</strong>
                </span>
              </div>
            ))}
          </div>
        </VoltCard>

        <VoltCard title="Database, Redis & WebSocket Health" subtitle="Verified live backend connections">
          <div className="space-y-2.5 text-xs">
            <div className="flex items-center justify-between rounded border border-[#252D40] bg-[#0D101B] px-3 py-2.5">
              <span className="flex items-center gap-2">
                <Database className="h-4 w-4 text-[#3B82F6]" />
                Database ({streaming?.database.dialect}) {streaming?.database.timescaledb_enabled ? '+ TimescaleDB' : ''}
              </span>
              <StatusPill status={streaming?.database.status || 'disconnected'} />
            </div>
            <div className="flex items-center justify-between rounded border border-[#252D40] bg-[#0D101B] px-3 py-2.5">
              <span className="flex items-center gap-2">
                <Server className="h-4 w-4 text-[#8B5CF6]" /> Redis Cache
              </span>
              <StatusPill status={streaming?.redis.status || 'disconnected'} />
            </div>
            <div className="flex items-center justify-between rounded border border-[#252D40] bg-[#0D101B] px-3 py-2.5">
              <span className="flex items-center gap-2">
                <Activity className="h-4 w-4 text-[#34D399]" /> WebSocket Gateway ({streaming?.websocket.connected_clients ?? 0} clients)
              </span>
              <StatusPill status={streaming?.websocket.status || 'active'} />
            </div>
            <div className="rounded border border-[#252D40] bg-[#191F31] p-2.5 text-[11px] text-[#94A3B8]">
              <Cpu className="mr-1 inline h-3.5 w-3.5 text-[#22D3EE]" />
              {streaming?.pipeline_summary.note}
            </div>
          </div>
        </VoltCard>
      </div>
        </>
      )}
    </div>
  );
};
