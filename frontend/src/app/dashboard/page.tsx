"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Clock,
  CopyCheck,
  RefreshCw,
  IndianRupee,
  Plug,
  BarChart3,
  Download,
  ShieldCheck,
  Users,
  GraduationCap,
} from "lucide-react";
import { api } from "@/lib/api-client";
import { formatCurrency } from "@/lib/utils";
import { DashboardMetrics } from "@/types";

export default function DashboardPage() {
  const [academyDash, setAcademyDash] = useState<any>(null);
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchDashboardData = useCallback(async (silent = false) => {
    if (!silent) {
      setLoading(true);
    }
    setError(null);
    try {
      const [acadRes, repRes] = await Promise.all([
        api.get<any>("/integrations/academy/dashboard?mock_mode=false"),
        api.get<DashboardMetrics>("/reports/dashboard"),
      ]);
      setAcademyDash(acadRes);
      setMetrics(repRes);
    } catch (err: any) {
      if (!silent) {
        setError(err.message || "Failed to load dashboard");
      }
    } finally {
      setLoading(false);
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
        <p className="text-sm font-medium">Loading live dashboard...</p>
      </div>
    );
  }

  if (error || !academyDash) {
    return (
      <div className="p-6 bg-rose-50 border border-rose-200 rounded-xl text-rose-700 max-w-xl mx-auto mt-8">
        <p className="font-semibold text-sm">Could not load dashboard</p>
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

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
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
          <Link href="/settings?tab=integrations" className="text-xs font-semibold text-blue-600 hover:underline">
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

      {/* Separated Section: Official Uploaded Bills & Invoices */}
      <div className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-bold text-navy-900">Official Uploaded Bills &amp; Invoices</h2>
            <p className="text-xs text-slate-400">Separate from fee payment acknowledgements</p>
          </div>
          <Link href="/documents" className="text-xs font-semibold text-blue-600 hover:underline">
            Open Vault →
          </Link>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-1">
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
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-1 text-xs">
          <Link href="/settings?tab=users" className="p-2.5 rounded-lg border border-slate-200 hover:border-blue-300 flex items-center gap-2 font-semibold text-slate-700">
            <Users className="h-3.5 w-3.5 text-blue-600" /> Admin Users
          </Link>
          <Link href="/settings?tab=integrations" className="p-2.5 rounded-lg border border-slate-200 hover:border-blue-300 flex items-center gap-2 font-semibold text-slate-700">
            <Plug className="h-3.5 w-3.5 text-blue-600" /> Academy &amp; API
          </Link>
          <Link href="/reports" className="p-2.5 rounded-lg border border-slate-200 hover:border-blue-300 flex items-center gap-2 font-semibold text-slate-700">
            <BarChart3 className="h-3.5 w-3.5 text-emerald-600" /> Reports
          </Link>
          <Link href="/documents" className="p-2.5 rounded-lg border border-slate-200 hover:border-blue-300 flex items-center gap-2 font-semibold text-slate-700">
            <CopyCheck className="h-3.5 w-3.5 text-indigo-600" /> Vault ({students.length} Live)
          </Link>
        </div>
      </div>
    </div>
  );
}
