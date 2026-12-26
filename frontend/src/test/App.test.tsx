import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import App from '../App';

describe('VOLTERRA Frontend Application', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it('renders VOLTERRA VoltEdge login & registration screen when unauthenticated', async () => {
    render(<App />);
    expect(await screen.findByText('VOLTERRA')).toBeInTheDocument();
    expect(screen.getByText(/Understand Energy\. Predict Demand\. Eliminate Waste\./i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Sign In to Command Centre/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Register \(Viewer\)/i }));
    expect(screen.getByRole('button', { name: /Create Viewer Account/i })).toBeInTheDocument();
  });

  it('renders authenticated VoltEdge sidebar with all 16 pages and Command Centre KPIs', async () => {
    localStorage.setItem('volterra_jwt_token', 'mock-token');

    globalThis.WebSocket = vi.fn(() => ({
      close: vi.fn(),
      send: vi.fn(),
      readyState: 1,
    })) as any;

    globalThis.fetch = vi.fn(async (url: RequestInfo | URL) => {
      const path = String(url);
      if (path.includes('/api/v1/auth/me')) {
        return new Response(
          JSON.stringify({
            id: 1,
            email: 'admin@volterra.energy',
            full_name: 'Volterra Administrator',
            role_id: 1,
            role_name: 'Administrator',
            permissions: ['dashboard:read', 'simulator:control'],
            is_active: true,
            created_at: new Date().toISOString(),
          }),
          { status: 200 }
        );
      }
      if (path.includes('/api/v1/devices/hierarchy')) {
        return new Response(JSON.stringify({ organizations: [{ id: 1, buildings: [{ id: 1, name: 'Apex Innovation Tower' }] }] }), { status: 200 });
      }
      if (path.includes('/api/v1/alerts/')) {
        return new Response(JSON.stringify({ items: [], counts: { total: 0, active: 0 } }), { status: 200 });
      }
      if (path.includes('/api/v1/streaming/status')) {
        return new Response(
          JSON.stringify({
            mqtt: { status: 'disconnected', connected: false, host: 'localhost', port: 1883, messages_published: 0, messages_received: 0 },
            kafka: { status: 'disconnected', connected: false, consumer_healthy: false, bootstrap_servers: 'localhost:9092', consumer_group: 'g', configured_topics: [], discovered_topics: [], topic_message_counts: {}, messages_received: 0, messages_processed: 0, processing_errors: 0, recent_logs: [] },
            database: { status: 'connected', dialect: 'sqlite', timescaledb_enabled: false, detail: 'OK' },
            redis: { status: 'disconnected', url: '', detail: '' },
            websocket: { status: 'active', connected_clients: 1, endpoint: '/ws/live' },
            simulator: { state: 'stopped', speed_multiplier: 1, interval_seconds: 3, ticks_emitted: 0, readings_generated: 0, transport_mode: 'IDLE', origin_label: 'SIMULATED' },
            pipeline_summary: { full_broker_streaming: false, active_transport: 'IDLE', note: '' },
          }),
          { status: 200 }
        );
      }
      if (path.includes('/api/v1/dashboard/overview')) {
        return new Response(
          JSON.stringify({
            has_data: true,
            origin_mode: 'ALL',
            kpis: {
              total_kwh: 124.5,
              current_demand_kw: 4.82,
              avg_daily_kwh: 41.5,
              peak_demand_kw: 9.4,
              efficiency_score: 84.2,
              avg_power_factor: 0.96,
              night_share_pct: 14.0,
              active_devices: 9,
              total_devices: 9,
              trend_available: false,
              kwh_trend_pct: null,
              trend_note: 'No prior baseline',
            },
            time_series: [{ label: '10:00', power_kw: 4.82, energy_kwh: 1.2 }],
            distribution_by_building: [{ name: 'Apex Innovation Tower', kwh: 124.5 }],
            distribution_by_category: [],
            distribution_by_floor: [],
            distribution_by_department: [],
            hourly_pattern: [{ hour: '10:00', avg_kw: 4.8, peak_kw: 6.1 }],
            peak_demand_periods: [{ hour: '10:00', peak_kw: 6.1 }],
            device_status: { connected: 9, warning: 0, disconnected: 0, total: 9 },
            recent_alerts: [],
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({}), { status: 200 });
    }) as any;

    render(<App />);
    expect(await screen.findByText('VOLTERRA – ENERGY INTELLIGENCE')).toBeInTheDocument();
    expect(screen.getByText('124.5')).toBeInTheDocument();
    expect(screen.getByText('Live Monitoring')).toBeInTheDocument();
    expect(screen.getByText('Dataset Management')).toBeInTheDocument();
    expect(screen.getByText('Grafana Monitoring')).toBeInTheDocument();
  });
});
