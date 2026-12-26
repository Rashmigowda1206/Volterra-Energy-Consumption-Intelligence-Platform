import React, { useEffect, useState } from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bell,
  Building2,
  Cpu,
  Database,
  FileBarChart2,
  Gauge,
  LayoutDashboard,
  Lightbulb,
  LogOut,
  Menu,
  Radio,
  Search,
  Settings,
  ShieldAlert,
  TrendingUp,
  Users,
  X,
  Zap,
} from 'lucide-react';
import { api } from '../../api/client';
import { useAppFilters } from '../../context/AppFilterContext';
import { useAuth } from '../../context/AuthContext';
import type { DataOriginMode, DateRangeOption, StreamingStatus } from '../../types';
import { ModeBadge } from '../common/VoltComponents';

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/live', label: 'Live Monitoring', icon: Activity },
  { to: '/analytics', label: 'Energy Analytics', icon: BarChart3 },
  { to: '/forecasting', label: 'Consumption Forecasting', icon: TrendingUp },
  { to: '/anomalies', label: 'Anomaly Detection', icon: ShieldAlert },
  { to: '/efficiency', label: 'Energy Efficiency', icon: Lightbulb },
  { to: '/devices', label: 'Device Management', icon: Cpu },
  { to: '/buildings', label: 'Building Comparison', icon: Building2 },
  { to: '/alerts', label: 'Alerts', icon: AlertTriangle },
  { to: '/reports', label: 'Reports', icon: FileBarChart2 },
  { to: '/datasets', label: 'Dataset Management', icon: Database },
  { to: '/sources', label: 'Data Sources', icon: Radio },
  { to: '/models', label: 'Model Performance', icon: Gauge },
  { to: '/grafana', label: 'Grafana Monitoring', icon: Activity },
  { to: '/users', label: 'User Management', icon: Users },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export const AppShell: React.FC<{
  wsConnected: boolean;
  children: React.ReactNode;
}> = ({ wsConnected, children }) => {
  const { user, logout } = useAuth();
  const { originMode, setOriginMode, dateRange, setDateRange, buildingId, setBuildingId, searchQuery, setSearchQuery } =
    useAppFilters();
  const location = useLocation();
  const navigate = useNavigate();

  const [mobileOpen, setMobileOpen] = useState(false);
  const [buildings, setBuildings] = useState<Array<{ id: number; name: string }>>([]);
  const [activeAlerts, setActiveAlerts] = useState<any[]>([]);
  const [notifOpen, setNotifOpen] = useState(false);
  const [streamStatus, setStreamStatus] = useState<StreamingStatus | null>(null);

  const currentNav = NAV_ITEMS.find((n) => n.to === location.pathname) || NAV_ITEMS[0];

  useEffect(() => {
    let mounted = true;
    const loadChrome = async () => {
      try {
        const [hier, al, st] = await Promise.all([
          api.get<{ organizations: Array<{ buildings: Array<{ id: number; name: string }> }> }>('/api/v1/devices/hierarchy'),
          api.get<{ items: any[] }>('/api/v1/alerts/?status=active&limit=8'),
          api.get<StreamingStatus>('/api/v1/streaming/status'),
        ]);
        if (!mounted) return;
        const bList = hier.organizations.flatMap((o) => o.buildings.map((b) => ({ id: b.id, name: b.name })));
        setBuildings(bList);
        setActiveAlerts(al.items || []);
        setStreamStatus(st);
      } catch {
        // ignore transient fetch errors
      }
    };
    loadChrome();
    const timer = window.setInterval(loadChrome, 12000);
    return () => {
      mounted = false;
      window.clearInterval(timer);
    };
  }, []);

  const handleGlobalSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchQuery.trim().toLowerCase();
    if (!q) return;
    const matchedNav = NAV_ITEMS.find((n) => n.label.toLowerCase().includes(q));
    if (matchedNav) {
      navigate(matchedNav.to);
    }
  };

  const sidebarContent = (
    <div className="flex h-full flex-col bg-[#0D101B]">
      <div className="flex items-center gap-3 border-b border-[#252D40] px-5 py-4">
        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-[#8B5CF6] to-[#3B82F6] text-white shadow-md shadow-[#8B5CF6]/20">
          <Zap className="h-5 w-5" />
        </div>
        <div>
          <div className="font-display text-base font-bold tracking-wider text-[#F8FAFC]">VOLTERRA</div>
          <div className="text-[10px] font-medium uppercase tracking-widest text-[#22D3EE]">Energy Intelligence</div>
        </div>
      </div>

      <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 py-3">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2 text-xs font-medium transition-colors ${
                  isActive
                    ? 'border border-[#8B5CF6]/40 bg-[#191F31] text-[#F8FAFC]'
                    : 'border border-transparent text-[#94A3B8] hover:bg-[#131827] hover:text-[#F8FAFC]'
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0 text-[#3B82F6]" />
              <span className="truncate">{item.label}</span>
            </NavLink>
          );
        })}
      </nav>

      <div className="border-t border-[#252D40] p-3 text-[11px] text-[#94A3B8]">
        <div className="rounded-lg border border-[#252D40] bg-[#131827] p-2.5">
          <div className="flex items-center justify-between">
            <span>Simulator</span>
            <span className={streamStatus?.simulator.state === 'running' ? 'text-[#34D399]' : 'text-[#94A3B8]'}>
              {streamStatus?.simulator.state || 'stopped'}
            </span>
          </div>
          <div className="mt-1 flex items-center justify-between">
            <span>MQTT / Kafka</span>
            <span className={streamStatus?.pipeline_summary.full_broker_streaming ? 'text-[#34D399]' : 'text-[#F59E0B]'}>
              {streamStatus?.pipeline_summary.full_broker_streaming ? 'Online' : 'Offline'}
            </span>
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex h-screen overflow-hidden bg-[#090B14] text-[#F8FAFC]">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-[#252D40] lg:block">{sidebarContent}</aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-64 border-r border-[#252D40] bg-[#0D101B]">{sidebarContent}</div>
          <div className="flex-1 bg-black/60" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      {/* Main Content Shell */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        {/* Top Navigation */}
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-[#252D40] bg-[#0D101B] px-4 py-3 lg:px-6">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(!mobileOpen)}
              className="rounded-lg border border-[#252D40] bg-[#131827] p-1.5 text-[#94A3B8] lg:hidden"
            >
              {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </button>
            <div>
              <div className="flex items-center gap-2.5">
                <h1 className="font-display text-base font-semibold text-[#F8FAFC] lg:text-lg">{currentNav.label}</h1>
                <ModeBadge mode={originMode} />
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {/* Global Search */}
            <form onSubmit={handleGlobalSearchSubmit} className="relative hidden md:block">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[#94A3B8]" />
              <input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search pages, devices..."
                className="w-44 rounded-lg border border-[#252D40] bg-[#131827] py-1.5 pl-8 pr-3 text-xs text-[#F8FAFC] placeholder-[#94A3B8] focus:border-[#3B82F6] focus:outline-none"
              />
            </form>

            {/* Data Origin Mode Selector */}
            <select
              aria-label="Data Mode"
              value={originMode}
              onChange={(e) => setOriginMode(e.target.value as DataOriginMode)}
              className="rounded-lg border border-[#252D40] bg-[#131827] px-2.5 py-1.5 text-xs text-[#F8FAFC] focus:border-[#3B82F6] focus:outline-none"
            >
              <option value="ALL">Mode: Combined</option>
              <option value="HISTORICAL">Mode: Historical</option>
              <option value="SIMULATED">Mode: Simulated</option>
              <option value="LIVE_HARDWARE">Mode: Live Hardware</option>
            </select>

            {/* Date Range Selector */}
            <select
              aria-label="Date Range"
              value={dateRange}
              onChange={(e) => setDateRange(e.target.value as DateRangeOption)}
              className="rounded-lg border border-[#252D40] bg-[#131827] px-2.5 py-1.5 text-xs text-[#F8FAFC] focus:border-[#3B82F6] focus:outline-none"
            >
              <option value="1h">Last 1H</option>
              <option value="24h">Last 24H</option>
              <option value="7d">Last 7D</option>
              <option value="30d">Last 30D</option>
              <option value="all">All Time</option>
            </select>

            {/* Building Selector */}
            <select
              aria-label="Building Selector"
              value={buildingId ?? ''}
              onChange={(e) => setBuildingId(e.target.value ? Number(e.target.value) : null)}
              className="rounded-lg border border-[#252D40] bg-[#131827] px-2.5 py-1.5 text-xs text-[#F8FAFC] focus:border-[#3B82F6] focus:outline-none"
            >
              <option value="">All Buildings</option>
              {buildings.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>

            {/* Live WebSocket Status */}
            <div
              title={wsConnected ? 'WebSocket live telemetry stream active' : 'WebSocket disconnected'}
              className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium ${
                wsConnected
                  ? 'border-[#34D399]/35 bg-[#34D399]/10 text-[#34D399]'
                  : 'border-[#F43F5E]/35 bg-[#F43F5E]/10 text-[#F43F5E]'
              }`}
            >
              <span className={`h-2 w-2 rounded-full ${wsConnected ? 'animate-pulse bg-[#34D399]' : 'bg-[#F43F5E]'}`} />
              <span>{wsConnected ? 'WS Live' : 'WS Offline'}</span>
            </div>

            {/* Notifications */}
            <div className="relative">
              <button
                onClick={() => setNotifOpen(!notifOpen)}
                className="relative rounded-lg border border-[#252D40] bg-[#131827] p-2 text-[#94A3B8] hover:text-[#F8FAFC]"
              >
                <Bell className="h-4 w-4" />
                {activeAlerts.length > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-[#F43F5E] text-[10px] font-bold text-white">
                    {activeAlerts.length}
                  </span>
                )}
              </button>
              {notifOpen && (
                <div className="absolute right-0 z-40 mt-2 w-80 rounded-xl border border-[#252D40] bg-[#131827] p-3 shadow-2xl">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-xs font-semibold text-[#F8FAFC]">Active Alerts</span>
                    <button
                      onClick={() => {
                        setNotifOpen(false);
                        navigate('/alerts');
                      }}
                      className="text-[11px] text-[#3B82F6] hover:underline"
                    >
                      View all
                    </button>
                  </div>
                  {activeAlerts.length === 0 ? (
                    <p className="py-4 text-center text-xs text-[#94A3B8]">No active alerts</p>
                  ) : (
                    <div className="max-h-60 space-y-2 overflow-y-auto">
                      {activeAlerts.map((a) => (
                        <div key={a.id} className="rounded-lg border border-[#252D40] bg-[#191F31] p-2 text-xs">
                          <div className="font-medium text-[#F8FAFC]">{a.title}</div>
                          <div className="mt-0.5 line-clamp-2 text-[11px] text-[#94A3B8]">{a.description}</div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* User Profile */}
            <div className="flex items-center gap-2 rounded-lg border border-[#252D40] bg-[#131827] px-2.5 py-1.5">
              <div className="text-right">
                <div className="text-xs font-medium text-[#F8FAFC]">{user?.full_name}</div>
                <div className="text-[10px] text-[#8B5CF6]">{user?.role_name}</div>
              </div>
              <button
                onClick={logout}
                title="Sign out"
                className="rounded p-1 text-[#94A3B8] hover:bg-[#191F31] hover:text-[#F43F5E]"
              >
                <LogOut className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </header>

        {/* Scrollable Page Viewport */}
        <main className="flex-1 overflow-y-auto p-4 lg:p-6">{children}</main>
      </div>
    </div>
  );
};
