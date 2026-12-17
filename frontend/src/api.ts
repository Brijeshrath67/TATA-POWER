import type {
  EdaResponse,
  ModelMetricsResponse,
  PriorityListItem,
  SummaryResponse,
  TransformerRecord,
} from './types';

const API_BASE = '/api';

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${url}`, init);
  if (!res.ok) {
    throw new Error(`API error ${res.status}: ${await res.text()}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getSummary: () => fetchJson<SummaryResponse>('/summary'),
  getTransformers: (params?: { risk_category?: string; zone?: string; search?: string }) => {
    const sp = new URLSearchParams();
    if (params?.risk_category && params.risk_category !== 'All') sp.set('risk_category', params.risk_category);
    if (params?.zone && params.zone !== 'All') sp.set('zone', params.zone);
    if (params?.search) sp.set('search', params.search);
    const qs = sp.toString();
    return fetchJson<{ total: number; items: TransformerRecord[] }>(`/transformers${qs ? `?${qs}` : ''}`);
  },
  getPriorityList: (includeMedium = true) =>
    fetchJson<{ total: number; items: PriorityListItem[] }>(`/priority-list?include_medium=${includeMedium}&limit=100`),
  getModelMetrics: () => fetchJson<ModelMetricsResponse>('/model-metrics'),
  getEda: () => fetchJson<EdaResponse>('/eda'),
  predictCustom: (payload: Record<string, unknown>) =>
    fetchJson<Record<string, unknown>>('/predict', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  logLiveEvent: (payload: Record<string, unknown>) =>
    fetchJson<{ status: string; last_updated: string; transformer: TransformerRecord }>('/events', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  retrainModel: () =>
    fetchJson<{ status: string; last_updated: string; best_model: string; best_model_roc_auc: number }>(
      '/retrain',
      { method: 'POST' },
    ),
  getReportPreview: (params: {
    days?: number | null;
    start_date?: string;
    end_date?: string;
    risk_category?: string;
    notification_type?: string;
  }) => {
    const sp = new URLSearchParams();
    if (params.days && params.days > 0) sp.set('days', String(params.days));
    if (params.start_date) sp.set('start_date', params.start_date);
    if (params.end_date) sp.set('end_date', params.end_date);
    if (params.risk_category && params.risk_category !== 'All') sp.set('risk_category', params.risk_category);
    if (params.notification_type && params.notification_type !== 'All')
      sp.set('notification_type', params.notification_type);
    return fetchJson<Record<string, any>>(`/reports/preview?${sp.toString()}`);
  },
  getReportCsvUrl: (params: {
    days?: number | null;
    start_date?: string;
    end_date?: string;
    risk_category?: string;
    notification_type?: string;
  }) => {
    const sp = new URLSearchParams();
    if (params.days && params.days > 0) sp.set('days', String(params.days));
    if (params.start_date) sp.set('start_date', params.start_date);
    if (params.end_date) sp.set('end_date', params.end_date);
    if (params.risk_category && params.risk_category !== 'All') sp.set('risk_category', params.risk_category);
    if (params.notification_type && params.notification_type !== 'All')
      sp.set('notification_type', params.notification_type);
    return `${API_BASE}/reports/export.csv?${sp.toString()}`;
  },
  exportCsvUrl: `${API_BASE}/export/priority-list.csv`,
};
