import React, { useState } from 'react';
import { Lock, Mail, User as UserIcon, Zap } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { FeedbackBanner } from '../components/common/VoltComponents';

export const LoginPage: React.FC = () => {
  const { login, register } = useAuth();
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [fullName, setFullName] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === 'login') {
        await login(email, password);
      } else {
        await register(email, fullName, password);
      }
    } catch (err: any) {
      setError(err?.message || 'Authentication failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#090B14] px-4 py-10">
      <div className="w-full max-w-md rounded-2xl border border-[#252D40] bg-[#131827] p-8 shadow-2xl shadow-black/50">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-[#8B5CF6] to-[#3B82F6] text-white">
            <Zap className="h-6 w-6" />
          </div>
          <div>
            <h1 className="font-display text-xl font-bold tracking-wider text-[#F8FAFC]">VOLTERRA</h1>
            <p className="text-xs text-[#94A3B8]">Understand Energy. Predict Demand. Eliminate Waste.</p>
          </div>
        </div>

        <div className="mb-5 grid grid-cols-2 rounded-lg border border-[#252D40] bg-[#0D101B] p-1">
          <button
            type="button"
            onClick={() => setMode('login')}
            className={`rounded-md py-1.5 text-xs font-medium transition-colors ${
              mode === 'login' ? 'bg-[#191F31] text-[#F8FAFC]' : 'text-[#94A3B8]'
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => setMode('register')}
            className={`rounded-md py-1.5 text-xs font-medium transition-colors ${
              mode === 'register' ? 'bg-[#191F31] text-[#F8FAFC]' : 'text-[#94A3B8]'
            }`}
          >
            Register (Viewer)
          </button>
        </div>

        {error && (
          <div className="mb-4">
            <FeedbackBanner type="error" message={error} onClose={() => setError(null)} />
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === 'register' && (
            <div>
              <label className="mb-1.5 block text-xs font-medium text-[#94A3B8]">Full Name</label>
              <div className="relative">
                <UserIcon className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[#94A3B8]" />
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Alex Mercer"
                  className="w-full rounded-lg border border-[#252D40] bg-[#0D101B] py-2 pl-9 pr-3 text-sm text-[#F8FAFC] focus:border-[#3B82F6] focus:outline-none"
                />
              </div>
            </div>
          )}

          <div>
            <label className="mb-1.5 block text-xs font-medium text-[#94A3B8]">Email Address</label>
            <div className="relative">
              <Mail className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[#94A3B8]" />
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="admin@volterra.energy"
                className="w-full rounded-lg border border-[#252D40] bg-[#0D101B] py-2 pl-9 pr-3 text-sm text-[#F8FAFC] focus:border-[#3B82F6] focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-[#94A3B8]">Password</label>
            <div className="relative">
              <Lock className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[#94A3B8]" />
              <input
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••••"
                className="w-full rounded-lg border border-[#252D40] bg-[#0D101B] py-2 pl-9 pr-3 text-sm text-[#F8FAFC] focus:border-[#3B82F6] focus:outline-none"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-gradient-to-r from-[#8B5CF6] to-[#3B82F6] py-2.5 text-sm font-semibold text-white transition-opacity hover:opacity-95 disabled:opacity-50"
          >
            {submitting ? 'Authenticating...' : mode === 'login' ? 'Sign In to Command Centre' : 'Create Viewer Account'}
          </button>
        </form>

        <div className="mt-6 rounded-lg border border-[#252D40] bg-[#0D101B] p-3 text-[11px] text-[#94A3B8]">
          <div className="font-semibold text-[#F8FAFC]">Bootstrap Administrator (Local Dev):</div>
          <div className="mt-1">
            Email: <code className="text-[#22D3EE]">admin@volterra.energy</code>
          </div>
          <div>
            Password: <code className="text-[#22D3EE]">VolterraAdmin!2026</code>
          </div>
        </div>
      </div>
    </div>
  );
};
