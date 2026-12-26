import React, { useCallback, useEffect, useState } from 'react';
import { Download, FileBarChart2 } from 'lucide-react';
import { api } from '../api/client';
import { useAppFilters } from '../context/AppFilterContext';
import { useAuth } from '../context/AuthContext';
import { FeedbackBanner, ModeBadge, VoltCard } from '../components/common/VoltComponents';

const REPORT_TYPES = [
  { value: 'daily', label: 'Daily Energy Report' },
  { value: 'weekly', label: 'Weekly Energy Report' },
  { value: 'monthly', label: 'Monthly Consumption Report' },
  { value: 'building_comparison', label: 'Building Comparison Report' },
  { value: 'device_consumption', label: 'Device Consumption Report' },
  { value: 'energy_wastage', label: 'Energy Wastage Report' },
  { value: 'forecast', label: 'Forecast Report' },
  { value: 'anomaly', label: 'Anomaly Report' },
  { value: 'efficiency', label: 'Energy Efficiency Report' },
];

export const ReportsPage: React.FC = () => {
  const { originMode, buildingId, dateRange } = useAppFilters();
  const { hasPermission } = useAuth();
  const canGenerate = hasPermission('reports:generate');

  const [reports, setReports] = useState<any[]>([]);
  const [title, setTitle] = useState('VOLTERRA Energy Intelligence Summary');
  const [reportType, setReportType] = useState('daily');
  const [exportFormat, setExportFormat] = useState<'pdf' | 'xlsx' | 'csv'>('pdf');
  const [generating, setGenerating] = useState(false);
  const [msg, setMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const loadReports = useCallback(async () => {
    const res = await api.get<any[]>('/api/v1/reports/');
    setReports(res || []);
  }, []);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    setGenerating(true);
    try {
      await api.post('/api/v1/reports/generate', {
        title,
        report_type: reportType,
        export_format: exportFormat,
        origin_type: originMode,
        building_id: buildingId,
        date_range: dateRange === '1h' ? '24h' : dateRange,
      });
      setMsg({ type: 'success', text: `Generated ${exportFormat.toUpperCase()} report from live database metrics.` });
      loadReports();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div className="space-y-6">
      {msg && <FeedbackBanner type={msg.type} message={msg.text} onClose={() => setMsg(null)} />}

      {canGenerate && (
        <VoltCard title="Generate Analytics Report" subtitle="Exports real database values, charts, summary statistics, and generation timestamps">
          <form onSubmit={handleGenerate} className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
            <input
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Report Title"
              className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-2 text-[#F8FAFC]"
            />
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value)}
              className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-2 text-[#F8FAFC]"
            >
              {REPORT_TYPES.map((t) => (
                <option key={t.value} value={t.value}>
                  {t.label}
                </option>
              ))}
            </select>
            <select
              value={exportFormat}
              onChange={(e) => setExportFormat(e.target.value as any)}
              className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-2 text-[#F8FAFC]"
            >
              <option value="pdf">PDF (With Charts & Tables)</option>
              <option value="xlsx">Excel (.xlsx Workbook)</option>
              <option value="csv">CSV (Raw Tabular Export)</option>
            </select>
            <button
              type="submit"
              disabled={generating}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-gradient-to-r from-[#8B5CF6] to-[#3B82F6] px-4 py-2 font-semibold text-white disabled:opacity-50"
            >
              <FileBarChart2 className="h-4 w-4" />
              {generating ? 'Generating...' : 'Generate Report'}
            </button>
          </form>
        </VoltCard>
      )}

      <VoltCard title="Generated Reports Archive" subtitle="Click Download to retrieve PDF, Excel, or CSV file">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#252D40] text-[11px] uppercase text-[#94A3B8]">
              <tr>
                <th className="py-2 pr-3">Title</th>
                <th className="py-2 pr-3">Report Type</th>
                <th className="py-2 pr-3">Format</th>
                <th className="py-2 pr-3">Mode</th>
                <th className="py-2 pr-3">Size</th>
                <th className="py-2 pr-3">Generated At</th>
                <th className="py-2">Download</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#252D40]/60">
              {reports.map((r) => (
                <tr key={r.id} className="hover:bg-[#191F31]/50">
                  <td className="py-2.5 pr-3 font-medium text-[#F8FAFC]">{r.title}</td>
                  <td className="py-2.5 pr-3 capitalize text-[#94A3B8]">{r.report_type.replace(/_/g, ' ')}</td>
                  <td className="py-2.5 pr-3 uppercase font-mono text-[#22D3EE]">{r.export_format}</td>
                  <td className="py-2.5 pr-3"><ModeBadge mode={r.origin_type} /></td>
                  <td className="py-2.5 pr-3 text-[#94A3B8]">{(r.file_size_bytes / 1024).toFixed(1)} KB</td>
                  <td className="py-2.5 pr-3 text-[#94A3B8]">{new Date(r.generated_at).toLocaleString()}</td>
                  <td className="py-2.5">
                    <button
                      onClick={() => api.downloadBlob(r.download_url, `volterra_${r.report_type}_${r.id}.${r.export_format}`)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#3B82F6]/40 bg-[#3B82F6]/15 px-2.5 py-1 text-[11px] font-medium text-[#93C5FD] hover:bg-[#3B82F6]/25"
                    >
                      <Download className="h-3.5 w-3.5" /> Download
                    </button>
                  </td>
                </tr>
              ))}
              {reports.length === 0 && (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-[#94A3B8]">
                    No reports generated yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </VoltCard>
    </div>
  );
};
