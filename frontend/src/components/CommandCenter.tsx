import React, { useState } from 'react';
import {
  Sparkles,
  Search,
  CheckCircle2,
  AlertCircle,
  Zap,
  Clock,
} from 'lucide-react';
import { AIQueryResponse, User } from '../types';
import { MarkdownBlock } from './MarkdownBlock';

interface CommandCenterProps {
  user: User;
  latestResponse: AIQueryResponse | null;
  recentQueries?: Array<{ id: number; query: string }>;
  isQuerying: boolean;
  queryError?: string | null;
  onSubmitQuery: (query: string, executeActions: boolean) => Promise<void>;
}

const SAMPLE_PROMPTS = [
  'What is pending this week?',
  "Schedule tomorrow's team standup",
  'Which employee documents are pending?',
  'Which important documents or agreements need attention?',
  'What did we decide in the last meeting?',
  'Create the employee onboarding document',
];

export const CommandCenter: React.FC<CommandCenterProps> = ({
  user,
  latestResponse,
  recentQueries = [],
  isQuerying,
  queryError,
  onSubmitQuery,
}) => {
  const [query, setQuery] = useState('');
  const [executeActions, setExecuteActions] = useState(true);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim() || isQuerying) return;
    await onSubmitQuery(query.trim(), executeActions);
  };

  const runPrompt = async (prompt: string) => {
    setQuery(prompt);
    await onSubmitQuery(prompt, executeActions);
  };

  return (
    <div className="space-y-6">
      {/* Single-Box AI Search Header */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 md:p-8">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <div className="inline-flex items-center gap-1.5 text-[11px] font-medium px-2.5 py-1 rounded-full bg-indigo-50 text-indigo-700 mb-2">
              <Sparkles className="w-3.5 h-3.5" />
              Company Workspace Assistant
            </div>
            <h2 className="text-xl font-semibold text-slate-900">
              How can MEMORY help you today, {user.full_name.split(' ')[0]}?
            </h2>
          </div>
          <div className="text-xs text-slate-500">
            Signed in as <span className="font-medium text-slate-800">{user.role_label}</span>
          </div>
        </div>

        {/* Single Unified Search Box */}
        <form onSubmit={handleSearch} className="relative">
          <div className="flex items-center gap-2 p-2 rounded-2xl border border-slate-200 bg-slate-50/70 focus-within:bg-white focus-within:border-indigo-400 focus-within:ring-4 focus-within:ring-indigo-500/10 transition">
            <Search className="w-5 h-5 text-slate-400 ml-3 shrink-0" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask anything — check pending work, schedule a standup, summarize a meeting, or draft a document..."
              className="w-full bg-transparent py-2.5 px-2 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none"
            />
            <button
              type="submit"
              disabled={isQuerying || !query.trim()}
              className="px-4 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium shrink-0 transition disabled:opacity-50 flex items-center gap-1.5"
            >
              <Zap className="w-3.5 h-3.5" />
              {isQuerying ? 'Working...' : 'Ask'}
            </button>
          </div>

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-1.5">
              {SAMPLE_PROMPTS.map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => runPrompt(p)}
                  className="text-[11px] px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-indigo-50 hover:text-indigo-700 text-slate-600 transition"
                >
                  {p}
                </button>
              ))}
            </div>
            <label className="flex items-center gap-2 text-xs text-slate-500 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={executeActions}
                onChange={(e) => setExecuteActions(e.target.checked)}
                className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
              />
              Allow automatic actions
            </label>
          </div>
        </form>
      </div>

      {queryError && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          Ask MEMORY failed: {queryError}
        </div>
      )}

      {/* User-Friendly AI Response (no exposed agents, no raw citations) */}
      {latestResponse ? (
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 md:p-7 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-slate-100">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center">
                <Sparkles className="w-4 h-4" />
              </div>
              <div>
                <div className="text-sm font-semibold text-slate-900">MEMORY Assistant</div>
                <div className="text-[11px] text-slate-500 truncate max-w-xl">
                  &ldquo;{latestResponse.query}&rdquo;
                </div>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
              <span>Mode: {latestResponse.execution_mode}</span>
              <span className="flex items-center gap-1">
                <Clock className="w-3 h-3" />
                {latestResponse.execution_ms} ms
              </span>
            </div>
          </div>

          {latestResponse.actions_taken.length > 0 && (
            <div className="space-y-2">
              {latestResponse.actions_taken.map((act, idx) => {
                const denied = act.type === 'permission_denied';
                return (
                  <div
                    key={idx}
                    className={`flex items-start gap-2.5 p-3 rounded-xl border text-xs ${
                      denied
                        ? 'bg-rose-50 border-rose-200 text-rose-800'
                        : 'bg-teal-50 border-teal-200 text-teal-900'
                    }`}
                  >
                    {denied ? (
                      <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                    ) : (
                      <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
                    )}
                    <div>{act.detail}</div>
                  </div>
                );
              })}
            </div>
          )}

          <MarkdownBlock content={latestResponse.response_markdown} />
        </div>
      ) : (
        <div className="bg-white rounded-2xl border border-dashed border-slate-200 p-10 text-center space-y-4">
          <Sparkles className="w-8 h-8 text-indigo-300 mx-auto" />
          <div>
            <h3 className="text-sm font-semibold text-slate-800 mb-1">
              Ask Anything About Your Company
            </h3>
            <p className="text-xs text-slate-500 max-w-md mx-auto">
              Type a question or request above to get clear answers from your tasks, meetings, and company documents.
            </p>
          </div>
          {recentQueries.length > 0 && (
            <div className="pt-2">
              <div className="text-[11px] text-slate-400 mb-2">Recent searches</div>
              <div className="flex flex-wrap justify-center gap-1.5">
                {recentQueries.slice(0, 4).map((hq) => (
                  <button
                    key={hq.id}
                    type="button"
                    onClick={() => runPrompt(hq.query)}
                    className="text-[11px] px-2.5 py-1 rounded-lg border border-slate-200 hover:border-indigo-300 text-slate-600 transition"
                  >
                    {hq.query}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
