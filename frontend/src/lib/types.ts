export interface CostParams {
  rider_hourly_inr: number;
  shift_hours?: number;
  fuel_per_km_inr: number;
  reattempt_cost_inr: number;
  rto_cost_inr: number;
  second_attempt_fail_factor: number;
  intervention_cost_whatsapp_inr: number;
  intervention_cost_prepaid_inr: number;
  intervention_cost_reschedule_inr: number;
  intervention_cost_holdback_inr: number;
  intervention_cost_call_inr: number;
  intervention_cost_move_wave_inr: number;
  intervention_cost_hold_store_inr: number;
}

export const DEFAULT_COST_PARAMS: CostParams = {
  rider_hourly_inr: 165,
  shift_hours: 9,
  fuel_per_km_inr: 3.8,
  reattempt_cost_inr: 65,
  rto_cost_inr: 145,
  second_attempt_fail_factor: 0.72,
  intervention_cost_whatsapp_inr: 4,
  intervention_cost_prepaid_inr: 12,
  intervention_cost_reschedule_inr: 6,
  intervention_cost_holdback_inr: 15,
  intervention_cost_call_inr: 8,
  intervention_cost_move_wave_inr: 6,
  intervention_cost_hold_store_inr: 15,
};

export interface Hub {
  id: string;
  name: string;
  lat: number;
  lng: number;
  pincode: string;
}

export interface Order {
  order_id: string;
  lat: number;
  lng: number;
  digipin: string;
  digipin_cell: string;
  h3_cell: string;
  building_id: string;
  society_name: string;
  is_society: boolean;
  address_text: string;
  address_type: "complete" | "partial" | "landmark_only";
  address_quality_score: number;
  payment_mode: "COD" | "PREPAID";
  order_value_inr: number;
  weight_kg: number;
  time_window_slot: string;
  tw_start_min: number;
  tw_end_min: number;
  prior_failures: number;
  past_orders: number;
  pincode: string;
  area: string;
  pincode_fail_rate: number;
  weather: string;
  day_name: string;
}

export interface ShapReason {
  feature: string;
  label: string;
  impact: number;
  direction: "increases_risk" | "reduces_risk";
}

export interface OrderPrediction {
  order_id: string;
  p_fail: number;
  risk_bucket: "low" | "medium" | "high";
  top_reasons: ShapReason[];
  reason_summary: string;
}

export interface ConsolidatedStop {
  stop_id: string;
  group_key: string;
  lat: number;
  lng: number;
  digipin: string;
  digipin_cell: string;
  h3_cell: string;
  pincode: string;
  area: string;
  society_name: string;
  is_society: boolean;
  order_ids: string[];
  parcel_count: number;
  weight_kg: number;
  tw_start_min: number;
  tw_end_min: number;
  service_min: number;
  p_fail_avg: number;
  p_fail_max: number;
  cod_count: number;
  cluster_id: string | null;
}

export interface Cluster {
  cluster_id: string;
  lat: number;
  lng: number;
  stop_count: number;
  parcel_count: number;
  pincode: string;
  avg_p_fail: number;
}

export interface RouteStop {
  id: string;
  order_ids?: string[];
  society_name?: string;
  lat: number;
  lng: number;
  arrival_min: number;
  wait_min?: number;
  tw_start_min?: number;
  tw_end_min?: number;
  parcel_count: number;
  p_fail_avg?: number;
  on_time: boolean;
  pincode?: string;
  digipin?: string;
  cluster_id?: string | null;
  trip?: number;
}

export interface RiderRoute {
  rider_id: string;
  rider_name: string;
  vehicle_type: string;
  home_area?: string;
  distance_km: number;
  duration_min: number;
  duration_hours: number;
  stops_count: number;
  parcels_count: number;
  capacity_parcels: number;
  trips_count?: number;
  utilization_pct?: number;
  stops: RouteStop[];
}

export interface WaterfallStep {
  step: string;
  value: number;
  kind: "total" | "saving" | "increase" | "summary";
}

export interface PlannedVsMeasured {
  planned_km: number;
  measured_km: number;
  delta_km: number;
  planned_on_time_pct: number;
  measured_on_time_pct: number;
  delta_on_time_pp: number;
  planned_hours: number;
  measured_hours: number;
  delta_hours: number;
}

export interface PlanComparisonRow {
  key: string;
  label: string;
  active_riders: number;
  trips_used: number;
  stops: number;
  total_km: number;
  on_time_pct: number;
  first_attempt_success_pct: number;
  rider_hours: number;
  cost_per_delivery_inr: number;
  saving_vs_c_inr: number;
  saving_vs_today_inr: number;
  planned_vs_measured: PlannedVsMeasured;
  terms: {
    rider_shift_cpd_inr: number;
    fuel_cpd_inr: number;
    reattempt_cpd_inr: number;
    rto_cpd_inr: number;
    intervention_cpd_inr: number;
  };
}

export interface StageCost {
  fuel_cost_inr: number;
  rider_cost_inr: number;
  reattempt_cost_inr?: number;
  rto_cost_inr?: number;
  failure_cost_inr: number;
  intervention_cost_inr: number;
  total_cost_inr: number;
  successful_deliveries?: number;
  cost_per_delivery_inr: number;
  rider_shift_cpd_inr?: number;
  fuel_cpd_inr?: number;
  reattempt_cpd_inr?: number;
  rto_cpd_inr?: number;
  intervention_cpd_inr?: number;
  routing_cost_per_delivery_inr: number;
  failure_cost_per_delivery_inr: number;
  intervention_cost_per_delivery_inr: number;
  total_km: number;
  km_per_delivery?: number;
  rider_hours: number;
  stops: number;
  stops_per_delivery?: number;
  on_time_pct: number;
  first_attempt_success_pct?: number;
  active_riders?: number;
  trips_used?: number;
  solve_ms?: number;
  dropped_stops?: number;
  dropped_stop_ids?: string[];
  planned_vs_measured?: PlannedVsMeasured;
}

export interface InterventionRow {
  action: string;
  label: string;
  count: number;
  total_cost_inr: number;
  expected_saving_inr: number;
  net_benefit_inr: number;
  prevented_failures: number;
}

export interface InterventionDecision {
  order_id: string;
  action: string;
  label: string;
  p_fail_before: number;
  p_fail_after: number;
  action_cost_inr: number;
  expected_saving_inr: number;
  net_benefit_inr: number;
}

export interface OrderRiskRow {
  order_id: string;
  pincode: string;
  area: string;
  payment_mode: string;
  order_value_inr: number;
  time_window_slot: string;
  p_fail: number;
  risk_bucket: "low" | "medium" | "high";
  top_reasons: string[];
  action: string;
  action_label: string;
  action_cost_inr: number;
  expected_saving_inr: number;
  net_benefit_inr: number;
}

export interface OrdersRiskResponse {
  total_orders: number;
  filtered_count: number;
  total_expected_benefit_inr: number;
  total_action_cost_inr: number;
  total_gross_saving_inr: number;
  intervened_orders: number;
  orders: OrderRiskRow[];
}

export interface FairnessMetrics {
  gini_hours: number;
  max_hours: number;
  min_hours: number;
  spread_hours: number;
  routing_cost_per_delivery_inr?: number;
}

export interface SustainabilityMetrics {
  baseline_co2_kg: number;
  optimised_co2_kg: number;
  co2_saved_kg: number;
  co2_saved_pct: number;
  fuel_saved_litres: number;
  ev_km_share_pct: number;
  annual_co2_saved_tonnes: number;
}

export interface PincodeRiskRow {
  pincode: string;
  area: string;
  orders: number;
  cod_pct: number;
  avg_p_fail: number;
  expected_failures: number;
}

export interface OptimiseSummary {
  data_source: "simulated" | "imported";
  data_label: string;
  seed: number | null;
  weather: string;
  day_name?: string;
  saving_per_delivery_inr: number;
  saving_pct: number;
  total_daily_saving_inr: number;
  saving_vs_today_inr: number;
  saving_vs_today_pct: number;
  total_daily_saving_vs_today_inr: number;
  sustainability?: SustainabilityMetrics;
  pincode_risk?: PincodeRiskRow[];
  plans_comparison: PlanComparisonRow[];
  baseline: StageCost;
  consol_only: StageCost;
  manual_waves: StageCost;
  vrp_only: StageCost;
  optimised: StageCost;
  waterfall: WaterfallStep[];
  fairness: FairnessMetrics;
  fairness_comparison: {
    unfair: FairnessMetrics;
    fair: FairnessMetrics;
    cost_of_fairness_per_delivery_inr: number;
  };
  interventions: {
    flagged_orders: number;
    intervened_orders: number;
    hold_back_count: number;
    total_action_cost_inr: number;
    total_expected_saving_inr: number;
    total_expected_benefit_inr?: number;
    total_net_benefit_inr: number;
    prevented_failures: number;
  };
  interventions_table: InterventionRow[];
  consolidation: {
    orders_total: number;
    stops_before: number;
    stops_after: number;
    stops_reduced: number;
    stops_reduced_pct: number;
    multi_order_stops: number;
    cluster_count: number;
    consolidation_ratio: number;
  };
}

export interface MlMetrics {
  model_type: string;
  calibration_method: string;
  train_rows: number;
  calibration_rows: number;
  test_rows: number;
  test_prevalence: number;
  roc_auc: number;
  pr_auc: number;
  brier_uncalibrated: number;
  brier_calibrated: number;
  calibration_curve_uncalibrated: { bin_center: number; mean_predicted: number; observed_rate: number; count: number }[];
  calibration_curve_calibrated: { bin_center: number; mean_predicted: number; observed_rate: number; count: number }[];
  global_shap: { feature: string; mean_abs_shap: number }[];
}

export interface ZonePenalty {
  pincode: string;
  multiplier: number;
  deviation_rate: number;
  trips_observed: number;
  note: string;
}

export interface DisruptionResponse {
  disruption: {
    kind: string;
    label: string;
    solve_ms: number;
    removed_riders: string[];
    blocked_pincode: string | null;
    affected_trips_count: number;
    unaffected_trips_count: number;
    orders_moved: number;
    disruption_cost_inr: number;
    changed_riders_count: number;
    changed_riders: string[];
    before: { total_km: number; total_hours: number; on_time_pct: number; active_riders: number; total_cost_inr: number };
    after: { total_km: number; total_hours: number; on_time_pct: number; active_riders: number; total_cost_inr: number };
    delta_km: number;
    delta_hours: number;
    delta_on_time_pp: number;
  };
  before_routes: RiderRoute[];
  after_routes: RiderRoute[];
  stops: ConsolidatedStop[];
  orders_count: number;
}

export interface AddressSuggestResponse {
  order_id: string;
  current: {
    address_text: string;
    digipin: string;
    p_fail: number;
    scores: {
      overall_score: number;
      completeness: number;
      landmark_ambiguity: number;
      geocode_confidence: number;
      needs_correction: boolean;
      issues: string[];
    };
  };
  suggested: {
    address_text: string;
    digipin: string;
    snapped_lat: number;
    snapped_lng: number;
    p_fail: number;
    scores: {
      overall_score: number;
      completeness: number;
      landmark_ambiguity: number;
      geocode_confidence: number;
    };
  };
  risk_reduction_abs: number;
  risk_reduction_pct: number;
}

export interface MonteCarloCi {
  mean: number;
  ci95: number;
  low: number;
  high: number;
}

export interface WeeklyPairedMc {
  n_weeks: number;
  days_per_week: number;
  baseline_label: string;
  mean_saving_per_delivery_inr: number;
  p5_saving_per_delivery_inr: number;
  p95_saving_per_delivery_inr: number;
  min_saving_per_delivery_inr: number;
  max_saving_per_delivery_inr: number;
  mean_baseline_cpd_inr: number;
  mean_dropwise_cpd_inr: number;
  dropwise_cheaper_pct: number;
  histogram: {
    bin_label: string;
    bin_min: number;
    bin_max: number;
    count: number;
    is_saving: boolean;
  }[];
}

export interface MonteCarloResponse {
  n_days: number;
  start_seed: number;
  n_orders_per_day: number;
  n_riders: number;
  daily: {
    seed: number;
    day_name: string;
    weather: string;
    baseline: { cost_per_delivery_inr: number; first_attempt_success_pct: number; km_per_delivery: number; stops_per_delivery: number; on_time_pct: number };
    manual_waves: { cost_per_delivery_inr: number; first_attempt_success_pct: number; km_per_delivery: number; stops_per_delivery: number; on_time_pct: number };
    optimised: { cost_per_delivery_inr: number; first_attempt_success_pct: number; km_per_delivery: number; stops_per_delivery: number; on_time_pct: number };
    saving_inr: number;
    saving_pct: number;
    saving_vs_today_inr: number;
  }[];
  summary: {
    cost_per_delivery_inr: { baseline: MonteCarloCi; manual_waves: MonteCarloCi; optimised: MonteCarloCi };
    first_attempt_success_pct: { baseline: MonteCarloCi; manual_waves: MonteCarloCi; optimised: MonteCarloCi };
    km_per_delivery: { baseline: MonteCarloCi; manual_waves: MonteCarloCi; optimised: MonteCarloCi };
    stops_per_delivery: { baseline: MonteCarloCi; optimised: MonteCarloCi };
    on_time_pct: { baseline: MonteCarloCi; manual_waves: MonteCarloCi; optimised: MonteCarloCi };
    saving_per_delivery_inr: MonteCarloCi;
    saving_pct: MonteCarloCi;
    saving_vs_today_inr: MonteCarloCi;
  };
  weekly_paired: WeeklyPairedMc;
}

export interface SensitivityResponse {
  seed: number;
  base_saving_inr: number;
  base_saving_pct: number;
  tornado: {
    factor: string;
    base_saving_inr: number;
    low_label: string;
    low_saving_inr: number;
    low_delta_inr: number;
    high_label: string;
    high_saving_inr: number;
    high_delta_inr: number;
    swing_inr: number;
  }[];
}

export interface CsvPreviewResponse {
  headers: string[];
  column_mapping: Record<string, string>;
  missing_required: string[];
  unmapped_columns: string[];
  row_count: number;
  errors: string[];
  sample_rows: Record<string, string>[];
}
