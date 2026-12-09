const API_ORIGIN = import.meta.env.VITE_API_URL?.replace(/\/$/, '');
const API_BASE = API_ORIGIN ? `${API_ORIGIN}/api/v1` : '/api/v1';

let accessToken: string | null = localStorage.getItem('memory_access_token');

export function setAuthToken(token: string | null) {
  accessToken = token;
  if (token) {
    localStorage.setItem('memory_access_token', token);
  } else {
    localStorage.removeItem('memory_access_token');
  }
}

export function getAuthToken(): string | null {
  return accessToken;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>),
  };
  if (accessToken) {
    headers['Authorization'] = `Bearer ${accessToken}`;
  }
  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed for ${options.method || 'GET'} ${path} (${res.status})`;
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch {
      // ignore json parse error
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  login: (email: string, password: string) =>
    request<{ access_token: string; refresh_token: string; user: any }>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  me: () => request<any>('/auth/me'),
  hierarchy: () => request<any[]>('/auth/hierarchy'),
  registerUser: (body: Record<string, unknown>) =>
    request<any>('/auth/register', { method: 'POST', body: JSON.stringify(body) }),

  aiQuery: (query: string, executeActions = true) =>
    request<any>('/ai/query', {
      method: 'POST',
      body: JSON.stringify({ query, execute_actions: executeActions }),
    }),
  aiManagers: () => request<any[]>('/ai/managers'),
  aiHistory: () => request<any[]>('/ai/history'),
  vectorStats: () => request<any>('/ai/vector-stats'),

  dailyOperations: () => request<any>('/operations/daily'),

  listTasks: (status?: string) => request<any[]>(status ? `/tasks?status=${status}` : '/tasks'),
  createTask: (body: Record<string, unknown>) =>
    request<any>('/tasks', { method: 'POST', body: JSON.stringify(body) }),
  updateTask: (id: number, body: Record<string, unknown>) =>
    request<any>(`/tasks/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  taskComments: (id: number) => request<any[]>(`/tasks/${id}/comments`),
  addTaskComment: (id: number, content: string) =>
    request<any>(`/tasks/${id}/comments`, { method: 'POST', body: JSON.stringify({ content }) }),
  taskHistory: (id: number) => request<any[]>(`/tasks/${id}/history`),

  listMeetings: () => request<any[]>('/meetings'),
  createMeeting: (body: Record<string, unknown>) =>
    request<any>('/meetings', { method: 'POST', body: JSON.stringify(body) }),
  updateMeeting: (id: number, body: Record<string, unknown>) =>
    request<any>(`/meetings/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteMeeting: (id: number) =>
    request<any>(`/meetings/${id}`, { method: 'DELETE' }),
  redactMeetingNotes: (id: number) => request<any>(`/meetings/${id}/notes`, { method: 'DELETE' }),
  listNotifications: () => request<any[]>('/notifications'),
  markAllNotificationsRead: () => request<any>('/notifications/read-all', { method: 'POST' }),
  markNotificationRead: (id: number) => request<any>(`/notifications/${id}/read`, { method: 'PATCH' }),
  deleteNotification: (id: number) => request<any>(`/notifications/${id}`, { method: 'DELETE' }),
  captureMeetingNotes: (id: number, body: { raw_notes: string; transcript: string; auto_create_tasks: boolean }) =>
    request<any>(`/meetings/${id}/capture-notes`, { method: 'POST', body: JSON.stringify(body) }),
  uploadMeetingTranscript: (id: number, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<any>(`/meetings/${id}/upload-transcript`, { method: 'POST', body: fd });
  },

  listDocuments: (search?: string) => request<any[]>(search ? `/documents?search=${encodeURIComponent(search)}` : '/documents'),
  getDocument: (id: number) => request<any>(`/documents/${id}`),
  deleteDocument: (id: number) => request<any>(`/documents/${id}`, { method: 'DELETE' }),
  documentVersions: (id: number) => request<any[]>(`/documents/${id}/versions`),
  uploadDocument: (formData: FormData) =>
    request<any>('/documents/upload', { method: 'POST', body: formData }),
  draftDocument: (body: Record<string, unknown>) =>
    request<any>('/documents/draft', { method: 'POST', body: JSON.stringify(body) }),

  listReports: () => request<any[]>('/reports'),
  generateReport: (body: { report_type: string; title?: string; focus_topic?: string }) =>
    request<any>('/reports/generate', { method: 'POST', body: JSON.stringify(body) }),

  orgOverview: () => request<any>('/org/overview'),
  updateUserRole: (userId: number, body: Record<string, unknown>) =>
    request<any>(`/org/users/${userId}`, { method: 'PATCH', body: JSON.stringify(body) }),

  listIntegrations: () => request<any[]>('/integrations'),
  simulateWebhook: (provider: string, payload: Record<string, unknown>) =>
    request<any>(`/integrations/webhooks/${provider}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  auditLogs: () => request<any[]>('/audit-logs'),
  retentionPreview: (days: number) => request<any>(`/data-controls/retention-preview?older_than_days=${days}`),
  applyRetention: (days: number) => request<any>(`/data-controls/apply-retention?older_than_days=${days}`, { method: 'POST' }),
};
