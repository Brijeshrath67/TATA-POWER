import React from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  FileText,
  Wrench,
  X,
} from 'lucide-react';
import type { TransformerRecord } from '../types';
import { RiskBadge } from './RiskBadge';

interface Props {
  transformer: TransformerRecord | null;
  onClose: () => void;
}

export const TransformerModal: React.FC<Props> = ({ transformer, onClose }) => {
  if (!transformer) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs">
      <div className="max-h-[90vh] w-full max-w-4xl overflow-y-auto rounded-2xl border border-[#E2E8F0] bg-white shadow-xl">
        {/* Header */}
        <div className="sticky top-0 z-10 flex items-start justify-between border-b border-[#E2E8F0] bg-white/95 px-6 py-4 backdrop-blur">
          <div>
            <div className="flex items-center gap-3">
              <span className="rounded-md bg-[#E0F2FE] px-2.5 py-1 text-xs font-bold text-[#0B3B75]">
                Rank #{transformer.rank}
              </span>
              <h2 className="text-xl font-bold text-[#1E293B]">{transformer.transformer_id}</h2>
              <RiskBadge category={transformer.risk_category} size="md" />
            </div>
            <p className="mt-1 text-sm font-medium text-[#1E293B]">{transformer.functional_location_text}</p>
            <p className="text-xs text-[#64748B]">
              Maint ID: <span className="font-mono">{transformer.canonical_maint_id}</span> •{' '}
              {transformer.equipment_text} • Zone: {transformer.zone}
            </p>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#F4F6F9] hover:text-[#1E293B]"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="space-y-5 p-6">
          {/* Top Metrics */}
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
              <p className="text-xs font-medium text-[#64748B]">Failure Risk Score</p>
              <p className="mt-1 text-2xl font-bold text-[#1E293B]">
                {transformer.risk_score} <span className="text-xs font-normal text-[#64748B]">/ 100</span>
              </p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
              <p className="text-xs font-medium text-[#64748B]">90-Day Failure Prob</p>
              <p className="mt-1 text-2xl font-bold text-[#D97706]">{transformer.prob_90d_pct}%</p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
              <p className="text-xs font-medium text-[#64748B]">History (BD / Corr / PM)</p>
              <p className="mt-1 text-lg font-bold text-[#1E293B]">
                <span className="text-[#DC2626]">{transformer.breakdown_count}</span> /{' '}
                <span className="text-[#D97706]">{transformer.corrective_count}</span> /{' '}
                <span className="text-[#059669]">{transformer.preventive_count}</span>
              </p>
            </div>
            <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
              <p className="text-xs font-medium text-[#64748B]">Loading & Stress Index</p>
              <p className="mt-1 text-2xl font-bold text-[#14539A]">{transformer.loading_stress_index}</p>
            </div>
          </div>

          {/* Failure Risk Explanation */}
          <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-5">
            <div className="mb-3 flex items-center gap-2 text-sm font-bold text-[#1E293B]">
              <Activity className="h-4 w-4 text-[#14539A]" />
              Failure Risk Explanation
            </div>
            <div className="grid gap-4 md:grid-cols-2">
              <div className="space-y-3 text-sm">
                <div>
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                    Breakdown Patterns
                  </span>
                  <p className="text-[#1E293B]">{transformer.explanation.breakdown_patterns}</p>
                </div>
                <div>
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                    Repeated Maintenance Issues
                  </span>
                  <p className="text-[#1E293B]">{transformer.explanation.repeated_maintenance_issues}</p>
                </div>
                <div>
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                    Loading & Stress Patterns
                  </span>
                  <p className="text-[#1E293B]">{transformer.explanation.loading_stress_patterns}</p>
                </div>
                <div>
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                    Faults Extracted from Technician Notes (NLP)
                  </span>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {transformer.explanation.extracted_faults.map((f) => (
                      <span
                        key={f}
                        className="rounded-md border border-[#FCD34D] bg-[#FEF3C7] px-2 py-0.5 text-xs font-medium text-[#92400E]"
                      >
                        {f}
                      </span>
                    ))}
                  </div>
                </div>
              </div>

              <div className="space-y-2">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                  Main Contributing Risk Factors
                </span>
                {transformer.explanation.contributing_factors.map((cf, i) => (
                  <div
                    key={i}
                    className="rounded-lg border border-[#E2E8F0] bg-white p-3 text-xs"
                  >
                    <div className="flex items-center justify-between font-semibold text-[#1E293B]">
                      <span>{cf.factor}</span>
                      <span
                        className={
                          cf.impact === 'High'
                            ? 'text-[#DC2626]'
                            : cf.impact === 'Medium'
                              ? 'text-[#D97706]'
                              : 'text-[#059669]'
                        }
                      >
                        {cf.impact} Impact
                      </span>
                    </div>
                    <p className="mt-0.5 text-[#64748B]">{cf.detail}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Recommended Maintenance Actions */}
          <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-5">
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-bold text-[#1E293B]">
                <Wrench className="h-4 w-4 text-[#059669]" />
                Recommended Maintenance Actions
              </div>
              <span className="rounded-md bg-[#E0F2FE] px-2.5 py-1 text-xs font-semibold text-[#0B3B75]">
                {transformer.inspection_priority}
              </span>
            </div>

            <div className="grid gap-4 text-sm md:grid-cols-3">
              <div>
                <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                  Components to Inspect
                </p>
                <ul className="space-y-1.5 text-[#1E293B]">
                  {transformer.recommendations.components_to_inspect.map((c) => (
                    <li key={c} className="flex items-start gap-1.5">
                      <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#14539A]" />
                      <span>{c}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                  Potential Problems to Investigate
                </p>
                <ul className="space-y-1.5 text-[#1E293B]">
                  {transformer.recommendations.potential_problems.map((p) => (
                    <li key={p} className="flex items-start gap-1.5">
                      <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#D97706]" />
                      <span>{p}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                  Suggested Actions
                </p>
                <ul className="space-y-1.5 text-[#1E293B]">
                  {transformer.recommendations.suggested_actions.map((a) => (
                    <li key={a} className="flex items-start gap-1.5">
                      <Wrench className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#059669]" />
                      <span>{a}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>

          {/* Maintenance Timeline */}
          <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-5">
            <div className="mb-3 flex items-center gap-2 text-sm font-bold text-[#1E293B]">
              <FileText className="h-4 w-4 text-[#14539A]" />
              Historical Maintenance & Technician Notes ({transformer.timeline.length})
            </div>
            <div className="space-y-2">
              {transformer.timeline.map((ev, idx) => (
                <div
                  key={idx}
                  className="flex flex-col justify-between gap-2 rounded-lg border border-[#E2E8F0] bg-white p-3 sm:flex-row sm:items-center"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="flex items-center gap-1 font-mono text-xs text-[#64748B]">
                        <Clock className="h-3 w-3" /> {ev.date || 'N/A'}
                      </span>
                      <span
                        className={`rounded px-2 py-0.5 text-[11px] font-semibold ${
                          ev.type === 'Breakdown Maintenance'
                            ? 'bg-[#FEE2E2] text-[#DC2626]'
                            : ev.type === 'Corrective Maintenance'
                              ? 'bg-[#FEF3C7] text-[#D97706]'
                              : 'bg-[#D1FAE5] text-[#059669]'
                        }`}
                      >
                        {ev.type}
                      </span>
                      {ev.parts_serviced && (
                        <span className="rounded bg-[#F1F5F9] px-2 py-0.5 text-[11px] font-medium text-[#1E293B]">
                          Part: {ev.parts_serviced}
                        </span>
                      )}
                    </div>
                    <p className="mt-1 text-sm text-[#1E293B]">{ev.note}</p>
                  </div>
                  {ev.repair_days !== null && (
                    <span className="shrink-0 text-xs font-medium text-[#64748B]">
                      Repair: {ev.repair_days}d
                    </span>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
