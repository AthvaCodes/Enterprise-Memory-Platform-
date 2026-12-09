import React, { useEffect, useRef, useState } from 'react';
import {
  Sparkles,
  Search,
  CheckCircle2,
  AlertCircle,
  Zap,
  Clock,
  Mic,
  MicOff,
  Volume2,
  VolumeX,
  ArrowRight,
  History,
  RotateCw,
} from 'lucide-react';
import { AIQueryResponse, User } from '../types';
import { formatISTDateTime } from '../utils/time';
import { MarkdownBlock } from './MarkdownBlock';

interface HistoryItem extends AIQueryResponse {
  id: number;
  created_at?: string;
}

interface CommandCenterProps {
  user: User;
  latestResponse: AIQueryResponse | null;
  recentQueries?: HistoryItem[];
  isQuerying: boolean;
  onSubmitQuery: (query: string, executeActions: boolean) => Promise<void>;
  onSelectHistory?: (item: HistoryItem) => void;
  onNavigateTab?: (tab: 'tasks' | 'meetings' | 'documents') => void;
}

const SAMPLE_PROMPTS = [
  'What is pending this week?',
  'Schedule a meeting tomorrow at 10am',
  'Schedule a task to review Q4 budget',
  'Which employee documents are pending?',
  'What did we decide in the last meeting?',
];

export const CommandCenter: React.FC<CommandCenterProps> = ({
  user,
  latestResponse,
  recentQueries = [],
  isQuerying,
  onSubmitQuery,
  onSelectHistory,
  onNavigateTab,
}) => {
  const [query, setQuery] = useState('');
  const [executeActions, setExecuteActions] = useState(true);
  const [listening, setListening] = useState(false);
  const [voiceReply, setVoiceReply] = useState(false);
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const recognitionRef = useRef<any>(null);

  useEffect(() => {
    return () => {
      try {
        recognitionRef.current?.stop();
        window.speechSynthesis?.cancel();
      } catch {
        // ignore cleanup errors
      }
    };
  }, []);

  useEffect(() => {
    if (!voiceReply || !latestResponse?.response_markdown) return;
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const plain = latestResponse.response_markdown
      .replace(/[#*_`>]/g, ' ')
      .replace(/\s+/g, ' ')
      .trim()
      .slice(0, 600);
    if (plain) {
      const utter = new SpeechSynthesisUtterance(plain);
      utter.rate = 1.02;
      window.speechSynthesis.speak(utter);
    }
  }, [latestResponse, voiceReply]);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim() || isQuerying) return;
    await onSubmitQuery(query.trim(), executeActions);
  };

  const runPrompt = async (prompt: string) => {
    setQuery(prompt);
    await onSubmitQuery(prompt, executeActions);
  };

  const toggleVoiceAssistant = () => {
    setVoiceError(null);
    if (listening) {
      recognitionRef.current?.stop();
      setListening(false);
      return;
    }

    const SpeechRecognitionAPI =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;

    if (!SpeechRecognitionAPI) {
      setVoiceError('Voice input is not supported in this browser. Try Chrome or Edge.');
      return;
    }

    const recognition = new SpeechRecognitionAPI();
    recognition.lang = 'en-US';
    recognition.interimResults = true;
    recognition.continuous = false;

    recognition.onstart = () => setListening(true);
    recognition.onerror = (event: any) => {
      setListening(false);
      if (event.error !== 'no-speech' && event.error !== 'aborted') {
        setVoiceError(`Microphone error: ${event.error}`);
      }
    };
    recognition.onend = () => setListening(false);

    recognition.onresult = (event: any) => {
      let transcript = '';
      let isFinal = false;
      for (let i = 0; i < event.results.length; i++) {
        transcript += event.results[i][0].transcript;
        if (event.results[i].isFinal) isFinal = true;
      }
      setQuery(transcript);
      if (isFinal && transcript.trim()) {
        setListening(false);
        onSubmitQuery(transcript.trim(), executeActions);
      }
    };

    recognitionRef.current = recognition;
    recognition.start();
  };

  const getActionTargetTab = (actionType: string): 'tasks' | 'meetings' | 'documents' | null => {
    if (actionType === 'meeting_scheduled') return 'meetings';
    if (actionType === 'task_created') return 'tasks';
    if (actionType === 'document_created') return 'documents';
    return null;
  };

  return (
    <div className="space-y-6">
      {/* Single-Box AI Search Header with Voice Assistant */}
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

          <button
            type="button"
            onClick={() => {
              if (voiceReply) window.speechSynthesis?.cancel();
              setVoiceReply((v) => !v);
            }}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border text-xs font-medium transition ${
              voiceReply
                ? 'bg-indigo-50 border-indigo-200 text-indigo-700'
                : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
            }`}
            title="Toggle spoken voice replies"
          >
            {voiceReply ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
            {voiceReply ? 'Voice Reply On' : 'Voice Reply Off'}
          </button>
        </div>

        {/* Single Unified Search Box */}
        <form onSubmit={handleSearch} className="relative">
          <div
            className={`flex items-center gap-2 p-2 rounded-2xl border transition ${
              listening
                ? 'bg-rose-50/40 border-rose-300 ring-4 ring-rose-500/10'
                : 'border-slate-200 bg-slate-50/70 focus-within:bg-white focus-within:border-indigo-400 focus-within:ring-4 focus-within:ring-indigo-500/10'
            }`}
          >
            <Search className="w-5 h-5 text-slate-400 ml-3 shrink-0" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={
                listening
                  ? 'Listening... speak your question or say "Schedule a meeting tomorrow at 10am"'
                  : 'Ask or speak — schedule a task or meeting, check pending work, or search company docs...'
              }
              className="w-full bg-transparent py-2.5 px-2 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none"
            />
            <button
              type="button"
              onClick={toggleVoiceAssistant}
              title={listening ? 'Stop voice assistant' : 'Speak to MEMORY'}
              className={`p-2.5 rounded-xl transition shrink-0 ${
                listening
                  ? 'bg-rose-600 text-white animate-pulse'
                  : 'bg-white border border-slate-200 text-slate-600 hover:border-indigo-300 hover:text-indigo-600'
              }`}
            >
              {listening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
            </button>
            <button
              type="submit"
              disabled={isQuerying || !query.trim()}
              className="px-4 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium shrink-0 transition disabled:opacity-50 flex items-center gap-1.5"
            >
              <Zap className="w-3.5 h-3.5" />
              {isQuerying ? 'Working...' : 'Ask'}
            </button>
          </div>

          {voiceError && (
            <div className="mt-2 text-xs text-rose-600">{voiceError}</div>
          )}

          {/* Active Agent Indicator directly below the search box */}
          {isQuerying ? (
            <div className="mt-3 inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-indigo-50 border border-indigo-200 text-xs font-medium text-indigo-700">
              <span className="w-2 h-2 rounded-full bg-indigo-600 animate-ping" />
              Agent working on this...
            </div>
          ) : latestResponse?.primary_manager_label ? (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-slate-100 border border-slate-200 text-[11px] font-medium text-slate-700">
                <span className="w-2 h-2 rounded-full bg-teal-500" />
                Active Agent: <strong className="text-slate-900">{latestResponse.primary_manager_label}</strong>
              </span>
              {latestResponse.activated_managers
                ?.filter((m) => !m.is_primary)
                .map((m) => (
                  <span
                    key={m.key}
                    className="inline-flex items-center px-2.5 py-1 rounded-full bg-slate-50 border border-slate-200 text-[11px] text-slate-600"
                  >
                    + {m.short_name}
                  </span>
                ))}
            </div>
          ) : null}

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

      {/* User-Friendly AI Response */}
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
            <span className="flex items-center gap-1 text-[11px] text-slate-400">
              <Clock className="w-3 h-3" />
              {latestResponse.execution_ms} ms
            </span>
          </div>

          {latestResponse.actions_taken.length > 0 && (
            <div className="space-y-2">
              {latestResponse.actions_taken.map((act, idx) => {
                const denied = act.type === 'permission_denied';
                const targetTab = getActionTargetTab(act.type);
                return (
                  <div
                    key={idx}
                    className={`flex flex-wrap items-center justify-between gap-2 p-3 rounded-xl border text-xs ${
                      denied
                        ? 'bg-rose-50 border-rose-200 text-rose-800'
                        : 'bg-teal-50 border-teal-200 text-teal-900'
                    }`}
                  >
                    <div className="flex items-center gap-2">
                      {denied ? (
                        <AlertCircle className="w-4 h-4 shrink-0" />
                      ) : (
                        <CheckCircle2 className="w-4 h-4 shrink-0" />
                      )}
                      <span>{act.detail}</span>
                    </div>
                    {targetTab && onNavigateTab && (
                      <button
                        type="button"
                        onClick={() => onNavigateTab(targetTab)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-teal-200 text-teal-800 hover:bg-teal-100/60 font-medium transition"
                      >
                        View in {targetTab.charAt(0).toUpperCase() + targetTab.slice(1)}
                        <ArrowRight className="w-3 h-3" />
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          <MarkdownBlock content={latestResponse.response_markdown} />
        </div>
      ) : (
        <div className="bg-white rounded-2xl border border-dashed border-slate-200 p-10 text-center space-y-2">
          <Sparkles className="w-8 h-8 text-indigo-300 mx-auto" />
          <h3 className="text-sm font-semibold text-slate-800">Ask or Speak Anything</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto">
            Type or click the microphone to schedule a task, book a meeting, or get answers from your workspace.
          </p>
        </div>
      )}

      {/* Persistent Last 5 Searches & Saved Results */}
      {recentQueries.length > 0 && (
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <History className="w-3.5 h-3.5 text-indigo-600" />
              Last 5 Searches
            </div>
            <span className="text-[11px] text-slate-400">Saved automatically</span>
          </div>

          <div className="space-y-2.5">
            {recentQueries.slice(0, 5).map((hq) => {
              const isSelected = latestResponse?.query === hq.query && latestResponse?.response_markdown === hq.response_markdown;
              const previewText = (hq.response_markdown || '')
                .replace(/[#*_`>]/g, ' ')
                .replace(/\s+/g, ' ')
                .trim();

              return (
                <div
                  key={hq.id}
                  className={`p-3.5 rounded-xl border transition ${
                    isSelected
                      ? 'bg-indigo-50/50 border-indigo-200'
                      : 'bg-slate-50/60 border-slate-100 hover:border-slate-200'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                    <button
                      type="button"
                      onClick={() => onSelectHistory?.(hq)}
                      className="text-left text-xs font-semibold text-slate-900 hover:text-indigo-700 transition"
                    >
                      {hq.query}
                    </button>
                    <div className="flex items-center gap-2 shrink-0">
                      {hq.created_at && (
                        <span className="text-[10px] text-slate-400">
                          {formatISTDateTime(hq.created_at)}
                        </span>
                      )}
                      <button
                        type="button"
                        onClick={() => runPrompt(hq.query)}
                        title="Re-run search"
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-white border border-slate-200 hover:border-indigo-300 text-[10px] font-medium text-slate-600 transition"
                      >
                        <RotateCw className="w-2.5 h-2.5" />
                        Re-run
                      </button>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onSelectHistory?.(hq)}
                    className="w-full text-left text-xs text-slate-600 line-clamp-2"
                  >
                    {previewText}
                  </button>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};
