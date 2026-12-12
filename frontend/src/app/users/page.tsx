"use client";

import { useEffect, useState } from "react";
import {
  Users,
  ShieldCheck,
  UserPlus,
  Building2,
  RefreshCw,
  CheckCircle2,
  XCircle,
  Search,
  KeyRound,
} from "lucide-react";
import { api } from "@/lib/api-client";

interface AdminUserRow {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  is_superuser: boolean;
  organization_id: string;
  organization_name: string;
  organization_slug: string;
  api_keys_count: number;
  audit_events_count: number;
  documents_count: number;
  last_activity_at: string | null;
  created_at: string;
}

export default function UsersAdminPage() {
  const [users, setUsers] = useState<AdminUserRow[]>([]);
  const [currentUser, setCurrentUser] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");

  // New user form
  const [newEmail, setNewEmail] = useState("");
  const [newName, setNewName] = useState("");
  const [newRole, setNewRole] = useState("Admin");
  const [newPassword, setNewPassword] = useState("");
  const [creating, setCreating] = useState(false);

  // Org rename form
  const [orgName, setOrgName] = useState("");
  const [savingOrg, setSavingOrg] = useState(false);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [meRes, usersRes] = await Promise.all([
        api.get<any>("/auth/me"),
        api.get<AdminUserRow[]>("/admin/users"),
      ]);
      setCurrentUser(meRes);
      setOrgName(meRes?.organization?.name || "");
      localStorage.setItem("documind_user", JSON.stringify(meRes));
      setUsers(usersRes);
    } catch (err: any) {
      setError(err.message || "Failed to load admin user directory");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    try {
      await api.post("/admin/users", {
        email: newEmail.trim(),
        full_name: newName.trim(),
        role: newRole,
        password: newPassword,
        grant_superuser: false,
      });
      setNewEmail("");
      setNewName("");
      setNewPassword("");
      await loadData();
    } catch (err: any) {
      alert(err.message || "Failed to create user");
    } finally {
      setCreating(false);
    }
  };

  const handleToggleActive = async (u: AdminUserRow) => {
    const actionLabel = u.is_active ? "disable" : "enable";
    if (!confirm(`Confirm ${actionLabel} login for ${u.email}?`)) return;
    try {
      await api.patch(`/admin/users/${u.id}`, { is_active: !u.is_active });
      await loadData();
    } catch (err: any) {
      alert(err.message || `Failed to ${actionLabel} user`);
    }
  };

  const handleSaveOrgName = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingOrg(true);
    try {
      await api.patch("/admin/organization", { name: orgName.trim(), legal_name: orgName.trim() });
      await loadData();
      alert("Organization display name updated.");
    } catch (err: any) {
      alert(err.message || "Failed to update organization");
    } finally {
      setSavingOrg(false);
    }
  };

  const filteredUsers = users.filter((u) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      u.email.toLowerCase().includes(q) ||
      u.full_name.toLowerCase().includes(q) ||
      u.organization_name.toLowerCase().includes(q) ||
      u.role.toLowerCase().includes(q)
    );
  });

  const activeCount = users.filter((u) => u.is_active).length;
  const disabledCount = users.filter((u) => !u.is_active).length;
  const orgCount = new Set(users.map((u) => u.organization_id)).size;

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-slate-200">
        <div>
          <h1 className="text-2xl font-bold text-navy-900 tracking-tight flex items-center gap-2.5">
            <Users className="h-6 w-6 text-blue-600" />
            Users &amp; Organization Administration
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Inspect user logins, roles, active status, API keys, and audit activity across authorized workspaces.
          </p>
        </div>
        <button
          onClick={loadData}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          <span>Refresh Directory</span>
        </button>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs font-medium">
          {error}
        </div>
      )}

      {/* KPIs */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm">
          <p className="text-[11px] font-semibold text-slate-500 uppercase">Total User Logins</p>
          <p className="text-2xl font-bold text-navy-900 mt-1">{users.length}</p>
        </div>
        <div className="p-4 bg-white rounded-xl border border-emerald-200 shadow-sm">
          <p className="text-[11px] font-semibold text-emerald-700 uppercase">Active Logins</p>
          <p className="text-2xl font-bold text-emerald-700 mt-1">{activeCount}</p>
        </div>
        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm">
          <p className="text-[11px] font-semibold text-slate-500 uppercase">Disabled / Retired</p>
          <p className="text-2xl font-bold text-slate-600 mt-1">{disabledCount}</p>
        </div>
        <div className="p-4 bg-white rounded-xl border border-blue-200 shadow-sm">
          <p className="text-[11px] font-semibold text-blue-700 uppercase">Organizations Visible</p>
          <p className="text-2xl font-bold text-blue-700 mt-1">{orgCount}</p>
        </div>
      </div>

      {/* Organization Name + Add User */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <form onSubmit={handleSaveOrgName} className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm space-y-3 text-xs">
          <div className="flex items-center gap-2 font-bold text-sm text-navy-900">
            <Building2 className="h-4 w-4 text-blue-600" />
            <span>Organization Profile</span>
          </div>
          <div>
            <label className="block font-semibold text-slate-600 mb-1">Display Name</label>
            <input
              type="text"
              required
              value={orgName}
              onChange={(e) => setOrgName(e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-3 py-2"
            />
          </div>
          {currentUser?.organization?.id && (
            <p className="text-[11px] text-slate-400 font-mono truncate">
              Tenant ID: {currentUser.organization.id}
            </p>
          )}
          <button
            type="submit"
            disabled={savingOrg}
            className="w-full py-2 rounded-lg bg-navy-900 hover:bg-navy-800 text-white font-semibold"
          >
            {savingOrg ? "Saving..." : "Update Organization Name"}
          </button>
        </form>

        <form onSubmit={handleCreateUser} className="lg:col-span-2 p-5 bg-white rounded-xl border border-slate-200 shadow-sm space-y-3 text-xs">
          <div className="flex items-center gap-2 font-bold text-sm text-navy-900">
            <UserPlus className="h-4 w-4 text-blue-600" />
            <span>Add Production User Login</span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block font-semibold text-slate-600 mb-1">Full Name</label>
              <input
                type="text"
                required
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="e.g. Finance Reviewer"
                className="w-full border border-slate-300 rounded-lg px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-600 mb-1">Work Email</label>
              <input
                type="email"
                required
                value={newEmail}
                onChange={(e) => setNewEmail(e.target.value)}
                placeholder="reviewer@intellektacademy.in"
                className="w-full border border-slate-300 rounded-lg px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-600 mb-1">Role</label>
              <select
                value={newRole}
                onChange={(e) => setNewRole(e.target.value)}
                className="w-full border border-slate-300 rounded-lg px-3 py-2 bg-white"
              >
                <option value="Admin">Admin</option>
                <option value="Accountant">Accountant</option>
                <option value="Reviewer">Reviewer</option>
                <option value="Read-only User">Read-only User</option>
              </select>
            </div>
            <div>
              <label className="block font-semibold text-slate-600 mb-1">Password (min 10 chars)</label>
              <input
                type="password"
                required
                minLength={10}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Strong password"
                className="w-full border border-slate-300 rounded-lg px-3 py-2"
              />
            </div>
          </div>
          <button
            type="submit"
            disabled={creating}
            className="px-5 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-semibold"
          >
            {creating ? "Creating..." : "Create User Account"}
          </button>
        </form>
      </div>

      {/* User Directory Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-sm font-bold text-navy-900">All User Accounts &amp; Activity</h2>
          <div className="relative w-full sm:w-72">
            <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search email, name, org, or role..."
              className="w-full border border-slate-200 rounded-lg pl-8 pr-3 py-1.5 text-xs focus:outline-none focus:border-blue-500"
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="bg-slate-50 border-b text-slate-500 uppercase text-[11px]">
                <th className="py-3 px-4">User &amp; Email</th>
                <th className="py-3 px-4">Organization</th>
                <th className="py-3 px-4">Role &amp; Privileges</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4 text-right">API Keys / Docs / Audits</th>
                <th className="py-3 px-4">Last Activity / Created</th>
                <th className="py-3 px-4 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading && users.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-10 text-center text-slate-400">Loading user directory...</td>
                </tr>
              ) : filteredUsers.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-10 text-center text-slate-400">No users match the search filter.</td>
                </tr>
              ) : (
                filteredUsers.map((u) => {
                  const isSelf = currentUser?.id === u.id;
                  return (
                    <tr key={u.id} className="hover:bg-slate-50/70">
                      <td className="py-3 px-4">
                        <div className="font-bold text-navy-900">{u.full_name}</div>
                        <div className="font-mono text-[11px] text-slate-600">{u.email}</div>
                      </td>
                      <td className="py-3 px-4">
                        <div className="font-semibold text-slate-800">{u.organization_name}</div>
                        <div className="font-mono text-[10px] text-slate-400">{u.organization_slug}</div>
                      </td>
                      <td className="py-3 px-4">
                        <span className="px-2 py-0.5 rounded bg-blue-50 text-blue-700 font-semibold border border-blue-200">
                          {u.role}
                        </span>
                        {u.is_superuser && (
                          <span className="ml-1.5 inline-flex items-center gap-1 px-2 py-0.5 rounded bg-indigo-100 text-indigo-800 font-bold text-[10px]">
                            <ShieldCheck className="h-3 w-3" /> Super Admin
                          </span>
                        )}
                      </td>
                      <td className="py-3 px-4">
                        {u.is_active ? (
                          <span className="inline-flex items-center gap-1 text-emerald-700 font-bold">
                            <CheckCircle2 className="h-3.5 w-3.5" /> Active
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-rose-600 font-semibold">
                            <XCircle className="h-3.5 w-3.5" /> Disabled
                          </span>
                        )}
                      </td>
                      <td className="py-3 px-4 text-right font-mono text-[11px] text-slate-700">
                        <span className="inline-flex items-center gap-1"><KeyRound className="h-3 w-3 text-slate-400" /> {u.api_keys_count}</span>
                        {" · "}
                        <span>{u.documents_count} docs</span>
                        {" · "}
                        <span>{u.audit_events_count} events</span>
                      </td>
                      <td className="py-3 px-4 text-[11px] text-slate-500">
                        <div>Active: {u.last_activity_at ? new Date(u.last_activity_at).toLocaleString() : "—"}</div>
                        <div>Created: {new Date(u.created_at).toLocaleDateString()}</div>
                      </td>
                      <td className="py-3 px-4 text-right">
                        {!isSelf ? (
                          <button
                            onClick={() => handleToggleActive(u)}
                            className={`px-3 py-1 rounded-lg text-[11px] font-bold border ${
                              u.is_active
                                ? "border-rose-200 text-rose-700 hover:bg-rose-50"
                                : "border-emerald-200 text-emerald-700 hover:bg-emerald-50"
                            }`}
                          >
                            {u.is_active ? "Disable" : "Enable"}
                          </button>
                        ) : (
                          <span className="text-[11px] text-slate-400 italic">Current session</span>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
