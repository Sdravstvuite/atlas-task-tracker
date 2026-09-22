export type Role = "admin" | "member";
export type Priority = "low" | "medium" | "high" | "urgent";
export type TaskType = "epic" | "task" | "subtask";
export type TokenScope = "personal" | "admin";
export type ResourceType =
  | "server"
  | "domain"
  | "hosting_account"
  | "person"
  | "service"
  | "other";
export type Permission = "read" | "manage";
export type ProjectRole = "manager" | "designer" | "developer" | "content" | "member";

export const PROJECT_ROLE_LABELS: Record<ProjectRole, string> = {
  manager: "Менеджер",
  designer: "Дизайнер",
  developer: "Разработчик",
  content: "Контент",
  member: "Участник",
};

export interface User {
  id: number;
  email: string;
  name: string;
  role: Role;
  is_active: boolean;
}

export interface StatusCol {
  id: number;
  name: string;
  order: number;
  is_done: boolean;
}

export type ProjectMode = "simple" | "pro";

export interface Project {
  id: number;
  key: string;
  name: string;
  description: string;
  mode: ProjectMode;
  is_archived: boolean;
  client_id: number | null;
  created_at: string;
  statuses: StatusCol[];
}

export interface UserRef {
  id: number;
  name: string;
}

export interface Label {
  id: number;
  name: string;
  color: string;
}

export interface Task {
  id: number;
  ref: string;
  project_id: number;
  project_key: string;
  number: number;
  title: string;
  description: string;
  type: TaskType;
  parent: string | null;
  children: string[];
  progress: number | null;
  status: { id: number; name: string; is_done: boolean };
  assignee: UserRef | null;
  reporter: UserRef | null;
  priority: Priority;
  start_date: string | null;
  due_date: string | null;
  milestone: { id: number; name: string } | null;
  estimate: number | null;
  position: number;
  labels: Label[];
  blocks: string[];
  blocked_by: string[];
  relations: Relation[];
  mentioned_in_docs?: string[];
  created_at: string;
  updated_at: string;
}

export interface Relation {
  type: "relates" | "duplicates";
  ref: string;
  label: string;
}

export interface Activity {
  id: number;
  kind: string;
  detail: string;
  actor: UserRef | null;
  created_at: string;
}

export interface Attachment {
  id: number;
  filename: string;
  content_type: string;
  size: number;
  created_at: string;
}

export interface Comment {
  id: number;
  body: string;
  author: UserRef | null;
  created_at: string;
}

export interface Notification {
  id: number;
  kind: "assigned" | "mentioned" | "commented";
  task_ref: string | null;
  actor: UserRef | null;
  text: string;
  is_read: boolean;
  created_at: string;
}

export interface Milestone {
  id: number;
  project_id: number;
  name: string;
  description: string;
  due_date: string | null;
  is_closed: boolean;
  created_at: string;
  total_tasks: number;
  done_tasks: number;
  total_points: number;
  done_points: number;
}

export interface ApiToken {
  id: number;
  name: string;
  token_prefix: string;
  scope: TokenScope;
  created_at: string;
  last_used_at: string | null;
  expires_at: string | null;
}

export interface TokenCreated extends ApiToken {
  token: string;
}

export interface Resource {
  id: number;
  type: ResourceType;
  name: string;
  notes: string;
  parent_id: number | null;
  created_at: string;
}

export interface CredentialMeta {
  id: number;
  resource_id: number;
  label: string;
  created_at: string;
}

export interface CredentialReveal extends CredentialMeta {
  secret: Record<string, unknown>;
}

export interface Grant {
  id: number;
  resource_id: number;
  user_id: number;
  permission: Permission;
}

export interface ProjectMember extends User {
  project_role: ProjectRole;
}

export interface TemplateStatus {
  name: string;
  is_done: boolean;
}

export interface TemplateTask {
  title: string;
  description: string;
  role: ProjectRole | null;
  status: string | null;
  priority: Priority;
  type: TaskType;
  start_offset_days: number | null;
  due_offset_days: number | null;
  estimate: number | null;
  children: TemplateTask[];
}

export interface TemplateResource {
  type: ResourceType;
  name: string;
  notes: string;
  roles: ProjectRole[];
  permission: Permission;
}

export interface TemplateBody {
  statuses: TemplateStatus[];
  tasks: TemplateTask[];
  resources: TemplateResource[];
}

export interface ProjectTemplate {
  id: number;
  slug: string;
  name: string;
  description: string;
  mode: ProjectMode;
  body: TemplateBody;
  is_builtin: boolean;
  created_at: string;
  updated_at: string;
}

export interface ApplyTemplateResult {
  project_id: number;
  project_key: string;
  task_refs: string[];
  resources: { id: number; name: string; type: ResourceType }[];
}

export interface RoleGrant {
  id: number;
  resource_id: number;
  project_id: number;
  role: ProjectRole | null;
  permission: Permission;
}

export interface ProjectStats {
  total: number;
  done: number;
  overdue: number;
}

export interface Client {
  id: number;
  name: string;
  contact_person: string;
  phone: string;
  telegram: string;
  email: string;
  notes: string;
  is_archived: boolean;
  created_at: string;
  projects_count: number;
  open_tasks: number;
  overdue_tasks: number;
}
