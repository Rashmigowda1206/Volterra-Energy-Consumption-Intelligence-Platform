import React, { useCallback, useEffect, useState } from 'react';
import { Database, DownloadCloud, Trash2, Upload } from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { FeedbackBanner, ModeBadge, StatusPill, VoltCard } from '../components/common/VoltComponents';

export const DatasetsPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const canWrite = hasPermission('datasets:write');

  const [datasets, setDatasets] = useState<any[]>([]);
  const [history, setHistory] = useState<any[]>([]);
  const [previewData, setPreviewData] = useState<any>(null);
  const [activeDatasetId, setActiveDatasetId] = useState<number | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [unitPower, setUnitPower] = useState<'W' | 'kW'>('kW');
  const [maxRows, setMaxRows] = useState(20000);

  const [file, setFile] = useState<File | null>(null);
  const [dsName, setDsName] = useState('');
  const [sourceType, setSourceType] = useState('custom_csv');
  const [siteKey, setSiteKey] = useState('household_site_1');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const loadAll = useCallback(async () => {
    const [dRes, hRes] = await Promise.all([
      api.get<any[]>('/api/v1/datasets/'),
      api.get<any[]>('/api/v1/datasets/history'),
    ]);
    setDatasets(dRes || []);
    setHistory(hRes || []);
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setMsg(null);
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('name', dsName || file.name);
      fd.append('source_type', sourceType);
      fd.append('household_or_site_key', siteKey);

      const res = await api.post<any>('/api/v1/datasets/upload', fd);
      setPreviewData(res.preview);
      setActiveDatasetId(res.dataset.id);
      const rec = res.preview.recommended_mapping || {};
      setMapping({
        timestamp: rec.timestamp || '',
        date: rec.date || '',
        time: rec.time || '',
        active_power: rec.active_power || '',
        reactive_power: rec.reactive_power || '',
        voltage: rec.voltage || '',
        current: rec.current || '',
        energy_kwh: rec.energy_kwh || '',
        power_factor: rec.power_factor || '',
        sub_metering_1: rec.sub_metering_1 || '',
        sub_metering_2: rec.sub_metering_2 || '',
        sub_metering_3: rec.sub_metering_3 || '',
      });
      setUnitPower(rec.detected_unit_power || 'kW');
      setMsg({ type: 'success', text: `Uploaded '${res.dataset.name}'. Review detected schema mapping below and click Ingest.` });
      loadAll();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    } finally {
      setBusy(false);
    }
  };

  const handleIngest = async () => {
    if (!activeDatasetId) return;
    setBusy(true);
    try {
      const cleanMap: Record<string, string | null> = {};
      Object.entries(mapping).forEach(([k, v]) => {
        cleanMap[k] = v ? v : null;
      });
      const res = await api.post<any>(`/api/v1/datasets/${activeDatasetId}/ingest`, {
        column_mapping: cleanMap,
        unit_power: unitPower,
        max_rows: maxRows,
        household_or_site_key: siteKey,
      });
      setMsg({
        type: 'success',
        text: `Ingested ${res.rows_inserted} valid rows (${res.duplicates_removed} duplicates removed, ${res.invalid_rows_rejected} invalid rejected, ${res.missing_values} missing values handled).`,
      });
      setPreviewData(null);
      setActiveDatasetId(null);
      loadAll();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    } finally {
      setBusy(false);
    }
  };

  const handleImportUci = async () => {
    setBusy(true);
    setMsg(null);
    try {
      const res = await api.post<any>(`/api/v1/datasets/import-uci?max_rows=${maxRows}`);
      setMsg({
        type: 'success',
        text: `Authentic UCI Household dataset imported: ${res.rows_inserted} valid 1-min rows (${res.hourly_buckets_created} hourly buckets).`,
      });
      loadAll();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (id: number, name: string) => {
    if (!window.confirm(`Delete dataset '${name}' and all its ingested historical measurements?`)) return;
    try {
      await api.delete(`/api/v1/datasets/${id}?confirm=true`);
      setMsg({ type: 'success', text: `Deleted dataset '${name}'.` });
      loadAll();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  return (
    <div className="space-y-6">
      {msg && <FeedbackBanner type={msg.type} message={msg.text} onClose={() => setMsg(null)} />}

      {/* Authentic Public Sources + Upload */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <VoltCard
          title="Authentic Reference Datasets"
          subtitle="Historical public research datasets preserved with source identity, license, and sampling interval"
        >
          <div className="space-y-3 text-xs">
            <div className="rounded-xl border border-[#252D40] bg-[#0D101B] p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="font-semibold text-[#F8FAFC]">UCI Individual Household Electric Power Consumption</div>
                  <div className="mt-0.5 text-[11px] text-[#94A3B8]">
                    1-minute sampling • Active/Reactive Power, Voltage, Intensity, Sub-metering 1-3 • CC BY 4.0
                  </div>
                </div>
                {canWrite && (
                  <button
                    onClick={handleImportUci}
                    disabled={busy}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[#8B5CF6] px-3 py-1.5 font-semibold text-white hover:bg-[#7C3AED] disabled:opacity-50"
                  >
                    <DownloadCloud className="h-3.5 w-3.5" />
                    {busy ? 'Importing...' : 'Download & Ingest UCI'}
                  </button>
                )}
              </div>
            </div>

            <div className="rounded-xl border border-[#252D40] bg-[#0D101B] p-4">
              <div className="font-semibold text-[#F8FAFC]">REFIT Electrical Load Measurements (Cleaned)</div>
              <div className="mt-0.5 text-[11px] text-[#94A3B8]">
                8-second sampling • Aggregate + Appliance1..9 • University of Strathclyde (CC BY 4.0). Upload a REFIT CSV file on the right and select source type <code className="text-[#22D3EE]">REFIT Electrical</code>.
              </div>
            </div>
          </div>
        </VoltCard>

        {canWrite && (
          <VoltCard title="Upload CSV / Excel / ZIP Dataset" subtitle="Automatic column detection, timestamp parsing, validation & unit normalization">
            <form onSubmit={handleUpload} className="space-y-3 text-xs">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <input
                  required
                  value={dsName}
                  onChange={(e) => setDsName(e.target.value)}
                  placeholder="Dataset Display Name"
                  className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-2 text-[#F8FAFC]"
                />
                <input
                  required
                  value={siteKey}
                  onChange={(e) => setSiteKey(e.target.value)}
                  placeholder="Source Household / Site ID"
                  className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-2 text-[#F8FAFC]"
                />
                <select
                  value={sourceType}
                  onChange={(e) => setSourceType(e.target.value)}
                  className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-2 text-[#F8FAFC]"
                >
                  <option value="custom_csv">Custom CSV</option>
                  <option value="custom_excel">Custom Excel (.xlsx/.xls)</option>
                  <option value="uci_household">UCI Household Format</option>
                  <option value="refit_electrical">REFIT Electrical Format</option>
                </select>
                <input
                  type="file"
                  required
                  accept=".csv,.txt,.xlsx,.xls,.zip"
                  onChange={(e) => setFile(e.target.files?.[0] || null)}
                  className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-1.5 text-[#94A3B8]"
                />
              </div>
              <button
                type="submit"
                disabled={busy || !file}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#3B82F6] px-4 py-2 font-semibold text-white disabled:opacity-50"
              >
                <Upload className="h-3.5 w-3.5" />
                {busy ? 'Parsing...' : 'Upload & Preview Schema'}
              </button>
            </form>
          </VoltCard>
        )}
      </div>

      {/* Interactive Column Mapper & Preview */}
      {previewData && activeDatasetId && (
        <VoltCard
          title="Schema Column Mapping & Data Quality Preview"
          subtitle={`Inspected ${previewData.sample_rows_inspected} sample rows across ${previewData.columns.length} columns`}
        >
          <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
            {['timestamp', 'date', 'time', 'active_power', 'energy_kwh', 'voltage', 'current', 'power_factor'].map((field) => (
              <div key={field}>
                <label className="mb-1 block capitalize text-[#94A3B8]">{field.replace(/_/g, ' ')}</label>
                <select
                  value={mapping[field] || ''}
                  onChange={(e) => setMapping({ ...mapping, [field]: e.target.value })}
                  className="w-full rounded border border-[#252D40] bg-[#0D101B] px-2.5 py-1.5 text-[#F8FAFC]"
                >
                  <option value="">(Not Mapped)</option>
                  {previewData.columns.map((col: string) => (
                    <option key={col} value={col}>
                      {col}
                    </option>
                  ))}
                </select>
              </div>
            ))}
            <div>
              <label className="mb-1 block text-[#94A3B8]">Input Power Unit</label>
              <select
                value={unitPower}
                onChange={(e) => setUnitPower(e.target.value as 'W' | 'kW')}
                className="w-full rounded border border-[#252D40] bg-[#0D101B] px-2.5 py-1.5 text-[#F8FAFC]"
              >
                <option value="kW">Kilowatts (kW)</option>
                <option value="W">Watts (W)</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[#94A3B8]">Max Rows to Ingest</label>
              <input
                type="number"
                value={maxRows}
                onChange={(e) => setMaxRows(Number(e.target.value))}
                className="w-full rounded border border-[#252D40] bg-[#0D101B] px-2.5 py-1.5 text-[#F8FAFC]"
              />
            </div>
          </div>

          <div className="mb-4 max-h-48 overflow-auto rounded-lg border border-[#252D40]">
            <table className="w-full text-left text-[11px]">
              <thead className="bg-[#0D101B] text-[#94A3B8]">
                <tr>
                  {previewData.columns.map((c: string) => (
                    <th key={c} className="px-2.5 py-1.5">{c}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#252D40]/60">
                {previewData.preview_rows.slice(0, 8).map((row: any, idx: number) => (
                  <tr key={idx}>
                    {previewData.columns.map((c: string) => (
                      <td key={c} className="px-2.5 py-1 text-[#CBD5E1]">{row[c] ?? 'NULL'}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <button
            onClick={handleIngest}
            disabled={busy}
            className="rounded-lg bg-[#34D399] px-5 py-2 text-xs font-semibold text-[#090B14] hover:bg-[#10B981]"
          >
            Validate, Normalize & Ingest Dataset
          </button>
        </VoltCard>
      )}

      {/* Registered Datasets */}
      <VoltCard title="Ingested Datasets & Quality Audit" subtitle="Preserves source identity, license, missing/duplicate counts, and date spans">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#252D40] text-[11px] uppercase text-[#94A3B8]">
              <tr>
                <th className="py-2 pr-3">Name & Source</th>
                <th className="py-2 pr-3">Site Key</th>
                <th className="py-2 pr-3">Mode</th>
                <th className="py-2 pr-3">Valid / Total Rows</th>
                <th className="py-2 pr-3">Missing / Dup / Invalid</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#252D40]/60">
              {datasets.map((d) => (
                <tr key={d.id} className="hover:bg-[#191F31]/50">
                  <td className="py-2.5 pr-3">
                    <div className="font-medium text-[#F8FAFC]">{d.name}</div>
                    <div className="text-[11px] text-[#94A3B8]">{d.source_name} ({d.license_info})</div>
                  </td>
                  <td className="py-2.5 pr-3 font-mono text-[#22D3EE]">{d.household_or_site_key}</td>
                  <td className="py-2.5 pr-3"><ModeBadge mode={d.origin_type} /></td>
                  <td className="py-2.5 pr-3">{d.valid_row_count.toLocaleString()} / {d.row_count.toLocaleString()}</td>
                  <td className="py-2.5 pr-3 text-[#94A3B8]">{d.missing_value_count} / {d.duplicate_count} / {d.invalid_row_count}</td>
                  <td className="py-2.5 pr-3"><StatusPill status={d.status} /></td>
                  <td className="py-2.5">
                    {canWrite && (
                      <button
                        onClick={() => handleDelete(d.id, d.name)}
                        className="rounded p-1 text-[#94A3B8] hover:text-[#F43F5E]"
                        title="Delete dataset"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {datasets.length === 0 && (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-[#94A3B8]">
                    <Database className="mx-auto mb-2 h-6 w-6 text-[#3B82F6]" />
                    No datasets imported yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </VoltCard>

      {/* Import History */}
      <VoltCard title="Dataset Import History" subtitle="Audit trail of previews, validations, and ingestions">
        <div className="max-h-52 space-y-1.5 overflow-y-auto text-xs">
          {history.map((h) => (
            <div key={h.id} className="flex flex-wrap items-center justify-between rounded border border-[#252D40] bg-[#0D101B] px-3 py-2">
              <span>
                Dataset #{h.dataset_id} — <strong className="uppercase text-[#22D3EE]">{h.action}</strong> ({h.rows_inserted} inserted, {h.rows_skipped} skipped, {h.duration_ms}ms)
              </span>
              <span className="text-[#94A3B8]">{new Date(h.created_at).toLocaleString()}</span>
            </div>
          ))}
        </div>
      </VoltCard>
    </div>
  );
};
