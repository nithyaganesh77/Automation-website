"use client";

import { useEffect, useState } from "react";
import {
  Plug,
  KeyRound,
  GraduationCap,
  ShieldCheck,
  Plus,
  Trash2,
  Copy,
  Check,
  Download,
  RefreshCw,
  AlertTriangle,
  IndianRupee,
  FileText,
  X,
  FlaskConical,
} from "lucide-react";
import { api } from "@/lib/api-client";
import { formatCurrency } from "@/lib/utils";

export default function IntegrationsPage() {
  const [activeTab, setActiveTab] = useState<"academy" | "apikeys" | "config">("academy");
  const [mockMode, setMockMode] = useState(true);
  const [loading, setLoading] = useState(true);

  // Dashboard Data
  const [dashboard, setDashboard] = useState<any>(null);
  const [apiKeys, setApiKeys] = useState<any[]>([]);
  const [config, setConfig] = useState<any>(null);

  // Student History Modal
  const [selectedHistory, setSelectedHistory] = useState<any>(null);

  // Create API Key Form
  const [keyName, setKeyName] = useState("Intellekt Academy");
  const [scopeRead, setScopeRead] = useState(true);
  const [scopeWrite, setScopeWrite] = useState(true);
  const [expiresDays, setExpiresDays] = useState("365");
  const [creatingKey, setCreatingKey] = useState(false);
  const [newlyCreatedKey, setNewlyCreatedKey] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState(false);

  // Config Form
  const [academyName, setAcademyName] = useState("Intellekt Academy");
  const [academyGstin, setAcademyGstin] = useState("");
  const [academyAddress, setAcademyAddress] = useState("");
  const [academyPhone, setAcademyPhone] = useState("");
  const [gstEnabled, setGstEnabled] = useState(false);
  const [defaultGstRate, setDefaultGstRate] = useState("0");
  const [sacCode, setSacCode] = useState("999293");
  const [accountingVerified, setAccountingVerified] = useState(false);
  const [productionEnabled, setProductionEnabled] = useState(false);
  const [acknowledgementVerified, setAcknowledgementVerified] = useState(false);
  const [productionAckEnabled, setProductionAckEnabled] = useState(false);
  const [savingConfig, setSavingConfig] = useState(false);

  const fetchAll = async () => {
    setLoading(true);
    try {
      const [dashRes, keysRes, cfgRes] = await Promise.all([
        api.get<any>(`/integrations/academy/dashboard?mock_mode=${mockMode}`),
        api.get<any[]>("/api-keys"),
        api.get<any>("/integrations/academy/config"),
      ]);
      setDashboard(dashRes);
      setApiKeys(keysRes);
      setConfig(cfgRes);
      if (cfgRes) {
        setAcademyName(cfgRes.academy_name || "Intellekt Academy");
        setAcademyGstin(cfgRes.academy_gstin || "");
        setAcademyAddress(cfgRes.academy_address || "");
        setAcademyPhone(cfgRes.academy_phone || "");
        setGstEnabled(Boolean(cfgRes.gst_enabled));
        setDefaultGstRate(String(cfgRes.default_gst_rate ?? 0));
        setSacCode(cfgRes.sac_code || "999293");
        setAccountingVerified(Boolean(cfgRes.accounting_verified));
        setProductionEnabled(Boolean(cfgRes.production_invoicing_enabled));
        setAcknowledgementVerified(Boolean(cfgRes.acknowledgement_verified));
        setProductionAckEnabled(Boolean(cfgRes.production_acknowledgements_enabled));
      }
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAll();
  }, [mockMode]);

  const handleCreateKey = async (e: React.FormEvent) => {
    e.preventDefault();
    const selectedScopes: string[] = [];
    if (scopeRead) selectedScopes.push("academy:read");
    if (scopeWrite) selectedScopes.push("academy:write");
    if (selectedScopes.length === 0) {
      alert("Please enable at least one scope (academy:read or academy:write).");
      return;
    }
    setCreatingKey(true);
    setNewlyCreatedKey(null);
    try {
      const res = await api.post<any>("/api-keys", {
        name: keyName,
        scopes: selectedScopes,
        expires_in_days: expiresDays ? Number(expiresDays) : null,
      });
      setNewlyCreatedKey(res.api_key);
      setKeyName("Intellekt Academy");
      await fetchAll();
    } catch (err: any) {
      alert(err.message || "Failed to create API key");
    } finally {
      setCreatingKey(false);
    }
  };

  const handleRevokeKey = async (id: string) => {
    if (!confirm("Revoke this API key? Any n8n workflow using it will immediately stop authenticating.")) return;
    try {
      await api.delete(`/api-keys/${id}`);
      await fetchAll();
    } catch (err: any) {
      alert(err.message || "Failed to revoke API key");
    }
  };

  const handleCopyKey = () => {
    if (!newlyCreatedKey) return;
    navigator.clipboard.writeText(newlyCreatedKey);
    setCopiedKey(true);
    setTimeout(() => setCopiedKey(false), 2500);
  };

  const handleSaveConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    if (productionEnabled && !accountingVerified) {
      alert("Please confirm that Accounting & GST requirements are verified before enabling production invoicing.");
      return;
    }
    setSavingConfig(true);
    try {
      await api.patch("/integrations/academy/config", {
        academy_name: academyName,
        academy_gstin: academyGstin || null,
        academy_address: academyAddress || null,
        academy_phone: academyPhone || null,
        gst_enabled: gstEnabled,
        default_gst_rate: gstEnabled ? Number(defaultGstRate) : 0,
        sac_code: sacCode,
        acknowledgement_verified: acknowledgementVerified,
        production_acknowledgements_enabled: productionAckEnabled,
        accounting_verified: accountingVerified,
        production_invoicing_enabled: productionEnabled,
      });
      alert("Academy accounting & integration settings saved.");
      await fetchAll();
    } catch (err: any) {
      alert(err.message || "Failed to update configuration");
    } finally {
      setSavingConfig(false);
    }
  };

  const handleViewStudentHistory = async (iaNumber: string) => {
    try {
      const hist = await api.get<any>(
        `/integrations/academy/students/${encodeURIComponent(iaNumber)}/history?mock_mode=${mockMode}`
      );
      setSelectedHistory(hist);
    } catch (err: any) {
      alert(err.message || "Failed to load student installment history");
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-5">
        <div>
          <h1 className="text-2xl font-bold text-navy-900 tracking-tight flex items-center gap-2.5">
            <Plug className="h-6 w-6 text-blue-600" />
            Integrations &amp; Intellekt Academy Billing
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Manage Intellekt Academy student receipts, installment balances, n8n API keys, and verified GST accounting rules.
          </p>
        </div>

        {/* Live vs Mock Mode Toggle */}
        <div className="flex items-center gap-2 bg-white p-1.5 rounded-xl border border-slate-200 shadow-sm">
          <button
            onClick={() => setMockMode(true)}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold flex items-center gap-1.5 transition-all ${
              mockMode ? "bg-amber-500 text-white shadow-sm" : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            <FlaskConical className="h-3.5 w-3.5" /> Mock / Test Ledger
          </button>
          <button
            onClick={() => setMockMode(false)}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold flex items-center gap-1.5 transition-all ${
              !mockMode ? "bg-emerald-600 text-white shadow-sm" : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            <ShieldCheck className="h-3.5 w-3.5" /> Live Production Ledger
          </button>
        </div>
      </div>

      {/* Production Verification Notice Banner */}
      {config && !config.production_invoicing_enabled && (
        <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0" />
            <span>
              <strong>Production invoicing is currently paused</strong> until you verify your Academy GST &amp; accounting configuration.
              Mock / Test mode (<code className="bg-amber-100 px-1 rounded">mock_mode: true</code>) is active for safe n8n testing.
            </span>
          </div>
          <button
            onClick={() => setActiveTab("config")}
            className="px-3 py-1.5 rounded-lg bg-amber-600 text-white font-bold shrink-0 hover:bg-amber-500"
          >
            Review Settings
          </button>
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        {[
          { id: "academy", label: "Intellekt Academy Billing", icon: GraduationCap },
          { id: "apikeys", label: "API Keys (for n8n)", icon: KeyRound },
          { id: "config", label: "Accounting & GST Verification", icon: ShieldCheck },
        ].map((t) => (
          <button
            key={t.id}
            onClick={() => setActiveTab(t.id as any)}
            className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold transition-all ${
              activeTab === t.id
                ? "bg-navy-900 text-white shadow-sm"
                : "bg-white border border-slate-200 text-slate-600 hover:bg-slate-50"
            }`}
          >
            <t.icon className="h-4 w-4" />
            {t.label}
          </button>
        ))}
      </div>

      {/* TAB 1: INTELLEKT ACADEMY BILLING DASHBOARD */}
      {activeTab === "academy" && (
        <div className="space-y-6">
          {loading || !dashboard ? (
            <div className="py-16 text-center text-slate-400">
              <RefreshCw className="h-6 w-6 animate-spin mx-auto text-blue-600 mb-2" />
              Loading Intellekt Academy ledger...
            </div>
          ) : (
            <>
              {/* KPIs */}
              <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
                <div className="p-5 bg-white rounded-2xl border border-slate-200 shadow-sm">
                  <p className="text-xs font-semibold text-slate-500 uppercase">Students Enrolled</p>
                  <p className="text-2xl font-extrabold text-navy-900 mt-1">{dashboard.total_students}</p>
                  <span className="text-[11px] text-slate-400">{dashboard.receipt_count} receipts generated</span>
                </div>
                <div className="p-5 bg-white rounded-2xl border border-slate-200 shadow-sm">
                  <p className="text-xs font-semibold text-slate-500 uppercase">Total Agreed Fees</p>
                  <p className="text-2xl font-extrabold text-navy-900 mt-1">{formatCurrency(dashboard.total_agreed_fees)}</p>
                </div>
                <div className="p-5 bg-white rounded-2xl border border-emerald-200 shadow-sm">
                  <p className="text-xs font-semibold text-emerald-700 uppercase">Total Collected</p>
                  <p className="text-2xl font-extrabold text-emerald-700 mt-1">{formatCurrency(dashboard.total_collected)}</p>
                </div>
                <div className="p-5 bg-white rounded-2xl border border-amber-200 shadow-sm">
                  <p className="text-xs font-semibold text-amber-700 uppercase">Outstanding Balance</p>
                  <p className="text-2xl font-extrabold text-amber-700 mt-1">{formatCurrency(dashboard.total_outstanding)}</p>
                </div>
              </div>

              {/* Student Fee Accounts Table */}
              <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
                <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
                  <div>
                    <h2 className="text-sm font-bold text-navy-900">Student-Wise Fee Accounts ({mockMode ? "Mock / Test" : "Live"})</h2>
                    <p className="text-xs text-slate-400">Authoritative payment data synced from Intellekt Academy via n8n</p>
                  </div>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs border-collapse">
                    <thead>
                      <tr className="bg-slate-50 border-b text-slate-500 uppercase text-[11px]">
                        <th className="py-3 px-4">IA Admission No.</th>
                        <th className="py-3 px-4">Student &amp; Parent</th>
                        <th className="py-3 px-4">Class &amp; Board</th>
                        <th className="py-3 px-4 text-right">Agreed Fee</th>
                        <th className="py-3 px-4 text-right">Total Paid</th>
                        <th className="py-3 px-4 text-right">Remaining</th>
                        <th className="py-3 px-4">Next Due</th>
                        <th className="py-3 px-4 text-right">History</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {dashboard.students.length === 0 ? (
                        <tr>
                          <td colSpan={8} className="py-12 text-center text-slate-400">
                            No student payments recorded in {mockMode ? "Mock" : "Live"} mode yet.
                          </td>
                        </tr>
                      ) : (
                        dashboard.students.map((s: any) => (
                          <tr key={s.id} className="hover:bg-slate-50/70">
                            <td className="py-3 px-4 font-mono font-bold text-navy-900">{s.ia_admission_number}</td>
                            <td className="py-3 px-4">
                              <p className="font-bold text-slate-900">{s.student_name}</p>
                              <p className="text-[11px] text-slate-500">Parent: {s.parent_name}</p>
                            </td>
                            <td className="py-3 px-4 text-slate-600">{s.class_board}</td>
                            <td className="py-3 px-4 text-right font-mono">{formatCurrency(s.total_agreed_fee)}</td>
                            <td className="py-3 px-4 text-right font-mono font-bold text-emerald-700">{formatCurrency(s.total_paid_amount)}</td>
                            <td className="py-3 px-4 text-right font-mono font-bold text-amber-700">{formatCurrency(s.remaining_balance)}</td>
                            <td className="py-3 px-4 text-slate-600">{s.next_payment_due_date || "Paid"}</td>
                            <td className="py-3 px-4 text-right">
                              <button
                                onClick={() => handleViewStudentHistory(s.ia_admission_number)}
                                className="px-3 py-1 rounded-lg bg-blue-50 hover:bg-blue-100 text-blue-700 font-bold text-[11px]"
                              >
                                {s.last_installment_number} Receipt(s)
                              </button>
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Recent Receipts Table */}
              <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
                <div className="px-5 py-4 border-b border-slate-100">
                  <h2 className="text-sm font-bold text-navy-900">Recent Academy Receipts &amp; PDFs</h2>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs border-collapse">
                    <thead>
                      <tr className="bg-slate-50 border-b text-slate-500 uppercase text-[11px]">
                        <th className="py-3 px-4">Receipt / Invoice No.</th>
                        <th className="py-3 px-4">Installment</th>
                        <th className="py-3 px-4">Payment Date</th>
                        <th className="py-3 px-4">Method &amp; Reference</th>
                        <th className="py-3 px-4 text-right">Amount Paid</th>
                        <th className="py-3 px-4 text-right">PDF Document</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {dashboard.recent_receipts.length === 0 ? (
                        <tr>
                          <td colSpan={6} className="py-10 text-center text-slate-400">No receipts generated yet.</td>
                        </tr>
                      ) : (
                        dashboard.recent_receipts.map((r: any) => (
                          <tr key={r.id} className="hover:bg-slate-50/70">
                            <td className="py-3 px-4 font-mono font-bold text-navy-900">
                              <div>{r.invoice_number}</div>
                              <span className="text-[10px] font-sans font-semibold px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                                {r.document_type}
                              </span>
                            </td>
                            <td className="py-3 px-4">#{r.installment_number}</td>
                            <td className="py-3 px-4 text-slate-600">{r.payment_date || r.payment_detection_timestamp || "Cumulative Sync"}</td>
                            <td className="py-3 px-4">
                              <span className="font-semibold">{r.payment_method || "Fee Sync"}</span> • <span className="font-mono text-slate-500">{r.transaction_reference || r.automation_event_id || "Event"}</span>
                            </td>
                            <td className="py-3 px-4 text-right font-mono font-bold text-emerald-700">{formatCurrency(r.payment_amount)}</td>
                            <td className="py-3 px-4 text-right">
                              <a
                                href={r.pdf_download_url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 px-3 py-1 rounded-lg bg-navy-900 hover:bg-navy-800 text-white text-[11px] font-semibold"
                              >
                                <Download className="h-3 w-3" /> PDF
                              </a>
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* TAB 2: API KEYS MANAGER */}
      {activeTab === "apikeys" && (
        <div className="space-y-6">
          {/* Create Key Card */}
          <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4">
            <div>
              <h2 className="text-base font-bold text-navy-900">Create Scoped API Key for n8n</h2>
              <p className="text-xs text-slate-500">
                Paste this key into your n8n HTTP Request Header Auth credential as <code className="bg-slate-100 px-1 rounded">X-API-Key</code>.
              </p>
            </div>
            <form onSubmit={handleCreateKey} className="flex flex-wrap items-end gap-3 text-xs">
              <div className="flex-1 min-w-[220px]">
                <label className="block font-semibold text-slate-700 mb-1">Integration Label</label>
                <input
                  type="text"
                  required
                  value={keyName}
                  onChange={(e) => setKeyName(e.target.value)}
                  placeholder="e.g. Intellekt Academy n8n Production"
                  className="w-full border border-slate-300 rounded-lg px-3 py-2"
                />
              </div>
              <div className="w-40">
                <label className="block font-semibold text-slate-700 mb-1">Expires (Days)</label>
                <input
                  type="number"
                  min="1"
                  max="3650"
                  value={expiresDays}
                  onChange={(e) => setExpiresDays(e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2"
                />
              </div>
              <div className="flex items-center gap-4 py-2 px-3 rounded-lg bg-slate-50 border border-slate-200">
                <label className="flex items-center gap-1.5 font-semibold text-slate-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={scopeRead}
                    onChange={(e) => setScopeRead(e.target.checked)}
                  />
                  <code>academy:read</code>
                </label>
                <label className="flex items-center gap-1.5 font-semibold text-slate-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={scopeWrite}
                    onChange={(e) => setScopeWrite(e.target.checked)}
                  />
                  <code>academy:write</code>
                </label>
              </div>
              <button
                type="submit"
                disabled={creatingKey}
                className="flex items-center gap-1.5 px-5 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white font-bold shadow-sm"
              >
                <Plus className="h-4 w-4" />
                {creatingKey ? "Generating..." : "Generate API Key"}
              </button>
            </form>

            {newlyCreatedKey && (
              <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-300 space-y-2">
                <p className="text-xs font-bold text-emerald-900">
                  API Key Generated — Copy and save it now (it will not be shown again):
                </p>
                <div className="flex items-center gap-2">
                  <code className="flex-1 bg-white border border-emerald-200 rounded-lg px-3 py-2 text-xs font-mono text-navy-900 break-all">
                    {newlyCreatedKey}
                  </code>
                  <button
                    onClick={handleCopyKey}
                    className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold"
                  >
                    {copiedKey ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
                    {copiedKey ? "Copied!" : "Copy Key"}
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* Keys Table */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-50 border-b text-slate-500 uppercase text-[11px]">
                  <th className="py-3 px-4">Key Name</th>
                  <th className="py-3 px-4">Prefix</th>
                  <th className="py-3 px-4">Scopes</th>
                  <th className="py-3 px-4">Last Used</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {apiKeys.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="py-10 text-center text-slate-400">No API keys created yet.</td>
                  </tr>
                ) : (
                  apiKeys.map((k) => (
                    <tr key={k.id}>
                      <td className="py-3 px-4 font-bold text-slate-900">{k.name}</td>
                      <td className="py-3 px-4 font-mono text-slate-600">{k.key_prefix}••••••</td>
                      <td className="py-3 px-4">
                        {(k.scopes || []).map((sc: string) => (
                          <span key={sc} className="inline-block mr-1 px-2 py-0.5 rounded bg-blue-50 text-blue-700 text-[10px] font-bold">
                            {sc}
                          </span>
                        ))}
                      </td>
                      <td className="py-3 px-4 text-slate-500">
                        {k.last_used_at ? new Date(k.last_used_at).toLocaleString() : "Never"}
                      </td>
                      <td className="py-3 px-4">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${k.is_active ? "bg-emerald-100 text-emerald-800" : "bg-rose-100 text-rose-700"}`}>
                          {k.is_active ? "Active" : "Revoked"}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-right">
                        {k.is_active && (
                          <button
                            onClick={() => handleRevokeKey(k.id)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 font-bold text-[11px]"
                          >
                            <Trash2 className="h-3 w-3" /> Revoke
                          </button>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 3: ACCOUNTING & GST VERIFICATION SETTINGS */}
      {activeTab === "config" && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm max-w-2xl space-y-5 text-xs">
          <div>
            <h2 className="text-base font-bold text-navy-900">Academy Branding &amp; Accounting Verification</h2>
            <p className="text-slate-500 mt-0.5">
              Verify Indian GST applicability (e.g. GST-exempt educational fee receipt vs. 18% GST coaching invoice) before activating live invoicing.
            </p>
          </div>
          <form onSubmit={handleSaveConfig} className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Academy Brand Name</label>
                <input type="text" required value={academyName} onChange={(e) => setAcademyName(e.target.value)} className="w-full border border-slate-300 rounded-lg px-3 py-2" />
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Academy Phone</label>
                <input type="text" value={academyPhone} onChange={(e) => setAcademyPhone(e.target.value)} className="w-full border border-slate-300 rounded-lg px-3 py-2" />
              </div>
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Academy Address (Printed on PDF Header)</label>
              <input type="text" value={academyAddress} onChange={(e) => setAcademyAddress(e.target.value)} className="w-full border border-slate-300 rounded-lg px-3 py-2" />
            </div>

            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
              <div className="flex items-center gap-2">
                <input id="gst-toggle" type="checkbox" checked={gstEnabled} onChange={(e) => setGstEnabled(e.target.checked)} />
                <label htmlFor="gst-toggle" className="font-bold text-navy-900">
                  GST Applicable on Academy Fees (Generates Tax Invoice with CGST/SGST or IGST)
                </label>
              </div>
              {gstEnabled && (
                <div className="grid grid-cols-3 gap-3 pt-1">
                  <div>
                    <label className="block font-semibold text-slate-700 mb-1">Academy GSTIN</label>
                    <input type="text" maxLength={15} value={academyGstin} onChange={(e) => setAcademyGstin(e.target.value.toUpperCase())} className="w-full border border-slate-300 rounded-lg px-3 py-2 bg-white font-mono" />
                  </div>
                  <div>
                    <label className="block font-semibold text-slate-700 mb-1">GST Rate (%)</label>
                    <select value={defaultGstRate} onChange={(e) => setDefaultGstRate(e.target.value)} className="w-full border border-slate-300 rounded-lg px-3 py-2 bg-white">
                      <option value="0">0%</option>
                      <option value="5">5%</option>
                      <option value="12">12%</option>
                      <option value="18">18%</option>
                    </select>
                  </div>
                  <div>
                    <label className="block font-semibold text-slate-700 mb-1">SAC Code</label>
                    <input type="text" value={sacCode} onChange={(e) => setSacCode(e.target.value)} className="w-full border border-slate-300 rounded-lg px-3 py-2 bg-white font-mono" />
                  </div>
                </div>
              )}
            </div>

            <div className="p-4 rounded-xl bg-amber-50/70 border border-amber-200 space-y-2.5">
              <p className="font-bold text-amber-950">1. Production Payment Acknowledgements (Cumulative fee_paid Sync)</p>
              <div className="flex items-center gap-2">
                <input
                  id="ack-verified"
                  type="checkbox"
                  checked={acknowledgementVerified}
                  onChange={(e) => {
                    setAcknowledgementVerified(e.target.checked);
                    if (!e.target.checked) setProductionAckEnabled(false);
                  }}
                />
                <label htmlFor="ack-verified" className="font-semibold text-amber-950">
                  Academy leadership has approved cumulative fee_paid Payment Acknowledgements.
                </label>
              </div>
              <div className="flex items-center gap-2">
                <input
                  id="prod-ack-enabled"
                  type="checkbox"
                  disabled={!acknowledgementVerified}
                  checked={productionAckEnabled}
                  onChange={(e) => setProductionAckEnabled(e.target.checked)}
                />
                <label htmlFor="prod-ack-enabled" className={`font-bold ${acknowledgementVerified ? "text-amber-800" : "text-slate-400"}`}>
                  Enable Live Payment Acknowledgements (mock_mode=false with PAYMENT_ACKNOWLEDGEMENT)
                </label>
              </div>
            </div>

            <div className="p-4 rounded-xl bg-blue-50/70 border border-blue-200 space-y-2.5">
              <p className="font-bold text-blue-950">2. Verified Official Payment Receipts &amp; Tax Invoices</p>
              <div className="flex items-center gap-2">
                <input
                  id="acct-verified"
                  type="checkbox"
                  checked={accountingVerified}
                  onChange={(e) => {
                    setAccountingVerified(e.target.checked);
                    if (!e.target.checked) setProductionEnabled(false);
                  }}
                />
                <label htmlFor="acct-verified" className="font-bold text-blue-950">
                  I confirm that GST / Non-GST accounting rules have been verified with our Chartered Accountant.
                </label>
              </div>
              <div className="flex items-center gap-2">
                <input
                  id="prod-enabled"
                  type="checkbox"
                  disabled={!accountingVerified}
                  checked={productionEnabled}
                  onChange={(e) => setProductionEnabled(e.target.checked)}
                />
                <label htmlFor="prod-enabled" className={`font-bold ${accountingVerified ? "text-emerald-800" : "text-slate-400"}`}>
                  Enable Verified Official Receipt Issuance (Requires verified transaction reference &amp; payment date)
                </label>
              </div>
            </div>

            <button
              type="submit"
              disabled={savingConfig}
              className="px-6 py-2.5 rounded-xl bg-navy-900 hover:bg-navy-800 text-white font-bold shadow-sm"
            >
              {savingConfig ? "Saving..." : "Save Verification & Settings"}
            </button>
          </form>
        </div>
      )}

      {/* STUDENT INSTALLMENT HISTORY MODAL */}
      {selectedHistory && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-2xl max-w-2xl w-full max-h-[85vh] overflow-y-auto p-6 shadow-2xl space-y-4 text-xs">
            <div className="flex items-center justify-between border-b pb-3">
              <div>
                <h3 className="text-base font-bold text-navy-900">
                  {selectedHistory.student.student_name} ({selectedHistory.student.ia_admission_number})
                </h3>
                <p className="text-slate-500">
                  Parent: {selectedHistory.student.parent_name} • {selectedHistory.student.class_board}
                </p>
              </div>
              <button onClick={() => setSelectedHistory(null)}><X className="h-5 w-5 text-slate-400" /></button>
            </div>
            <div className="grid grid-cols-3 gap-3">
              <div className="p-3 rounded-lg bg-slate-50 border">
                <span className="text-slate-500">Agreed Fee</span>
                <p className="font-bold text-navy-900 text-sm">{formatCurrency(selectedHistory.student.total_agreed_fee)}</p>
              </div>
              <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200">
                <span className="text-emerald-700">Total Paid</span>
                <p className="font-bold text-emerald-800 text-sm">{formatCurrency(selectedHistory.student.total_paid_amount)}</p>
              </div>
              <div className="p-3 rounded-lg bg-amber-50 border border-amber-200">
                <span className="text-amber-700">Remaining</span>
                <p className="font-bold text-amber-800 text-sm">{formatCurrency(selectedHistory.student.remaining_balance)}</p>
              </div>
            </div>
            <table className="w-full text-left border border-slate-200">
              <thead className="bg-slate-50 font-bold text-slate-600">
                <tr>
                  <th className="p-2 border-b">Inst #</th>
                  <th className="p-2 border-b">Receipt No.</th>
                  <th className="p-2 border-b">Date &amp; Ref</th>
                  <th className="p-2 border-b text-right">Amount</th>
                  <th className="p-2 border-b text-right">PDF</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {selectedHistory.receipts.map((r: any) => (
                  <tr key={r.id}>
                    <td className="p-2 font-bold">#{r.installment_number}</td>
                    <td className="p-2 font-mono">{r.invoice_number}</td>
                    <td className="p-2">{r.payment_date} ({r.transaction_reference})</td>
                    <td className="p-2 text-right font-mono font-bold text-emerald-700">{formatCurrency(r.payment_amount)}</td>
                    <td className="p-2 text-right">
                      <a href={r.pdf_download_url} target="_blank" rel="noreferrer" className="text-blue-600 font-bold hover:underline">
                        Download
                      </a>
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
