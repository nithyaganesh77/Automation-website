"use client";

import { useEffect, useState } from "react";
import {
  ShieldCheck,
  Server,
  Building2,
  Users,
  KeyRound,
  Activity,
  RefreshCw,
  PlusCircle,
  Database,
  CheckCircle2,
  XCircle,
  Search,
  Trash2,
  Lock,
  AlertTriangle,
} from "lucide-react";
import { api } from "@/lib/api-client";

interface OrgOverview {
  id: string;
  name: string;
  slug: string;
  legal_name: string | null;
  gstin: string | null;
  created_at: string;
  members_count: number;
  documents_count: number;
  invoices_total_amount: number;
  subscription_plan: string;
  subscription_status: string;
  onboarding_completed: boolean;
  academy_students_count: number;
  academy_receipts_count: number;
  academy_collected_inr: number;
  active_api_keys_count: number;
}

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

interface ApiKeyRow {
  id: string;
  organization_id: string;
  organization_name: string;
  name: string;
  key_prefix: string;
  scopes: string[];
  is_active: boolean;
  last_used_at: string | null;
  expires_at: string | null;
  created_at: string;
}

interface AuditLogRow {
  id: string;
  organization_id: string;
  organization_name: string;
  user_id: string | null;
  user_email: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  ip_address: string | null;
  details: Record<string, any>;
  created_at: string;
}

const formatInr = (val: number | string | undefined) => {
  const n = Number(val || 0);
  return `₹${n.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
};

export default function SuperAdminControlCenterPage() {
  const [activeTab, setActiveTab] = useState<"overview" | "organizations" | "users" | "apikeys" | "auditlogs">("overview");
  const [currentUser, setCurrentUser] = useState<any>(null);
  const [metrics, setMetrics] = useState<any>(null);
  const [orgs, setOrgs] = useState<OrgOverview[]>([]);
  const [users, setUsers] = useState<AdminUserRow[]>([]);
  const [apiKeys, setApiKeys] = useState<ApiKeyRow[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [accessError, setAccessError] = useState<string | null>(null);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [lastUpdated, setLastUpdated] = useState<string>("");

  // Filters
  const [userSearch, setUserSearch] = useState("");
  const [auditOrgFilter, setAuditOrgFilter] = useState("");
  const [auditActionFilter, setAuditActionFilter] = useState("");

  // Create Organization form
  const [orgName, setOrgName] = useState("");
  const [orgSlug, setOrgSlug] = useState("");
  const [orgPlan, setOrgPlan] = useState("ENTERPRISE");
  const [orgStatus, setOrgStatus] = useState("ACTIVE");
  const [orgAdminName, setOrgAdminName] = useState("");
  const [orgAdminEmail, setOrgAdminEmail] = useState("");
  const [orgAdminPassword, setOrgAdminPassword] = useState("");
  const [creatingOrg, setCreatingOrg] = useState(false);

  // Org subscription edits map
  const [orgEdits, setOrgEdits] = useState<Record<string, { plan: string; status: string }>>({});

  // Create Cross-tenant User form
  const [uOrgId, setUOrgId] = useState("");
  const [uName, setUName] = useState("");
  const [uEmail, setUEmail] = useState("");
  const [uRole, setURole] = useState("Admin");
  const [uPassword, setUPassword] = useState("");
  const [uSuperuser, setUSuperuser] = useState(false);
  const [creatingUser, setCreatingUser] = useState(false);

  const loadAll = async (silent = false) => {
    if (!silent) setLoading(true);
    setAccessError(null);
    try {
      const me = await api.get<any>("/auth/me");
      setCurrentUser(me);
      localStorage.setItem("documind_user", JSON.stringify(me));

      if (!me?.is_superuser) {
        setAccessError("Access denied: Global Platform Super Admin privileges are required to view the Control Center.");
        setLoading(false);
        return;
      }

      const auditParams = new URLSearchParams({ limit: "100" });
      if (auditOrgFilter) auditParams.set("organization_id", auditOrgFilter);
      if (auditActionFilter.trim()) auditParams.set("action", auditActionFilter.trim());

      const [mRes, oRes, uRes, kRes, aRes] = await Promise.all([
        api.get<any>("/admin/metrics"),
        api.get<OrgOverview[]>("/admin/organizations"),
        api.get<AdminUserRow[]>("/admin/users"),
        api.get<ApiKeyRow[]>("/admin/api-keys"),
        api.get<AuditLogRow[]>(`/admin/audit-logs?${auditParams.toString()}`),
      ]);

      setMetrics(mRes);
      setOrgs(oRes);
      setUsers(uRes);
      setApiKeys(kRes);
      setAuditLogs(aRes);

      if (!uOrgId && oRes.length > 0) {
        setUOrgId(oRes[0].id);
      }
      const nextEdits: Record<string, { plan: string; status: string }> = {};
      oRes.forEach((o) => {
        nextEdits[o.id] = { plan: o.subscription_plan, status: o.subscription_status };
      });
      setOrgEdits(nextEdits);
      setLastUpdated(new Date().toLocaleTimeString());
    } catch (err: any) {
      setAccessError(err.message || "Failed to load Platform Control Center");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll(false);
  }, [auditOrgFilter]);

  useEffect(() => {
    if (!autoRefresh) return;
    const timer = setInterval(() => {
      loadAll(true);
    }, 15000);
    return () => clearInterval(timer);
  }, [autoRefresh, auditOrgFilter, auditActionFilter]);

  const handleCreateOrg = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreatingOrg(true);
    try {
      await api.post("/admin/organizations", {
        name: orgName.trim(),
        slug: orgSlug.trim() || undefined,
        subscription_plan: orgPlan,
        subscription_status: orgStatus,
        admin_email: orgAdminEmail.trim() || undefined,
        admin_password: orgAdminPassword || undefined,
        admin_full_name: orgAdminName.trim() || undefined,
        admin_role: "Admin",
        grant_superuser: false,
      });
      setOrgName("");
      setOrgSlug("");
      setOrgAdminName("");
      setOrgAdminEmail("");
      setOrgAdminPassword("");
      await loadAll(true);
    } catch (err: any) {
      alert(err.message || "Failed to create organization");
    } finally {
      setCreatingOrg(false);
    }
  };

  const handleSaveOrgSub = async (orgId: string) => {
    const edit = orgEdits[orgId];
    if (!edit) return;
    try {
      await api.patch(`/admin/organizations/${orgId}`, {
        subscription_plan: edit.plan,
        subscription_status: edit.status,
      });
      await loadAll(true);
    } catch (err: any) {
      alert(err.message || "Failed to update organization");
    }
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreatingUser(true);
    try {
      await api.post("/admin/users", {
        organization_id: uOrgId || undefined,
        full_name: uName.trim(),
        email: uEmail.trim(),
        role: uRole,
        password: uPassword,
        grant_superuser: uSuperuser,
      });
      setUName("");
      setUEmail("");
      setUPassword("");
      setUSuperuser(false);
      await loadAll(true);
    } catch (err: any) {
      alert(err.message || "Failed to create user");
    } finally {
      setCreatingUser(false);
    }
  };

  const handleToggleUserActive = async (u: AdminUserRow) => {
    const actionLabel = u.is_active ? "disable" : "enable";
    if (!confirm(`Confirm ${actionLabel} login for ${u.email}?`)) return;
    try {
      await api.patch(`/admin/users/${u.id}`, { is_active: !u.is_active });
      await loadAll(true);
    } catch (err: any) {
      alert(err.message || `Failed to ${actionLabel} user`);
    }
  };

  const handleToggleSuperuser = async (u: AdminUserRow) => {
    const label = u.is_superuser ? "revoke global Super Admin privileges from" : "grant global Super Admin privileges to";
    if (!confirm(`Are you sure you want to ${label} ${u.email}?`)) return;
    try {
      await api.patch(`/admin/users/${u.id}`, { is_superuser: !u.is_superuser });
      await loadAll(true);
    } catch (err: any) {
      alert(err.message || "Failed to update superuser flag");
    }
  };

  const handleResetUserPassword = async (u: AdminUserRow) => {
    const pwd = prompt(`Enter a new password (min 10 characters) for ${u.email}:`);
    if (!pwd) return;
    if (pwd.length < 10) {
      alert("Password must be at least 10 characters.");
      return;
    }
    try {
      await api.patch(`/admin/users/${u.id}`, { password: pwd });
      alert(`Password updated for ${u.email}.`);
    } catch (err: any) {
      alert(err.message || "Failed to reset password");
    }
  };

  const handleRemoveUser = async (u: AdminUserRow) => {
    if (
      !confirm(
        `Permanently remove user "${u.email}" (${u.full_name}) from ${u.organization_name}?\n\nOrganization invoices, documents, bills, and API keys will be preserved.`
      )
    ) {
      return;
    }
    try {
      await api.delete(`/admin/users/${u.id}?confirm_delete=true`);
      await loadAll(true);
    } catch (err: any) {
      alert(err.message || "Failed to remove user");
    }
  };

  const handleRevokeKey = async (k: ApiKeyRow) => {
    if (!confirm(`Revoke API key "${k.name}" (${k.key_prefix}...) for ${k.organization_name}?`)) return;
    try {
      await api.delete(`/admin/api-keys/${k.id}`);
      await loadAll(true);
    } catch (err: any) {
      alert(err.message || "Failed to revoke API key");
    }
  };

  if (accessError) {
    return (
      <div className="max-w-2xl mx-auto mt-10 p-6 rounded-2xl bg-rose-50 border border-rose-200 text-rose-800 space-y-2">
        <div className="flex items-center gap-2 font-bold text-base">
          <Lock className="h-5 w-5 text-rose-600" />
          <span>Platform Control Center Restricted</span>
        </div>
        <p className="text-xs leading-relaxed">{accessError}</p>
        <p className="text-xs text-rose-700">
          Sign in with your global Platform Super Admin account (<span className="font-mono font-semibold">superadmin@documind.ai</span>) to monitor all organizations, users, API keys, and system telemetry.
        </p>
      </div>
    );
  }

  const filteredUsers = users.filter((u) => {
    const q = userSearch.trim().toLowerCase();
    if (!q) return true;
    return (
      u.email.toLowerCase().includes(q) ||
      u.full_name.toLowerCase().includes(q) ||
      u.organization_name.toLowerCase().includes(q) ||
      u.role.toLowerCase().includes(q)
    );
  });

  const dbInfo = metrics?.system_health?.database || {};
  const dbStorage = dbInfo?.storage || {};

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-slate-200">
        <div>
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-6 w-6 text-indigo-600" />
            <h1 className="text-2xl font-bold text-navy-900 tracking-tight">Platform Control Center</h1>
            <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-indigo-100 text-indigo-700 border border-indigo-200">
              Global Super Admin
            </span>
          </div>
          <p className="text-xs text-slate-500 mt-0.5">
            Monitor infrastructure health, all tenant organizations, user logins, API keys, and security audit trails across DocuMind AI.
          </p>
        </div>

        <div className="flex items-center gap-2.5 text-xs">
          {lastUpdated && <span className="text-slate-400">Updated {lastUpdated}</span>}
          <label className="inline-flex items-center gap-1.5 px-2.5 py-2 rounded-lg border border-slate-200 bg-white font-medium text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={autoRefresh}
              onChange={(e) => setAutoRefresh(e.target.checked)}
              className="rounded border-slate-300"
            />
            15s Auto-Refresh
          </label>
          <button
            onClick={() => loadAll(false)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 bg-white font-semibold text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Global KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm">
          <p className="text-[11px] font-semibold text-slate-500 uppercase">Organizations</p>
          <p className="text-2xl font-extrabold text-navy-900 mt-1">{metrics?.total_organizations ?? orgs.length}</p>
          <p className="text-[11px] text-slate-400 mt-0.5">Cross-tenant workspaces</p>
        </div>
        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm">
          <p className="text-[11px] font-semibold text-slate-500 uppercase">Platform Users</p>
          <p className="text-2xl font-extrabold text-navy-900 mt-1">{metrics?.active_users ?? 0} Active</p>
          <p className="text-[11px] text-slate-400 mt-0.5">{metrics?.disabled_users ?? 0} disabled / retired</p>
        </div>
        <div className="p-4 bg-white rounded-xl border border-emerald-200 shadow-sm">
          <p className="text-[11px] font-semibold text-emerald-700 uppercase">Live Academy Sync</p>
          <p className="text-2xl font-extrabold text-emerald-700 mt-1">{formatInr(metrics?.academy_live_collected_inr)}</p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {metrics?.academy_live_students ?? 0} students • {metrics?.academy_live_receipts ?? 0} acknowledgements
          </p>
        </div>
        <div className="p-4 bg-white rounded-xl border border-blue-200 shadow-sm">
          <p className="text-[11px] font-semibold text-blue-700 uppercase">PostgreSQL &amp; BYTEA PDFs</p>
          <p className="text-2xl font-extrabold text-blue-700 mt-1">{dbStorage?.db_size_mb ?? "—"} MB</p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {metrics?.academy_pdf_blobs_count ?? 0} PDF blobs ({dbStorage?.utilization_pct ?? 0}% of 512MB)
          </p>
        </div>
        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm">
          <p className="text-[11px] font-semibold text-slate-500 uppercase">Active API Keys</p>
          <p className="text-2xl font-extrabold text-navy-900 mt-1">{metrics?.active_api_keys_count ?? 0}</p>
          <p className="text-[11px] text-slate-400 mt-0.5">{apiKeys.length} total provisioned</p>
        </div>
      </div>

      {/* Navigation Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2 text-xs font-semibold">
        {[
          { id: "overview", label: "Overview & Health", icon: Server },
          { id: "organizations", label: `Organizations (${orgs.length})`, icon: Building2 },
          { id: "users", label: `All Users (${users.length})`, icon: Users },
          { id: "apikeys", label: `API Keys (${apiKeys.length})`, icon: KeyRound },
          { id: "auditlogs", label: `Audit Logs (${auditLogs.length})`, icon: Activity },
        ].map((t) => {
          const Icon = t.icon;
          const active = activeTab === t.id;
          return (
            <button
              key={t.id}
              onClick={() => setActiveTab(t.id as any)}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg transition-colors ${
                active ? "bg-indigo-600 text-white shadow-sm" : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              <span>{t.label}</span>
            </button>
          );
        })}
      </div>

      {/* TAB 1: OVERVIEW & HEALTH */}
      {activeTab === "overview" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm space-y-3 text-xs">
            <div className="flex items-center gap-2 font-bold text-sm text-navy-900">
              <Database className="h-4 w-4 text-indigo-600" />
              <span>Database, Storage &amp; Academy Safeguards</span>
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                <span className="text-slate-400 block">Dialect / Status</span>
                <span className="font-bold text-navy-900">
                  {dbInfo.dialect || "—"} ({dbInfo.status || "—"})
                </span>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                <span className="text-slate-400 block">Alembic Revision</span>
                <span className="font-mono font-bold text-navy-900">{dbInfo.alembic_revision || "—"}</span>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                <span className="text-slate-400 block">PDF Binary Engine</span>
                <span className="font-bold text-navy-900">{dbInfo.pdf_storage || "—"}</span>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                <span className="text-slate-400 block">Live Acknowledgements</span>
                <span className="font-bold text-emerald-700">
                  {dbInfo.academy_production_acknowledgements_enabled ? "Enabled" : "Disabled"}
                </span>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                <span className="text-slate-400 block">Production Tax Invoicing</span>
                <span className="font-bold text-amber-700">
                  {dbInfo.academy_production_invoicing_enabled ? "Enabled" : "Safely Disabled"}
                </span>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                <span className="text-slate-400 block">OCR Pipeline Docs / Failed</span>
                <span className="font-bold text-navy-900">
                  {metrics?.total_documents ?? 0} total / {metrics?.failed_processing_jobs_count ?? 0} failed
                </span>
              </div>
            </div>
          </div>

          <div className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm space-y-3 text-xs">
            <div className="flex items-center gap-2 font-bold text-sm text-navy-900">
              <Server className="h-4 w-4 text-indigo-600" />
              <span>AI Engine &amp; Runtime Status</span>
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                <span className="text-slate-400 block">Primary / Fallback AI</span>
                <span className="font-bold text-navy-900">
                  {metrics?.system_health?.ai_engine?.primary || "gemini"} → {metrics?.system_health?.ai_engine?.fallback || "groq"}
                </span>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                <span className="text-slate-400 block">Workers / Runtime</span>
                <span className="font-bold text-navy-900">
                  FastAPI: {metrics?.system_health?.active_daemons?.fastapi || "running"}
                </span>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                <span className="text-slate-400 block">Uploaded Docs Value (INR)</span>
                <span className="font-bold text-navy-900">{formatInr(metrics?.total_invoices_value_inr)}</span>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                <span className="text-slate-400 block">BYTEA Storage Used</span>
                <span className="font-bold text-navy-900">
                  {((metrics?.academy_pdf_blobs_bytes || 0) / 1024).toFixed(1)} KB
                </span>
              </div>
            </div>
            <div className="p-3 rounded-lg bg-indigo-50 border border-indigo-200 text-indigo-800 flex items-start gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-indigo-600" />
              <span>
                You are signed in as <strong>{currentUser?.email}</strong> ({currentUser?.organization?.name}). Tenant accounts such as{" "}
                <span className="font-mono">admin@intellektacademy.in</span> remain isolated to their own workspace.
              </span>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: ORGANIZATIONS */}
      {activeTab === "organizations" && (
        <div className="space-y-5">
          <form onSubmit={handleCreateOrg} className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm space-y-3 text-xs">
            <div className="flex items-center gap-2 font-bold text-sm text-navy-900">
              <PlusCircle className="h-4 w-4 text-indigo-600" />
              <span>Provision New Tenant Organization &amp; Admin</span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-6 gap-3">
              <input
                type="text"
                required
                value={orgName}
                onChange={(e) => setOrgName(e.target.value)}
                placeholder="Organization Name *"
                className="border border-slate-300 rounded-lg px-3 py-2"
              />
              <input
                type="text"
                value={orgSlug}
                onChange={(e) => setOrgSlug(e.target.value)}
                placeholder="Slug (optional)"
                className="border border-slate-300 rounded-lg px-3 py-2"
              />
              <select
                value={orgPlan}
                onChange={(e) => setOrgPlan(e.target.value)}
                className="border border-slate-300 rounded-lg px-3 py-2 bg-white"
              >
                <option value="STARTER">STARTER</option>
                <option value="PROFESSIONAL">PROFESSIONAL</option>
                <option value="ENTERPRISE">ENTERPRISE</option>
              </select>
              <input
                type="text"
                value={orgAdminName}
                onChange={(e) => setOrgAdminName(e.target.value)}
                placeholder="Admin Name (optional)"
                className="border border-slate-300 rounded-lg px-3 py-2"
              />
              <input
                type="email"
                value={orgAdminEmail}
                onChange={(e) => setOrgAdminEmail(e.target.value)}
                placeholder="Admin Email (optional)"
                className="border border-slate-300 rounded-lg px-3 py-2"
              />
              <input
                type="password"
                minLength={10}
                value={orgAdminPassword}
                onChange={(e) => setOrgAdminPassword(e.target.value)}
                placeholder="Admin Password (10+ chars)"
                className="border border-slate-300 rounded-lg px-3 py-2"
              />
            </div>
            <button
              type="submit"
              disabled={creatingOrg}
              className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white font-semibold"
            >
              {creatingOrg ? "Provisioning..." : "Create Organization"}
            </button>
          </form>

          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-50 border-b text-slate-500 uppercase text-[11px]">
                  <th className="py-3 px-4">Organization</th>
                  <th className="py-3 px-4">Members / Keys</th>
                  <th className="py-3 px-4">Academy Live Sync</th>
                  <th className="py-3 px-4">OCR Docs</th>
                  <th className="py-3 px-4">Plan</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Save</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {orgs.map((o) => {
                  const ed = orgEdits[o.id] || { plan: o.subscription_plan, status: o.subscription_status };
                  return (
                    <tr key={o.id} className="hover:bg-slate-50">
                      <td className="py-3 px-4">
                        <p className="font-bold text-navy-900">{o.name}</p>
                        <p className="text-[11px] font-mono text-slate-400">
                          {o.slug} • {o.id.slice(0, 8)}
                        </p>
                      </td>
                      <td className="py-3 px-4">
                        <span className="font-semibold text-slate-700">{o.members_count} users</span>
                        <span className="block text-[11px] text-slate-400">{o.active_api_keys_count} active API keys</span>
                      </td>
                      <td className="py-3 px-4">
                        <span className="font-bold text-emerald-700">{formatInr(o.academy_collected_inr)}</span>
                        <span className="block text-[11px] text-slate-500">
                          {o.academy_students_count} students • {o.academy_receipts_count} docs
                        </span>
                      </td>
                      <td className="py-3 px-4">{o.documents_count}</td>
                      <td className="py-3 px-4">
                        <select
                          value={ed.plan}
                          onChange={(e) =>
                            setOrgEdits((prev) => ({ ...prev, [o.id]: { ...ed, plan: e.target.value } }))
                          }
                          className="border border-slate-200 rounded-md px-2 py-1 bg-white"
                        >
                          <option value="STARTER">STARTER</option>
                          <option value="PROFESSIONAL">PROFESSIONAL</option>
                          <option value="ENTERPRISE">ENTERPRISE</option>
                        </select>
                      </td>
                      <td className="py-3 px-4">
                        <select
                          value={ed.status}
                          onChange={(e) =>
                            setOrgEdits((prev) => ({ ...prev, [o.id]: { ...ed, status: e.target.value } }))
                          }
                          className="border border-slate-200 rounded-md px-2 py-1 bg-white"
                        >
                          <option value="TRIAL">TRIAL</option>
                          <option value="ACTIVE">ACTIVE</option>
                          <option value="PAST_DUE">PAST_DUE</option>
                          <option value="CANCELLED">CANCELLED</option>
                        </select>
                      </td>
                      <td className="py-3 px-4 text-right">
                        <button
                          onClick={() => handleSaveOrgSub(o.id)}
                          className="px-3 py-1.5 rounded-lg bg-navy-900 hover:bg-navy-800 text-white font-semibold text-[11px]"
                        >
                          Update
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 3: ALL USERS */}
      {activeTab === "users" && (
        <div className="space-y-5">
          <form onSubmit={handleCreateUser} className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm space-y-3 text-xs">
            <div className="flex items-center gap-2 font-bold text-sm text-navy-900">
              <Users className="h-4 w-4 text-indigo-600" />
              <span>Add User to Any Organization</span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
              <select
                value={uOrgId}
                onChange={(e) => setUOrgId(e.target.value)}
                className="border border-slate-300 rounded-lg px-3 py-2 bg-white"
              >
                {orgs.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.name} ({o.slug})
                  </option>
                ))}
              </select>
              <input
                type="text"
                required
                value={uName}
                onChange={(e) => setUName(e.target.value)}
                placeholder="Full Name *"
                className="border border-slate-300 rounded-lg px-3 py-2"
              />
              <input
                type="email"
                required
                value={uEmail}
                onChange={(e) => setUEmail(e.target.value)}
                placeholder="Work Email *"
                className="border border-slate-300 rounded-lg px-3 py-2"
              />
              <select
                value={uRole}
                onChange={(e) => setURole(e.target.value)}
                className="border border-slate-300 rounded-lg px-3 py-2 bg-white"
              >
                <option value="Admin">Admin</option>
                <option value="Super Admin">Super Admin</option>
                <option value="Accountant">Accountant</option>
                <option value="Reviewer">Reviewer</option>
                <option value="Read-only User">Read-only User</option>
              </select>
              <input
                type="password"
                required
                minLength={10}
                value={uPassword}
                onChange={(e) => setUPassword(e.target.value)}
                placeholder="Password (10+ chars) *"
                className="border border-slate-300 rounded-lg px-3 py-2"
              />
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <label className="inline-flex items-center gap-2 text-slate-700 font-medium cursor-pointer">
                <input
                  type="checkbox"
                  checked={uSuperuser}
                  onChange={(e) => setUSuperuser(e.target.checked)}
                  className="rounded border-slate-300"
                />
                Grant Global Platform Super Admin (`is_superuser`)
              </label>
              <button
                type="submit"
                disabled={creatingUser}
                className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white font-semibold"
              >
                {creatingUser ? "Creating..." : "Create User"}
              </button>
            </div>
          </form>

          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-sm font-bold text-navy-900">Global User Directory</h2>
              <div className="relative w-full sm:w-72">
                <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="text"
                  value={userSearch}
                  onChange={(e) => setUserSearch(e.target.value)}
                  placeholder="Filter users by email, name, org, role..."
                  className="w-full border border-slate-200 rounded-lg pl-8 pr-3 py-1.5 text-xs focus:outline-none focus:border-indigo-500"
                />
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-50 border-b text-slate-500 uppercase text-[11px]">
                    <th className="py-3 px-4">User &amp; Email</th>
                    <th className="py-3 px-4">Organization</th>
                    <th className="py-3 px-4">Role</th>
                    <th className="py-3 px-4">Status</th>
                    <th className="py-3 px-4 text-right">Keys / Docs / Audits</th>
                    <th className="py-3 px-4 text-right">Controls</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredUsers.map((u) => {
                    const isSelf = currentUser?.id === u.id;
                    return (
                      <tr key={u.id} className="hover:bg-slate-50">
                        <td className="py-3 px-4">
                          <p className="font-bold text-navy-900">{u.full_name}</p>
                          <p className="font-mono text-[11px] text-slate-500">{u.email}</p>
                        </td>
                        <td className="py-3 px-4">
                          <p className="font-semibold text-slate-700">{u.organization_name}</p>
                          <p className="font-mono text-[11px] text-slate-400">{u.organization_slug}</p>
                        </td>
                        <td className="py-3 px-4">
                          <div className="flex flex-wrap items-center gap-1">
                            <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-semibold">{u.role}</span>
                            {u.is_superuser && (
                              <span className="px-2 py-0.5 rounded bg-indigo-100 text-indigo-700 font-bold text-[10px]">
                                Super Admin
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="py-3 px-4">
                          {u.is_active ? (
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700 font-semibold">
                              <CheckCircle2 className="h-3 w-3" /> Active
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-200 text-slate-600 font-semibold">
                              <XCircle className="h-3 w-3" /> Disabled
                            </span>
                          )}
                        </td>
                        <td className="py-3 px-4 text-right font-mono text-slate-600">
                          {u.api_keys_count} / {u.documents_count} / {u.audit_events_count}
                        </td>
                        <td className="py-3 px-4 text-right">
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              onClick={() => handleResetUserPassword(u)}
                              className="px-2.5 py-1 rounded-md border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 font-semibold text-[11px]"
                            >
                              Reset Password
                            </button>
                            {!isSelf && (
                              <>
                                <button
                                  onClick={() => handleToggleSuperuser(u)}
                                  className="px-2.5 py-1 rounded-md border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 font-semibold text-[11px]"
                                >
                                  {u.is_superuser ? "Revoke Super" : "Make Super"}
                                </button>
                                <button
                                  onClick={() => handleToggleUserActive(u)}
                                  className={`px-2.5 py-1 rounded-md border font-semibold text-[11px] ${
                                    u.is_active
                                      ? "border-amber-200 bg-amber-50 text-amber-700 hover:bg-amber-100"
                                      : "border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100"
                                  }`}
                                >
                                  {u.is_active ? "Disable" : "Enable"}
                                </button>
                                <button
                                  onClick={() => handleRemoveUser(u)}
                                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 font-semibold text-[11px]"
                                  title="Permanently remove user login"
                                >
                                  <Trash2 className="h-3 w-3" /> Remove
                                </button>
                              </>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 4: API KEYS */}
      {activeTab === "apikeys" && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="bg-slate-50 border-b text-slate-500 uppercase text-[11px]">
                <th className="py-3 px-4">Key Name &amp; Prefix</th>
                <th className="py-3 px-4">Organization</th>
                <th className="py-3 px-4">Scopes</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4">Last Used</th>
                <th className="py-3 px-4 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {apiKeys.map((k) => (
                <tr key={k.id} className="hover:bg-slate-50">
                  <td className="py-3 px-4">
                    <p className="font-bold text-navy-900">{k.name}</p>
                    <p className="font-mono text-[11px] text-slate-500">{k.key_prefix}...</p>
                  </td>
                  <td className="py-3 px-4 font-semibold text-slate-700">{k.organization_name}</td>
                  <td className="py-3 px-4">
                    <div className="flex flex-wrap gap-1">
                      {(k.scopes || []).map((s) => (
                        <span key={s} className="px-2 py-0.5 rounded bg-blue-50 text-blue-700 font-mono text-[10px]">
                          {s}
                        </span>
                      ))}
                    </div>
                  </td>
                  <td className="py-3 px-4">
                    {k.is_active ? (
                      <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700 font-semibold">Active</span>
                    ) : (
                      <span className="px-2 py-0.5 rounded-full bg-slate-200 text-slate-600 font-semibold">Revoked</span>
                    )}
                  </td>
                  <td className="py-3 px-4 text-slate-500">
                    {k.last_used_at ? new Date(k.last_used_at).toLocaleString() : "Never"}
                  </td>
                  <td className="py-3 px-4 text-right">
                    {k.is_active && (
                      <button
                        onClick={() => handleRevokeKey(k)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 font-semibold text-[11px]"
                      >
                        <Trash2 className="h-3 w-3" /> Revoke
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* TAB 5: AUDIT LOGS */}
      {activeTab === "auditlogs" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3 bg-white p-3.5 rounded-xl border border-slate-200 text-xs">
            <select
              value={auditOrgFilter}
              onChange={(e) => setAuditOrgFilter(e.target.value)}
              className="border border-slate-200 rounded-lg px-3 py-2 bg-white font-medium text-slate-700"
            >
              <option value="">All Organizations</option>
              {orgs.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </select>
            <input
              type="text"
              value={auditActionFilter}
              onChange={(e) => setAuditActionFilter(e.target.value)}
              placeholder="Filter action (e.g. ACADEMY_PAYMENT, LOGIN, USER)..."
              className="flex-1 min-w-[220px] border border-slate-200 rounded-lg px-3 py-2"
            />
            <button
              onClick={() => loadAll(false)}
              className="px-3.5 py-2 rounded-lg bg-navy-900 text-white font-semibold"
            >
              Apply Filter
            </button>
          </div>

          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-50 border-b text-slate-500 uppercase text-[11px]">
                  <th className="py-3 px-4">Timestamp</th>
                  <th className="py-3 px-4">Organization</th>
                  <th className="py-3 px-4">Actor</th>
                  <th className="py-3 px-4">Action &amp; Entity</th>
                  <th className="py-3 px-4">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {auditLogs.map((l) => (
                  <tr key={l.id} className="hover:bg-slate-50">
                    <td className="py-2.5 px-4 text-slate-500 whitespace-nowrap">
                      {new Date(l.created_at).toLocaleString()}
                    </td>
                    <td className="py-2.5 px-4 font-semibold text-slate-700">{l.organization_name}</td>
                    <td className="py-2.5 px-4 font-mono text-[11px] text-slate-600">{l.user_email || "API Key / System"}</td>
                    <td className="py-2.5 px-4">
                      <span className="px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 font-bold text-[11px]">
                        {l.action}
                      </span>
                      <span className="block text-[10px] text-slate-400 mt-0.5">
                        {l.entity_type} {l.entity_id ? `(${l.entity_id.slice(0, 8)})` : ""}
                      </span>
                    </td>
                    <td className="py-2.5 px-4 font-mono text-[11px] text-slate-500 max-w-sm truncate">
                      {JSON.stringify(l.details)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
