export interface UserInfo {
  id: string;
  email: string;
  full_name: string;
  role: string;
}

export interface DashboardData {
  kpis: {
    total_incidents: number;
    open_incidents: number;
    critical_incidents: number;
    auto_routed_incidents: number;
    pending_approvals: number;
    sla_breaches: number;
    avg_triage_time_seconds: number;
    total_tickets: number;
    duplicate_suppressed: number;
    active_clusters: number;
    total_checkpoints: number;
  };
  by_severity: { name: string; value: number }[];
  by_priority: { name: string; value: number }[];
  by_status: { name: string; value: number }[];
  application_health: {
    id: string;
    name: string;
    slug: string;
    tier: string;
    business_criticality: string;
    open_incidents: number;
    critical_incidents: number;
    health_status: string;
  }[];
  trend_7d: { date: string; total: number; critical: number; correlated: number }[];
  data_source: string;
}

export interface IncidentSummary {
  id: string;
  incident_key: string;
  title: string;
  severity: string;
  priority: string;
  status: string;
  workflow_status: string;
  source: string;
  environment: string;
  application_id?: string;
  application_name: string;
  component_name?: string;
  category?: string;
  technical_domain?: string;
  classification_confidence?: number;
  assigned_team_name?: string;
  resolver_group?: string;
  assigned_developer_name?: string;
  ownership_confidence?: number;
  ownership_uncertain: boolean;
  requires_human_approval: boolean;
  approval_status: string;
  is_duplicate: boolean;
  parent_incident_id?: string;
  cluster_id?: string;
  sla_due_at?: string;
  sla_risk: string;
  sla_breached: boolean;
  triage_time_seconds?: number;
  execution_mode: string;
  scenario_tag?: string;
  ticket_count: number;
  primary_ticket_key?: string;
  created_at: string;
  updated_at: string;
}
