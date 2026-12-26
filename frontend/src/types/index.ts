export type DataOriginMode = 'ALL' | 'HISTORICAL' | 'SIMULATED' | 'LIVE_HARDWARE';
export type DateRangeOption = '1h' | '24h' | '7d' | '30d' | 'all';

export interface User {
  id: number;
  email: string;
  full_name: string;
  role_id: number;
  role_name: 'Administrator' | 'Energy Manager' | 'Analyst' | 'Viewer' | string;
  permissions: string[];
  is_active: boolean;
  last_login_at?: string | null;
  created_at: string;
}

export interface DeviceItem {
  id: number;
  device_code: string;
  name: string;
  category: string;
  data_origin: 'SIMULATED' | 'LIVE_HARDWARE' | 'HISTORICAL';
  organization_id: number;
  building_id: number;
  building_name: string;
  floor_id?: number | null;
  floor_name?: string;
  department_id?: number | null;
  department_name?: string;
  nominal_voltage_v: number;
  rated_power_w: number;
  sampling_interval_sec: number;
  connection_status: 'connected' | 'disconnected' | 'warning' | 'not_configured';
  is_enabled: boolean;
  fault_mode: 'none' | 'spike' | 'night_waste' | 'offline';
  last_seen_at?: string | null;
}

export interface LiveEvent {
  id?: number;
  device_id: number;
  device_code: string;
  device_name: string;
  category: string;
  building_id: number;
  building_name?: string;
  origin_type: string;
  recorded_at: string;
  voltage_v: number;
  current_a: number;
  active_power_w: number;
  power_kw: number;
  reactive_power_var: number;
  energy_kwh: number;
  power_factor: number;
  frequency_hz: number;
  connection_status?: string;
  ingested_via?: string;
}

export interface StreamingStatus {
  mqtt: {
    status: string;
    connected: boolean;
    host: string;
    port: number;
    messages_published: number;
    messages_received: number;
    last_error?: string | null;
  };
  kafka: {
    status: string;
    connected: boolean;
    consumer_healthy: boolean;
    bootstrap_servers: string;
    consumer_group: string;
    configured_topics: string[];
    discovered_topics: string[];
    topic_message_counts: Record<string, number>;
    messages_received: number;
    messages_processed: number;
    processing_errors: number;
    last_error?: string | null;
    recent_logs: Array<{ timestamp: string; level: string; topic: string; message: string }>;
  };
  database: { status: string; dialect: string; timescaledb_enabled: boolean; detail: string };
  redis: { status: string; url: string; detail: string };
  websocket: { status: string; connected_clients: number; endpoint: string };
  simulator: {
    state: 'running' | 'paused' | 'stopped';
    speed_multiplier: number;
    interval_seconds: number;
    simulated_hour_override?: number | null;
    weekend_override?: boolean | null;
    ticks_emitted: number;
    readings_generated: number;
    transport_mode: string;
    last_tick_at?: string | null;
    origin_label: string;
  };
  pipeline_summary: {
    full_broker_streaming: boolean;
    active_transport: string;
    note: string;
  };
}
