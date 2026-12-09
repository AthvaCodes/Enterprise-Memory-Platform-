import React, { useEffect, useState } from 'react';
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
  Download,
  Printer,
  Trash2,
  Link2,
} from 'lucide-react';
import { api } from '../api';
import { AuditLogItem, DocumentItem, IntegrationItem, ReportItem, User } from '../types';
import { formatISTDate, formatISTDateTime } from '../utils/time';
import { MarkdownBlock } from './MarkdownBlock';

function markdownToDocumentHtml(text: string): string {
  return (text || '')
    .split('\n')
    .map((raw) => {
      const line = raw.trim();
      if (!line) return '<p style="margin:6px 0;"></p>';
      const esc = line
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
        .replace(/`([^`]+)`/g, '<code>$1</code>');
      if (line.startsWith('### ')) return `<h3 style="margin:14px 0 6px;font-size:15px;">${esc.slice(4)}</h3>`;
      if (line.startsWith('## ')) return `<h2 style="margin:18px 0 8px;font-size:17px;border-bottom:1px solid #e2e8f0;padding-bottom:4px;">${esc.slice(3)}</h2>`;
      if (line.startsWith('# ')) return `<h1 style="margin:0 0 12px;font-size:22px;">${esc.slice(2)}</h1>`;
      if (line.startsWith('- ') || line.startsWith('* ')) return `<li style="margin:4px 0 4px 18px;">${esc.slice(2)}</li>`;
      return `<p style="margin:8px 0;line-height:1.6;">${esc}</p>`;
    })
    .join('\n');
}

function downloadAsWord(doc: DocumentItem) {
  const bodyHtml = markdownToDocumentHtml(doc.content_text || doc.summary);
  const wordHtml = `<!DOCTYPE html>
<html xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:w="urn:schemas-microsoft-com:office:word" xmlns="http://www.w3.org/TR/REC-html40">
<head><meta charset="utf-8"><title>${doc.title}</title></head>
<body style="font-family:Calibri,Arial,sans-serif;color:#1e293b;margin:40px;">
  <div style="border-bottom:2px solid #0f172a;padding-bottom:10px;margin-bottom:20px;">
    <h1 style="margin:0;font-size:24px;color:#0f172a;">${doc.title}</h1>
    <p style="margin:6px 0 0;font-size:12px;color:#64748b;">
      Version ${doc.version} &bull; Author: ${doc.uploaded_by_name} &bull; Updated: ${formatISTDate(doc.updated_at)}
    </p>
  </div>
  ${bodyHtml}
</body>
</html>`;
  const blob = new Blob(['\ufeff', wordHtml], { type: 'application/msword' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `${doc.title.toLowerCase().replace(/[^a-z0-9]+/g, '_')}_v${doc.version}.doc`;
  a.click();
  URL.revokeObjectURL(url);
}

function openPrintPdf(doc: DocumentItem) {
  const bodyHtml = markdownToDocumentHtml(doc.content_text || doc.summary);
  const win = window.open('', '_blank', 'width=860,height=900');
  if (!win) return;
  win.document.write(`<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>${doc.title}</title>
  <style>
    @page { margin: 20mm; }
    body { font-family: 'Segoe UI', Arial, sans-serif; color: #0f172a; max-width: 720px; margin: 32px auto; padding: 0 20px; }
    .doc-header { border-bottom: 2px solid #0f172a; padding-bottom: 12px; margin-bottom: 24px; }
    .doc-meta { font-size: 12px; color: #64748b; margin-top: 6px; }
  </style>
</head>
<body>
  <div class="doc-header">
    <h1 style="margin:0;font-size:24px;">${doc.title}</h1>
    <div class="doc-meta">Version ${doc.version} &bull; ${doc.uploaded_by_name} &bull; ${formatISTDate(doc.updated_at)}</div>
  </div>
  ${bodyHtml}
</body>
</html>`);
  win.document.close();
  win.focus();
  win.print();
}

/* -------------------- DOCUMENTS & COMPANY MEMORY -------------------- */
export const DocumentsView: React.FC<{
  user: User;
  documents: DocumentItem[];
  requestedDocumentId?: number | null;
  onRefresh: () => void;
}> = ({ user, documents, requestedDocumentId, onRefresh }) => {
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

  useEffect(() => {
    if (requestedDocumentId) void openPreview(requestedDocumentId);
  }, [requestedDocumentId]);

  const handleDeleteDocument = async (doc: DocumentItem) => {
    if (!window.confirm(`Delete “${doc.title}” and remove it from company search?`)) return;
    setErr(null);
    try {
      await api.deleteDocument(doc.id);
      setPreviewDoc(null);
      setStatusMsg(`Deleted “${doc.title}” from Company Memory.`);
      await onRefresh();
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

      {/* Document List + Paper-Style Document Viewer */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-5 bg-white rounded-2xl border border-slate-200/80 shadow-sm divide-y divide-slate-100">
          {documents.map((d) => (
            <div
              key={d.id}
              className={`p-4 space-y-2 transition ${
                previewDoc?.id === d.id ? 'bg-indigo-50/40' : 'hover:bg-slate-50/60'
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-1.5 mb-1">
                    <FileText className="w-4 h-4 text-indigo-600 shrink-0" />
                    <span className="text-sm font-semibold text-slate-900">{d.title}</span>
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 font-medium">
                      v{d.version}
                    </span>
                  </div>
                  <p className="text-xs text-slate-600 line-clamp-2">{d.summary}</p>
                  <div className="text-[11px] text-slate-400 mt-1">
                    {d.uploaded_by_name} &bull; {formatISTDate(d.updated_at)}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-2 pt-1">
                <button
                  onClick={() => openPreview(d.id)}
                  className="px-3 py-1.5 rounded-full bg-slate-900 hover:bg-slate-800 text-white text-[11px] font-medium flex items-center gap-1.5 transition"
                >
                  <Eye className="w-3 h-3" />
                  Open Document
                </button>
                <button
                  type="button"
                  onClick={() => prepareNewVersion(d)}
                  className="px-3 py-1.5 rounded-full border border-slate-200 hover:bg-slate-100 text-[11px] font-medium text-slate-700 transition"
                >
                  New version
                </button>
              </div>
            </div>
          ))}
        </div>

        {/* Paper Sheet Document Reader (Word / PDF layout) */}
        <div className="lg:col-span-7 bg-slate-100/80 rounded-2xl border border-slate-200/80 p-4 md:p-6">
          {previewDoc ? (
            <div className="space-y-4">
              {/* Document Action Toolbar */}
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  {previewVersions.map((version) => (
                    <button
                      key={version.id}
                      type="button"
                      onClick={() => openPreview(version.id)}
                      className={`px-3 py-1 rounded-full border text-[11px] font-medium transition ${
                        version.id === previewDoc.id
                          ? 'bg-slate-900 border-slate-900 text-white'
                          : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                      }`}
                    >
                      v{version.version}
                    </button>
                  ))}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => downloadAsWord(previewDoc)}
                    className="px-3.5 py-1.5 rounded-full bg-white border border-slate-200 hover:border-indigo-300 text-xs font-medium text-slate-800 flex items-center gap-1.5 shadow-xs transition"
                  >
                    <Download className="w-3.5 h-3.5 text-indigo-600" />
                    Open in Word (.doc)
                  </button>
                  <button
                    type="button"
                    onClick={() => openPrintPdf(previewDoc)}
                    className="px-3.5 py-1.5 rounded-full bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium flex items-center gap-1.5 shadow-xs transition"
                  >
                    <Printer className="w-3.5 h-3.5" />
                    Save / Print PDF
                  </button>
                  {(user.role === 'hr_admin' || user.role === 'executive' || previewDoc.uploaded_by_id === user.id) && (
                    <button type="button" onClick={() => void handleDeleteDocument(previewDoc)} className="px-3.5 py-1.5 rounded-full bg-rose-50 border border-rose-200 text-rose-700 text-xs font-medium flex items-center gap-1.5">
                      <Trash2 className="w-3.5 h-3.5" /> Delete
                    </button>
                  )}
                </div>
              </div>

              {/* A4-Style Document Page */}
              <article className="bg-white rounded-xl border border-slate-200 shadow-md p-8 md:p-10 min-h-[440px]">
                <header className="border-b-2 border-slate-900 pb-4 mb-6">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] uppercase tracking-wider text-slate-500 mb-1.5">
                    <span>{previewDoc.category} &bull; {previewDoc.sensitivity}</span>
                    <span>Version {previewDoc.version}</span>
                  </div>
                  <h1 className="text-xl md:text-2xl font-semibold text-slate-900 tracking-tight">
                    {previewDoc.title}
                  </h1>
                  <p className="text-xs text-slate-500 mt-1.5">
                    Author: {previewDoc.uploaded_by_name} &bull; Updated {formatISTDate(previewDoc.updated_at)}
                  </p>
                </header>

                <div className="prose prose-sm max-w-none text-slate-800">
                  <MarkdownBlock content={previewDoc.content_text || previewDoc.summary} />
                </div>
              </article>
            </div>
          ) : (
            <div className="bg-white rounded-xl border border-dashed border-slate-200 text-xs text-slate-400 py-24 text-center">
              Click <strong>Open Document</strong> on any file to read it in document layout or export to Word / PDF.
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
  onOpenSource?: (source: { type: 'task' | 'meeting' | 'document'; id: number }) => void;
}> = ({ user, reports, onRefresh, onOpenSource }) => {
  const [reportType, setReportType] = useState('weekly');
  const [focusTopic, setFocusTopic] = useState('');
  const [selected, setSelected] = useState<ReportItem | null>(reports[0] || null);
  const [generating, setGenerating] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const handleGenerate = async () => {
    setErr(null);
    setGenerating(true);
    try {
      const rep = await api.generateReport({ report_type: reportType, focus_topic: focusTopic });
      setSelected(rep);
      setFocusTopic('');
      await onRefresh();
    } catch (e: any) {
      setErr(e.message || 'Could not generate report');
    } finally {
      setGenerating(false);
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
              disabled={generating}
              className="px-4 py-2 rounded-full bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium flex items-center gap-1.5 disabled:opacity-60 transition"
            >
              <BarChart3 className="w-3.5 h-3.5" />
              {generating ? 'Generating...' : 'Generate Report'}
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
          {selected ? <>
            <MarkdownBlock content={selected.content_markdown} />
            {!!selected.sources?.length && <div className="mt-6 pt-4 border-t border-slate-100">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 mb-2">Source records</div>
              <div className="flex flex-wrap gap-2">{selected.sources.map((source) => <button key={`${source.type}-${source.id}`} onClick={() => onOpenSource?.({ type: source.type, id: source.id })} className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1.5 text-[11px] text-slate-700 hover:border-indigo-300 hover:text-indigo-700"><Link2 className="w-3 h-3" />{source.title}</button>)}</div>
            </div>}
          </> : <p className="text-xs text-slate-400">Select a report.</p>}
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
const FRIENDLY_ACTIONS: Record<string, string> = {
  auth_login_success: 'Signed in to workspace',
  auth_login_failed: 'Failed sign-in attempt',
  ai_single_box_query: 'Asked MEMORY Assistant',
  ai_agent_schedule_meeting: 'Scheduled meeting via Assistant',
  ai_agent_create_document: 'Created document via Assistant',
  task_created: 'Created a task',
  task_updated: 'Updated a task',
  meeting_scheduled: 'Scheduled a meeting',
  meeting_notes_captured: 'Saved meeting notes',
  document_uploaded: 'Uploaded a document',
  document_deleted: 'Deleted a document',
  meeting_notes_redacted: 'Redacted meeting notes',
  retention_policy_applied: 'Applied retention controls',
  document_access_denied: 'Blocked restricted document access',
  report_generated: 'Generated a report',
  rbac_role_updated: 'Updated member role',
  user_provisioned: 'Added new team member',
  integration_webhook_ingested: 'Synced external integration',
};

export const AuditView: React.FC<{
  logs: AuditLogItem[];
  onRefresh?: () => void;
}> = ({ logs, onRefresh }) => {
  const [retentionDays, setRetentionDays] = useState(365);
  const [retentionPreview, setRetentionPreview] = useState<any>(null);
  const [retentionMessage, setRetentionMessage] = useState('');
  const [retentionError, setRetentionError] = useState('');
  const [retentionBusy, setRetentionBusy] = useState(false);
  const blockedCount = logs.filter((l) => l.status === 'denied').length;
  const allowedCount = logs.length - blockedCount;

  const previewRetention = async () => {
    setRetentionBusy(true);
    setRetentionError('');
    try { setRetentionPreview(await api.retentionPreview(retentionDays)); }
    catch (e: any) { setRetentionError(e.message); }
    finally { setRetentionBusy(false); }
  };

  const applyRetention = async () => {
    if (!window.confirm(`Delete uploaded documents and redact meeting notes older than ${retentionDays} days? This cannot be undone.`)) return;
    setRetentionBusy(true);
    setRetentionError('');
    try {
      const result = await api.applyRetention(retentionDays);
      setRetentionMessage(`Deleted ${result.documents_deleted} documents and redacted notes from ${result.meeting_notes_redacted} meetings.`);
      setRetentionPreview(null);
      onRefresh?.();
    } catch (e: any) { setRetentionError(e.message); }
    finally { setRetentionBusy(false); }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Security &amp; Activity</h2>
        <p className="text-xs text-slate-500">
          Clear overview of sign-ins, document access, and team actions across your workspace.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm">
          <div className="text-xs text-slate-500">Recent Events</div>
          <div className="text-2xl font-semibold text-slate-900 mt-1">{logs.length}</div>
        </div>
        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm">
          <div className="text-xs text-slate-500">Allowed Actions</div>
          <div className="text-2xl font-semibold text-teal-600 mt-1">{allowedCount}</div>
        </div>
        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-sm">
          <div className="text-xs text-slate-500">Blocked Attempts</div>
          <div className="text-2xl font-semibold text-rose-600 mt-1">{blockedCount}</div>
        </div>
      </div>

      <section className="rounded-2xl border border-amber-200 bg-amber-50/60 p-5 space-y-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Data retention controls</h3>
          <p className="mt-1 text-xs text-slate-600">Preview and remove uploaded files and meeting notes older than a chosen age. Meeting schedules and follow-up tasks stay in place.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="text-xs text-slate-600">Keep records newer than
            <input type="number" min="30" max="3650" value={retentionDays} onChange={(e) => setRetentionDays(Number(e.target.value))} className="mx-2 w-24 rounded-lg border border-slate-200 bg-white px-2 py-1.5" />days
          </label>
          <button disabled={retentionBusy} onClick={() => void previewRetention()} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 disabled:opacity-50">Preview</button>
          {retentionPreview && <button disabled={retentionBusy} onClick={() => void applyRetention()} className="rounded-lg bg-rose-700 px-3 py-2 text-xs font-medium text-white disabled:opacity-50">Apply retention</button>}
        </div>
        {retentionPreview && <div className="text-xs text-slate-700">This will delete <b>{retentionPreview.documents_to_delete}</b> documents and redact notes/transcripts from <b>{retentionPreview.meeting_notes_to_redact}</b> meetings, created before {formatISTDateTime(retentionPreview.cutoff)}.</div>}
        {retentionMessage && <div className="text-xs font-medium text-teal-800">{retentionMessage}</div>}
        {retentionError && <div className="text-xs text-rose-700">{retentionError}</div>}
      </section>

      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-100 flex items-center gap-2 text-sm font-semibold text-slate-900">
          <Shield className="w-4 h-4 text-teal-600" />
          Activity Feed
        </div>
        <div className="divide-y divide-slate-100 max-h-[520px] overflow-y-auto">
          {logs.map((l) => {
            const label = FRIENDLY_ACTIONS[l.action] || l.action.replace(/_/g, ' ');
            const isDenied = l.status === 'denied';
            return (
              <div key={l.id} className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-3 text-xs">
                <div className="space-y-0.5">
                  <div className="font-medium text-slate-900">{label}</div>
                  <div className="text-[11px] text-slate-500">
                    {l.user_email || 'Unknown user'}
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-[11px] font-medium ${
                      isDenied ? 'bg-rose-50 text-rose-700' : 'bg-teal-50 text-teal-700'
                    }`}
                  >
                    {isDenied ? 'Blocked' : 'Allowed'}
                  </span>
                  <span className="text-[11px] text-slate-400">
                    {formatISTDateTime(l.created_at)}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
