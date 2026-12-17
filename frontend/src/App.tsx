import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  AlertOctagon,
  AlertTriangle,
  BarChart3,
  Calendar,
  Check,
  CheckCircle2,
  ClipboardList,
  Clock,
  Download,
  FileText,
  LayoutDashboard,
  Lightbulb,
  Menu,
  PlusCircle,
  Search,
  Server,
  Sparkles,
  TrendingUp,
  X,
  Zap,
} from 'lucide-react';
import {
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from './api';
import { LoadingScreen } from './components/LoadingScreen';
import { LogEventModal } from './components/LogEventModal';
import { ReportsTab } from './components/ReportsTab';
import { RiskBadge } from './components/RiskBadge';
import { Sparkline } from './components/Sparkline';
import { TataPowerLogo } from './components/TataPowerLogo';
import { TransformerModal } from './components/TransformerModal';
import { WhatIfPredictor } from './components/WhatIfPredictor';
import type {
  EdaResponse,
  ModelMetricsResponse,
  PriorityListItem,
  SummaryResponse,
  TransformerRecord,
} from './types';

type TabKey = 'dashboard' | 'transformers' | 'analytics' | 'priority' | 'reports' | 'predictor';

const RISK_COLORS: Record<string, string> = {
  High: '#DC2626',
  Medium: '#D97706',
  Low: '#059669',
};

function priorityCode(priorityText: string): 'P1' | 'P2' | 'P3' | 'P4' {
  if (priorityText.startsWith('P1')) return 'P1';
  if (priorityText.startsWith('P2')) return 'P2';
  if (priorityText.startsWith('P3')) return 'P3';
  return 'P4';
}

const PRIORITY_BADGE: Record<string, string> = {
  P1: 'bg-[#FEE2E2] text-[#DC2626] border border-[#FCA5A5]',
  P2: 'bg-[#FEF3C7] text-[#D97706] border border-[#FCD34D]',
  P3: 'bg-[#E0F2FE] text-[#0284C7] border border-[#7DD3FC]',
  P4: 'bg-[#D1FAE5] text-[#059669] border border-[#6EE7B7]',
};

export default function App() {
  const [activeTab, setActiveTab] = useState<TabKey>('dashboard');
  const [summary, setSummary] = useState<SummaryResponse | null>(null);
  const [transformers, setTransformers] = useState<TransformerRecord[]>([]);
  const [priorityList, setPriorityList] = useState<PriorityListItem[]>([]);
  const [modelMetrics, setModelMetrics] = useState<ModelMetricsResponse | null>(null);
  const [eda, setEda] = useState<EdaResponse | null>(null);
  const [selectedTransformer, setSelectedTransformer] = useState<TransformerRecord | null>(null);
  const [spotlightIdx, setSpotlightIdx] = useState(0);

  const [riskFilter, setRiskFilter] = useState('All');
  const [zoneFilter, setZoneFilter] = useState('All');
  const [searchQuery, setSearchQuery] = useState('');
  const [includeMediumPriority, setIncludeMediumPriority] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [showSplash, setShowSplash] = useState(true);
  const [fadingSplash, setFadingSplash] = useState(false);
  const [splashSubtitle, setSplashSubtitle] = useState(
    'Initializing Predictive Maintenance Intelligence...',
  );
  const [autoSync] = useState(true);
  const [logModalOpen, setLogModalOpen] = useState(false);
  const [liveToast, setLiveToast] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  // Dynamic Transformer Health Trend date filter
  const [trendPreset, setTrendPreset] = useState<'30d' | '90d' | '180d' | 'all' | 'exact' | 'custom'>('180d');
  const [trendExactDate, setTrendExactDate] = useState<string>('2026-03-26');
  const [trendStart, setTrendStart] = useState<string>('2025-10-01');
  const [trendEnd, setTrendEnd] = useState<string>('2026-03-26');

  const loadAllData = async () => {
    const [sumRes, trRes, prioRes, metRes, edaRes] = await Promise.all([
      api.getSummary(),
      api.getTransformers(),
      api.getPriorityList(includeMediumPriority),
      api.getModelMetrics(),
      api.getEda(),
    ]);
    setSummary(sumRes);
    setTransformers(trRes.items);
    setPriorityList(prioRes.items);
    setModelMetrics(metRes);
    setEda(edaRes);
  };

  const handleTabChange = (nextTab: TabKey) => {
    if (nextTab === activeTab) return;
    setSplashSubtitle('Loading Workspace View...');
    setFadingSplash(false);
    setShowSplash(true);
    setActiveTab(nextTab);
    setTimeout(() => {
      setFadingSplash(true);
      setTimeout(() => setShowSplash(false), 450);
    }, 1000);
  };

  useEffect(() => {
    const startTime = Date.now();
    loadAllData()
      .then(() => {
        const elapsed = Date.now() - startTime;
        const remaining = Math.max(0, 2000 - elapsed);
        setTimeout(() => {
          setFadingSplash(true);
          setTimeout(() => setShowSplash(false), 450);
        }, remaining);
      })
      .catch((err) => {
        setShowSplash(false);
        setError(err instanceof Error ? err.message : 'Failed to load API data');
      });
  }, []);

  useEffect(() => {
    if (!autoSync) return;
    const timer = setInterval(() => {
      loadAllData().catch(() => {});
    }, 15000);
    return () => clearInterval(timer);
  }, [autoSync, includeMediumPriority]);

  useEffect(() => {
    api
      .getPriorityList(includeMediumPriority)
      .then((res) => setPriorityList(res.items))
      .catch(() => {});
  }, [includeMediumPriority]);

  const zones = useMemo(() => {
    const s = new Set(transformers.map((t) => t.zone));
    return ['All', ...Array.from(s).sort()];
  }, [transformers]);

  const filteredTransformers = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return transformers.filter((t) => {
      if (riskFilter !== 'All' && t.risk_category !== riskFilter) return false;
      if (zoneFilter !== 'All' && t.zone !== zoneFilter) return false;
      if (q && !t.transformer_id.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [transformers, riskFilter, zoneFilter, searchQuery]);

  const riskPieData = useMemo(() => {
    if (!summary) return [];
    const highTotal = (summary.risk_counts.Critical || 0) + (summary.risk_counts.High || 0);
    const highPct = Number(
      ((summary.risk_percentages.Critical || 0) + (summary.risk_percentages.High || 0)).toFixed(1),
    );
    return [
      { name: 'High Risk', value: highTotal, pct: highPct, color: RISK_COLORS.High },
      {
        name: 'Medium Risk',
        value: summary.risk_counts.Medium || 0,
        pct: summary.risk_percentages.Medium || 0,
        color: RISK_COLORS.Medium,
      },
      {
        name: 'Low Risk',
        value: summary.risk_counts.Low || 0,
        pct: summary.risk_percentages.Low || 0,
        color: RISK_COLORS.Low,
      },
    ];
  }, [summary]);

  const healthTrendData = useMemo(() => {
    const maxBound = summary?.date_range?.end || '2026-03-26';
    const minBound = summary?.date_range?.start || '2025-06-10';

    if (trendPreset === 'exact') {
      const targetDate = trendExactDate || maxBound;
      const rows: Array<Record<string, string | number | null>> = [];
      for (const tr of transformers) {
        const dayEvents = (tr.timeline || []).filter((ev) => ev.date === targetDate);
        if (dayEvents.length === 0) continue;
        const isHigh = tr.risk_category === 'Critical' || tr.risk_category === 'High';
        const isMed = tr.risk_category === 'Medium';
        const isLow = tr.risk_category === 'Low';
        rows.push({
          month: tr.transformer_id,
          'High Risk': isHigh ? tr.risk_score : null,
          'Medium Risk': isMed ? tr.risk_score : null,
          'Low Risk': isLow ? tr.risk_score : null,
          events: dayEvents.length,
        });
      }
      return rows;
    }

    let effStart = minBound;
    let effEnd = maxBound;

    if (trendPreset === 'custom') {
      effStart = trendStart || minBound;
      effEnd = trendEnd || maxBound;
    } else if (trendPreset !== 'all') {
      const days = trendPreset === '30d' ? 30 : trendPreset === '90d' ? 90 : 180;
      const endMs = new Date(`${maxBound}T00:00:00`).getTime();
      const startDt = new Date(endMs - days * 86400000);
      effStart = startDt.toISOString().slice(0, 10);
    }

    const spanDays = Math.max(
      1,
      Math.round(
        (new Date(`${effEnd}T00:00:00`).getTime() - new Date(`${effStart}T00:00:00`).getTime()) /
          86400000,
      ),
    );
    const groupByDay = spanDays <= 60;

    type Bucket = {
      highScores: number[];
      medScores: number[];
      lowScores: number[];
      events: number;
    };
    const buckets = new Map<string, Bucket>();

    for (const tr of transformers) {
      for (const ev of tr.timeline || []) {
        if (!ev.date) continue;
        if (ev.date < effStart || ev.date > effEnd) continue;
        const key = groupByDay ? ev.date.slice(5) : ev.date.slice(2, 7);
        const cur = buckets.get(key) || {
          highScores: [],
          medScores: [],
          lowScores: [],
          events: 0,
        };
        cur.events += 1;
        if (tr.risk_category === 'Critical' || tr.risk_category === 'High') {
          cur.highScores.push(tr.risk_score);
        } else if (tr.risk_category === 'Medium') {
          cur.medScores.push(tr.risk_score);
        } else {
          cur.lowScores.push(tr.risk_score);
        }
        buckets.set(key, cur);
      }
    }

    const avg = (arr: number[]) =>
      arr.length ? Number((arr.reduce((a, b) => a + b, 0) / arr.length).toFixed(1)) : null;

    const sortedKeys = Array.from(buckets.keys()).sort();
    return sortedKeys.map((key) => {
      const b = buckets.get(key)!;
      return {
        month: key,
        'High Risk': avg(b.highScores),
        'Medium Risk': avg(b.medScores),
        'Low Risk': avg(b.lowScores),
        events: b.events,
      };
    });
  }, [transformers, summary, trendPreset, trendExactDate, trendStart, trendEnd]);

  const spotlight = summary?.top_risk_transformers[spotlightIdx] || null;

  if (error) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F4F6F9] p-6">
        <div className="max-w-md rounded-2xl border border-[#FCA5A5] bg-white p-6 text-center shadow-sm">
          <AlertOctagon className="mx-auto mb-3 h-10 w-10 text-[#DC2626]" />
          <h2 className="text-lg font-bold text-[#1E293B]">Backend Connection Error</h2>
          <p className="mt-2 text-sm text-[#64748B]">{error}</p>
          <p className="mt-2 text-xs text-[#64748B]">
            Ensure the FastAPI server is running on port 8000.
          </p>
        </div>
      </div>
    );
  }

  if (!summary) {
    return <LoadingScreen fadingOut={fadingSplash} subtitle={splashSubtitle} />;
  }

  const navItems: Array<{ key: TabKey; label: string; icon: React.ReactNode }> = [
    { key: 'dashboard', label: 'Dashboard', icon: <LayoutDashboard className="h-4 w-4" /> },
    { key: 'transformers', label: 'Transformers', icon: <Server className="h-4 w-4" /> },
    { key: 'analytics', label: 'Analytics', icon: <BarChart3 className="h-4 w-4" /> },
    { key: 'priority', label: 'Maintenance Plan', icon: <ClipboardList className="h-4 w-4" /> },
    { key: 'reports', label: 'Reports', icon: <FileText className="h-4 w-4" /> },
    { key: 'predictor', label: 'Live Predictor', icon: <Sparkles className="h-4 w-4" /> },
  ];

  return (
    <div className="flex min-h-screen bg-[#F4F6F9] text-[#1E293B] lg:h-screen lg:overflow-hidden">
      {showSplash && <LoadingScreen fadingOut={fadingSplash} subtitle={splashSubtitle} />}

      {/* Collapsible 3-line Corporate Sidebar Drawer */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-900/35 backdrop-blur-[1px]"
          onClick={() => setSidebarOpen(false)}
        />
      )}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-64 flex-col justify-between overflow-hidden border-r border-[#E2E8F0] bg-white p-4 shadow-xl transition-transform duration-300 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div>
          <div className="mb-7 flex items-center justify-between border-b border-[#E2E8F0] pb-4 pt-1">
            <TataPowerLogo variant="full" />
            <button
              onClick={() => setSidebarOpen(false)}
              className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#F4F6F9] hover:text-[#1E293B]"
              title="Collapse sidebar"
            >
              <X className="h-5 w-5" />
            </button>
          </div>

          <nav className="space-y-1.5">
            {navItems.map((item) => (
              <button
                key={item.key}
                onClick={() => {
                  setSidebarOpen(false);
                  handleTabChange(item.key);
                }}
                className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
                  activeTab === item.key
                    ? 'bg-[#0B3B75] text-white shadow-xs'
                    : 'text-[#1E293B] hover:bg-[#F4F6F9] hover:text-[#0B3B75]'
                }`}
              >
                {item.icon}
                {item.label}
              </button>
            ))}
          </nav>
        </div>

        <div className="border-t border-[#E2E8F0] pt-4 text-center">
          <p className="text-xs font-semibold leading-snug text-[#0B3B75]">
            Reliable Power.
            <br />A Brighter Tomorrow.
          </p>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col lg:h-screen lg:overflow-y-auto">
        {/* Authentic Tata Corporate Navy Top Header */}
        <header className="relative shrink-0 border-b border-[#082C59] bg-[#0B3B75] px-3 py-2.5 text-white shadow-xs sm:px-6 sm:py-3">
          <div className="flex items-center justify-between gap-2 sm:gap-4">
            <div className="flex min-w-0 items-center gap-2.5 sm:gap-3.5">
              <button
                onClick={() => setSidebarOpen((v) => !v)}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-white/20 bg-white/10 text-white transition hover:bg-white/20 sm:h-10 sm:w-10 sm:rounded-xl"
                title="Open navigation menu"
                aria-label="Toggle navigation menu"
              >
                <Menu className="h-5 w-5" />
              </button>
              <div className="hidden sm:block">
                <TataPowerLogo variant="full" />
              </div>
              <div className="flex h-9 shrink-0 items-center justify-center rounded-lg bg-white px-2 sm:hidden">
                <TataPowerLogo variant="icon" className="h-6 w-auto" />
              </div>
              <div className="min-w-0 border-l border-white/20 pl-2.5 sm:pl-3.5">
                <h1 className="truncate text-sm font-bold tracking-tight text-white sm:text-xl">
                  <span className="sm:hidden">DTR Predictive AI</span>
                  <span className="hidden sm:inline">Predictive Maintenance of Distribution Transformers</span>
                </h1>
                <p className="hidden text-xs text-slate-200 sm:block">
                  AI-Powered Insights for a More Reliable Power Supply
                </p>
                <p className="truncate text-[10px] text-slate-200 sm:hidden">
                  Tata Power Distribution
                </p>
              </div>
            </div>

            <div className="flex shrink-0 items-center">
              <button
                onClick={() => setLogModalOpen(true)}
                className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg bg-[#059669] px-2.5 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-[#047857] sm:px-3.5"
              >
                <PlusCircle className="h-3.5 w-3.5" />
                <span className="sm:hidden">Log</span>
                <span className="hidden sm:inline">Log Live Event</span>
              </button>
            </div>
          </div>
        </header>

        <main className="flex-1 space-y-3 p-3 pb-20 sm:space-y-3.5 sm:p-4 sm:pb-4">
          {/* TAB 1: DASHBOARD */}
          {activeTab === 'dashboard' && (
            <>
              {/* Top 4 KPI Cards (2x2 on mobile, 4-col on desktop) */}
              <div className="grid grid-cols-2 gap-2.5 sm:gap-4 xl:grid-cols-4">
                <div className="flex items-center justify-between rounded-xl border border-[#E2E8F0] bg-white px-3.5 py-3 shadow-xs sm:px-5 sm:py-3.5">
                  <div className="flex items-center gap-2.5 sm:gap-3.5">
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#E0F2FE] text-[#0B3B75] sm:h-11 sm:w-11">
                      <Server className="h-5 w-5 sm:h-6 sm:w-6" />
                    </div>
                    <div>
                      <div className="text-xl font-extrabold tracking-tight text-[#1E293B] sm:text-2xl">
                        {summary.total_transformers}
                      </div>
                      <div className="text-[11px] font-medium text-[#64748B] sm:text-xs">Transformers</div>
                      <div className="mt-0.5 text-[11px] font-semibold text-[#059669] sm:text-xs">
                        ↑ {summary.total_records} logs
                      </div>
                    </div>
                  </div>
                  <div className="hidden sm:block">
                    <Sparkline color="#14539A" />
                  </div>
                </div>

                <div className="flex items-center justify-between rounded-xl border border-[#E2E8F0] bg-white px-3.5 py-3 shadow-xs sm:px-5 sm:py-3.5">
                  <div className="flex items-center gap-2.5 sm:gap-3.5">
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#FEE2E2] text-[#DC2626] sm:h-11 sm:w-11">
                      <AlertTriangle className="h-5 w-5 sm:h-6 sm:w-6" />
                    </div>
                    <div>
                      <div className="text-xl font-extrabold tracking-tight text-[#1E293B] sm:text-2xl">
                        {summary.high_or_critical_count}
                      </div>
                      <div className="text-[11px] font-medium text-[#64748B] sm:text-xs">High Risk</div>
                      <div className="mt-0.5 text-[11px] font-semibold text-[#DC2626] sm:text-xs">
                        {summary.high_or_critical_pct}%
                      </div>
                    </div>
                  </div>
                  <div className="hidden sm:block">
                    <Sparkline color="#DC2626" points="0,24 16,18 32,20 48,14 64,17 80,8 100,6" />
                  </div>
                </div>

                <div className="flex items-center justify-between rounded-xl border border-[#E2E8F0] bg-white px-3.5 py-3 shadow-xs sm:px-5 sm:py-3.5">
                  <div className="flex items-center gap-2.5 sm:gap-3.5">
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#FEF3C7] text-[#D97706] sm:h-11 sm:w-11">
                      <AlertCircle className="h-5 w-5 sm:h-6 sm:w-6" />
                    </div>
                    <div>
                      <div className="text-xl font-extrabold tracking-tight text-[#1E293B] sm:text-2xl">
                        {summary.risk_counts.Medium}
                      </div>
                      <div className="text-[11px] font-medium text-[#64748B] sm:text-xs">Medium Risk</div>
                      <div className="mt-0.5 text-[11px] font-semibold text-[#D97706] sm:text-xs">
                        {summary.risk_percentages.Medium}%
                      </div>
                    </div>
                  </div>
                  <div className="hidden sm:block">
                    <Sparkline color="#D97706" points="0,22 18,24 35,16 52,19 70,12 85,15 100,7" />
                  </div>
                </div>

                <div className="flex items-center justify-between rounded-xl border border-[#E2E8F0] bg-white px-3.5 py-3 shadow-xs sm:px-5 sm:py-3.5">
                  <div className="flex items-center gap-2.5 sm:gap-3.5">
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#D1FAE5] text-[#059669] sm:h-11 sm:w-11">
                      <Check className="h-5 w-5 stroke-[2.5] sm:h-6 sm:w-6" />
                    </div>
                    <div>
                      <div className="text-xl font-extrabold tracking-tight text-[#1E293B] sm:text-2xl">
                        {summary.risk_counts.Low}
                      </div>
                      <div className="text-[11px] font-medium text-[#64748B] sm:text-xs">Low Risk</div>
                      <div className="mt-0.5 text-[11px] font-semibold text-[#059669] sm:text-xs">
                        {summary.risk_percentages.Low}%
                      </div>
                    </div>
                  </div>
                  <div className="hidden sm:block">
                    <Sparkline color="#059669" points="0,25 20,21 38,23 58,15 76,12 90,9 100,5" />
                  </div>
                </div>
              </div>

              {/* Middle Row: Risk Distribution | Transformer Health Trend | Top Risk Transformers */}
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
                {/* Risk Distribution */}
                <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-xs sm:p-5 xl:col-span-4">
                  <div className="mb-3 flex items-center gap-2 text-sm font-bold text-[#1E293B]">
                    <BarChart3 className="h-4 w-4 text-[#14539A]" />
                    Risk Distribution
                  </div>
                  <div className="flex items-center gap-3 sm:gap-4">
                    <div className="relative h-40 w-36 shrink-0 sm:h-48 sm:w-44">
                      <ResponsiveContainer width="100%" height="100%">
                        <PieChart>
                          <Pie
                            data={riskPieData}
                            dataKey="value"
                            nameKey="name"
                            cx="50%"
                            cy="50%"
                            innerRadius={48}
                            outerRadius={74}
                            stroke="none"
                          >
                            {riskPieData.map((entry) => (
                              <Cell key={entry.name} fill={entry.color} />
                            ))}
                          </Pie>
                          <Tooltip
                            contentStyle={{
                              backgroundColor: '#FFFFFF',
                              borderColor: '#E2E8F0',
                              borderRadius: '0.75rem',
                              color: '#1E293B',
                              boxShadow: '0 4px 12px rgba(15,23,42,0.08)',
                            }}
                            itemStyle={{ color: '#1E293B', fontWeight: 600 }}
                            labelStyle={{ color: '#1E293B', fontWeight: 600 }}
                          />
                        </PieChart>
                      </ResponsiveContainer>
                      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
                        <span className="text-lg font-extrabold text-[#1E293B]">100%</span>
                        <span className="text-[11px] text-[#64748B]">Total</span>
                      </div>
                    </div>

                    <div className="space-y-3.5 text-xs">
                      {riskPieData.map((item) => (
                        <div key={item.name} className="flex items-start gap-2.5">
                          <span
                            className="mt-1 h-2.5 w-2.5 shrink-0 rounded-full"
                            style={{ backgroundColor: item.color }}
                          />
                          <div>
                            <div className="font-semibold text-[#1E293B]">{item.name}</div>
                            <div className="font-bold text-[#1E293B]">
                              {item.pct}%{' '}
                              <span className="font-normal text-[#64748B]">({item.value})</span>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                {/* Transformer Health Trend */}
                <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-xs xl:col-span-5">
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-sm font-bold text-[#1E293B]">
                      <TrendingUp className="h-4 w-4 text-[#14539A]" />
                      Transformer Health Trend
                    </div>
                    <select
                      value={trendPreset}
                      onChange={(e) =>
                        setTrendPreset(
                          e.target.value as '30d' | '90d' | '180d' | 'all' | 'exact' | 'custom',
                        )
                      }
                      className="rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] px-2.5 py-1 text-[11px] font-medium text-[#1E293B]"
                    >
                      <option value="30d">Last 30 Days</option>
                      <option value="90d">Last 90 Days</option>
                      <option value="180d">Last 6 Months</option>
                      <option value="all">All Dataset Dates</option>
                      <option value="exact">Exact Date</option>
                      <option value="custom">Date Range (X to Y)</option>
                    </select>
                  </div>
                  {trendPreset === 'exact' && (
                    <div className="mb-2 flex flex-wrap items-center gap-2 text-[11px] text-[#64748B]">
                      <span>Exact Date:</span>
                      <input
                        type="date"
                        min={summary.date_range.start}
                        max={summary.date_range.end}
                        value={trendExactDate}
                        onChange={(e) => setTrendExactDate(e.target.value)}
                        className="rounded border border-[#CBD5E1] bg-white px-2 py-0.5 text-[11px] text-[#1E293B]"
                      />
                    </div>
                  )}
                  {trendPreset === 'custom' && (
                    <div className="mb-2 flex flex-wrap items-center gap-2 text-[11px] text-[#64748B]">
                      <span>From:</span>
                      <input
                        type="date"
                        min={summary.date_range.start}
                        max={trendEnd}
                        value={trendStart}
                        onChange={(e) => setTrendStart(e.target.value)}
                        className="rounded border border-[#CBD5E1] bg-white px-2 py-0.5 text-[11px] text-[#1E293B]"
                      />
                      <span>To:</span>
                      <input
                        type="date"
                        min={trendStart}
                        max={summary.date_range.end}
                        value={trendEnd}
                        onChange={(e) => setTrendEnd(e.target.value)}
                        className="rounded border border-[#CBD5E1] bg-white px-2 py-0.5 text-[11px] text-[#1E293B]"
                      />
                    </div>
                  )}
                  <div className="h-48">
                    {healthTrendData.length === 0 ? (
                      <div className="flex h-full items-center justify-center text-center text-xs text-[#64748B]">
                        No maintenance events recorded in this exact date/range ({summary.date_range.start} to{' '}
                        {summary.date_range.end}).
                      </div>
                    ) : (
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={healthTrendData}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                          <XAxis dataKey="month" tick={{ fill: '#64748B', fontSize: 11 }} />
                          <YAxis domain={[0, 100]} tick={{ fill: '#64748B', fontSize: 11 }} />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: '#FFFFFF',
                              borderColor: '#E2E8F0',
                              borderRadius: '0.75rem',
                              color: '#1E293B',
                              boxShadow: '0 4px 12px rgba(15,23,42,0.08)',
                            }}
                            itemStyle={{ color: '#1E293B', fontWeight: 600 }}
                            labelStyle={{ color: '#1E293B', fontWeight: 600 }}
                          />
                          <Line
                            type="monotone"
                            dataKey="High Risk"
                            stroke="#DC2626"
                            strokeWidth={2.5}
                            dot={{ r: 3.5 }}
                            connectNulls
                          />
                          <Line
                            type="monotone"
                            dataKey="Medium Risk"
                            stroke="#D97706"
                            strokeWidth={2.5}
                            dot={{ r: 3.5 }}
                            connectNulls
                          />
                          <Line
                            type="monotone"
                            dataKey="Low Risk"
                            stroke="#059669"
                            strokeWidth={2.5}
                            dot={{ r: 3.5 }}
                            connectNulls
                          />
                        </LineChart>
                      </ResponsiveContainer>
                    )}
                  </div>
                  <div className="mt-1 flex items-center justify-center gap-5 text-[11px] font-medium text-[#64748B]">
                    <span className="flex items-center gap-1.5">
                      <span className="h-2 w-2 rounded-full bg-[#DC2626]" /> High Risk
                    </span>
                    <span className="flex items-center gap-1.5">
                      <span className="h-2 w-2 rounded-full bg-[#D97706]" /> Medium Risk
                    </span>
                    <span className="flex items-center gap-1.5">
                      <span className="h-2 w-2 rounded-full bg-[#059669]" /> Low Risk
                    </span>
                  </div>
                </div>

                {/* Top Risk Transformers */}
                <div className="flex flex-col justify-between rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-xs xl:col-span-3">
                  <div>
                    <div className="mb-3 flex items-center gap-2 text-sm font-bold text-[#1E293B]">
                      <AlertTriangle className="h-4 w-4 text-[#DC2626]" />
                      Top Risk Transformers
                    </div>
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-[#E2E8F0] text-[11px] text-[#64748B]">
                        <tr>
                          <th className="pb-2">#</th>
                          <th className="pb-2">Transformer ID</th>
                          <th className="pb-2">Risk Score</th>
                          <th className="pb-2 text-right">Priority</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E2E8F0]">
                        {summary.top_risk_transformers.map((t, idx) => {
                          const pCode = priorityCode(t.inspection_priority);
                          return (
                            <tr
                              key={t.transformer_id}
                              onClick={() => setSpotlightIdx(idx)}
                              className={`cursor-pointer transition ${
                                spotlightIdx === idx ? 'bg-[#EFF6FF]' : 'hover:bg-[#F8FAFC]'
                              }`}
                            >
                              <td className="py-2 font-mono text-[#64748B]">{t.rank}</td>
                              <td className="py-2 font-semibold text-[#1E293B]">{t.transformer_id}</td>
                              <td className="py-2 font-bold text-[#DC2626]">{t.risk_score}%</td>
                              <td className="py-2 text-right">
                                <span
                                  className={`inline-block rounded px-1.5 py-0.5 text-[10px] font-bold ${PRIORITY_BADGE[pCode]}`}
                                >
                                  {pCode}
                                </span>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>

                  <button
                    onClick={() => handleTabChange('transformers')}
                    className="mt-3 flex w-full items-center justify-center gap-2 rounded-lg bg-[#0B3B75] py-2 text-xs font-semibold text-white transition hover:bg-[#14539A]"
                  >
                    <Calendar className="h-3.5 w-3.5" />
                    View Full List →
                  </button>
                </div>
              </div>

              {/* Bottom Row: Transformer Details | Maintenance Recommendation | Key Insights */}
              {spotlight && (
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
                  {/* Transformer Details */}
                  <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-xs">
                    <div className="mb-3 flex items-center justify-between">
                      <div className="flex items-center gap-2 text-sm font-bold text-[#1E293B]">
                        <Server className="h-4 w-4 text-[#14539A]" />
                        Transformer Details
                      </div>
                      <button
                        onClick={() => setSelectedTransformer(spotlight)}
                        className="rounded-lg bg-[#E0F2FE] px-2.5 py-1 text-[11px] font-semibold text-[#0B3B75] hover:bg-[#BAE6FD]"
                      >
                        View Details →
                      </button>
                    </div>

                    <div className="flex gap-4">
                      <img
                        src="/transformer-unit.png"
                        alt={spotlight.transformer_id}
                        className="h-36 w-28 shrink-0 rounded-xl border border-[#E2E8F0] object-cover"
                      />
                      <div className="min-w-0 flex-1 space-y-1.5 text-xs">
                        <div className="flex justify-between gap-2">
                          <span className="text-[#64748B]">ID</span>
                          <span className="font-bold text-[#1E293B]">{spotlight.transformer_id}</span>
                        </div>
                        <div className="flex justify-between gap-2">
                          <span className="text-[#64748B]">Location</span>
                          <span className="truncate text-right font-medium text-[#1E293B]">
                            {spotlight.functional_location_text}
                          </span>
                        </div>
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[#64748B]">Risk Score</span>
                          <div className="flex items-center gap-1.5">
                            <span className="text-base font-extrabold text-[#DC2626]">
                              {spotlight.risk_score}%
                            </span>
                            <RiskBadge category={spotlight.risk_category} />
                          </div>
                        </div>

                        <div className="pt-1">
                          <div className="mb-1 text-[11px] font-semibold text-[#1E293B]">
                            Key Indicators:
                          </div>
                          <ul className="space-y-1 text-[11px] text-[#64748B]">
                            {spotlight.explanation.contributing_factors.slice(0, 3).map((cf, i) => (
                              <li key={i} className="flex items-start gap-1.5">
                                <span className="mt-0.5 flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-full bg-[#DC2626] text-[9px] font-bold text-white">
                                  !
                                </span>
                                <span className="truncate text-[#1E293B]">{cf.factor}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* Maintenance Recommendation */}
                  <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-xs">
                    <div className="mb-3 flex items-center gap-2 text-sm font-bold text-[#1E293B]">
                      <Lightbulb className="h-4 w-4 text-[#D97706]" />
                      Maintenance Recommendation
                    </div>

                    <div className="flex items-start gap-3 rounded-xl border border-[#FCA5A5] bg-[#FEE2E2] p-3.5 text-[#991B1B]">
                      <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#DC2626] text-white">
                        <AlertTriangle className="h-4 w-4" />
                      </div>
                      <div>
                        <div className="text-sm font-extrabold">
                          {spotlight.risk_category === 'Critical'
                            ? 'Inspect Immediately'
                            : 'Urgent Inspection Required'}
                        </div>
                        <p className="mt-0.5 text-xs font-medium leading-snug">
                          Transformer {spotlight.transformer_id} has a {spotlight.prob_90d_pct}%
                          predicted risk of failure in next 90 days.
                        </p>
                      </div>
                    </div>

                    <ul className="mt-3.5 space-y-2 text-xs text-[#1E293B]">
                      {spotlight.recommendations.suggested_actions.slice(0, 3).map((act, i) => (
                        <li key={i} className="flex items-start gap-2">
                          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#059669]" />
                          <span>{act}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  {/* Key Insights */}
                  <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-xs">
                    <div className="mb-3 flex items-center gap-2 text-sm font-bold text-[#1E293B]">
                      <Sparkles className="h-4 w-4 text-[#14539A]" />
                      Key Insights
                    </div>
                    <ul className="space-y-3 text-xs text-[#1E293B]">
                      <li className="flex items-start gap-2.5">
                        <TrendingUp className="mt-0.5 h-4 w-4 shrink-0 text-[#D97706]" />
                        <span>
                          <span className="font-bold text-[#1E293B]">
                            {summary.high_or_critical_pct}%
                          </span>{' '}
                          of transformers ({summary.high_or_critical_count}/{summary.total_transformers}
                          ) are at High or Critical risk.
                        </span>
                      </li>
                      {summary.zone_risk_breakdown[0] && (
                        <li className="flex items-start gap-2.5">
                          <Zap className="mt-0.5 h-4 w-4 shrink-0 text-[#D97706]" />
                          <span>
                            High-risk units are concentrated in{' '}
                            <span className="font-bold text-[#1E293B]">
                              {summary.zone_risk_breakdown[0].zone}
                            </span>{' '}
                            ({summary.zone_risk_breakdown[0].critical_high} units).
                          </span>
                        </li>
                      )}
                      <li className="flex items-start gap-2.5">
                        <Clock className="mt-0.5 h-4 w-4 shrink-0 text-[#14539A]" />
                        <span>
                          Calibrated{' '}
                          <span className="font-bold text-[#1E293B]">{summary.best_model}</span> model
                          achieves{' '}
                          <span className="font-bold text-[#059669]">
                            {summary.best_model_roc_auc}
                          </span>{' '}
                          ROC-AUC.
                        </span>
                      </li>
                      <li className="flex items-start gap-2.5">
                        <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#059669]" />
                        <span>
                          Overall fleet health is{' '}
                          <span className="font-bold text-[#059669]">Good</span> (
                          {summary.risk_percentages.Low}% Low Risk).
                        </span>
                      </li>
                    </ul>
                  </div>
                </div>
              )}
            </>
          )}

          {/* TAB 2: ALL TRANSFORMERS RANKED */}
          {activeTab === 'transformers' && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-3 rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-xs">
                <div className="relative min-w-[220px] flex-1">
                  <Search className="absolute left-3 top-2.5 h-4 w-4 text-[#64748B]" />
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search by Transformer ID (e.g. DTR-050)..."
                    className="w-full rounded-lg border border-[#CBD5E1] bg-white py-2 pl-9 pr-3 text-sm text-[#1E293B] placeholder-[#94A3B8]"
                  />
                </div>
                <select
                  value={riskFilter}
                  onChange={(e) => setRiskFilter(e.target.value)}
                  className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-sm text-[#1E293B]"
                >
                  <option value="All">All Risk Categories</option>
                  <option value="Critical">Critical</option>
                  <option value="High">High</option>
                  <option value="Medium">Medium</option>
                  <option value="Low">Low</option>
                </select>
                <select
                  value={zoneFilter}
                  onChange={(e) => setZoneFilter(e.target.value)}
                  className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-sm text-[#1E293B]"
                >
                  {zones.map((z) => (
                    <option key={z} value={z}>
                      {z === 'All' ? 'All Zones' : z}
                    </option>
                  ))}
                </select>
                <span className="text-xs font-medium text-[#64748B]">
                  Showing {filteredTransformers.length} of {transformers.length}
                </span>
              </div>

              <div className="overflow-x-auto rounded-xl border border-[#E2E8F0] bg-white shadow-xs">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-xs uppercase text-[#64748B]">
                    <tr>
                      <th className="px-4 py-3">Rank</th>
                      <th className="px-4 py-3">Transformer</th>
                      <th className="px-4 py-3">Location</th>
                      <th className="px-4 py-3">kVA</th>
                      <th className="px-4 py-3">Risk Score</th>
                      <th className="px-4 py-3">90d Prob</th>
                      <th className="px-4 py-3">Category</th>
                      <th className="px-4 py-3">BD / Corr / PM</th>
                      <th className="px-4 py-3">Recommended Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E2E8F0]">
                    {filteredTransformers.map((t) => (
                      <tr
                        key={t.transformer_id}
                        onClick={() => setSelectedTransformer(t)}
                        className="cursor-pointer transition hover:bg-[#F8FAFC]"
                      >
                        <td className="px-4 py-3 font-mono text-xs text-[#64748B]">#{t.rank}</td>
                        <td className="px-4 py-3 font-bold text-[#14539A]">{t.transformer_id}</td>
                        <td className="px-4 py-3 text-[#1E293B]">{t.functional_location_text}</td>
                        <td className="px-4 py-3 text-[#64748B]">{t.kva_rating}</td>
                        <td className="px-4 py-3 font-bold text-[#1E293B]">{t.risk_score}</td>
                        <td className="px-4 py-3 font-semibold text-[#D97706]">{t.prob_90d_pct}%</td>
                        <td className="px-4 py-3">
                          <RiskBadge category={t.risk_category} />
                        </td>
                        <td className="px-4 py-3 text-xs font-medium">
                          <span className="text-[#DC2626]">{t.breakdown_count}</span> /{' '}
                          <span className="text-[#D97706]">{t.corrective_count}</span> /{' '}
                          <span className="text-[#059669]">{t.preventive_count}</span>
                        </td>
                        <td className="max-w-xs truncate px-4 py-3 text-xs text-[#64748B]">
                          {t.headline_action}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* TAB 3: MAINTENANCE PRIORITY LIST */}
          {activeTab === 'priority' && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-xs">
                <div>
                  <h2 className="text-base font-bold text-[#1E293B]">Actionable Maintenance Priority List</h2>
                  <p className="text-xs text-[#64748B]">
                    Ranked inspection queue with target components and NLP-detected faults.
                  </p>
                </div>
                <div className="flex items-center gap-4">
                  <label className="flex items-center gap-2 text-xs font-medium text-[#1E293B]">
                    <input
                      type="checkbox"
                      checked={includeMediumPriority}
                      onChange={(e) => setIncludeMediumPriority(e.target.checked)}
                      className="rounded border-[#CBD5E1]"
                    />
                    Include Medium Risk Units
                  </label>
                  <a
                    href={api.exportCsvUrl}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[#0B3B75] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#14539A]"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Export CSV
                  </a>
                </div>
              </div>

              <div className="overflow-x-auto rounded-xl border border-[#E2E8F0] bg-white shadow-xs">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-xs uppercase text-[#64748B]">
                    <tr>
                      <th className="px-4 py-3">Rank</th>
                      <th className="px-4 py-3">Transformer</th>
                      <th className="px-4 py-3">Location</th>
                      <th className="px-4 py-3">Risk</th>
                      <th className="px-4 py-3">Priority</th>
                      <th className="px-4 py-3">Recommended Action</th>
                      <th className="px-4 py-3">Components</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E2E8F0]">
                    {priorityList.map((item) => (
                      <tr
                        key={item.transformer_id}
                        onClick={() => {
                          const found = transformers.find((t) => t.transformer_id === item.transformer_id);
                          if (found) setSelectedTransformer(found);
                        }}
                        className="cursor-pointer transition hover:bg-[#F8FAFC]"
                      >
                        <td className="px-4 py-3 font-mono text-xs text-[#64748B]">#{item.rank}</td>
                        <td className="px-4 py-3 font-bold text-[#14539A]">{item.transformer_id}</td>
                        <td className="px-4 py-3 text-[#1E293B]">{item.location}</td>
                        <td className="px-4 py-3">
                          <RiskBadge category={item.risk_category} />
                        </td>
                        <td className="px-4 py-3 text-xs text-[#64748B]">{item.inspection_priority}</td>
                        <td className="px-4 py-3 text-xs font-medium text-[#1E293B]">{item.recommended_action}</td>
                        <td className="px-4 py-3 text-xs text-[#14539A]">
                          {item.components_to_inspect.join(', ')}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* TAB 4: ANALYTICS & ML */}
          {activeTab === 'analytics' && modelMetrics && eda && (
            <div className="space-y-6">
              <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-xs">
                <h3 className="text-base font-bold text-[#1E293B]">
                  ML Model Evaluation ({modelMetrics.cv_folds}-Fold Stratified Cross-Validation)
                </h3>
                <p className="mt-1 text-xs text-[#64748B]">
                  Selected Best Model:{' '}
                  <span className="font-semibold text-[#059669]">{modelMetrics.best_model}</span>{' '}
                  (Calibrated with Sigmoid Platt Scaling for 90-day failure probability)
                </p>
                <div className="mt-4 overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-xs uppercase text-[#64748B]">
                      <tr>
                        <th className="px-4 py-2.5">Model</th>
                        <th className="px-4 py-2.5">ROC-AUC</th>
                        <th className="px-4 py-2.5">PR-AUC</th>
                        <th className="px-4 py-2.5">F1 Score</th>
                        <th className="px-4 py-2.5">Precision</th>
                        <th className="px-4 py-2.5">Recall</th>
                        <th className="px-4 py-2.5">Brier Score</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E2E8F0]">
                      {modelMetrics.models.map((m) => (
                        <tr key={m.model}>
                          <td className="px-4 py-2.5 font-semibold text-[#1E293B]">{m.model}</td>
                          <td className="px-4 py-2.5 font-bold text-[#059669]">{m.roc_auc}</td>
                          <td className="px-4 py-2.5 font-semibold text-[#14539A]">{m.pr_auc}</td>
                          <td className="px-4 py-2.5 text-[#1E293B]">{m.f1}</td>
                          <td className="px-4 py-2.5 text-[#1E293B]">{m.precision}</td>
                          <td className="px-4 py-2.5 text-[#1E293B]">{m.recall}</td>
                          <td className="px-4 py-2.5 text-[#64748B]">{m.brier_score}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="grid gap-6 lg:grid-cols-2">
                <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-xs">
                  <h3 className="text-sm font-bold text-[#1E293B]">NLP-Extracted Fault Signals</h3>
                  <div className="mt-3 space-y-2.5">
                    {eda.top_fault_tags.slice(0, 8).map((item) => (
                      <div key={item.fault} className="flex items-center justify-between text-xs">
                        <span className="text-[#1E293B]">{item.fault}</span>
                        <span className="rounded-md bg-[#E0F2FE] px-2 py-0.5 font-semibold text-[#0B3B75]">
                          {item.count} events
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-xs">
                  <h3 className="text-sm font-bold text-[#1E293B]">Zone Risk Summary</h3>
                  <div className="mt-3 space-y-2.5">
                    {summary.zone_risk_breakdown.slice(0, 8).map((z) => (
                      <div key={z.zone} className="flex items-center justify-between text-xs">
                        <span className="text-[#1E293B]">{z.zone}</span>
                        <span className="text-[#64748B]">
                          {z.total} units •{' '}
                          <span className="font-semibold text-[#DC2626]">{z.critical_high} High/Crit</span>
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* TAB 5: REPORTS */}
          {activeTab === 'reports' && (
            <ReportsTab
              dateBounds={summary.date_range}
              transformers={transformers}
              onSelectTransformer={(id) => {
                const found = transformers.find((t) => t.transformer_id === id);
                if (found) setSelectedTransformer(found);
              }}
            />
          )}

          {/* TAB 6: LIVE PREDICTOR */}
          {activeTab === 'predictor' && <WhatIfPredictor />}
        </main>
      </div>

      {/* Mobile Bottom Navigation Bar */}
      <nav className="fixed inset-x-0 bottom-0 z-30 flex items-center justify-around border-t border-[#E2E8F0] bg-white/95 py-1.5 backdrop-blur sm:hidden">
        {[
          { key: 'dashboard' as TabKey, label: 'Home', icon: <LayoutDashboard className="h-4 w-4" /> },
          { key: 'transformers' as TabKey, label: 'Units', icon: <Server className="h-4 w-4" /> },
          { key: 'priority' as TabKey, label: 'Plan', icon: <ClipboardList className="h-4 w-4" /> },
          { key: 'reports' as TabKey, label: 'Reports', icon: <FileText className="h-4 w-4" /> },
          { key: 'predictor' as TabKey, label: 'Predict', icon: <Sparkles className="h-4 w-4" /> },
        ].map((item) => (
          <button
            key={item.key}
            onClick={() => handleTabChange(item.key)}
            className={`flex flex-col items-center gap-0.5 rounded-lg px-2.5 py-1 text-[10px] font-semibold ${
              activeTab === item.key ? 'text-[#0B3B75]' : 'text-[#64748B]'
            }`}
          >
            {item.icon}
            <span>{item.label}</span>
          </button>
        ))}
      </nav>

      {/* Transformer Drilldown Modal */}
      <TransformerModal
        transformer={selectedTransformer}
        onClose={() => setSelectedTransformer(null)}
      />

      {/* Log Live Maintenance Event Modal */}
      <LogEventModal
        open={logModalOpen}
        transformers={transformers}
        onClose={() => setLogModalOpen(false)}
        onSuccess={(updated) => {
          loadAllData();
          setSelectedTransformer(updated);
          setLiveToast(
            `Live event scored: ${updated.transformer_id} → Rank #${updated.rank} (${updated.risk_category}, ${updated.risk_score}/100)`,
          );
          setTimeout(() => setLiveToast(null), 5000);
        }}
      />

      {liveToast && (
        <div className="fixed bottom-5 right-5 z-50 rounded-xl border border-[#6EE7B7] bg-[#D1FAE5] px-4 py-3 text-xs font-semibold text-[#065F46] shadow-lg">
          {liveToast}
        </div>
      )}
    </div>
  );
}
