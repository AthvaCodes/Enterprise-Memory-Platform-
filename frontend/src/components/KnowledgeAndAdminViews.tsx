import React, { useState } from 'react';
import {
  Upload,
  FileText,
  Sparkles,
  BarChart3,
  Users,
  Plug,
  Shield,
  Play,
  CheckCircle2,
  Eye,
} from 'lucide-react';
import { api } from '../api';
import { AuditLogItem, DocumentItem, IntegrationItem, ReportItem, User } from '../types';
import { MarkdownBlock } from './MarkdownBlock';

/* -------------------- DOCUMENTS & COMPANY MEMORY -------------------- */
export const DocumentsView: React.FC<{
  user: User;
  documents: DocumentItem[];
  onRefresh: () => void;
}> = ({ user, documents, onRefresh }) => {
  const [title, setTitle] = useState('');
  const [category, setCategory] = useState('sop');
  const [domain, setDomain] = useState('documentation');
  const [sensitivity, setSensitivity] = useState('internal');
  const [file, setFile] = useState<File | null>(null);
  const [previewDoc, setPreviewDoc] = useState<DocumentItem | null>(null);
  const [previewVersions, setPreviewVersions] = useState<any[]>([]);
  const [parentDocId, setParentDocId] = useState<number | null>(null);
  const [draftPrompt, setDraftPrompt] = useState('');
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setErr(null);
    setStatusMsg(null);
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('title', title);
      fd.append('category', category);
      fd.append('manager_domain', domain);
      fd.append('sensitivity', sensitivity);
      if (parentDocId) fd.append('parent_doc_id', String(parentDocId));
      const res = await api.uploadDocument(fd);
      setTitle('');
      setFile(null);
      setParentDocId(null);
      setStatusMsg(`Saved '${res.title}' (v${res.version}) to Company Memory.`);
      await onRefresh();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleDraft = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!draftPrompt.trim()) return;
    setErr(null);
    setStatusMsg(null);
    try {
      const res = await api.draftDocument({
        title: title || 'New Company Document',
        prompt: draftPrompt,
        category,
        manager_domain: domain,
        sensitivity,
      });
      setDraftPrompt('');
      setPreviewDoc(res);
      setStatusMsg(res.generation_mode === 'local-outline'
        ? `Saved a context-backed outline for '${res.title}'. Configure an LLM provider for generated prose.`
        : `Created '${res.title}' using ${res.generation_mode}.`);
      await onRefresh();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const openPreview = async (docId: number) => {
    try {
      const [full, versions] = await Promise.all([api.getDocument(docId), api.documentVersions(docId)]);
      setPreviewDoc(full);
      setPreviewVersions(versions);
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const prepareNewVersion = (doc: DocumentItem) => {
    setParentDocId(doc.id);
    setTitle(doc.title);
    setCategory(doc.category);
    setDomain(doc.manager_domain);
    setSensitivity(doc.sensitivity);
    setStatusMsg(`Choose a replacement file above to create the next version of '${doc.title}'.`);
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Company Memory &amp; Document Vault</h2>
        <p className="text-xs text-slate-500">
          Upload PDF, DOCX, TXT, or Markdown documents with access levels so only authorized team members can view or search them.
        </p>
      </div>

      {err && <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700">{err}</div>}
      {statusMsg && (
        <div className="p-3 rounded-xl bg-teal-50 border border-teal-200 text-xs text-teal-800 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          {statusMsg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Upload Form */}
        <form onSubmit={handleUpload} className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm space-y-3">
          <div className="text-sm font-semibold text-slate-900 flex items-center gap-2">
            <Upload className="w-4 h-4 text-indigo-600" />
            Upload Document
          </div>
          <div className="grid grid-cols-2 gap-3">
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Document Title (optional)"
              className="col-span-2 px-3 py-2 rounded-xl border border-slate-200 text-xs"
            />
            <select value={domain} onChange={(e) => setDomain(e.target.value)} className="px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white">
              {user.capabilities.allowed_managers.map((manager) => <option key={manager} value={manager}>{manager}</option>)}
            </select>
            <select value={sensitivity} onChange={(e) => setSensitivity(e.target.value)} className="px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white">
              <option value="public">Public (L1+)</option>
              <option value="internal">Internal (L1+)</option>
              <option value="department">Department Only (L2+)</option>
              {user.clearance_level >= 4 && <option value="confidential">Confidential (L4+)</option>}
              {user.clearance_level >= 5 && <option value="restricted">Restricted Exec (L5)</option>}
            </select>
          </div>
          <input
            type="file"
            accept=".pdf,.docx,.txt,.md,.csv,.json"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
            required
            className="block w-full text-xs text-slate-600 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:bg-slate-100 file:text-slate-700"
          />
          <button type="submit" className="px-4 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium">
            Upload &amp; Save
          </button>
        </form>

        {/* AI Draft Form */}
        <form onSubmit={handleDraft} className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm space-y-3">
          <div className="text-sm font-semibold text-slate-900 flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-teal-600" />
            Draft a New Document
          </div>
          <p className="text-[11px] text-slate-500">Uses your configured LLM provider when available. Local mode creates a context-backed outline.</p>
          <textarea
            rows={3}
            value={draftPrompt}
            onChange={(e) => setDraftPrompt(e.target.value)}
            placeholder="Describe the SOP, policy, or onboarding checklist to draft..."
            className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs"
          />
          <button type="submit" className="px-4 py-2 rounded-xl bg-teal-700 hover:bg-teal-800 text-white text-xs font-medium">
            Draft &amp; Save Document
          </button>
        </form>
      </div>

      {/* Document Cards + Preview */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 bg-white rounded-2xl border border-slate-200/80 shadow-sm divide-y divide-slate-100">
          {documents.map((d) => (
            <div key={d.id} className="p-4 flex items-start justify-between gap-4 hover:bg-slate-50/50">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2 mb-1">
                  <FileText className="w-4 h-4 text-slate-400 shrink-0" />
                  <span className="text-sm font-semibold text-slate-900">{d.title}</span>
                  <span className="text-[10px] px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 font-medium">
                    v{d.version}
                  </span>
                  <span className="text-[10px] px-2 py-0.5 rounded bg-amber-50 text-amber-800 font-medium uppercase">
                    {d.sensitivity}
                  </span>
                </div>
                <p className="text-xs text-slate-600 line-clamp-2">{d.summary}</p>
                <div className="text-[11px] text-slate-400 mt-1">
                  {d.manager_domain} &bull; {d.file_type.toUpperCase()} &bull; Uploaded by {d.uploaded_by_name}
                </div>
              </div>
              <button
                onClick={() => openPreview(d.id)}
                className="px-2.5 py-1.5 rounded-lg border border-slate-200 hover:bg-slate-100 text-xs text-slate-700 flex items-center gap-1 shrink-0"
              >
                <Eye className="w-3.5 h-3.5" />
                Read
              </button>
              <button type="button" onClick={() => prepareNewVersion(d)} className="px-2.5 py-1.5 rounded-lg border border-slate-200 hover:bg-slate-100 text-xs text-slate-700 shrink-0">New version</button>
            </div>
          ))}
        </div>

        <div className="lg:col-span-5 bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5">
          {previewDoc ? (
            <div className="space-y-3">
              <div className="pb-3 border-b border-slate-100">
                <div className="text-xs uppercase font-semibold text-indigo-600">{previewDoc.sensitivity} &bull; v{previewDoc.version}</div>
                <h3 className="text-base font-semibold text-slate-900">{previewDoc.title}</h3>
              </div>
              <div className="max-h-96 overflow-y-auto pr-1">
                <MarkdownBlock content={previewDoc.content_text || previewDoc.summary} />
              </div>
              <div className="border-t border-slate-100 pt-3">
                <div className="text-[11px] font-semibold text-slate-500 mb-2">Version history</div>
                <div className="flex flex-wrap gap-2">{previewVersions.map((version) => <button key={version.id} type="button" onClick={() => openPreview(version.id)} className={`px-2.5 py-1 rounded-lg border text-[11px] ${version.id === previewDoc.id ? 'bg-indigo-50 border-indigo-200 text-indigo-700' : 'border-slate-200 text-slate-600'}`}>v{version.version}</button>)}</div>
              </div>
            </div>
          ) : (
            <div className="text-xs text-slate-400 py-16 text-center">
              Select any document to inspect its full text and clearance metadata.
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

/* -------------------- REPORTS VIEW -------------------- */
export const ReportsView: React.FC<{
  user: User;
  reports: ReportItem[];
  onRefresh: () => void;
}> = ({ user, reports, onRefresh }) => {
  const [reportType, setReportType] = useState('weekly');
  const [focusTopic, setFocusTopic] = useState('');
  const [selected, setSelected] = useState<ReportItem | null>(reports[0] || null);
  const [err, setErr] = useState<string | null>(null);

  const handleGenerate = async () => {
    setErr(null);
    try {
      const rep = await api.generateReport({ report_type: reportType, focus_topic: focusTopic });
      setSelected(rep);
      await onRefresh();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Executive &amp; Operational Reports</h2>
          <p className="text-xs text-slate-500">Synthesized directly from live tasks, meetings, and RBAC-scoped documents.</p>
        </div>
        {user.capabilities.can_generate_reports && (
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value)}
              className="px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white"
            >
              <option value="weekly">Weekly Report</option>
              <option value="daily">Daily Update</option>
              <option value="task">Task Report</option>
              <option value="meeting">Meeting Report</option>
              {user.capabilities.allowed_managers.includes('hr') && <option value="hr">HR Report</option>}
              {user.capabilities.allowed_managers.includes('technology') && <option value="project">Project / Tech Report</option>}
              <option value="management">Management Summary</option>
            </select>
            <input
              value={focusTopic}
              onChange={(e) => setFocusTopic(e.target.value)}
              placeholder="Optional focus..."
              className="px-3 py-2 rounded-xl border border-slate-200 text-xs"
            />
            <button
              onClick={handleGenerate}
              className="px-4 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium flex items-center gap-1.5"
            >
              <BarChart3 className="w-3.5 h-3.5" />
              Generate Report
            </button>
          </div>
        )}
      </div>

      {err && <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700">{err}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-4 bg-white rounded-2xl border border-slate-200/80 shadow-sm divide-y divide-slate-100">
          {reports.map((r) => (
            <button
              key={r.id}
              onClick={() => setSelected(r)}
              className={`w-full text-left p-4 ${selected?.id === r.id ? 'bg-indigo-50/50' : 'hover:bg-slate-50'}`}
            >
              <div className="text-xs font-semibold text-slate-900">{r.title}</div>
              <div className="text-[11px] text-slate-500 mt-1">{r.generated_by_agent}</div>
            </button>
          ))}
        </div>
        <div className="lg:col-span-8 bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6">
          {selected ? <MarkdownBlock content={selected.content_markdown} /> : <p className="text-xs text-slate-400">Select a report.</p>}
        </div>
      </div>
    </div>
  );
};

/* -------------------- ORGANIZATION & HIERARCHY -------------------- */
export const OrgView: React.FC<{
  user: User;
  orgData: { departments: any[]; members: User[] } | null;
  onRefresh: () => void;
}> = ({ user, orgData, onRefresh }) => {
  if (!orgData) return <div className="text-sm text-slate-500">Loading organization...</div>;

  const handleRoleChange = async (memberId: number, role: string) => {
    await api.updateUserRole(memberId, { role });
    await onRefresh();
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Organization &amp; Corporate Hierarchy</h2>
        <p className="text-xs text-slate-500">
          Departments, employee hierarchy levels (L1–L5), and role-based AI clearance mapping.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {orgData.departments.map((d) => (
          <div key={d.id} className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm">
            <div className="text-sm font-semibold text-slate-900">{d.name}</div>
            <p className="text-xs text-slate-500 mt-1">{d.description}</p>
          </div>
        ))}
      </div>

      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-100 flex items-center gap-2 text-sm font-semibold text-slate-900">
          <Users className="w-4 h-4 text-indigo-600" />
          Company Directory &amp; Hierarchy Clearances
        </div>
        <div className="divide-y divide-slate-100">
          {orgData.members.map((m) => (
            <div key={m.id} className="p-4 flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="text-sm font-medium text-slate-900">
                  {m.full_name} <span className="text-xs text-slate-400">({m.email})</span>
                </div>
                <div className="text-xs text-slate-500">
                  {m.job_title} &bull; {m.department_name || 'Company-Wide'} &bull; Clearance L{m.clearance_level}
                </div>
              </div>
              {user.role === 'executive' ? (
                <select
                  value={m.role}
                  onChange={(e) => handleRoleChange(m.id, e.target.value)}
                  className="px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-medium bg-white"
                >
                  <option value="executive">Executive (L5)</option>
                  <option value="hr_admin">HR &amp; Compliance (L4)</option>
                  <option value="dept_manager">Dept Manager (L3)</option>
                  <option value="team_lead">Team Lead (L2)</option>
                  <option value="employee">Employee (L2)</option>
                </select>
              ) : (
                <span className="text-xs px-2.5 py-1 rounded-lg bg-slate-100 text-slate-700 font-medium">
                  {m.role_label}
                </span>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

/* -------------------- SCALABLE INTEGRATIONS (MS MEET, SLACK, GMEET) -------------------- */
export const IntegrationsView: React.FC<{
  integrations: IntegrationItem[];
  onRefresh: () => void;
}> = ({ integrations, onRefresh }) => {
  const [simLog, setSimLog] = useState<string | null>(null);

  const simulateSync = async (provider: string) => {
    const samplePayloads: Record<string, Record<string, unknown>> = {
      google_meet: {
        title: 'Google Meet Product Sync (Webhook Capture)',
        participants: ['Aarav Mehta', 'Rohan Kulkarni'],
        transcript:
          'Decision: Agreed to roll out Google Meet transcript auto-indexing in V2.\nAction: @Rohan Kulkarni to enable OAuth callback URLs.',
      },
      microsoft_meet: {
        subject: 'Microsoft Teams Engineering Review',
        attendees: ['Sneha Verma', 'Kabir Sharma'],
        vtt_transcript:
          'Decision: Confirmed MS Graph OnlineMeetings adapter compatibility.\nAction: @Kabir Sharma to verify Teams webhook signature.',
      },
      slack: {
        type: 'slack.message_capture',
        event: {
          channel: '#ops-standup',
          user: 'sneha.verma',
          text: 'Daily Standup Update: Qdrant RBAC filter deployed and passing integration tests.',
        },
      },
    };
    const payload = samplePayloads[provider] || {
      title: `${provider} Sync Event`,
      text: `Normalized sync event ingested from ${provider} adapter.`,
    };
    const res = await api.simulateWebhook(provider, payload);
    setSimLog(`Webhook processed via ${provider} adapter -> ${JSON.stringify(res)}`);
    await onRefresh();
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Scalable Integrations Hub (V2-Ready)</h2>
        <p className="text-xs text-slate-500">
          Built on modular <code className="text-indigo-700">IntegrationAdapter</code> contracts &amp; normalized webhook endpoints ready for Microsoft Meet/Teams, Slack, Google Meet, Gmail, Drive, and GitHub.
        </p>
      </div>

      {simLog && (
        <div className="p-3.5 rounded-xl bg-teal-50 border border-teal-200 text-xs text-teal-900 break-all">
          {simLog}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {integrations.map((conn) => (
          <div key={conn.provider} className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm flex flex-col justify-between space-y-4">
            <div>
              <div className="flex items-center justify-between gap-2 mb-2">
                <div className="flex items-center gap-2">
                  <Plug className="w-4 h-4 text-indigo-600" />
                  <span className="text-sm font-semibold text-slate-900">{conn.display_name}</span>
                </div>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 font-medium">
                  {conn.status.replace(/_/g, ' ')}
                </span>
              </div>
              <div className="text-[11px] font-mono text-slate-500 bg-slate-50 px-2.5 py-1.5 rounded-lg mb-3 truncate">
                POST {conn.webhook_url}
              </div>
              <div className="flex flex-wrap gap-1.5">
                {conn.capabilities.map((cap) => (
                  <span key={cap} className="text-[10px] px-2 py-0.5 rounded bg-slate-100 text-slate-600">
                    {cap}
                  </span>
                ))}
              </div>
            </div>

            <button
              onClick={() => simulateSync(conn.provider)}
              className="w-full py-2 px-3 rounded-xl border border-slate-200 hover:border-indigo-300 hover:bg-indigo-50/40 text-xs font-medium text-slate-800 flex items-center justify-center gap-1.5 transition"
            >
              <Play className="w-3.5 h-3.5 text-indigo-600" />
              Test Webhook Ingest into Qdrant
            </button>
          </div>
        ))}
      </div>
    </div>
  );
};

/* -------------------- SECURITY & AUDIT LOGS -------------------- */
export const AuditView: React.FC<{
  logs: AuditLogItem[];
  vectorStats: any;
}> = ({ logs, vectorStats }) => {
  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Security Controls &amp; Audit Trail</h2>
        <p className="text-xs text-slate-500">
          Immutable log of authentications, RBAC denials, document uploads, Qdrant clearance checks, and AI manager actions.
        </p>
      </div>

      {vectorStats && (
        <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm flex flex-wrap gap-6 text-xs">
          <div>
            <span className="text-slate-400 block">Vector DB</span>
            <span className="font-semibold text-slate-900">Qdrant ({vectorStats.mode})</span>
          </div>
          <div>
            <span className="text-slate-400 block">Collection</span>
            <span className="font-semibold text-slate-900">{vectorStats.collection}</span>
          </div>
          <div>
            <span className="text-slate-400 block">Indexed Memory Vectors</span>
            <span className="font-semibold text-indigo-600">{vectorStats.points_count}</span>
          </div>
          <div>
            <span className="text-slate-400 block">Vector Dimensions</span>
            <span className="font-semibold text-slate-900">{vectorStats.vector_size}</span>
          </div>
        </div>
      )}

      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-100 flex items-center gap-2 text-sm font-semibold text-slate-900">
          <Shield className="w-4 h-4 text-teal-600" />
          Recent Security &amp; Activity Events
        </div>
        <div className="divide-y divide-slate-100 max-h-[520px] overflow-y-auto">
          {logs.map((l) => (
            <div key={l.id} className="px-5 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
              <div>
                <span className="font-semibold text-slate-900">{l.action}</span>
                <span className="text-slate-400 mx-1.5">&bull;</span>
                <span className="text-slate-600">{l.user_email || 'anonymous'}</span>
                <span className="text-slate-400 mx-1.5">&bull;</span>
                <span className="text-slate-500">
                  {l.resource_type}
                  {l.resource_id ? `#${l.resource_id}` : ''}
                </span>
              </div>
              <div className="flex items-center gap-2">
                <span
                  className={`px-2 py-0.5 rounded text-[10px] font-semibold uppercase ${
                    l.status === 'denied' ? 'bg-rose-50 text-rose-700' : 'bg-teal-50 text-teal-700'
                  }`}
                >
                  {l.status}
                </span>
                <span className="text-[11px] text-slate-400">
                  {new Date(l.created_at).toLocaleTimeString()}
                </span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
