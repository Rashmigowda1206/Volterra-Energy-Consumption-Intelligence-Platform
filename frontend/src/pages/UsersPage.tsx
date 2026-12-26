import React, { useCallback, useEffect, useState } from 'react';
import { UserPlus } from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { FeedbackBanner, StatusPill, VoltCard } from '../components/common/VoltComponents';

export const UsersPage: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role_name === 'Administrator';

  const [users, setUsers] = useState<any[]>([]);
  const [roles, setRoles] = useState<any[]>([]);
  const [logs, setLogs] = useState<any[]>([]);
  const [email, setEmail] = useState('');
  const [fullName, setFullName] = useState('');
  const [password, setPassword] = useState('');
  const [roleName, setRoleName] = useState('Analyst');
  const [msg, setMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const loadData = useCallback(async () => {
    const rRes = await api.get<any[]>('/api/v1/users/roles');
    setRoles(rRes || []);
    if (isAdmin) {
      const [uRes, lRes] = await Promise.all([
        api.get<any[]>('/api/v1/users/'),
        api.get<any[]>('/api/v1/users/audit-logs?limit=40'),
      ]);
      setUsers(uRes || []);
      setLogs(lRes || []);
    } else if (user?.role_name === 'Energy Manager') {
      const lRes = await api.get<any[]>('/api/v1/users/audit-logs?limit=40');
      setLogs(lRes || []);
    }
  }, [isAdmin, user?.role_name]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post('/api/v1/users/', { email, full_name: fullName, password, role_name: roleName });
      setMsg({ type: 'success', text: `Created ${roleName} account for ${email}.` });
      setEmail('');
      setFullName('');
      setPassword('');
      loadData();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const toggleActive = async (u: any) => {
    try {
      await api.patch(`/api/v1/users/${u.id}`, { is_active: !u.is_active });
      loadData();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  return (
    <div className="space-y-6">
      {msg && <FeedbackBanner type={msg.type} message={msg.text} onClose={() => setMsg(null)} />}

      <VoltCard title="Role-Based Access Control Matrix" subtitle="Four enterprise RBAC tiers enforced on all backend routes">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4 text-xs">
          {roles.map((r) => (
            <div key={r.id} className="rounded-lg border border-[#252D40] bg-[#0D101B] p-3">
              <div className="font-display font-semibold text-[#8B5CF6]">{r.name}</div>
              <p className="mt-1 text-[11px] text-[#94A3B8]">{r.description}</p>
            </div>
          ))}
        </div>
      </VoltCard>

      {isAdmin ? (
        <>
          <VoltCard title="Provision New User" subtitle="Assign role privileges upon creation">
            <form onSubmit={handleCreateUser} className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5 text-xs">
              <input
                type="email"
                required
                placeholder="Email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-2 text-[#F8FAFC]"
              />
              <input
                required
                placeholder="Full Name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-2 text-[#F8FAFC]"
              />
              <input
                type="password"
                required
                minLength={8}
                placeholder="Password (min 8 chars)"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-2 text-[#F8FAFC]"
              />
              <select
                value={roleName}
                onChange={(e) => setRoleName(e.target.value)}
                className="rounded-lg border border-[#252D40] bg-[#0D101B] px-3 py-2 text-[#F8FAFC]"
              >
                {roles.map((r) => (
                  <option key={r.id} value={r.name}>{r.name}</option>
                ))}
              </select>
              <button type="submit" className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#8B5CF6] px-4 py-2 font-semibold text-white">
                <UserPlus className="h-3.5 w-3.5" /> Create User
              </button>
            </form>
          </VoltCard>

          <VoltCard title="Platform Users">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#252D40] text-[11px] uppercase text-[#94A3B8]">
                  <tr>
                    <th className="py-2 pr-3">Name</th>
                    <th className="py-2 pr-3">Email</th>
                    <th className="py-2 pr-3">Role</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#252D40]/60">
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td className="py-2 pr-3 font-medium text-[#F8FAFC]">{u.full_name}</td>
                      <td className="py-2 pr-3 text-[#22D3EE]">{u.email}</td>
                      <td className="py-2 pr-3 text-[#8B5CF6]">{u.role_name}</td>
                      <td className="py-2 pr-3"><StatusPill status={u.is_active ? 'active' : 'disconnected'} /></td>
                      <td className="py-2">
                        {u.id !== user?.id && (
                          <button
                            onClick={() => toggleActive(u)}
                            className="rounded border border-[#252D40] bg-[#191F31] px-2.5 py-1 text-[11px]"
                          >
                            {u.is_active ? 'Deactivate' : 'Activate'}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </VoltCard>
        </>
      ) : (
        <FeedbackBanner type="info" message="User management is restricted to Administrators." />
      )}

      {logs.length > 0 && (
        <VoltCard title="Security Audit Logs" subtitle="Recent authentication, ingestion, ML training, and control actions">
          <div className="max-h-60 space-y-1.5 overflow-y-auto text-xs">
            {logs.map((l) => (
              <div key={l.id} className="flex flex-wrap justify-between rounded border border-[#252D40] bg-[#0D101B] px-3 py-1.5">
                <span>
                  <strong className="text-[#22D3EE]">{l.action}</strong> by {l.user_email || 'system'} ({l.resource_type} {l.resource_id || ''})
                </span>
                <span className="text-[#94A3B8]">{new Date(l.created_at).toLocaleString()}</span>
              </div>
            ))}
          </div>
        </VoltCard>
      )}
    </div>
  );
};
