import React, { useEffect, useState } from 'react';
import { Calendar, Download, FileText, Filter, RefreshCw, Server, Wrench } from 'lucide-react';
import { api } from '../api';
import type { RiskCategory, TransformerRecord } from '../types';
import { RiskBadge } from './RiskBadge';

interface ReportRow {
  date: string | null;
  transformer_id: string;
  canonical_maint_id: string;
  location: string;
  zone: string;
  kva_rating: number;
  rank: number;
  risk_score: number;
  risk_category: RiskCategory;
  prob_90d_pct: number;
  notification_type: string;
  technician_note: string;
  parts_serviced: string;
  repair_days: number | null;
  fault_tags: string[];
  recommended_action: string;
}

interface Props {
  dateBounds: { start: string; end: string };
  onSelectTransformer: (id: string) => void;
  transformers: TransformerRecord[];
}

export const ReportsTab: React.FC<Props> = ({ dateBounds, onSelectTransformer }) => {
  const [mode, setMode] = useState<'days' | 'range'>('days');
  const [daysPreset, setDaysPreset] = useState<number | null>(90);
  const [customDays, setCustomDays] = useState<number>(45);
  const [startDate, setStartDate] = useState<string>(dateBounds.start);
  const [endDate, setEndDate] = useState<string>(dateBounds.end);
  const [riskCategory, setRiskCategory] = useState<string>('All');
  const [notificationType, setNotificationType] = useState<string>('All');
  const [loading, setLoading] = useState(false);

  const [report, setReport] = useState<{
    date_bounds: { min: string; max: string };
    active_window: { start: string; end: string; days: number | null };
    summary: {
      total_records: number;
      unique_transformers: number;
      type_counts: Record<string, number>;
    };
    items: ReportRow[];
  } | null>(null);

  const activeDays = mode === 'days' ? (daysPreset === -1 ? customDays : daysPreset) : null;

  const queryParams = {
    days: activeDays,
    start_date: mode === 'range' ? startDate : undefined,
    end_date: mode === 'range' ? endDate : undefined,
    risk_category: riskCategory,
    notification_type: notificationType,
  };

  const fetchReport = async () => {
    setLoading(true);
    try {
      const res = await api.getReportPreview(queryParams);
      setReport(res as any);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchReport();
  }, [mode, daysPreset, customDays, startDate, endDate, riskCategory, notificationType]);

  const csvUrl = api.getReportCsvUrl(queryParams);

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-xs">
        <div className="flex flex-col gap-3 border-b border-[#E2E8F0] pb-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-center gap-2.5">
            <FileText className="h-5 w-5 text-[#14539A]" />
            <div>
              <h2 className="text-base font-bold text-[#1E293B]">Custom Date & Day-Range Reports</h2>
              <p className="text-xs text-[#64748B]">
                Dataset coverage: <span className="font-medium text-[#1E293B]">{dateBounds.start}</span> to{' '}
                <span className="font-medium text-[#1E293B]">{dateBounds.end}</span> • Preview records live and download exact slice
              </p>
            </div>
          </div>

          <a
            href={csvUrl}
            className="inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg bg-[#0B3B75] px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-[#14539A]"
          >
            <Download className="h-4 w-4" />
            Download Filtered Report (CSV)
          </a>
        </div>

        <div className="mt-4 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          <div className="space-y-2">
            <div className="flex items-center gap-2 text-xs font-semibold text-[#1E293B]">
              <Calendar className="h-3.5 w-3.5 text-[#14539A]" />
              Time Window Mode
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => setMode('days')}
                className={`flex-1 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  mode === 'days'
                    ? 'bg-[#0B3B75] text-white'
                    : 'border border-[#CBD5E1] bg-[#F8FAFC] text-[#1E293B] hover:bg-[#E2E8F0]'
                }`}
              >
                By Days
              </button>
              <button
                onClick={() => setMode('range')}
                className={`flex-1 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  mode === 'range'
                    ? 'bg-[#0B3B75] text-white'
                    : 'border border-[#CBD5E1] bg-[#F8FAFC] text-[#1E293B] hover:bg-[#E2E8F0]'
                }`}
              >
                Exact Date Range
              </button>
            </div>
          </div>

          {mode === 'days' ? (
            <div className="space-y-2">
              <div className="text-xs font-semibold text-[#1E293B]">Select Days Window</div>
              <div className="flex flex-wrap gap-1.5">
                {[
                  { label: '7d', val: 7 },
                  { label: '30d', val: 30 },
                  { label: '90d', val: 90 },
                  { label: '180d', val: 180 },
                  { label: 'All', val: null },
                  { label: 'Custom', val: -1 },
                ].map((opt) => (
                  <button
                    key={opt.label}
                    onClick={() => setDaysPreset(opt.val)}
                    className={`rounded-lg px-2.5 py-1.5 text-xs font-medium transition ${
                      daysPreset === opt.val
                        ? 'bg-[#14539A] text-white'
                        : 'border border-[#CBD5E1] bg-[#F8FAFC] text-[#1E293B] hover:bg-[#E2E8F0]'
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
              {daysPreset === -1 && (
                <div className="flex items-center gap-2 pt-1">
                  <input
                    type="number"
                    min={1}
                    max={1000}
                    value={customDays}
                    onChange={(e) => setCustomDays(Math.max(1, Number(e.target.value)))}
                    className="w-24 rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1 text-xs text-[#1E293B]"
                  />
                  <span className="text-xs text-[#64748B]">days back from {dateBounds.end}</span>
                </div>
              )}
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-2">
              <label className="block text-xs font-medium text-[#1E293B]">
                Start Date
                <input
                  type="date"
                  min={dateBounds.start}
                  max={endDate}
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-xs text-[#1E293B]"
                />
              </label>
              <label className="block text-xs font-medium text-[#1E293B]">
                End Date
                <input
                  type="date"
                  min={startDate}
                  max={dateBounds.end}
                  value={endDate}
                  onChange={(e) => setEndDate(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-xs text-[#1E293B]"
                />
              </label>
            </div>
          )}

          <label className="block text-xs font-semibold text-[#1E293B]">
            <span className="mb-1.5 flex items-center gap-1.5">
              <Filter className="h-3.5 w-3.5 text-[#14539A]" /> Risk Category
            </span>
            <select
              value={riskCategory}
              onChange={(e) => setRiskCategory(e.target.value)}
              className="w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs font-normal text-[#1E293B]"
            >
              <option value="All">All Risk Categories</option>
              <option value="Critical">Critical</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </select>
          </label>

          <label className="block text-xs font-semibold text-[#1E293B]">
            <span className="mb-1.5 flex items-center gap-1.5">
              <Wrench className="h-3.5 w-3.5 text-[#14539A]" /> Maintenance Type
            </span>
            <select
              value={notificationType}
              onChange={(e) => setNotificationType(e.target.value)}
              className="w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs font-normal text-[#1E293B]"
            >
              <option value="All">All Maintenance Types</option>
              <option value="Breakdown Maintenance">Breakdown Maintenance</option>
              <option value="Corrective Maintenance">Corrective Maintenance</option>
              <option value="Preventive Maintenance">Preventive Maintenance</option>
            </select>
          </label>
        </div>
      </div>

      {report && (
        <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
          <div className="rounded-xl border border-[#E2E8F0] bg-white px-5 py-4 shadow-xs">
            <div className="text-xs font-medium text-[#64748B]">Matching Records</div>
            <div className="mt-1 text-2xl font-extrabold text-[#1E293B]">{report.summary.total_records}</div>
            <div className="mt-0.5 text-[11px] font-medium text-[#14539A]">
              {report.active_window.start} → {report.active_window.end}
            </div>
          </div>
          <div className="rounded-xl border border-[#E2E8F0] bg-white px-5 py-4 shadow-xs">
            <div className="text-xs font-medium text-[#64748B]">Unique Transformers</div>
            <div className="mt-1 flex items-center gap-2 text-2xl font-extrabold text-[#1E293B]">
              <Server className="h-5 w-5 text-[#14539A]" />
              {report.summary.unique_transformers}
            </div>
          </div>
          <div className="rounded-xl border border-[#E2E8F0] bg-white px-5 py-4 shadow-xs">
            <div className="text-xs font-medium text-[#64748B]">Breakdowns / Corrective</div>
            <div className="mt-1 text-2xl font-extrabold text-[#1E293B]">
              <span className="text-[#DC2626]">
                {report.summary.type_counts['Breakdown Maintenance'] || 0}
              </span>{' '}
              /{' '}
              <span className="text-[#D97706]">
                {report.summary.type_counts['Corrective Maintenance'] || 0}
              </span>
            </div>
          </div>
          <div className="rounded-xl border border-[#E2E8F0] bg-white px-5 py-4 shadow-xs">
            <div className="text-xs font-medium text-[#64748B]">Preventive (DTPM)</div>
            <div className="mt-1 text-2xl font-extrabold text-[#059669]">
              {report.summary.type_counts['Preventive Maintenance'] || 0}
            </div>
          </div>
        </div>
      )}

      <div className="overflow-x-auto rounded-xl border border-[#E2E8F0] bg-white shadow-xs">
        <div className="flex items-center justify-between border-b border-[#E2E8F0] bg-[#F8FAFC] px-5 py-3">
          <span className="text-xs font-semibold text-[#1E293B]">
            In-Tab Report Preview ({report?.items.length || 0} rows)
          </span>
          {loading && <RefreshCw className="h-3.5 w-3.5 animate-spin text-[#14539A]" />}
        </div>

        <table className="w-full text-left text-xs">
          <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] uppercase text-[#64748B]">
            <tr>
              <th className="px-4 py-3">Date</th>
              <th className="px-4 py-3">Transformer</th>
              <th className="px-4 py-3">Location</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Risk</th>
              <th className="px-4 py-3">Technician Note</th>
              <th className="px-4 py-3">Parts Serviced</th>
              <th className="px-4 py-3">Repair</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#E2E8F0]">
            {(report?.items || []).map((r, idx) => (
              <tr
                key={`${r.transformer_id}-${r.date}-${idx}`}
                onClick={() => onSelectTransformer(r.transformer_id)}
                className="cursor-pointer transition hover:bg-[#F8FAFC]"
              >
                <td className="whitespace-nowrap px-4 py-3 font-mono text-[#64748B]">{r.date || 'N/A'}</td>
                <td className="whitespace-nowrap px-4 py-3 font-bold text-[#14539A]">
                  {r.transformer_id}
                </td>
                <td className="px-4 py-3 text-[#1E293B]">{r.location}</td>
                <td className="whitespace-nowrap px-4 py-3">
                  <span
                    className={`rounded px-2 py-0.5 text-[11px] font-semibold ${
                      r.notification_type === 'Breakdown Maintenance'
                        ? 'bg-[#FEE2E2] text-[#DC2626]'
                        : r.notification_type === 'Corrective Maintenance'
                          ? 'bg-[#FEF3C7] text-[#D97706]'
                          : 'bg-[#D1FAE5] text-[#059669]'
                    }`}
                  >
                    {r.notification_type}
                  </span>
                </td>
                <td className="whitespace-nowrap px-4 py-3">
                  <div className="flex items-center gap-1.5">
                    <span className="font-bold text-[#1E293B]">{r.risk_score}</span>
                    <RiskBadge category={r.risk_category} />
                  </div>
                </td>
                <td className="max-w-xs truncate px-4 py-3 text-[#1E293B]">{r.technician_note}</td>
                <td className="whitespace-nowrap px-4 py-3 text-[#64748B]">{r.parts_serviced}</td>
                <td className="whitespace-nowrap px-4 py-3 text-[#64748B]">
                  {r.repair_days !== null ? `${r.repair_days}d` : '—'}
                </td>
              </tr>
            ))}
            {report && report.items.length === 0 && (
              <tr>
                <td colSpan={8} className="px-4 py-8 text-center text-[#64748B]">
                  No records match this date range and filter combination.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};
