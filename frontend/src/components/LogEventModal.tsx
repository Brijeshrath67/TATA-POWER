import React, { useState } from 'react';
import { Loader2, PlusCircle, X } from 'lucide-react';
import { api } from '../api';
import type { TransformerRecord } from '../types';

interface Props {
  open: boolean;
  transformers: TransformerRecord[];
  onClose: () => void;
  onSuccess: (updated: TransformerRecord) => void;
}

export const LogEventModal: React.FC<Props> = ({ open, transformers, onClose, onSuccess }) => {
  const [transformerId, setTransformerId] = useState(transformers[0]?.transformer_id || 'DTR-020');
  const [notifType, setNotifType] = useState('Corrective Maintenance');
  const [parts, setParts] = useState('TRANSFORMER OIL');
  const [repairDays, setRepairDays] = useState(3);
  const [note, setNote] = useState('Oil topup and tyco box overheating observed during feeder check');
  const [submitting, setSubmitting] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setErr(null);
    try {
      const res = await api.logLiveEvent({
        transformer_id: transformerId,
        notification_type: notifType,
        parts_serviced: parts === 'NONE' ? null : parts,
        repair_days: repairDays,
        technician_note: note,
      });
      onSuccess(res.transformer);
      onClose();
    } catch (error) {
      setErr(error instanceof Error ? error.message : 'Failed to log live event');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs">
      <div className="w-full max-w-lg rounded-2xl border border-[#E2E8F0] bg-white p-6 shadow-xl">
        <div className="flex items-center justify-between border-b border-[#E2E8F0] pb-3">
          <div className="flex items-center gap-2 text-base font-bold text-[#1E293B]">
            <PlusCircle className="h-5 w-5 text-[#059669]" />
            Log Live Maintenance Event
          </div>
          <button onClick={onClose} className="rounded-lg p-1 text-[#64748B] hover:bg-[#F4F6F9] hover:text-[#1E293B]">
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          <label className="block text-xs font-medium text-[#1E293B]">
            Transformer ID
            <input
              list="dtr-id-options"
              value={transformerId}
              onChange={(e) => setTransformerId(e.target.value)}
              required
              className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-sm text-[#1E293B]"
              placeholder="e.g. DTR-020 or DTR-NEW-1"
            />
            <datalist id="dtr-id-options">
              {transformers.slice(0, 50).map((t) => (
                <option key={t.transformer_id} value={t.transformer_id}>
                  {t.functional_location_text}
                </option>
              ))}
            </datalist>
          </label>

          <div className="grid grid-cols-2 gap-3">
            <label className="block text-xs font-medium text-[#1E293B]">
              Notification Type
              <select
                value={notifType}
                onChange={(e) => setNotifType(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-sm text-[#1E293B]"
              >
                <option value="Breakdown Maintenance">Breakdown Maintenance</option>
                <option value="Corrective Maintenance">Corrective Maintenance</option>
                <option value="Preventive Maintenance">Preventive Maintenance</option>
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
          </div>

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

          <label className="block text-xs font-medium text-[#1E293B]">
            Technician Work Note (Processed Live by NLP & ML)
            <textarea
              rows={3}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              required
              className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-sm text-[#1E293B]"
            />
          </label>

          {err && <p className="text-xs text-[#DC2626]">{err}</p>}

          <button
            type="submit"
            disabled={submitting}
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#0B3B75] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#14539A] disabled:opacity-60"
          >
            {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <PlusCircle className="h-4 w-4" />}
            Submit & Re-Score Live
          </button>
        </form>
      </div>
    </div>
  );
};
