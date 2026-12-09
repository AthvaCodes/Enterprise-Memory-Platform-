import React, { useEffect, useState } from 'react';
import {
  CheckSquare,
  Calendar,
  AlertTriangle,
  Plus,
  FileText,
  Upload,
  Sparkles,
  Video,
  CheckCircle2,
  Check,
  Clock,
  Trash2,
  Pencil,
  Search,
} from 'lucide-react';
import { api } from '../api';
import { MeetingItem, TaskItem, User } from '../types';
import { formatISTDate, formatISTDateTime, formatMeetingTimeIST, fromDatetimeLocalIST, toDatetimeLocalIST } from '../utils/time';

const STATUS_META: Record<
  TaskItem['status'],
  { label: string; pillClass: string; dotClass: string }
> = {
  todo: {
    label: 'Pending',
    pillClass: 'bg-slate-100 text-slate-700 border-slate-200',
    dotClass: 'bg-slate-400',
  },
  in_progress: {
    label: 'Almost Done',
    pillClass: 'bg-amber-50 text-amber-800 border-amber-200',
    dotClass: 'bg-amber-500',
  },
  blocked: {
    label: 'Needs Attention',
    pillClass: 'bg-rose-50 text-rose-700 border-rose-200',
    dotClass: 'bg-rose-500',
  },
  done: {
    label: 'Done',
    pillClass: 'bg-teal-50 text-teal-800 border-teal-200',
    dotClass: 'bg-teal-600',
  },
};

const TEAM_LABELS: Record<string, string> = {
  operations: 'Operations',
  hr: 'People & HR',
  documentation: 'Documentation',
  technology: 'Engineering',
  legal: 'Legal & Compliance',
};

const PRIORITY_LABELS: Record<string, string> = {
  urgent: 'Urgent',
  high: 'High',
  medium: 'Normal',
  low: 'Low',
};

/* -------------------- DAILY OPERATIONS -------------------- */
export const DailyOperationsView: React.FC<{
  dailyData: any;
  onRefresh: () => void;
  onAskAI: (q: string) => void;
}> = ({ dailyData, onRefresh, onAskAI }) => {
  if (!dailyData) {
    return <div className="text-sm text-slate-500 p-6">Loading daily operations...</div>;
  }
  const { metrics, pending_tasks, meetings, attention_docs, manager_alerts } = dailyData;

  const toggleDone = async (t: TaskItem) => {
    await api.updateTask(t.id, { status: t.status === 'done' ? 'todo' : 'done' });
    await onRefresh();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Daily Operations</h2>
          <p className="text-xs text-slate-500">
            Your daily snapshot of pending tasks, meetings, and documents needing review.
          </p>
        </div>
        <button
          onClick={() => onAskAI('Prepare the weekly report')}
          className="px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium flex items-center gap-1.5 transition"
        >
          <Sparkles className="w-3.5 h-3.5" />
          Generate Weekly Summary
        </button>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: 'Pending & Active', value: metrics.pending_tasks, tone: 'text-indigo-600' },
          { label: 'Overdue Items', value: metrics.overdue_tasks, tone: 'text-amber-600' },
          { label: 'Needs Attention', value: metrics.blocked_tasks, tone: 'text-rose-600' },
          { label: 'Shared Documents', value: metrics.accessible_documents, tone: 'text-teal-600' },
        ].map((kpi) => (
          <div key={kpi.label} className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm">
            <div className="text-xs text-slate-500 font-medium">{kpi.label}</div>
            <div className={`text-2xl font-semibold mt-1 ${kpi.tone}`}>{kpi.value}</div>
          </div>
        ))}
      </div>

      {/* Workspace Alerts */}
      {manager_alerts?.length > 0 && (
        <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm space-y-2.5">
          <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-amber-500" />
            Today&apos;s Reminders
          </h3>
          {manager_alerts.map((al: any, idx: number) => (
            <div
              key={idx}
              className="flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-100 text-xs text-slate-700"
            >
              <span>{al.message}</span>
            </div>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Pending Tasks with Checkboxes */}
        <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900 mb-3 flex items-center gap-2">
            <CheckSquare className="w-4 h-4 text-indigo-600" />
            Priority Tasks
          </h3>
          <div className="space-y-2.5">
            {pending_tasks.map((t: TaskItem) => {
              const isDone = t.status === 'done';
              const meta = STATUS_META[t.status] || STATUS_META.todo;
              return (
                <div
                  key={t.id}
                  className="p-3 rounded-xl border border-slate-100 bg-slate-50/70 flex items-start gap-3"
                >
                  <button
                    type="button"
                    onClick={() => toggleDone(t)}
                    aria-label={`Mark ${t.title} as ${isDone ? 'pending' : 'done'}`}
                    className={`mt-0.5 w-5 h-5 rounded-md border flex items-center justify-center shrink-0 transition ${
                      isDone
                        ? 'bg-teal-600 border-teal-600 text-white'
                        : 'bg-white border-slate-300 hover:border-indigo-500'
                    }`}
                  >
                    {isDone && <Check className="w-3.5 h-3.5 stroke-[2.5]" />}
                  </button>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`text-xs font-semibold ${
                          isDone ? 'line-through text-slate-400' : 'text-slate-900'
                        }`}
                      >
                        {t.title}
                      </span>
                      <span
                        className={`text-[10px] font-medium px-2 py-0.5 rounded-full border shrink-0 ${meta.pillClass}`}
                      >
                        {meta.label}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-500 mt-1">
                      {t.owner_name} &bull; {TEAM_LABELS[t.manager_domain] || t.manager_domain}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Upcoming / Recent Meetings & Attention Docs */}
        <div className="space-y-6">
          <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm">
            <h3 className="text-sm font-semibold text-slate-900 mb-3 flex items-center gap-2">
              <Calendar className="w-4 h-4 text-teal-600" />
              Meetings &amp; Standups
            </h3>
            <div className="space-y-2.5">
              {meetings.map((m: MeetingItem) => (
                <div key={m.id} className="p-3 rounded-xl border border-slate-100 bg-slate-50/70 space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-slate-900">{m.title}</span>
                    <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200 shrink-0">
                      <Clock className="w-2.5 h-2.5" />
                      {formatMeetingTimeIST(m.scheduled_at)}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-500 capitalize">{m.platform.replace('_', ' ')}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm">
            <h3 className="text-sm font-semibold text-slate-900 mb-3 flex items-center gap-2">
              <FileText className="w-4 h-4 text-amber-600" />
              Documents Due for Review
            </h3>
            {attention_docs.length === 0 ? (
              <p className="text-xs text-slate-500">No urgent document reviews within 14 days.</p>
            ) : (
              <div className="space-y-2">
                {attention_docs.map((d: any) => (
                  <div
                    key={d.id}
                    className="p-2.5 rounded-xl bg-amber-50/60 border border-amber-100 text-xs flex justify-between"
                  >
                    <span className="font-medium text-slate-900">{d.title}</span>
                    <span className="text-amber-800 capitalize">{d.sensitivity}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

/* -------------------- TASKS & FOLLOW-UPS VIEW -------------------- */
export const TasksView: React.FC<{
  tasks: TaskItem[];
  user: User;
  members: User[];
  requestedTaskId?: number | null;
  onRefresh: () => void;
}> = ({ tasks, user, members, requestedTaskId, onRefresh }) => {
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [priority, setPriority] = useState('medium');
  const [domain, setDomain] = useState('operations');
  const [ownerId, setOwnerId] = useState(String(user.id));
  const [dueDate, setDueDate] = useState('');
  const [repeatWeekly, setRepeatWeekly] = useState(false);
  const [dependencies, setDependencies] = useState<number[]>([]);
  const [filterStatus, setFilterStatus] = useState<string>('all');
  const [taskSearch, setTaskSearch] = useState('');
  const [domainFilter, setDomainFilter] = useState('all');
  const [deadlineFilter, setDeadlineFilter] = useState('all');
  const [showAdvancedTask, setShowAdvancedTask] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [expandedTask, setExpandedTask] = useState<number | null>(null);
  const [comments, setComments] = useState<any[]>([]);
  const [history, setHistory] = useState<any[]>([]);
  const [commentDraft, setCommentDraft] = useState('');

  const assignableMembers = members.filter((member) => user.role === 'executive' || member.department_id === user.department_id);
  const allowedDomains = user.capabilities.allowed_managers;
  const canManageTask = (task: TaskItem) =>
    user.role === 'executive' || task.owner_id === user.id ||
    (['team_lead', 'dept_manager'].includes(user.role) && task.department_id === user.department_id) ||
    (user.role === 'hr_admin' && ['hr', 'legal'].includes(task.manager_domain));

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    setBusy(true);
    setErr(null);
    try {
      await api.createTask({
        title, description, priority, manager_domain: domain,
        owner_id: ownerId ? Number(ownerId) : user.id,
        due_date: dueDate ? new Date(dueDate).toISOString() : null,
        is_recurring: repeatWeekly,
        recurrence_rule: repeatWeekly ? 'FREQ=WEEKLY' : '',
        dependencies,
      });
      setTitle('');
      setDescription('');
      setDueDate('');
      setDependencies([]);
      await onRefresh();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  const changeStatus = async (id: number, status: TaskItem['status']) => {
    setErr(null);
    try {
      await api.updateTask(id, { status });
      await onRefresh();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const showTaskDetails = async (taskId: number) => {
    if (expandedTask === taskId) {
      setExpandedTask(null);
      return;
    }
    setExpandedTask(taskId);
    setErr(null);
    try {
      const [taskComments, taskHistory] = await Promise.all([api.taskComments(taskId), api.taskHistory(taskId)]);
      setComments(taskComments);
      setHistory(taskHistory);
    } catch (e: any) {
      setErr(e.message);
    }
  };

  useEffect(() => {
    if (!requestedTaskId) return;
    setExpandedTask(requestedTaskId);
    Promise.all([api.taskComments(requestedTaskId), api.taskHistory(requestedTaskId)])
      .then(([taskComments, taskHistory]) => { setComments(taskComments); setHistory(taskHistory); })
      .catch((e: any) => setErr(e.message));
  }, [requestedTaskId]);

  const submitComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!expandedTask || !commentDraft.trim()) return;
    setErr(null);
    try {
      await api.addTaskComment(expandedTask, commentDraft.trim());
      setCommentDraft('');
      const [taskComments, taskHistory] = await Promise.all([api.taskComments(expandedTask), api.taskHistory(expandedTask)]);
      setComments(taskComments);
      setHistory(taskHistory);
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const toggleMainCheckbox = async (t: TaskItem) => {
    const nextStatus: TaskItem['status'] = t.status === 'done' ? 'todo' : 'done';
    await changeStatus(t.id, nextStatus);
  };

  const visible = tasks.filter((task) => {
    const matchesStatus = filterStatus === 'all' || task.status === filterStatus;
    const matchesDomain = domainFilter === 'all' || task.manager_domain === domainFilter;
    const search = taskSearch.trim().toLowerCase();
    const matchesSearch = !search || [task.title, task.description, task.owner_name, task.priority].some((value) => value.toLowerCase().includes(search));
    const due = task.due_date ? new Date(task.due_date).getTime() : null;
    const now = Date.now();
    const matchesDeadline = deadlineFilter === 'all' || (deadlineFilter === 'overdue' && due !== null && due < now && task.status !== 'done') || (deadlineFilter === '7days' && due !== null && due >= now && due <= now + 7 * 86400000);
    return matchesStatus && matchesDomain && matchesSearch && matchesDeadline;
  });

  const counts = {
    all: tasks.length,
    todo: tasks.filter((t) => t.status === 'todo').length,
    in_progress: tasks.filter((t) => t.status === 'in_progress').length,
    blocked: tasks.filter((t) => t.status === 'blocked').length,
    done: tasks.filter((t) => t.status === 'done').length,
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Tasks &amp; Follow-Ups</h2>
          <p className="text-xs text-slate-500">
            Check off completed items or mark progress as Pending, Almost Done, or Done.
          </p>
        </div>

        {/* Friendly Rounded Filter Pills */}
        <div className="flex flex-wrap gap-2">
          {[
            { key: 'all', label: `All (${counts.all})` },
            { key: 'todo', label: `Pending (${counts.todo})` },
            { key: 'in_progress', label: `Almost Done (${counts.in_progress})` },
            { key: 'blocked', label: `Needs Attention (${counts.blocked})` },
            { key: 'done', label: `Done (${counts.done})` },
          ].map((tab) => (
            <button
              key={tab.key}
              onClick={() => setFilterStatus(tab.key)}
              className={`px-3.5 py-1.5 rounded-full text-xs font-medium transition ${
                filterStatus === tab.key
                  ? 'bg-slate-900 text-white shadow-sm'
                  : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <label className="relative min-w-56 flex-1">
          <Search className="absolute left-3 top-2.5 w-3.5 h-3.5 text-slate-400" />
          <input value={taskSearch} onChange={(e) => setTaskSearch(e.target.value)} placeholder="Search tasks, owners, priority..." className="w-full rounded-xl border border-slate-200 bg-white py-2 pl-9 pr-3 text-xs" />
        </label>
        <select value={domainFilter} onChange={(e) => setDomainFilter(e.target.value)} className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs">
          <option value="all">All teams</option>
          {allowedDomains.map((item) => <option key={item} value={item}>{TEAM_LABELS[item] || item}</option>)}
        </select>
        <select value={deadlineFilter} onChange={(e) => setDeadlineFilter(e.target.value)} className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs">
          <option value="all">Any due date</option>
          <option value="overdue">Overdue</option>
          <option value="7days">Due in 7 days</option>
        </select>
      </div>

      {err && <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700">{err}</div>}

      {/* Clean Quick Create Task */}
      <form
        onSubmit={handleCreate}
        className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm space-y-3"
      >
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
          <div className="md:col-span-5">
            <label className="block text-[11px] font-medium text-slate-600 mb-1">New Task or Follow-Up</label>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              required
              placeholder="e.g., Follow up on vendor security form"
              className="w-full px-3.5 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:border-indigo-400"
            />
          </div>
          <div className="md:col-span-3">
            <label className="block text-[11px] font-medium text-slate-600 mb-1">Team</label>
            <select
              value={domain}
              onChange={(e) => setDomain(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white"
            >
              {allowedDomains.map((value) => <option key={value} value={value}>{TEAM_LABELS[value] || value}</option>)}
            </select>
          </div>
          <div className="md:col-span-2">
            <label className="block text-[11px] font-medium text-slate-600 mb-1">Priority</label>
            <select
              value={priority}
              onChange={(e) => setPriority(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white"
            >
              <option value="low">Low</option>
              <option value="medium">Normal</option>
              <option value="high">High</option>
              <option value="urgent">Urgent</option>
            </select>
          </div>
          <div className="md:col-span-2">
            <button
              type="submit"
              disabled={busy}
              className="w-full py-2.5 px-4 rounded-full bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium flex items-center justify-center gap-1.5 transition"
            >
              <Plus className="w-4 h-4" />
              Add Task
            </button>
          </div>
        </div>

        <div>
          <button
            type="button"
            onClick={() => setShowAdvancedTask((v) => !v)}
            className="text-[11px] text-slate-500 hover:text-slate-800"
          >
            {showAdvancedTask ? 'Hide extra options' : '+ More options (assignee, due date, notes)'}
          </button>

          {showAdvancedTask && (
            <div className="mt-3 pt-3 border-t border-slate-100 grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
              <div className="md:col-span-4">
                <label className="block text-[11px] font-medium text-slate-600 mb-1">Details</label>
                <input value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Optional notes" className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs" />
              </div>
              <div className="md:col-span-3">
                <label className="block text-[11px] font-medium text-slate-600 mb-1">Assign to</label>
                <select value={ownerId} onChange={(e) => setOwnerId(e.target.value)} disabled={!user.capabilities.can_assign_others} className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white">
                  {assignableMembers.map((member) => <option key={member.id} value={member.id}>{member.full_name}</option>)}
                </select>
              </div>
              <div className="md:col-span-3">
                <label className="block text-[11px] font-medium text-slate-600 mb-1">Due date (IST)</label>
                <input type="datetime-local" value={dueDate} onChange={(e) => setDueDate(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs" />
              </div>
              <label className="md:col-span-2 flex items-center gap-2 text-xs text-slate-600 pb-2">
                <input type="checkbox" checked={repeatWeekly} onChange={(e) => setRepeatWeekly(e.target.checked)} /> Repeat weekly
              </label>
            </div>
          )}
        </div>
      </form>

      {/* Checklist Task Rows */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm divide-y divide-slate-100">
        {visible.length === 0 ? (
          <div className="p-10 text-center text-xs text-slate-400">
            No tasks in this view right now.
          </div>
        ) : (
          visible.map((t) => {
            const isDone = t.status === 'done';
            const isAlmost = t.status === 'in_progress';
            const meta = STATUS_META[t.status] || STATUS_META.todo;
            const editable = canManageTask(t);
            const reassignable = user.capabilities.can_assign_others && (user.role === 'executive' || t.department_id === user.department_id);

            return (
              <div key={t.id}>
              <div className={`p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4 transition ${isDone ? 'bg-slate-50/50' : 'hover:bg-slate-50/50'}`}>
                <div className="flex items-start gap-3.5 min-w-0 flex-1">
                  {/* Primary Completion Checkbox */}
                  <button
                    type="button"
                    disabled={!editable}
                    onClick={() => toggleMainCheckbox(t)}
                    title={isDone ? 'Mark as Pending' : 'Mark as Done'}
                    className={`mt-0.5 w-5 h-5 rounded-md border-2 flex items-center justify-center shrink-0 transition ${
                      isDone
                        ? 'bg-teal-600 border-teal-600 text-white'
                        : isAlmost
                        ? 'bg-amber-50 border-amber-400 text-amber-600 hover:bg-amber-100'
                        : 'bg-white border-slate-300 hover:border-indigo-500'
                    }`}
                  >
                    {isDone ? (
                      <Check className="w-3.5 h-3.5 stroke-[2.5]" />
                    ) : isAlmost ? (
                      <Clock className="w-3 h-3" />
                    ) : null}
                  </button>

                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2 mb-1">
                      <span
                        className={`text-sm font-medium ${
                          isDone ? 'line-through text-slate-400' : 'text-slate-900'
                        }`}
                      >
                        {t.title}
                      </span>
                      <span className="text-[10px] font-medium px-2 py-0.5 rounded bg-slate-100 text-slate-600">
                        {PRIORITY_LABELS[t.priority] || t.priority}
                      </span>
                      <span className="text-[10px] px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 font-medium">
                        {TEAM_LABELS[t.manager_domain] || t.manager_domain}
                      </span>
                    </div>
                    <p className="text-xs text-slate-500">
                      {t.owner_name}
                      {t.due_date ? ` • Due ${formatISTDate(t.due_date)}` : ''}
                    </p>
                  </div>
                </div>

                {/* User-Friendly Rounded Status Checkboxes / Selector Pills */}
                <div className="flex flex-wrap items-center gap-1.5 shrink-0 pl-8 sm:pl-0">
                  {(
                    [
                      { key: 'todo', label: 'Pending' },
                      { key: 'in_progress', label: 'Almost Done' },
                      { key: 'done', label: 'Done' },
                      { key: 'blocked', label: 'Blocked' },
                    ] as Array<{ key: TaskItem['status']; label: string }>
                  ).map((opt) => {
                    const active = t.status === opt.key;
                    return (
                      <button
                        key={opt.key}
                        type="button"
                        disabled={!editable}
                        onClick={() => changeStatus(t.id, opt.key)}
                        className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full border text-[11px] font-medium transition ${
                          active
                            ? meta.pillClass + ' ring-1 ring-slate-900/10 shadow-xs'
                            : 'bg-white border-slate-200 text-slate-500 hover:bg-slate-50 hover:text-slate-800'
                        }`}
                      >
                        <span
                          className={`w-3 h-3 rounded-full border flex items-center justify-center ${
                            active
                              ? 'border-current bg-white/80'
                              : 'border-slate-300 bg-white'
                          }`}
                        >
                          {active && <Check className="w-2.5 h-2.5 stroke-[3]" />}
                        </span>
                        {opt.label}
                      </button>
                    );
                  })}
                </div>
                <button type="button" onClick={() => showTaskDetails(t.id)} className="px-3 py-1 rounded-full border border-slate-200 hover:bg-slate-50 text-[11px] font-medium text-indigo-700 shrink-0">
                  {expandedTask === t.id ? 'Hide details' : 'Details'}
                </button>
              </div>
              {expandedTask === t.id && (
                <div className="border-t border-slate-100 bg-slate-50/60 p-4 grid grid-cols-1 md:grid-cols-2 gap-5">
                  <div className="space-y-3">
                    <div>
                      <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Task details</div>
                      <p className="text-xs text-slate-700 mt-1">{t.description || 'No description provided.'}</p>
                      <p className="text-[11px] text-slate-500 mt-2">{t.is_recurring ? `Repeats: ${t.recurrence_rule || 'recurring'}` : 'Does not repeat'}</p>
                      {t.dependencies.length > 0 && <p className="text-[11px] text-slate-500 mt-1">Depends on: {t.dependencies.map((id) => `#${id}`).join(', ')}</p>}
                    </div>
                    {reassignable && (
                      <label className="block text-[11px] text-slate-600">Assign to
                        <select value={String(t.owner_id || '')} onChange={async (e) => {
                          try { await api.updateTask(t.id, { owner_id: Number(e.target.value) }); await onRefresh(); }
                          catch (e: any) { setErr(e.message); }
                        }} className="mt-1 w-full px-3 py-2 rounded-lg border border-slate-200 text-xs bg-white">
                          {assignableMembers.filter((member) => user.role === 'executive' || member.department_id === t.department_id).map((member) => <option key={member.id} value={member.id}>{member.full_name}</option>)}
                        </select>
                      </label>
                    )}
                    <div>
                      <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 mb-1">Activity</div>
                      {history.length ? history.map((event, index) => <p key={`${event.created_at}-${index}`} className="text-[11px] text-slate-600">{event.action.replace(/_/g, ' ')} · {event.user_email || 'System'} · {new Date(event.created_at).toLocaleString()}</p>) : <p className="text-[11px] text-slate-400">No recorded activity yet.</p>}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 mb-2">Comments</div>
                    <div className="space-y-2 mb-3">{comments.length ? comments.map((comment) => <div key={comment.id} className="rounded-lg bg-white border border-slate-200 p-2.5"><div className="text-[10px] text-slate-400">{comment.author_name} · {new Date(comment.created_at).toLocaleString()}</div><p className="text-xs text-slate-700 mt-1">{comment.content}</p></div>) : <p className="text-[11px] text-slate-400">No comments yet.</p>}</div>
                    {editable && <form onSubmit={submitComment} className="flex gap-2"><input value={commentDraft} onChange={(e) => setCommentDraft(e.target.value)} maxLength={2000} placeholder="Add a comment" className="flex-1 px-3 py-2 rounded-lg border border-slate-200 text-xs"/><button className="px-3 py-2 rounded-lg bg-slate-900 text-white text-xs">Add</button></form>}
                  </div>
                </div>
              )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};

/* -------------------- MEETINGS & NOTES CAPTURE -------------------- */
export const MeetingsView: React.FC<{
  user: User;
  members?: User[];
  meetings: MeetingItem[];
  requestedMeetingId?: number | null;
  onOpenTask?: (id: number) => void;
  onRefresh: () => void;
}> = ({ user, members, meetings, requestedMeetingId, onOpenTask, onRefresh }) => {
  const [title, setTitle] = useState('');
  const [agenda, setAgenda] = useState('');
  const [platform, setPlatform] = useState('google_meet');
  const [scheduledAt, setScheduledAt] = useState('');
  const [meetingDuration, setMeetingDuration] = useState('30');
  const [meetingRecurrence, setMeetingRecurrence] = useState('');
  const [meetingParticipants, setMeetingParticipants] = useState<string[]>([]);
  const [showMoreOptions, setShowMoreOptions] = useState(false);
  const [showTranscriptBox, setShowTranscriptBox] = useState(false);
  const [selectedMeeting, setSelectedMeeting] = useState<MeetingItem | null>(meetings[0] || null);
  const [rawNotes, setRawNotes] = useState(meetings[0]?.raw_notes || '');
  const [transcript, setTranscript] = useState(meetings[0]?.transcript || '');
  const [editingTime, setEditingTime] = useState(false);
  const [editScheduledAt, setEditScheduledAt] = useState('');
  const [editDuration, setEditDuration] = useState('30');
  const [captureResult, setCaptureResult] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [createdFollowUps, setCreatedFollowUps] = useState<TaskItem[]>([]);
  const [meetingSearch, setMeetingSearch] = useState('');
  const [meetingStatusFilter, setMeetingStatusFilter] = useState('all');

  useEffect(() => {
    if (!requestedMeetingId) return;
    const meeting = meetings.find((item) => item.id === requestedMeetingId);
    if (!meeting) return;
    setSelectedMeeting(meeting);
    setRawNotes(meeting.raw_notes || '');
    setTranscript(meeting.transcript || '');
  }, [meetings, requestedMeetingId]);

  const visibleMeetings = meetings.filter((meeting) => {
    const query = meetingSearch.trim().toLowerCase();
    const matchesText = !query || [meeting.title, meeting.agenda, meeting.summary, ...meeting.participants].some((value) => value.toLowerCase().includes(query));
    const matchesStatus = meetingStatusFilter === 'all' || meeting.status === meetingStatusFilter;
    return matchesText && matchesStatus;
  });

  const openTimeEditor = (m: MeetingItem) => {
    setEditScheduledAt(toDatetimeLocalIST(m.scheduled_at));
    setEditDuration(String(m.duration_minutes || 30));
    setEditingTime(true);
  };

  const handleSaveTiming = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedMeeting || !editScheduledAt) return;
    setErr(null);
    try {
      const updated = await api.updateMeeting(selectedMeeting.id, {
        scheduled_at: fromDatetimeLocalIST(editScheduledAt),
        duration_minutes: Number(editDuration) || 30,
      });
      setSelectedMeeting(updated);
      setEditingTime(false);
      setCaptureResult('Meeting timing updated.');
      await onRefresh();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleDeleteMeeting = async (meetingId: number) => {
    setErr(null);
    try {
      await api.deleteMeeting(meetingId);
      if (selectedMeeting?.id === meetingId) {
        const remaining = meetings.filter((m) => m.id !== meetingId);
        setSelectedMeeting(remaining[0] || null);
        setRawNotes(remaining[0]?.raw_notes || '');
        setTranscript(remaining[0]?.transcript || '');
      }
      setCaptureResult('Meeting deleted.');
      await onRefresh();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleRedactMeetingNotes = async (meeting: MeetingItem) => {
    if (!window.confirm(`Permanently remove notes and transcript for “${meeting.title}”? The meeting schedule and follow-up tasks will remain.`)) return;
    setErr(null);
    try {
      const updated = await api.redactMeetingNotes(meeting.id);
      setSelectedMeeting(updated);
      setRawNotes('');
      setTranscript('');
      setCaptureResult('Meeting notes and transcript were removed. Follow-up tasks remain.');
      await onRefresh();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleSchedule = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      const m = await api.createMeeting({
        title,
        agenda,
        platform,
        duration_minutes: Number(meetingDuration) || 30,
        is_recurring: Boolean(meetingRecurrence),
        recurrence_rule: meetingRecurrence,
        participants: meetingParticipants,
        scheduled_at: scheduledAt ? fromDatetimeLocalIST(scheduledAt) : null,
      });
      setTitle('');
      setAgenda('');
      setScheduledAt('');
      setMeetingRecurrence('');
      setMeetingParticipants([]);
      setCaptureResult(meetingRecurrence ? `Created the next 12 ${meetingRecurrence === 'FREQ=WEEKLY' ? 'weekly' : 'monthly'} meeting occurrences.` : 'Meeting scheduled.');
      setSelectedMeeting(m);
      setRawNotes(m.raw_notes || '');
      setTranscript(m.transcript || '');
      await onRefresh();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleCaptureNotes = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedMeeting) return;
    setErr(null);
    setCaptureResult(null);
    try {
      const res = await api.captureMeetingNotes(selectedMeeting.id, {
        raw_notes: rawNotes,
        transcript,
        auto_create_tasks: true,
      });
      setSelectedMeeting(res.meeting);
      setCaptureResult(
        `Notes saved! Added ${res.created_tasks.length} follow-up task(s).`
      );
      setCreatedFollowUps(res.created_tasks || []);
      await onRefresh();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleTranscriptFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!selectedMeeting || !e.target.files?.[0]) return;
    setErr(null);
    try {
      const res = await api.uploadMeetingTranscript(selectedMeeting.id, e.target.files[0]);
      setSelectedMeeting(res.meeting);
      setCaptureResult(`Transcript uploaded! Added ${res.created_tasks.length} follow-up task(s).`);
      setCreatedFollowUps(res.created_tasks || []);
      await onRefresh();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      e.target.value = '';
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Meetings</h2>
        <p className="text-xs text-slate-500">
          Schedule meetings and jot down quick notes or action items.
        </p>
      </div>

      {err && <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700">{err}</div>}
      {captureResult && (
        <div className="p-3 rounded-xl bg-teal-50 border border-teal-200 text-xs text-teal-800 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          {captureResult}
        </div>
      )}
      {createdFollowUps.length > 0 && <div className="rounded-xl border border-teal-200 bg-teal-50 p-3 space-y-2">
        <div className="text-xs font-semibold text-teal-900">Follow-up tasks from this meeting</div>
        {createdFollowUps.map((task) => <div key={task.id} className="flex items-center justify-between gap-2 text-xs text-teal-900"><span>{task.title}</span><button onClick={() => onOpenTask?.(task.id)} className="font-semibold underline">Open task</button></div>)}
      </div>}

      {/* Clean Compact Schedule Bar */}
      {user.capabilities.can_schedule_meetings && (
        <form
          onSubmit={handleSchedule}
          className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm space-y-3"
        >
          <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
            <div className="md:col-span-4">
              <label className="block text-[11px] font-medium text-slate-600 mb-1">Title</label>
              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
                placeholder="e.g., Weekly Team Standup"
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
            <div className="md:col-span-3">
              <label className="block text-[11px] font-medium text-slate-600 mb-1">Date &amp; Time (IST)</label>
              <input
                type="datetime-local"
                value={scheduledAt}
                onChange={(e) => setScheduledAt(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs"
              />
            </div>
            <div className="md:col-span-3">
              <label className="block text-[11px] font-medium text-slate-600 mb-1">Platform</label>
              <select
                value={platform}
                onChange={(e) => setPlatform(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white"
              >
                <option value="google_meet">Google Meet</option>
                <option value="ms_teams">Microsoft Teams</option>
                <option value="internal">Internal Room</option>
              </select>
            </div>
            <div className="md:col-span-2">
              <button
                type="submit"
                className="w-full py-2.5 px-3 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium flex items-center justify-center gap-1.5"
              >
                <Video className="w-3.5 h-3.5" />
                Schedule
              </button>
            </div>
          </div>

          <div>
            <button
              type="button"
              onClick={() => setShowMoreOptions((v) => !v)}
              className="text-[11px] text-slate-500 hover:text-slate-800"
            >
              {showMoreOptions ? 'Hide agenda' : '+ Add agenda (optional)'}
            </button>
            {showMoreOptions && (
              <div className="mt-2 grid grid-cols-1 md:grid-cols-3 gap-2">
                <input value={agenda} onChange={(e) => setAgenda(e.target.value)} placeholder="Short meeting agenda..." className="md:col-span-2 w-full px-3 py-2 rounded-xl border border-slate-200 text-xs" />
                <label className="flex items-center gap-2 text-xs text-slate-600">Duration
                  <input type="number" min="5" max="600" value={meetingDuration} onChange={(e) => setMeetingDuration(e.target.value)} aria-label="Duration in minutes" className="w-20 px-3 py-2 rounded-xl border border-slate-200 text-xs" /> min
                </label>
                <select value={meetingRecurrence} onChange={(e) => setMeetingRecurrence(e.target.value)} aria-label="Repeat meeting" className="md:col-span-2 w-full px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white">
                  <option value="">Does not repeat</option>
                  <option value="FREQ=WEEKLY">Repeat weekly</option>
                  <option value="FREQ=MONTHLY">Repeat monthly</option>
                </select>
                {members && <select multiple value={meetingParticipants} onChange={(e) => setMeetingParticipants(Array.from(e.currentTarget.selectedOptions, (option) => option.value))} aria-label="Meeting participants" className="md:col-span-3 h-20 w-full px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white">
                  {members.filter((member) => user.role === 'executive' || member.department_id === user.department_id).map((member) => <option key={member.id} value={member.full_name}>{member.full_name}</option>)}
                </select>}
              </div>
            )}
          </div>
        </form>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Clean Left Meeting List with Highlighted Times */}
        <div className="lg:col-span-5 bg-white rounded-2xl border border-slate-200/80 shadow-sm divide-y divide-slate-100">
          <div className="p-3 flex gap-2">
            <label className="relative flex-1"><Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-400" /><input value={meetingSearch} onChange={(e) => setMeetingSearch(e.target.value)} placeholder="Search meetings and participants" className="w-full rounded-lg border border-slate-200 py-2 pl-8 pr-2 text-xs" /></label>
            <select value={meetingStatusFilter} onChange={(e) => setMeetingStatusFilter(e.target.value)} className="rounded-lg border border-slate-200 bg-white px-2 text-xs"><option value="all">All</option><option value="scheduled">Scheduled</option><option value="completed">Completed</option><option value="cancelled">Cancelled</option></select>
          </div>
          {visibleMeetings.length === 0 && <p className="p-4 text-xs text-slate-500">No meetings match these filters.</p>}
          {visibleMeetings.map((m) => (
            <div
              key={m.id}
              className={`p-4 transition ${
                selectedMeeting?.id === m.id ? 'bg-indigo-50/50' : 'hover:bg-slate-50'
              }`}
            >
              <button
                type="button"
                onClick={() => {
                  setSelectedMeeting(m);
                  setRawNotes(m.raw_notes || '');
                  setTranscript(m.transcript || '');
                  setCaptureResult(null);
                }}
                className="w-full text-left space-y-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-slate-900 truncate">{m.title}</span>
                  <span className="text-[10px] px-2 py-0.5 rounded bg-slate-100 text-slate-600 font-medium capitalize shrink-0">
                    {m.platform.replace('_', ' ')}
                  </span>
                </div>

                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1 rounded-lg bg-indigo-50 text-indigo-700 border border-indigo-200">
                    <Clock className="w-3.5 h-3.5" />
                    {formatMeetingTimeIST(m.scheduled_at)}
                  </span>
                  <span className="text-[11px] text-slate-400 capitalize">{m.status}</span>
                </div>
              </button>
            </div>
          ))}
        </div>

        {/* Clean Right Notes Panel */}
        <div className="lg:col-span-7 bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 space-y-4">
          {selectedMeeting ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-100">
                <div className="space-y-1.5">
                  <h3 className="text-base font-semibold text-slate-900">{selectedMeeting.title}</h3>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200">
                      <Clock className="w-3.5 h-3.5" />
                      {formatMeetingTimeIST(selectedMeeting.scheduled_at)}
                    </span>
                    <span className="text-xs text-slate-500">
                      {selectedMeeting.duration_minutes} min &bull; {selectedMeeting.organizer_name}
                    </span>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {user.capabilities.can_schedule_meetings && (
                    <>
                      <button
                        type="button"
                        onClick={() => openTimeEditor(selectedMeeting)}
                        className="px-3 py-1.5 rounded-full border border-slate-200 hover:bg-slate-50 text-xs font-medium text-slate-700 flex items-center gap-1.5"
                      >
                        <Pencil className="w-3 h-3" />
                        Change Time
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteMeeting(selectedMeeting.id)}
                        className="px-3 py-1.5 rounded-full border border-rose-200 hover:bg-rose-50 text-xs font-medium text-rose-600 flex items-center gap-1.5"
                      >
                        <Trash2 className="w-3 h-3" />
                        Delete occurrence
                      </button>
                      {(selectedMeeting.raw_notes || selectedMeeting.transcript) && <button type="button" onClick={() => void handleRedactMeetingNotes(selectedMeeting)} className="px-3 py-1.5 rounded-full border border-amber-200 hover:bg-amber-50 text-xs font-medium text-amber-700">Redact notes</button>}
                    </>
                  )}
                  <label className="cursor-pointer px-3 py-1.5 rounded-full border border-slate-200 hover:bg-slate-50 text-xs font-medium text-slate-700 flex items-center gap-1.5">
                    <Upload className="w-3.5 h-3.5" />
                    Upload File
                    <input
                      type="file"
                      accept=".txt,.vtt,.srt,.md,.docx,.pdf"
                      onChange={handleTranscriptFile}
                      className="hidden"
                    />
                  </label>
                </div>
              </div>

              {editingTime && (
                <form onSubmit={handleSaveTiming} className="p-3.5 rounded-xl bg-indigo-50/50 border border-indigo-200 flex flex-wrap items-end gap-3">
                  {selectedMeeting.is_recurring && <div className="w-full text-[11px] text-indigo-700">This changes only this occurrence in the recurring schedule.</div>}
                  <div>
                    <label className="block text-[11px] font-medium text-slate-600 mb-1">New Date &amp; Time (IST)</label>
                    <input
                      type="datetime-local"
                      required
                      value={editScheduledAt}
                      onChange={(e) => setEditScheduledAt(e.target.value)}
                      className="px-3 py-1.5 rounded-xl border border-slate-200 text-xs bg-white"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-medium text-slate-600 mb-1">Duration (min)</label>
                    <input
                      type="number"
                      min="5"
                      max="480"
                      value={editDuration}
                      onChange={(e) => setEditDuration(e.target.value)}
                      className="w-24 px-3 py-1.5 rounded-xl border border-slate-200 text-xs bg-white"
                    />
                  </div>
                  <button type="submit" className="px-3.5 py-1.5 rounded-full bg-slate-900 text-white text-xs font-medium">
                    Save Time
                  </button>
                  <button type="button" onClick={() => setEditingTime(false)} className="px-3 py-1.5 rounded-full border border-slate-200 bg-white text-xs text-slate-600">
                    Cancel
                  </button>
                </form>
              )}

              {selectedMeeting.decisions?.length > 0 && (
                <div className="p-3 rounded-xl bg-teal-50/70 border border-teal-100 space-y-1">
                  <div className="text-[11px] font-semibold uppercase text-teal-800">Key Decisions</div>
                  {selectedMeeting.decisions.map((d, i) => (
                    <div key={i} className="text-xs text-slate-800">&bull; {d}</div>
                  ))}
                </div>
              )}

              <form onSubmit={handleCaptureNotes} className="space-y-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1.5">
                    Meeting Notes
                  </label>
                  <textarea
                    rows={5}
                    value={rawNotes}
                    onChange={(e) => setRawNotes(e.target.value)}
                    placeholder="Write notes here. Prefix lines with Decision: or Action: to automatically create tasks."
                    className="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-xs focus:outline-none focus:border-indigo-400"
                  />
                </div>

                <div>
                  <button
                    type="button"
                    onClick={() => setShowTranscriptBox((v) => !v)}
                    className="text-[11px] text-slate-500 hover:text-slate-800"
                  >
                    {showTranscriptBox ? 'Hide call transcript' : '+ Paste call transcript (optional)'}
                  </button>
                  {showTranscriptBox && (
                    <textarea
                      rows={3}
                      value={transcript}
                      onChange={(e) => setTranscript(e.target.value)}
                      placeholder="Paste transcript from Google Meet or Microsoft Teams..."
                      className="mt-2 w-full px-3 py-2 rounded-xl border border-slate-200 text-xs focus:outline-none focus:border-indigo-400"
                    />
                  )}
                </div>

                <button
                  type="submit"
                  className="px-4 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium flex items-center gap-1.5"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  Save Notes &amp; Create Tasks
                </button>
              </form>
            </>
          ) : (
            <p className="text-xs text-slate-500">Select a meeting to view or add notes.</p>
          )}
        </div>
      </div>
    </div>
  );
};
