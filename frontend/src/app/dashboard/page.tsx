"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  FileText,
  Clock,
  CopyCheck,
  TrendingUp,
  ArrowRight,
  RefreshCw,
  IndianRupee,
  Receipt,
  Plug,
  CheckCircle2,
  BarChart3,
  UploadCloud,
} from "lucide-react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  PieChart,
  Pie,
  Cell,
} from "recharts";
import { api } from "@/lib/api-client";
import { formatCurrency } from "@/lib/utils";
import { DashboardMetrics } from "@/types";

const STATUS_COLORS: Record<string, string> = {
  Approved: "#10b981",
  "Needs Review": "#f59e0b",
  Processing: "#3b82f6",
  Completed: "#6366f1",
  Failed: "#ef4444",
  Uploaded: "#64748b",
};

export default function DashboardPage() {
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchDashboardData = async () => {
    setLoading(true);
    setError(null);
    try {
      const dashData = await api.get<DashboardMetrics>("/reports/dashboard");
      setMetrics(dashData);
    } catch (err: any) {
      setError(err.message || "Failed to load workspace overview");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDashboardData();
  }, []);

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center h-96 text-slate-400 gap-3">
        <RefreshCw className="h-7 w-7 animate-spin text-blue-600" />
        <p className="text-sm font-medium">Loading workspace...</p>
      </div>
    );
  }

  if (error || !metrics) {
    return (
      <div className="p-6 bg-rose-50 border border-rose-200 rounded-xl text-rose-700 max-w-xl mx-auto mt-8">
        <p className="font-semibold text-sm">Could not load dashboard metrics</p>
        <p className="text-xs mt-1">{error}</p>
        <button
          onClick={fetchDashboardData}
          className="mt-3 px-4 py-2 rounded-lg bg-rose-600 text-white text-xs font-semibold hover:bg-rose-700"
        >
          Retry
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      {/* Header & Primary Actions */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-slate-200">
        <div>
          <h1 className="text-2xl font-bold text-navy-900 tracking-tight">Overview</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Receipts, invoices, approvals, and API integration status.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            onClick={fetchDashboardData}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors"
          >
            <RefreshCw className="h-3.5 w-3.5 text-slate-500" />
            <span>Refresh</span>
          </button>
          <Link
            href="/billing?new=true"
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 bg-white text-slate-800 hover:bg-slate-50 text-xs font-semibold transition-colors"
          >
            <Receipt className="h-3.5 w-3.5 text-emerald-600" />
            <span>Create Bill</span>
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

      {/* Quick Navigation */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          { label: "Academy & API Keys", sub: "Receipts, balances & keys", href: "/integrations", icon: Plug, accent: "bg-blue-50 text-blue-600" },
          { label: "Documents Vault", sub: "Uploaded bills & OCR", href: "/documents", icon: FileText, accent: "bg-indigo-50 text-indigo-600" },
          { label: "Approval Queue", sub: "Review pending items", href: "/approvals", icon: CheckCircle2, accent: "bg-amber-50 text-amber-600" },
          { label: "Reports & Exports", sub: "Download summaries", href: "/reports", icon: BarChart3, accent: "bg-emerald-50 text-emerald-600" },
        ].map((item) => (
          <Link
            key={item.label}
            href={item.href}
            className="p-4 rounded-xl bg-white border border-slate-200 hover:border-blue-300 shadow-sm transition-all flex items-center gap-3 group"
          >
            <div className={`p-2.5 rounded-lg ${item.accent}`}>
              <item.icon className="h-4 w-4" />
            </div>
            <div className="min-w-0">
              <p className="text-xs font-bold text-navy-900 truncate group-hover:text-blue-600 transition-colors">{item.label}</p>
              <p className="text-[11px] text-slate-500 truncate">{item.sub}</p>
            </div>
          </Link>
        ))}
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm flex items-start justify-between">
          <div>
            <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">Invoice Volume</p>
            <p className="text-2xl font-bold text-navy-900 mt-1.5">
              {formatCurrency(metrics.total_invoice_value, metrics.currency)}
            </p>
            <span className="inline-flex items-center gap-1 text-[11px] text-emerald-600 mt-1">
              <TrendingUp className="h-3 w-3" />
              Verified records
            </span>
          </div>
          <div className="p-2.5 rounded-lg bg-blue-50 text-blue-600">
            <IndianRupee className="h-4 w-4" />
          </div>
        </div>

        <div className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm flex items-start justify-between">
          <div>
            <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">Documents</p>
            <p className="text-2xl font-bold text-navy-900 mt-1.5">{metrics.total_documents}</p>
            <span className="text-[11px] text-slate-400 mt-1 block">
              {metrics.processed_documents} processed
            </span>
          </div>
          <div className="p-2.5 rounded-lg bg-slate-100 text-slate-700">
            <FileText className="h-4 w-4" />
          </div>
        </div>

        <div className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm flex items-start justify-between">
          <div>
            <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">Pending Approvals</p>
            <p className="text-2xl font-bold text-amber-600 mt-1.5">{metrics.pending_approvals}</p>
            <Link href="/approvals" className="text-[11px] text-blue-600 font-semibold hover:underline mt-1 inline-flex items-center gap-1">
              Review <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
          <div className="p-2.5 rounded-lg bg-amber-50 text-amber-600">
            <Clock className="h-4 w-4" />
          </div>
        </div>

        <div className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm flex items-start justify-between">
          <div>
            <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">Duplicates Flagged</p>
            <p className="text-2xl font-bold text-rose-600 mt-1.5">{metrics.duplicate_warnings}</p>
            <span className="text-[11px] text-slate-400 mt-1 block">
              {metrics.failed_documents} failed checks
            </span>
          </div>
          <div className="p-2.5 rounded-lg bg-rose-50 text-rose-600">
            <CopyCheck className="h-4 w-4" />
          </div>
        </div>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 p-5 bg-white rounded-xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-bold text-navy-900">Monthly Volume &amp; Tax Trend</h2>
              <p className="text-xs text-slate-400">Aggregated document totals by month</p>
            </div>
            <div className="flex items-center gap-3 text-xs">
              <span className="flex items-center gap-1.5 text-slate-600">
                <span className="h-2.5 w-2.5 rounded-sm bg-blue-600" />
                Total
              </span>
              <span className="flex items-center gap-1.5 text-slate-600">
                <span className="h-2.5 w-2.5 rounded-sm bg-cyan-500" />
                Tax
              </span>
            </div>
          </div>
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={metrics.monthly_expense_trend} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                <XAxis dataKey="month" tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
                <Tooltip
                  formatter={(val: any) => formatCurrency(val)}
                  contentStyle={{ backgroundColor: "#102A43", borderColor: "#334E68", borderRadius: "8px", color: "#fff", fontSize: "12px" }}
                />
                <Bar dataKey="total" fill="#2563eb" radius={[4, 4, 0, 0]} name="Total Amount" />
                <Bar dataKey="tax" fill="#06b6d4" radius={[4, 4, 0, 0]} name="Tax" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm flex flex-col">
          <h2 className="text-sm font-bold text-navy-900 mb-1">Status Breakdown</h2>
          <p className="text-xs text-slate-400 mb-3">Document workflow states</p>
          <div className="h-44 w-full flex-1">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={metrics.processing_status_distribution}
                  cx="50%"
                  cy="50%"
                  innerRadius={45}
                  outerRadius={70}
                  paddingAngle={4}
                  dataKey="value"
                >
                  {metrics.processing_status_distribution.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={STATUS_COLORS[entry.name] || "#94a3b8"} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{ backgroundColor: "#102A43", borderColor: "#334E68", borderRadius: "8px", color: "#fff", fontSize: "12px" }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="grid grid-cols-2 gap-2 pt-2 border-t border-slate-100 text-xs">
            {metrics.processing_status_distribution.map((item) => (
              <div key={item.name} className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full shrink-0" style={{ backgroundColor: STATUS_COLORS[item.name] || "#94a3b8" }} />
                <span className="text-slate-500 truncate">{item.name}:</span>
                <span className="font-semibold text-slate-800 ml-auto">{item.value}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Recent Activity */}
      <div className="p-5 bg-white rounded-xl border border-slate-200 shadow-sm">
        <div className="flex items-center justify-between mb-3">
          <div>
            <h2 className="text-sm font-bold text-navy-900">Recent Activity</h2>
            <p className="text-xs text-slate-400">Latest workspace and integration events</p>
          </div>
          <Link href="/settings" className="text-xs font-semibold text-blue-600 hover:underline">
            Settings
          </Link>
        </div>

        <div className="divide-y divide-slate-100">
          {metrics.recent_activity.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-400">No recent activity recorded yet.</p>
          ) : (
            metrics.recent_activity.map((act) => (
              <div key={act.id} className="py-2.5 flex items-center justify-between text-xs">
                <div className="flex items-center gap-3">
                  <div className="h-7 w-7 rounded-full bg-slate-100 text-slate-600 flex items-center justify-center font-bold text-[10px]">
                    {act.entity.charAt(0)}
                  </div>
                  <div>
                    <p className="font-semibold text-slate-800">{act.action}</p>
                    <p className="text-slate-400 text-[11px] font-mono">{act.entity}</p>
                  </div>
                </div>
                <span className="text-slate-400 font-mono text-[11px]">{act.timestamp}</span>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
