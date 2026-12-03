import React, { useState } from 'react';
import { Building2, Lock, ShieldCheck, ArrowRight, Layers } from 'lucide-react';

interface LoginScreenProps {
  onLogin: (email: string, password: string) => Promise<void>;
}

const HIERARCHY_ACCOUNTS = [
  {
    role: 'Executive / C-Suite',
    level: 'L5 Clearance',
    name: 'Aarav Mehta (CEO)',
    email: 'ceo@memory.ai',
    badgeClass: 'bg-indigo-50 text-indigo-700 border-indigo-200',
    desc: 'All 5 AI Managers, Restricted Docs, Org Admin & Audit',
  },
  {
    role: 'HR & Compliance Officer',
    level: 'L4 Clearance',
    name: 'Priya Nair',
    email: 'hr@memory.ai',
    badgeClass: 'bg-teal-50 text-teal-700 border-teal-200',
    desc: 'HR & Legal Confidential Docs, Onboarding & Audit Logs',
  },
  {
    role: 'Department Manager',
    level: 'L3 Clearance',
    name: 'Rohan Kulkarni',
    email: 'tech.manager@memory.ai',
    badgeClass: 'bg-violet-50 text-violet-700 border-violet-200',
    desc: 'Dept Architecture Docs, Scheduling, Reports & Integrations',
  },
  {
    role: 'Team Lead',
    level: 'L2 Clearance',
    name: 'Sneha Verma',
    email: 'lead@memory.ai',
    badgeClass: 'bg-sky-50 text-sky-700 border-sky-200',
    desc: 'Standups, Sprint Tasks, Team Memory & Reports',
  },
  {
    role: 'Employee (IC)',
    level: 'L2 Scoped',
    name: 'Kabir Sharma',
    email: 'employee@memory.ai',
    badgeClass: 'bg-slate-100 text-slate-700 border-slate-200',
    desc: 'Personal Tasks, Public/Internal Docs & Single-Box AI',
  },
];

export const LoginScreen: React.FC<LoginScreenProps> = ({ onLogin }) => {
  const [email, setEmail] = useState('ceo@memory.ai');
  const [password, setPassword] = useState('Memory@2026!');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await onLogin(email, password);
    } catch (err: any) {
      setError(err.message || 'Sign in failed');
    } finally {
      setLoading(false);
    }
  };

  const quickLogin = async (acctEmail: string) => {
    setEmail(acctEmail);
    setPassword('Memory@2026!');
    setLoading(true);
    setError(null);
    try {
      await onLogin(acctEmail, 'Memory@2026!');
    } catch (err: any) {
      setError(err.message || 'Sign in failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F8FAFC] flex items-center justify-center p-6">
      <div className="w-full max-w-5xl grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        {/* Left: Minimalist Brand & Sign-In Card */}
        <div className="lg:col-span-6 bg-white rounded-2xl border border-slate-200/80 shadow-sm p-8 flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-3 mb-8">
              <div className="w-10 h-10 rounded-xl bg-slate-900 text-white flex items-center justify-center">
                <Layers className="w-5 h-5" />
              </div>
              <div>
                <h1 className="text-xl font-semibold tracking-tight text-slate-900">MEMORY</h1>
                <p className="text-xs text-slate-500">Enterprise AI Company Operating Platform</p>
              </div>
            </div>

            <h2 className="text-2xl font-semibold text-slate-900 mb-2">Workspace Sign In</h2>
            <p className="text-sm text-slate-500 mb-6">
              Access your specialized CrewAI Managers and RAG company memory scoped to your corporate hierarchy tier.
            </p>

            {error && (
              <div className="mb-4 px-3.5 py-2.5 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700">
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">Corporate Email</label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition"
                  placeholder="name@memory.ai"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">Password</label>
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition"
                  placeholder="••••••••••••"
                />
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-sm font-medium flex items-center justify-center gap-2 transition disabled:opacity-60"
              >
                <Lock className="w-4 h-4" />
                {loading ? 'Authenticating...' : 'Sign In to Workspace'}
              </button>
            </form>
          </div>

          <div className="mt-8 pt-5 border-t border-slate-100 flex items-center justify-between text-xs text-slate-400">
            <span className="flex items-center gap-1.5">
              <ShieldCheck className="w-4 h-4 text-teal-600" />
              JWT + Bcrypt + Qdrant Clearance Filtering
            </span>
            <span>V1.0</span>
          </div>
        </div>

        {/* Right: Corporate Hierarchy Login Selector */}
        <div className="lg:col-span-6 bg-white rounded-2xl border border-slate-200/80 shadow-sm p-8">
          <div className="flex items-center justify-between mb-5">
            <div className="flex items-center gap-2">
              <Building2 className="w-4 h-4 text-indigo-600" />
              <h3 className="text-sm font-semibold text-slate-900">Corporate Hierarchy Accounts</h3>
            </div>
            <span className="text-[11px] font-medium px-2.5 py-1 rounded-full bg-slate-100 text-slate-600">
              1-Click Role Switch
            </span>
          </div>
          <p className="text-xs text-slate-500 mb-4">
            Select any hierarchy level below to test role-based permissions, RAG document clearance, and AI manager capabilities.
          </p>

          <div className="space-y-2.5">
            {HIERARCHY_ACCOUNTS.map((acct) => (
              <button
                key={acct.email}
                type="button"
                disabled={loading}
                onClick={() => quickLogin(acct.email)}
                className="w-full text-left p-3.5 rounded-xl border border-slate-200/80 hover:border-indigo-300 hover:bg-indigo-50/30 transition group flex items-center justify-between gap-3"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2 mb-1">
                    <span className={`text-[11px] font-medium px-2 py-0.5 rounded-md border ${acct.badgeClass}`}>
                      {acct.role}
                    </span>
                    <span className="text-[11px] text-slate-400">{acct.level}</span>
                  </div>
                  <div className="text-sm font-medium text-slate-900 truncate">
                    {acct.name} <span className="text-xs font-normal text-slate-400">({acct.email})</span>
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5 truncate">{acct.desc}</p>
                </div>
                <ArrowRight className="w-4 h-4 text-slate-300 group-hover:text-indigo-600 shrink-0 transition" />
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
