import React, { useCallback, useEffect, useState } from 'react';
import {
  Sparkles,
  LayoutDashboard,
  CheckSquare,
  Calendar,
  FolderLock,
  BarChart3,
  Users,
  Plug,
  ShieldCheck,
  LogOut,
  PanelLeft,
  Layers,
} from 'lucide-react';
import { api, getAuthToken, setAuthToken } from './api';
import {
  AIQueryResponse,
  AuditLogItem,
  DocumentItem,
  IntegrationItem,
  MeetingItem,
  ReportItem,
  TaskItem,
  User,
} from './types';
import { LoginScreen } from './components/LoginScreen';
import { CommandCenter } from './components/CommandCenter';
import { DailyOperationsView, MeetingsView, TasksView } from './components/OperationsViews';
import {
  AuditView,
  DocumentsView,
  IntegrationsView,
  OrgView,
  ReportsView,
} from './components/KnowledgeAndAdminViews';

type TabKey =
  | 'command'
  | 'daily'
  | 'tasks'
  | 'meetings'
  | 'documents'
  | 'reports'
  | 'org'
  | 'integrations'
  | 'audit';

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [booting, setBooting] = useState(true);
  const [activeTab, setActiveTab] = useState<TabKey>('command');
  const [leftOpen, setLeftOpen] = useState(true);

  const [latestResponse, setLatestResponse] = useState<AIQueryResponse | null>(null);
  const [isQuerying, setIsQuerying] = useState(false);
  const [queryError, setQueryError] = useState<string | null>(null);
  const [queryHistory, setQueryHistory] = useState<any[]>([]);
  const [vectorStats, setVectorStats] = useState<any>(null);

  const [dailyData, setDailyData] = useState<any>(null);
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [meetings, setMeetings] = useState<MeetingItem[]>([]);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [orgData, setOrgData] = useState<{ departments: any[]; members: User[] } | null>(null);
  const [integrations, setIntegrations] = useState<IntegrationItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);

  const loadWorkspaceData = useCallback(async (loggedUser: User) => {
    const [hist, vstats, daily, tks, mtgs, docs, reps, org, ints] = await Promise.all([
      api.aiHistory(),
      api.vectorStats(),
      api.dailyOperations(),
      api.listTasks(),
      api.listMeetings(),
      api.listDocuments(),
      api.listReports(),
      api.orgOverview(),
      api.listIntegrations(),
    ]);
    setQueryHistory(hist);
    setVectorStats(vstats);
    setDailyData(daily);
    setTasks(tks);
    setMeetings(mtgs);
    setDocuments(docs);
    setReports(reps);
    setOrgData(org);
    setIntegrations(ints);

    if (loggedUser.capabilities.can_view_audit_logs) {
      const logs = await api.auditLogs();
      setAuditLogs(logs);
    } else {
      setAuditLogs([]);
    }
  }, []);

  useEffect(() => {
    const token = getAuthToken();
    if (!token) {
      setBooting(false);
      return;
    }
    api
      .me()
      .then(async (u) => {
        setUser(u);
        await loadWorkspaceData(u);
      })
      .catch(() => {
        setAuthToken(null);
      })
      .finally(() => setBooting(false));
  }, [loadWorkspaceData]);

  const handleLogin = async (email: string, password: string) => {
    const res = await api.login(email, password);
    setAuthToken(res.access_token);
    setUser(res.user);
    setLatestResponse(null);
    await loadWorkspaceData(res.user);
  };

  const handleLogout = () => {
    setAuthToken(null);
    setUser(null);
    setLatestResponse(null);
  };

  const handleAIQuery = async (query: string, executeActions = true) => {
    if (!user) return;
    setIsQuerying(true);
    setQueryError(null);
    setActiveTab('command');
    try {
      const res = await api.aiQuery(query, executeActions);
      setLatestResponse(res);
      try {
        await loadWorkspaceData(user);
      } catch (error) {
        setQueryError(`The answer was generated, but workspace refresh failed: ${error instanceof Error ? error.message : 'unknown error'}`);
      }
    } catch (error) {
      setQueryError(error instanceof Error ? error.message : 'MEMORY could not complete that request.');
    } finally {
      setIsQuerying(false);
    }
  };

  if (booting) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F8FAFC] text-sm text-slate-500">
        Initializing MEMORY workspace...
      </div>
    );
  }

  if (!user) {
    return <LoginScreen onLogin={handleLogin} />;
  }

  const navItems: Array<{ key: TabKey; label: string; icon: React.ReactNode; hidden?: boolean }> = [
    { key: 'command', label: 'Ask MEMORY', icon: <Sparkles className="w-4 h-4" /> },
    { key: 'daily', label: 'Daily Operations', icon: <LayoutDashboard className="w-4 h-4" /> },
    { key: 'tasks', label: 'Tasks & Follow-Ups', icon: <CheckSquare className="w-4 h-4" /> },
    { key: 'meetings', label: 'Meetings & Notes', icon: <Calendar className="w-4 h-4" /> },
    { key: 'documents', label: 'Company Memory', icon: <FolderLock className="w-4 h-4" /> },
    { key: 'reports', label: 'Reports', icon: <BarChart3 className="w-4 h-4" /> },
    { key: 'org', label: 'Organization', icon: <Users className="w-4 h-4" /> },
    { key: 'integrations', label: 'Integrations', icon: <Plug className="w-4 h-4" /> },
    {
      key: 'audit',
      label: 'Security & Audit',
      icon: <ShieldCheck className="w-4 h-4" />,
      hidden: !user.capabilities.can_view_audit_logs,
    },
  ];

  return (
    <div className="min-h-screen flex bg-[#F8FAFC] text-[#0F172A]">
      {/* LEFT NAVIGATION SIDEBAR */}
      {leftOpen && (
        <aside className="w-64 shrink-0 bg-white border-r border-slate-200/80 flex flex-col justify-between sticky top-0 h-screen">
          <div className="p-4 overflow-y-auto space-y-6">
            {/* Brand */}
            <div className="flex items-center gap-2.5 px-2 pt-1">
              <div className="w-8 h-8 rounded-xl bg-slate-900 text-white flex items-center justify-center">
                <Layers className="w-4 h-4" />
              </div>
              <div>
                <div className="text-sm font-semibold tracking-tight text-slate-900">MEMORY</div>
                <div className="text-[10px] text-slate-400">Company Operating Layer</div>
              </div>
            </div>

            {/* User Hierarchy Card */}
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/70">
              <div className="flex items-center justify-between gap-2 mb-1">
                <span className="text-[10px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded bg-indigo-50 text-indigo-700">
                  {user.role_label}
                </span>
              </div>
              <div className="text-xs font-semibold text-slate-900 truncate">{user.full_name}</div>
              <div className="text-[11px] text-slate-500 truncate">{user.job_title}</div>
            </div>

            {/* Primary Navigation */}
            <nav className="space-y-1">
              {navItems
                .filter((i) => !i.hidden)
                .map((item) => (
                  <button
                    key={item.key}
                    onClick={() => setActiveTab(item.key)}
                    className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-medium transition ${
                      activeTab === item.key
                        ? 'bg-slate-900 text-white shadow-sm'
                        : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                    }`}
                  >
                    {item.icon}
                    {item.label}
                  </button>
                ))}
            </nav>
          </div>

          <div className="p-4 border-t border-slate-100">
            <button
              onClick={handleLogout}
              className="w-full py-2 px-3 rounded-xl border border-slate-200 hover:bg-slate-50 text-xs font-medium text-slate-700 flex items-center justify-center gap-2 transition"
            >
              <LogOut className="w-3.5 h-3.5" />
              Switch Role / Sign Out
            </button>
          </div>
        </aside>
      )}

      {/* MAIN CONTENT AREA */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 bg-white/80 backdrop-blur border-b border-slate-200/80 px-5 flex items-center justify-between sticky top-0 z-10">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setLeftOpen((v) => !v)}
              className="p-1.5 rounded-lg hover:bg-slate-100 text-slate-500"
              title="Toggle Sidebar"
            >
              <PanelLeft className="w-4 h-4" />
            </button>
            <span className="text-xs font-medium text-slate-500">
              {user.department_name || 'Company Workspace'}
            </span>
          </div>

          <span className="text-xs text-slate-400">
            {user.full_name} &bull; {user.role_label}
          </span>
        </header>

        <main className="flex-1 p-6 md:p-8 max-w-6xl w-full mx-auto">
          {activeTab === 'command' && (
            <CommandCenter
              user={user}
              latestResponse={latestResponse}
              recentQueries={queryHistory}
              isQuerying={isQuerying}
              queryError={queryError}
              onSubmitQuery={handleAIQuery}
            />
          )}
          {activeTab === 'daily' && (
            <DailyOperationsView
              dailyData={dailyData}
              onRefresh={() => loadWorkspaceData(user)}
              onAskAI={(q) => handleAIQuery(q, true)}
            />
          )}
          {activeTab === 'tasks' && (
            <TasksView tasks={tasks} user={user} members={orgData?.members || []} onRefresh={() => loadWorkspaceData(user)} />
          )}
          {activeTab === 'meetings' && (
            <MeetingsView user={user} members={orgData?.members || []} meetings={meetings} onRefresh={() => loadWorkspaceData(user)} />
          )}
          {activeTab === 'documents' && (
            <DocumentsView user={user} documents={documents} onRefresh={() => loadWorkspaceData(user)} />
          )}
          {activeTab === 'reports' && (
            <ReportsView user={user} reports={reports} onRefresh={() => loadWorkspaceData(user)} />
          )}
          {activeTab === 'org' && (
            <OrgView user={user} orgData={orgData} onRefresh={() => loadWorkspaceData(user)} />
          )}
          {activeTab === 'integrations' && (
            <IntegrationsView integrations={integrations} onRefresh={() => loadWorkspaceData(user)} />
          )}
          {activeTab === 'audit' && (
            <AuditView logs={auditLogs} vectorStats={vectorStats} />
          )}
        </main>
      </div>
    </div>
  );
}
