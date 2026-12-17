import React, { useState } from 'react';
import { Sparkles, Loader2 } from 'lucide-react';
import { api } from '../api';
import { RiskBadge } from './RiskBadge';
import type { RiskCategory } from '../types';

export const WhatIfPredictor: React.FC = () => {
  const [kva, setKva] = useState(63);
  const [corrective, setCorrective] = useState(2);
  const [breakdown, setBreakdown] = useState(0);
  const [preventive, setPreventive] = useState(0);
  const [repairDays, setRepairDays] = useState(6);
  const [note, setNote] = useState('tyco box heating and oil topup required');
  const [parts, setParts] = useState('TRANSFORMER OIL');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<Record<string, any> | null>(null);

  const handlePredict = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      const res = await api.predictCustom({
        transformer_id: 'DTR-SIM',
        functional_location_text: 'BCDD1 SIMULATED FEEDER',
        kva_rating: kva,
        total_events: Math.max(1, corrective + breakdown + preventive),
        breakdown_count: breakdown,
        corrective_count: corrective,
        preventive_count: preventive,
        mean_repair_days: repairDays,
        max_repair_days: repairDays,
        unresolved_non_pm_count: 0,
        days_since_last_event: 12,
        recent_90d_events: Math.max(1, corrective + breakdown),
        technician_note: note,
        parts_serviced: parts === 'NONE' ? null : parts,
      });
      setResult(res);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <form
        onSubmit={handlePredict}
        className="space-y-4 rounded-xl border border-[#E2E8F0] bg-white p-6 shadow-xs"
      >
        <div className="flex items-center gap-2">
          <Sparkles className="h-5 w-5 text-[#14539A]" />
          <h3 className="text-lg font-bold text-[#1E293B]">Live Transformer Risk Simulator</h3>
        </div>
        <p className="text-xs text-[#64748B]">
          Enter transformer parameters and technician notes to run real-time calibrated ML + NLP failure prediction.
        </p>

        <div className="grid grid-cols-2 gap-4">
          <label className="block text-xs font-medium text-[#1E293B]">
            Capacity (kVA)
            <select
              value={kva}
              onChange={(e) => setKva(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-sm text-[#1E293B]"
            >
              <option value={63}>63 kVA</option>
              <option value={100}>100 kVA</option>
              <option value={250}>250 kVA</option>
              <option value={500}>500 kVA</option>
              <option value={630}>630 kVA</option>
            </select>
          </label>

          <label className="block text-xs font-medium text-[#1E293B]">
            Parts Serviced
            <select
              value={parts}
              onChange={(e) => setParts(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-sm text-[#1E293B]"
            >
              <option value="TRANSFORMER OIL">TRANSFORMER OIL</option>
              <option value="BUCHHOLTZ RELAY">BUCHHOLTZ RELAY</option>
              <option value="BREATHER">BREATHER</option>
              <option value="SILICA GEL">SILICA GEL</option>
              <option value="TRANSFORMER">TRANSFORMER</option>
              <option value="NONE">None</option>
            </select>
          </label>

          <label className="block text-xs font-medium text-[#1E293B]">
            Corrective Visits
            <input
              type="number"
              min={0}
              max={20}
              value={corrective}
              onChange={(e) => setCorrective(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-sm text-[#1E293B]"
            />
          </label>

          <label className="block text-xs font-medium text-[#1E293B]">
            Past Breakdowns
            <input
              type="number"
              min={0}
              max={10}
              value={breakdown}
              onChange={(e) => setBreakdown(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-sm text-[#1E293B]"
            />
          </label>

          <label className="block text-xs font-medium text-[#1E293B]">
            Preventive (DTPM) Visits
            <input
              type="number"
              min={0}
              max={20}
              value={preventive}
              onChange={(e) => setPreventive(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-sm text-[#1E293B]"
            />
          </label>

          <label className="block text-xs font-medium text-[#1E293B]">
            Repair Duration (Days)
            <input
              type="number"
              min={0}
              max={120}
              value={repairDays}
              onChange={(e) => setRepairDays(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-sm text-[#1E293B]"
            />
          </label>
        </div>

        <label className="block text-xs font-medium text-[#1E293B]">
          Technician Work Note (NLP Input)
          <textarea
            rows={3}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="e.g., DTR oil topup, tyco box install, cable replacement..."
            className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-sm text-[#1E293B]"
          />
        </label>

        <button
          type="submit"
          disabled={loading}
          className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#0B3B75] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#14539A] disabled:opacity-60"
        >
          {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
          Predict 90-Day Failure Risk
        </button>
      </form>

      {/* Output Card */}
      <div className="rounded-xl border border-[#E2E8F0] bg-white p-6 shadow-xs">
        {!result ? (
          <div className="flex h-full flex-col items-center justify-center text-center text-[#64748B]">
            <Sparkles className="mb-3 h-8 w-8 text-[#CBD5E1]" />
            <p className="text-sm font-semibold text-[#1E293B]">No simulation run yet</p>
            <p className="mt-1 max-w-xs text-xs">
              Adjust the parameters on the left and click Predict to see the calibrated 90-day failure probability and maintenance plan.
            </p>
          </div>
        ) : (
          <div className="space-y-5">
            <div className="flex items-center justify-between border-b border-[#E2E8F0] pb-4">
              <div>
                <p className="text-xs text-[#64748B]">Predicted Risk Score</p>
                <p className="text-3xl font-bold text-[#1E293B]">
                  {result.risk_score} <span className="text-sm font-normal text-[#64748B]">/ 100</span>
                </p>
              </div>
              <div className="text-right">
                <RiskBadge category={result.risk_category as RiskCategory} size="md" />
                <p className="mt-1.5 text-xs font-medium text-[#D97706]">
                  90-Day Failure Prob: <span className="font-bold">{result.prob_90d_pct}%</span>
                </p>
              </div>
            </div>

            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                Recommended Action ({result.inspection_priority})
              </p>
              <p className="mt-1 text-sm font-semibold text-[#1E293B]">{result.headline_action}</p>
            </div>

            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                NLP-Detected Faults
              </p>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {(result.explanation?.extracted_faults || []).map((f: string) => (
                  <span
                    key={f}
                    className="rounded-md border border-[#FCD34D] bg-[#FEF3C7] px-2 py-0.5 text-xs font-medium text-[#92400E]"
                  >
                    {f}
                  </span>
                ))}
              </div>
            </div>

            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                Components to Inspect
              </p>
              <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-[#1E293B]">
                {(result.recommendations?.components_to_inspect || []).map((c: string) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
