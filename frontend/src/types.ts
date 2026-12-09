export type UserRole = 'employee' | 'team_lead' | 'dept_manager' | 'hr_admin' | 'executive';

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  role_label: string;
  hierarchy_level: number;
  job_title: string;
  clearance_level: number;
  department_id: number | null;
  department_name: string | null;
  is_active: boolean;
  capabilities: {
    max_clearance: number;
    can_create_tasks: boolean;
    can_assign_others: boolean;
    can_schedule_meetings: boolean;
    can_upload_docs: boolean;
    can_generate_reports: boolean;
    can_view_audit_logs: boolean;
    can_manage_org: boolean;
    can_manage_integrations: boolean;
    allowed_managers: string[];
  };
}

export interface ActivatedManager {
  key: string;
  name: string;
  short_name: string;
  accent: string;
  confidence: number;
  matched_signals: string[];
  is_primary: boolean;
}

export interface CitationItem {
  source_id: string;
  source_type: string;
  title: string;
  manager_domain: string;
  sensitivity: string;
  score: number;
  excerpt: string;
}

export interface AIQueryResponse {
  query: string;
  primary_manager: string;
  primary_manager_label: string;
  activated_managers: ActivatedManager[];
  routing_reasoning: string;
  response_markdown: string;
  citations: CitationItem[];
  actions_taken: Array<{
    type: string;
    detail: string;
    [key: string]: unknown;
  }>;
  execution_mode: string;
  execution_ms: number;
}

export interface AIManagerSpec {
  key: string;
  name: string;
  short_name: string;
  role: string;
  goal: string;
  accent: string;
  framework: string;
  llm_mode: string;
}

export interface TaskItem {
  id: number;
  title: string;
  description: string;
  status: 'todo' | 'in_progress' | 'blocked' | 'done';
  priority: 'low' | 'medium' | 'high' | 'urgent';
  due_date: string | null;
  is_recurring: boolean;
  recurrence_rule: string;
  dependencies: number[];
  manager_domain: string;
  owner_id: number | null;
  owner_name: string;
  department_id: number | null;
  source_meeting_id: number | null;
  created_at: string;
  updated_at: string;
}

export interface MeetingItem {
  id: number;
  title: string;
  agenda: string;
  scheduled_at: string;
  duration_minutes: number;
  is_recurring: boolean;
  recurrence_rule: string;
  status: string;
  platform: string;
  external_meeting_url: string;
  participants: string[];
  raw_notes: string;
  transcript: string;
  summary: string;
  decisions: string[];
  action_items: Array<{
    title: string;
    priority: string;
    manager_domain: string;
  }>;
  organizer_name: string;
  created_at: string;
}

export interface DocumentItem {
  id: number;
  title: string;
  filename: string;
  file_type: string;
  file_size: number;
  category: string;
  manager_domain: string;
  department_id: number | null;
  sensitivity: 'public' | 'internal' | 'department' | 'confidential' | 'restricted';
  version: number;
  summary: string;
  content_text?: string;
  review_due_date: string | null;
  uploaded_by_name: string;
  uploaded_by_id?: number | null;
  created_at: string;
  updated_at: string;
}

export interface ReportItem {
  id: number;
  title: string;
  report_type: string;
  manager_domain: string;
  content_markdown: string;
  generated_by_agent: string;
  created_at: string;
  sources?: Array<{ type: 'task' | 'meeting' | 'document'; id: number; title: string }>;
}

export interface IntegrationItem {
  id: number;
  provider: string;
  display_name: string;
  category: string;
  status: string;
  webhook_url: string;
  capabilities: string[];
  config: Record<string, unknown>;
  oauth_preview_url: string;
  adapter_health: Record<string, unknown>;
  last_synced_at: string | null;
}

export interface AuditLogItem {
  id: number;
  user_email: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  details: Record<string, unknown>;
  ip_address: string;
  status: string;
  created_at: string;
}
