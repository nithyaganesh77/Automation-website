"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  FileText,
  Clock,
  CopyCheck,
  RefreshCw,
  IndianRupee,
  Plug,
  BarChart3,
  UploadCloud,
  Download,
  ShieldCheck,
  AlertTriangle,
  Users,
  GraduationCap,
} from "lucide-react";
import { api } from "@/lib/api-client";
import { formatCurrency } from "@/lib/utils";
import { DashboardMetrics } from "@/types";

export default function DashboardPage() {
  const [academyDash, setAcademyDash] = useState<any>(null);
  const [academyCfg, setAcademyCfg] = useState<any>(null);
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [lastSynced, setLastSynced] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  const fetchDashboardData = useCallback(async (silent = false) => {
    if (!silent) {
      setLoading(true);
    } else {
      setRefreshing(true);
    }
    setError(null);
    try {
      const [acadRes, cfgRes, repRes] = await Promise.all([
        api.get<any>("/integrations/academy/dashboard?mock_mode=false"),
        api.get<any>("/integrations/academy/config"),
        api.get<DashboardMetrics>("/reports/dashboard"),
      ]);
      setAcademyDash(acadRes);
      setAcademyCfg(cfgRes);
      setMetrics(repRes);
      setLastSynced(new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }));
    } catch (err: any) {
      if (!silent) {
        setError(err.message || "Failed to load production dashboard");
      }
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    fetchDashboardData(false);
    const intervalId = setInterval(() => {
      fetchDashboardData(true);
    }, 15000);
    return () => clearInterval(intervalId);
  }, [fetchDashboardData]);

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center h-96 text-slate-400 gap-3">
        <RefreshCw className="h-7 w-7 animate-spin text-blue-600" />
        <p className="text-sm font-medium">Loading live production dashboard...</p>
      </div>
    );
  }

  if (error || !academyDash) {
    return (
      <div className="p-6 bg-rose-50 border border-rose-200 rounded-xl text-rose-700 max-w-xl mx-auto mt-8">
        <p className="font-semibold text-sm">Could not load production dashboard</p>
        <p className="text-xs mt-1">{error}</p>
        <button
          onClick={() => fetchDashboardData(false)}
          className="mt-3 px-4 py-2 rounded-lg bg-rose-600 text-white text-xs font-semibold hover:bg-rose-700"
        >
          Retry
        </button>
      </div>
    );
  }

  const students = academyDash.students || [];
  const acknowledgements = academyDash.recent_receipts || [];
  const excludedCount = Number(academyDash.excluded_synthetic_students || 0);

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Header & Live Sync Indicator */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-slate-200">
        <div>
          <h1 className="text-2xl font-bold text-navy-900 tracking-tight">Production Overview</h1>
          <p className="text-xs text-slate-500 mt-0.5 flex flex-wrap items-center gap-2">
            <span>Real-time payment acknowledgements synced from Intellekt Academy Admissions.</span>
            <span className="inline-flex items-center gap-1.5 text-emerald-700 font-semibold bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded-full">
              <span className={`h-1.5 w-1.5 rounded-full bg-emerald-500 ${refreshing ? "animate-ping" : "animate-pulse"}`} />
              Auto-refresh 15s {lastSynced ? `· Synced ${lastSynced}` : ""}
            </span>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            onClick={() => fetchDashboardData(true)}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors"
          >
            <RefreshCw className={`h-3.5 w-3.5 text-slate-500 ${refreshing ? "animate-spin" : ""}`} />
            <span>Refresh Now</span>
          </button>
          <Link
            href="/integrations"
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 bg-white text-slate-800 hover:bg-slate-50 text-xs font-semibold transition-colors"
          >
            <Plug className="h-3.5 w-3.5 text-blue-600" />
            <span>Academy Console</span>
          </Link>
          <Link
            href="/upload"
            className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold shadow-sm transition-colors"
          >
            <UploadCloud className="h-3.5 w-3.5" />
            <span>Upload Document</span>
          </Link>
        </div>
      </div>

      {/* Production Authorization Boundary Banner */}
      {academyCfg && (
        <div className="p-3.5 rounded-xl bg-white border border-slate-200 shadow-xs text-xs flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full font-bold ${
              academyCfg.production_acknowledgements_enabled ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"
            }`}>
              <ShieldCheck className="h-3.5 w-3.5" />
              Payment Acknowledgements: {academyCfg.production_acknowledgements_enabled ? "Live Production Active (IA-ACK)" : "Paused"}
            </span>
            <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full font-bold ${
              academyCfg.production_invoicing_enabled ? "bg-blue-100 text-blue-800" : "bg-slate-100 text-slate-700"
            }`}>
              <AlertTriangle className="h-3.5 w-3.5" />
              Official Tax Invoices &amp; Accounting Receipts: {academyCfg.production_invoicing_enabled ? "Enabled" : "Disabled Until Approved"}
            </span>
          </div>
          {excludedCount > 0 && (
            <span className="text-[11px] font-medium text-slate-500">
              {excludedCount} legacy synthetic/test records excluded from live totals
            </span>
          )}
        </div>
      )}

      {/* Primary KPIs: Genuine Production Payment Acknowledgements */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm flex items-start justify-between">
          <div>
            <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">Active Students</p>
            <p className="text-2xl font-bold text-navy-900 mt-1.5">{academyDash.total_students}</p>
            <span className="text-[11px] text-slate-500 mt-1 block">
              {academyDash.receipt_count} payment acknowledgement(s)
            </span>
          </div>
          <div className="p-2.5 rounded-lg bg-blue-50 text-blue-600">
            <GraduationCap className="h-4 w-4" />
          </div>
        </div>

        <div className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm flex items-start justify-between">
          <div>
            <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">Total Agreed Fees</p>
            <p className="text-2xl font-bold text-navy-900 mt-1.5">
              {formatCurrency(academyDash.total_agreed_fees, "INR")}
            </p>
            <span className="text-[11px] text-slate-400 mt-1 block">Production student accounts</span>
          </div>
          <div className="p-2.5 rounded-lg bg-slate-100 text-slate-700">
            <IndianRupee className="h-4 w-4" />
          </div>
        </div>

        <div className="p-5 bg-white rounded-xl border border-emerald-200 shadow-sm flex items-start justify-between">
          <div>
            <p className="text-[11px] font-semibold text-emerald-700 uppercase tracking-wider">Total Collected</p>
            <p className="text-2xl font-bold text-emerald-700 mt-1.5">
              {formatCurrency(academyDash.total_collected, "INR")}
            </p>
            <span className="text-[11px] text-emerald-600 mt-1 block">Cumulative observed paid</span>
          </div>
          <div className="p-2.5 rounded-lg bg-emerald-50 text-emerald-600">
            <ShieldCheck className="h-4 w-4" />
          </div>
        </div>

        <div className="p-5 bg-white rounded-xl border border-amber-200 shadow-sm flex items-start justify-between">
          <div>
            <p className="text-[11px] font-semibold text-amber-700 uppercase tracking-wider">Pending Balance</p>
            <p className="text-2xl font-bold text-amber-700 mt-1.5">
              {formatCurrency(academyDash.total_outstanding, "INR")}
            </p>
            <span className="text-[11px] text-amber-600 mt-1 block">Remaining across active accounts</span>
          </div>
          <div className="p-2.5 rounded-lg bg-amber-50 text-amber-600">
            <Clock className="h-4 w-4" />
          </div>
        </div>
      </div>

      {/* Recent Production Payment Acknowledgements Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-bold text-navy-900">Production Payment Acknowledgements</h2>
            <p className="text-xs text-slate-400">
              Non-double-counted cumulative fee_paid updates (distinct from official tax invoices &amp; accounting receipts)
            </p>
          </div>
          <Link href="/integrations" className="text-xs font-semibold text-blue-600 hover:underline">
            View Full Student Accounts →
          </Link>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="bg-slate-50 border-b text-slate-500 uppercase text-[11px]">
                <th className="py-3 px-4">Student &amp; Admission No.</th>
                <th className="py-3 px-4">Acknowledgement No.</th>
                <th className="py-3 px-4">Academic Year</th>
                <th className="py-3 px-4 text-right">Newly Detected</th>
                <th className="py-3 px-4 text-right">Cumulative Paid</th>
                <th className="py-3 px-4 text-right">Remaining</th>
                <th className="py-3 px-4">Status &amp; Timestamp</th>
                <th className="py-3 px-4 text-right">PDF</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {acknowledgements.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-10 text-center text-slate-400">
                    No genuine production payment acknowledgements recorded yet.
                  </td>
                </tr>
              ) : (
                acknowledgements.map((r: any) => {
                  const isPaid = Number(r.remaining_balance_snapshot) <= 0;
                  return (
                    <tr key={r.id} className="hover:bg-slate-50/80">
                      <td className="py-3 px-4">
                        <div className="font-bold text-navy-900">{r.student_name || "Student"}</div>
                        <div className="text-[11px] font-mono text-slate-500">{r.student_ia_number || "—"}</div>
                      </td>
                      <td className="py-3 px-4">
                        <div className="font-mono font-bold text-navy-900">{r.invoice_number}</div>
                        <span className="inline-block text-[10px] font-semibold px-1.5 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200 mt-0.5">
                          {r.document_type === "PAYMENT_ACKNOWLEDGEMENT" ? "Payment Acknowledgement" : r.document_type}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-slate-600">{r.academic_year || "—"}</td>
                      <td className="py-3 px-4 text-right font-mono font-bold text-emerald-700">
                        {formatCurrency(r.payment_amount, "INR")}
                      </td>
                      <td className="py-3 px-4 text-right font-mono font-semibold text-slate-800">
                        {formatCurrency(r.total_paid_snapshot, "INR")}
                      </td>
                      <td className="py-3 px-4 text-right font-mono font-bold text-amber-700">
                        {formatCurrency(r.remaining_balance_snapshot, "INR")}
                      </td>
                      <td className="py-3 px-4">
                        <span className={`inline-block text-[10px] font-bold px-2 py-0.5 rounded-full ${
                          isPaid ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"
                        }`}>
                          {isPaid ? "Fully Paid" : "Partially Paid"}
                        </span>
                        <div className="text-[11px] text-slate-400 mt-0.5">
                          {r.payment_detection_timestamp || r.payment_date || new Date(r.created_at).toLocaleString()}
                        </div>
                      </td>
                      <td className="py-3 px-4 text-right">
                        <a
                          href={r.pdf_download_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-navy-900 hover:bg-navy-800 text-white text-[11px] font-semibold"
                        >
                          <Download className="h-3 w-3" /> PDF
                        </a>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Separated Section: Official Uploaded Invoices & Workspace Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-navy-900">Official Uploaded Bills &amp; Invoices</h2>
              <p className="text-xs text-slate-400">Separate from Intellekt Academy payment acknowledgements</p>
            </div>
            <Link href="/documents" className="text-xs font-semibold text-blue-600 hover:underline">
              Open Vault →
            </Link>
          </div>
          <div className="grid grid-cols-3 gap-3 pt-1">
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <p className="text-[10px] font-semibold text-slate-500 uppercase">Uploaded Docs</p>
              <p className="text-lg font-bold text-navy-900 mt-0.5">{metrics?.total_documents ?? 0}</p>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <p className="text-[10px] font-semibold text-slate-500 uppercase">Pending Review</p>
              <p className="text-lg font-bold text-amber-600 mt-0.5">{metrics?.pending_approvals ?? 0}</p>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <p className="text-[10px] font-semibold text-slate-500 uppercase">Invoice Total</p>
              <p className="text-lg font-bold text-navy-900 mt-0.5">{formatCurrency(metrics?.total_invoice_value ?? 0, "INR")}</p>
            </div>
          </div>
          <div className="grid grid-cols-3 gap-2 pt-1 text-xs">
            <Link href="/users" className="p-2.5 rounded-lg border border-slate-200 hover:border-blue-300 flex items-center gap-2 font-semibold text-slate-700">
              <Users className="h-3.5 w-3.5 text-blue-600" /> Admin Users
            </Link>
            <Link href="/reports" className="p-2.5 rounded-lg border border-slate-200 hover:border-blue-300 flex items-center gap-2 font-semibold text-slate-700">
              <BarChart3 className="h-3.5 w-3.5 text-emerald-600" /> Reports
            </Link>
            <Link href="/documents" className="p-2.5 rounded-lg border border-slate-200 hover:border-blue-300 flex items-center gap-2 font-semibold text-slate-700">
              <CopyCheck className="h-3.5 w-3.5 text-indigo-600" /> Vault ({students.length} Live)
            </Link>
          </div>
        </div>

        <div className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h2 className="text-sm font-bold text-navy-900">Recent Audit Activity</h2>
              <p className="text-xs text-slate-400">Latest system and integration events</p>
            </div>
            <Link href="/settings" className="text-xs font-semibold text-blue-600 hover:underline">
              Settings
            </Link>
          </div>
          <div className="divide-y divide-slate-100 max-h-48 overflow-y-auto">
            {!metrics || metrics.recent_activity.length === 0 ? (
              <p className="py-6 text-center text-xs text-slate-400">No recent audit events.</p>
            ) : (
              metrics.recent_activity.map((act) => (
                <div key={act.id} className="py-2 flex items-center justify-between text-xs">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <FileText className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                    <span className="font-semibold text-slate-800 truncate">{act.action}</span>
                  </div>
                  <span className="text-slate-400 font-mono text-[10px] shrink-0 ml-2">{act.timestamp}</span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
