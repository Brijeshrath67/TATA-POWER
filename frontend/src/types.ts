export type RiskCategory = 'Critical' | 'High' | 'Medium' | 'Low';

export interface ContributingFactor {
  factor: string;
  impact: 'High' | 'Medium' | 'Low';
  detail: string;
}

export interface TransformerExplanation {
  contributing_factors: ContributingFactor[];
  breakdown_patterns: string;
  repeated_maintenance_issues: string;
  loading_stress_patterns: string;
  extracted_faults: string[];
}

export interface TransformerRecommendations {
  components_to_inspect: string[];
  potential_problems: string[];
  suggested_actions: string[];
}

export interface TimelineEvent {
  date: string | null;
  end_date: string | null;
  type: string;
  note: string;
  parts_serviced: string | null;
  repair_days: number | null;
  fault_tags: string[];
}

export interface TransformerRecord {
  rank: number;
  transformer_id: string;
  canonical_maint_id: string;
  functional_location_text: string;
  zone: string;
  equipment_text: string;
  kva_rating: number;
  risk_score: number;
  risk_category: RiskCategory;
  prob_90d: number;
  prob_90d_pct: number;
  inspection_priority: string;
  headline_action: string;
  total_events: number;
  breakdown_count: number;
  corrective_count: number;
  preventive_count: number;
  mean_repair_days: number;
  max_repair_days: number;
  loading_stress_index: number;
  first_event_date: string | null;
  last_event_date: string | null;
  days_since_last_event: number;
  explanation: TransformerExplanation;
  recommendations: TransformerRecommendations;
  recent_notes: string[];
  timeline: TimelineEvent[];
}

export interface SummaryResponse {
  total_transformers: number;
  total_records: number;
  live_events_logged?: number;
  last_updated?: string;
  date_range: { start: string; end: string };
  risk_counts: Record<RiskCategory, number>;
  risk_percentages: Record<RiskCategory, number>;
  high_or_critical_count: number;
  high_or_critical_pct: number;
  best_model: string;
  best_model_roc_auc: number;
  top_risk_transformers: TransformerRecord[];
  zone_risk_breakdown: Array<{
    zone: string;
    total: number;
    critical_high: number;
    avg_risk: number;
  }>;
}

export interface PriorityListItem {
  rank: number;
  transformer_id: string;
  canonical_maint_id: string;
  location: string;
  zone: string;
  kva_rating: number;
  risk_category: RiskCategory;
  risk_score: number;
  prob_90d_pct: number;
  inspection_priority: string;
  recommended_action: string;
  components_to_inspect: string[];
  detected_faults: string[];
}

export interface ModelMetricsResponse {
  best_model: string;
  target_positive_rate: number;
  target_positive_count: number;
  total_transformers: number;
  cv_folds: number;
  models: Array<{
    model: string;
    roc_auc: number;
    pr_auc: number;
    f1: number;
    precision: number;
    recall: number;
    brier_score: number;
  }>;
  feature_importances: Array<{
    feature: string;
    importance: number;
  }>;
}

export interface EdaResponse {
  total_records: number;
  total_transformers: number;
  date_range: { start: string; end: string };
  notification_type_counts: Record<string, number>;
  parts_serviced_counts: Record<string, number>;
  kva_distribution: Array<{
    kva_rating: number;
    transformers: number;
    breakdowns: number;
    corrective: number;
  }>;
  zone_summary: Array<{
    zone: string;
    transformers: number;
    breakdowns: number;
    corrective: number;
    preventive: number;
  }>;
  monthly_events: Array<Record<string, string | number>>;
  top_fault_tags: Array<{ fault: string; count: number }>;
}
