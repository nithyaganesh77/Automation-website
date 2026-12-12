"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Clock,
  RefreshCw,
  IndianRupee,
  Download,
  ShieldCheck,
  GraduationCap,
  PieChart as PieChartIcon,
  BarChart3,
  TrendingUp,
  Search,
  Trash2,
} from "lucide-react";
import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  BarChart,
  Bar,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from "recharts";
import { api } from "@/lib/api-client";
import { formatCurrency } from "@/lib/utils";
import { SalesDocument } from "@/types";

const CHART_COLORS = ["#10B981", "#F59E0B", "#3B82F6", "#6366F1", "#EC4899", "#14B8A6"];

function compactInrAxis(val: number): string {
  const n = Number(val || 0);
  if (n >= 100000) return `₹${(n / 100000).toFixed(1)}L`;
  if (n >= 1000) return `₹${(n / 1000).toFixed(0)}k`;
  return `₹${n}`;
}

export default function DashboardPage() {
  const [academyDash, setAcademyDash] = useState<any>(null);
  const [salesDocs, setSalesDocs] = useState<SalesDocument[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Interactive chart controls
  const [pieMode, setPieMode] = useState<"collection" | "program" | "status">("collection");
  const [barMode, setBarMode] = useState<"stacked" | "collected">("stacked");
  const [activePieIndex, setActivePieIndex] = useState<number | null>(null);
  const [tableSearch, setTableSearch] = useState("");

  const fetchDashboardData = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    setError(null);
    try {
      const [acadRes, billingRes] = await Promise.all([
        api.get<any>("/integrations/academy/dashboard?mock_mode=false"),
        api.get<SalesDocument[]>("/billing").catch(() => [] as SalesDocument[]),
      ]);
      setAcademyDash(acadRes);
      setSalesDocs(billingRes || []);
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

  const handleRemovePayment = async (r: any) => {
    if (
      !confirm(
        `Remove payment "${r.invoice_number}" (${formatCurrency(r.payment_amount, "INR")}) for ${r.student_name || r.student_ia_number}? This removes the payment record and PDF permanently.`
      )
    ) {
      return;
    }
    try {
      await api.delete(`/integrations/academy/payments/${r.id}?confirm_delete=true`);
      await fetchDashboardData(false);
    } catch (err: any) {
      alert(err.message || "Failed to remove payment");
    }
  };

  const students: any[] = academyDash?.students || [];
  const acknowledgements: any[] = academyDash?.recent_receipts || [];

  const totalAgreed = Number(academyDash?.total_agreed_fees || 0);
  const totalCollected = Number(academyDash?.total_collected || 0);
  const totalPending = Number(academyDash?.total_outstanding || 0);

  const salesBilled = useMemo(
    () =>
      salesDocs
        .filter((d) => d.document_type === "TAX_INVOICE" || d.document_type === "BILL_OF_SUPPLY")
        .reduce((s, d) => s + Number(d.grand_total || 0), 0),
    [salesDocs]
  );
  const salesCollected = useMemo(
    () =>
      salesDocs
        .filter((d) => d.document_type === "TAX_INVOICE" || d.document_type === "BILL_OF_SUPPLY")
        .reduce((s, d) => s + Number(d.amount_paid || 0), 0),
    [salesDocs]
  );

  const combinedAgreedOrBilled = totalAgreed + salesBilled;
  const combinedCollected = totalCollected + salesCollected;
  const combinedPending = Math.max(0, totalPending + (salesBilled - salesCollected));
  const collectionPct =
    combinedAgreedOrBilled > 0 ? Math.min(100, (combinedCollected / combinedAgreedOrBilled) * 100) : 0;

  // Pie / Donut Dataset
  const pieData = useMemo(() => {
    if (pieMode === "collection") {
      const items = [
        { name: "Collected Amount", value: combinedCollected, color: "#10B981" },
        { name: "Pending Balance", value: combinedPending, color: "#F59E0B" },
      ].filter((x) => x.value > 0);
      return items.length > 0 ? items : [{ name: "No Activity Yet", value: 1, color: "#CBD5E1" }];
    }
    if (pieMode === "status") {
      let paid = 0;
      let partial = 0;
      students.forEach((s) => {
        if (Number(s.remaining_balance || 0) <= 0) paid += 1;
        else partial += 1;
      });
      salesDocs.forEach((d) => {
        if (d.payment_status === "PAID") paid += 1;
        else partial += 1;
      });
      const items = [
        { name: "Fully Paid", value: paid, color: "#10B981" },
        { name: "Partially / Pending", value: partial, color: "#F59E0B" },
      ].filter((x) => x.value > 0);
      return items.length > 0 ? items : [{ name: "No Accounts", value: 1, color: "#CBD5E1" }];
    }
    // Program / Board breakdown by agreed fee / billed amount
    const map = new Map<string, number>();
    students.forEach((s) => {
      const label = s.board || s.class_board || "Academic Fee";
      map.set(label, (map.get(label) || 0) + Number(s.total_agreed_fee || 0));
    });
    if (salesBilled > 0) {
      map.set("GST / Direct Bills", (map.get("GST / Direct Bills") || 0) + salesBilled);
    }
    const items = Array.from(map.entries()).map(([name, value], idx) => ({
      name,
      value,
      color: CHART_COLORS[idx % CHART_COLORS.length],
    }));
    return items.length > 0 ? items : [{ name: "No Programs", value: 1, color: "#CBD5E1" }];
  }, [pieMode, combinedCollected, combinedPending, students, salesDocs, salesBilled]);

  // Account / Student Bar Chart Dataset
  const barData = useMemo(() => {
    const rows = students.slice(0, 12).map((s) => {
      const roll = s.roll_number || s.ia_admission_number || "";
      const firstWord = String(s.student_name || "").split(" ")[0];
      return {
        label: roll ? `${roll} (${firstWord})` : firstWord || "Student",
        fullName: `${s.student_name || "Student"}${roll ? ` · ${roll}` : ""}`,
        collected: Number(s.total_paid_amount || 0),
        pending: Number(s.remaining_balance || 0),
        agreed: Number(s.total_agreed_fee || 0),
      };
    });
    if (rows.length === 0 && salesDocs.length > 0) {
      return salesDocs.slice(0, 10).map((d) => ({
        label: d.party_name.slice(0, 14),
        fullName: `${d.party_name} (${d.document_number})`,
        collected: Number(d.amount_paid || 0),
        pending: Math.max(0, Number(d.grand_total || 0) - Number(d.amount_paid || 0)),
        agreed: Number(d.grand_total || 0),
      }));
    }
    return rows;
  }, [students, salesDocs]);

  // Cumulative Payment Timeline Dataset
  const timelineData = useMemo(() => {
    const events: { ts: number; dateLabel: string; amount: number; ref: string; who: string }[] = [];
    acknowledgements.forEach((r) => {
      const rawDate = r.payment_detection_timestamp || r.payment_date || r.created_at;
      const parsed = rawDate ? Date.parse(String(rawDate).replace(" IST", "+05:30")) || Date.now() : Date.now();
      events.push({
        ts: parsed,
        dateLabel: new Date(parsed).toLocaleDateString("en-IN", { day: "2-digit", month: "short" }),
        amount: Number(r.payment_amount || 0),
        ref: r.invoice_number,
        who: r.student_name || r.student_ia_number || "Student",
      });
    });
    salesDocs
      .filter((d) => Number(d.amount_paid || 0) > 0)
      .forEach((d) => {
        const parsed = Date.parse(d.document_date || d.created_at) || Date.now();
        events.push({
          ts: parsed,
          dateLabel: new Date(parsed).toLocaleDateString("en-IN", { day: "2-digit", month: "short" }),
          amount: Number(d.amount_paid || 0),
          ref: d.document_number,
          who: d.party_name,
        });
      });

    events.sort((a, b) => a.ts - b.ts);
    let running = 0;
    return events.map((ev, i) => {
      running += ev.amount;
      return {
        step: `${ev.dateLabel} #${i + 1}`,
        dateLabel: ev.dateLabel,
        payment: ev.amount,
        cumulative: running,
        label: `${ev.who} (${ev.ref})`,
      };
    });
  }, [acknowledgements, salesDocs]);

  // Academic Year / Category Breakdown
  const yearBreakdown = useMemo(() => {
    const map = new Map<string, { year: string; students: number; collected: number; agreed: number }>();
    students.forEach((s) => {
      const yr = s.academic_year ? `AY ${s.academic_year}` : "Standard";
      const cur = map.get(yr) || { year: yr, students: 0, collected: 0, agreed: 0 };
      cur.students += 1;
      cur.collected += Number(s.total_paid_amount || 0);
      cur.agreed += Number(s.total_agreed_fee || 0);
      map.set(yr, cur);
    });
    return Array.from(map.values());
  }, [students]);

  const filteredAcknowledgements = acknowledgements.filter((r) => {
    const q = tableSearch.trim().toLowerCase();
    if (!q) return true;
    return (
      String(r.student_name || "").toLowerCase().includes(q) ||
      String(r.student_ia_number || "").toLowerCase().includes(q) ||
      String(r.invoice_number || "").toLowerCase().includes(q)
    );
  });

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center h-96 text-slate-400 gap-3">
        <RefreshCw className="h-7 w-7 animate-spin text-blue-600" />
        <p className="text-sm font-medium">Loading live analytics &amp; dashboard...</p>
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

  const pieTotal = pieData.reduce((s, d) => s + Number(d.value || 0), 0);

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Primary KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-5 bg-white rounded-2xl border border-slate-200 shadow-sm flex items-start justify-between">
          <div>
            <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">Active Students</p>
            <p className="text-2xl font-extrabold text-navy-900 mt-1.5">{academyDash.total_students}</p>
            <span className="text-[11px] text-slate-500 mt-1 block">
              {academyDash.receipt_count} payment acknowledgement(s)
            </span>
          </div>
          <div className="p-2.5 rounded-xl bg-blue-50 text-blue-600">
            <GraduationCap className="h-4 w-4" />
          </div>
        </div>

        <div className="p-5 bg-white rounded-2xl border border-slate-200 shadow-sm flex items-start justify-between">
          <div>
            <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">Total Agreed Fees</p>
            <p className="text-2xl font-extrabold text-navy-900 mt-1.5">
              {formatCurrency(combinedAgreedOrBilled, "INR")}
            </p>
            <span className="text-[11px] text-slate-400 mt-1 block">
              Avg: {students.length > 0 ? formatCurrency(totalAgreed / students.length, "INR") : "₹0.00"} / student
            </span>
          </div>
          <div className="p-2.5 rounded-xl bg-slate-100 text-slate-700">
            <IndianRupee className="h-4 w-4" />
          </div>
        </div>

        <div className="p-5 bg-white rounded-2xl border border-emerald-200 shadow-sm">
          <div className="flex items-start justify-between">
            <div>
              <p className="text-[11px] font-semibold text-emerald-700 uppercase tracking-wider">Total Collected</p>
              <p className="text-2xl font-extrabold text-emerald-700 mt-1.5">
                {formatCurrency(combinedCollected, "INR")}
              </p>
            </div>
            <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-emerald-100 text-emerald-800">
              {collectionPct.toFixed(1)}%
            </span>
          </div>
          <div className="w-full h-1.5 bg-emerald-100 rounded-full overflow-hidden mt-3">
            <div
              className="h-full bg-emerald-500 rounded-full transition-all duration-500"
              style={{ width: `${Math.max(4, collectionPct)}%` }}
            />
          </div>
        </div>

        <div className="p-5 bg-white rounded-2xl border border-amber-200 shadow-sm flex items-start justify-between">
          <div>
            <p className="text-[11px] font-semibold text-amber-700 uppercase tracking-wider">Pending Balance</p>
            <p className="text-2xl font-extrabold text-amber-700 mt-1.5">
              {formatCurrency(combinedPending, "INR")}
            </p>
            <span className="text-[11px] text-amber-600 mt-1 block">
              {(100 - collectionPct).toFixed(1)}% remaining to collect
            </span>
          </div>
          <div className="p-2.5 rounded-xl bg-amber-50 text-amber-600">
            <Clock className="h-4 w-4" />
          </div>
        </div>
      </div>

      {/* Interactive Analytics Row 1: Donut / Pie Chart + Student/Account Comparison Bar Chart */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Interactive Donut / Pie Chart Card */}
        <div className="p-5 bg-white rounded-2xl border border-slate-200 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <div className="p-2 rounded-lg bg-emerald-50 text-emerald-600">
                <PieChartIcon className="h-4 w-4" />
              </div>
              <div>
                <h2 className="text-sm font-bold text-navy-900">Collection &amp; Portfolio Mix</h2>
                <p className="text-[11px] text-slate-400">Hover or click slices to inspect exact breakdown</p>
              </div>
            </div>

            <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-lg text-[11px] font-semibold">
              {[
                { id: "collection", label: "Paid vs Pending" },
                { id: "program", label: "Program / Board" },
                { id: "status", label: "Status" },
              ].map((m) => (
                <button
                  key={m.id}
                  onClick={() => {
                    setPieMode(m.id as any);
                    setActivePieIndex(null);
                  }}
                  className={`px-2.5 py-1 rounded-md transition-all ${
                    pieMode === m.id ? "bg-white text-navy-900 shadow-xs" : "text-slate-600 hover:text-navy-900"
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-5 items-center gap-4">
            <div className="sm:col-span-3 h-64 relative">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={pieData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={58}
                    outerRadius={88}
                    paddingAngle={3}
                    onMouseEnter={(_, index) => setActivePieIndex(index)}
                    onMouseLeave={() => setActivePieIndex(null)}
                  >
                    {pieData.map((entry, idx) => (
                      <Cell
                        key={`slice-${entry.name}`}
                        fill={entry.color}
                        stroke={activePieIndex === idx ? "#0F172A" : "#FFFFFF"}
                        strokeWidth={activePieIndex === idx ? 2 : 1.5}
                      />
                    ))}
                  </Pie>
                  <Tooltip
                    formatter={(val: any, name: any) =>
                      pieMode === "status"
                        ? [`${val} account(s)`, name]
                        : [formatCurrency(Number(val), "INR"), name]
                    }
                    contentStyle={{
                      borderRadius: "10px",
                      border: "1px solid #E2E8F0",
                      fontSize: "12px",
                      boxShadow: "0 4px 12px rgba(15, 23, 42, 0.08)",
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
              <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
                <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  {pieMode === "collection" ? "Collected" : pieMode === "status" ? "Accounts" : "Programs"}
                </span>
                <span className="text-lg font-extrabold text-navy-900">
                  {pieMode === "collection"
                    ? `${collectionPct.toFixed(1)}%`
                    : pieMode === "status"
                    ? `${students.length + salesDocs.length}`
                    : `${pieData.length}`}
                </span>
              </div>
            </div>

            <div className="sm:col-span-2 space-y-2.5 text-xs">
              {pieData.map((entry, idx) => {
                const share = pieTotal > 0 ? (entry.value / pieTotal) * 100 : 0;
                return (
                  <div
                    key={entry.name}
                    onMouseEnter={() => setActivePieIndex(idx)}
                    onMouseLeave={() => setActivePieIndex(null)}
                    className={`p-2.5 rounded-xl border transition-all cursor-pointer ${
                      activePieIndex === idx ? "border-slate-400 bg-slate-50 shadow-xs" : "border-slate-100 bg-slate-50/50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="flex items-center gap-2 font-semibold text-slate-800 truncate">
                        <span className="h-2.5 w-2.5 rounded-full shrink-0" style={{ backgroundColor: entry.color }} />
                        <span className="truncate">{entry.name}</span>
                      </span>
                      <span className="text-[11px] font-bold text-slate-500">{share.toFixed(1)}%</span>
                    </div>
                    <p className="font-mono font-bold text-navy-900 mt-1 pl-4.5">
                      {pieMode === "status" ? `${entry.value} account(s)` : formatCurrency(entry.value, "INR")}
                    </p>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* Interactive Account Fee Comparison Bar Chart Card */}
        <div className="p-5 bg-white rounded-2xl border border-slate-200 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <div className="p-2 rounded-lg bg-blue-50 text-blue-600">
                <BarChart3 className="h-4 w-4" />
              </div>
              <div>
                <h2 className="text-sm font-bold text-navy-900">Student &amp; Account Fee Comparison</h2>
                <p className="text-[11px] text-slate-400">Collected vs. pending balance across active accounts</p>
              </div>
            </div>

            <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-lg text-[11px] font-semibold">
              {[
                { id: "stacked", label: "Paid vs Pending" },
                { id: "collected", label: "Collected Only" },
              ].map((m) => (
                <button
                  key={m.id}
                  onClick={() => setBarMode(m.id as any)}
                  className={`px-2.5 py-1 rounded-md transition-all ${
                    barMode === m.id ? "bg-white text-navy-900 shadow-xs" : "text-slate-600 hover:text-navy-900"
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
          </div>

          <div className="h-64">
            {barData.length === 0 ? (
              <div className="h-full flex items-center justify-center text-xs text-slate-400">
                No account records available yet to plot.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={barData} margin={{ top: 10, right: 12, left: 0, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#475569" }} axisLine={false} tickLine={false} />
                  <YAxis
                    tickFormatter={compactInrAxis}
                    tick={{ fontSize: 11, fill: "#64748B" }}
                    axisLine={false}
                    tickLine={false}
                    width={58}
                  />
                  <Tooltip
                    formatter={(val: any, name: any) => [formatCurrency(Number(val), "INR"), name]}
                    labelFormatter={(_, payload) => payload?.[0]?.payload?.fullName || ""}
                    contentStyle={{
                      borderRadius: "10px",
                      border: "1px solid #E2E8F0",
                      fontSize: "12px",
                      boxShadow: "0 4px 12px rgba(15, 23, 42, 0.08)",
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: "11px" }} />
                  <Bar
                    dataKey="collected"
                    name="Collected"
                    stackId={barMode === "stacked" ? "fee" : undefined}
                    fill="#10B981"
                    radius={barMode === "collected" ? [6, 6, 0, 0] : [0, 0, 0, 0]}
                    maxBarSize={48}
                  />
                  {barMode === "stacked" && (
                    <Bar
                      dataKey="pending"
                      name="Pending Balance"
                      stackId="fee"
                      fill="#F59E0B"
                      radius={[6, 6, 0, 0]}
                      maxBarSize={48}
                    />
                  )}
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>

      {/* Interactive Analytics Row 2: Collection Trajectory Area Chart + Academic Year Summary */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 p-5 bg-white rounded-2xl border border-slate-200 shadow-sm space-y-4">
          <div className="flex items-center gap-2">
            <div className="p-2 rounded-lg bg-indigo-50 text-indigo-600">
              <TrendingUp className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-navy-900">Cumulative Collection Trajectory</h2>
              <p className="text-[11px] text-slate-400">Chronological cash inflow and cumulative growth across verified payments</p>
            </div>
          </div>

          <div className="h-56">
            {timelineData.length === 0 ? (
              <div className="h-full flex items-center justify-center text-xs text-slate-400">
                Payment timeline will appear once payments are recorded.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={timelineData} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
                  <defs>
                    <linearGradient id="collectedGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#10B981" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#10B981" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
                  <XAxis dataKey="step" tick={{ fontSize: 11, fill: "#475569" }} axisLine={false} tickLine={false} />
                  <YAxis
                    tickFormatter={compactInrAxis}
                    tick={{ fontSize: 11, fill: "#64748B" }}
                    axisLine={false}
                    tickLine={false}
                    width={58}
                  />
                  <Tooltip
                    formatter={(val: any, name: any) => [formatCurrency(Number(val), "INR"), name]}
                    labelFormatter={(_, payload) => payload?.[0]?.payload?.label || ""}
                    contentStyle={{
                      borderRadius: "10px",
                      border: "1px solid #E2E8F0",
                      fontSize: "12px",
                      boxShadow: "0 4px 12px rgba(15, 23, 42, 0.08)",
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: "11px" }} />
                  <Area
                    type="monotone"
                    dataKey="cumulative"
                    name="Cumulative Collected"
                    stroke="#10B981"
                    strokeWidth={2.5}
                    fillOpacity={1}
                    fill="url(#collectedGrad)"
                  />
                  <Area
                    type="monotone"
                    dataKey="payment"
                    name="Individual Payment"
                    stroke="#3B82F6"
                    strokeWidth={2}
                    fillOpacity={0.08}
                    fill="#3B82F6"
                  />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="p-5 bg-white rounded-2xl border border-slate-200 shadow-sm space-y-4">
          <div>
            <h2 className="text-sm font-bold text-navy-900">Academic Year &amp; Collection Health</h2>
            <p className="text-[11px] text-slate-400">Progress across cohorts and live accounts</p>
          </div>

          <div className="space-y-3">
            {yearBreakdown.length === 0 ? (
              <p className="text-xs text-slate-400 py-6 text-center">No cohort breakdown available.</p>
            ) : (
              yearBreakdown.map((yb) => {
                const pct = yb.agreed > 0 ? Math.min(100, (yb.collected / yb.agreed) * 100) : 0;
                return (
                  <div key={yb.year} className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 space-y-2 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-navy-900">{yb.year}</span>
                      <span className="px-2 py-0.5 rounded bg-blue-50 text-blue-700 font-semibold text-[11px]">
                        {yb.students} student(s)
                      </span>
                    </div>
                    <div className="flex items-center justify-between font-mono text-[11px]">
                      <span className="text-emerald-700 font-bold">Paid: {formatCurrency(yb.collected, "INR")}</span>
                      <span className="text-slate-500">Agreed: {formatCurrency(yb.agreed, "INR")}</span>
                    </div>
                    <div className="w-full h-1.5 bg-slate-200 rounded-full overflow-hidden">
                      <div className="h-full bg-blue-600 rounded-full" style={{ width: `${Math.max(4, pct)}%` }} />
                    </div>
                  </div>
                );
              })
            )}

            {salesDocs.length > 0 && (
              <div className="p-3.5 rounded-xl bg-emerald-50/60 border border-emerald-200/80 text-xs flex items-center justify-between">
                <div>
                  <span className="font-bold text-emerald-900 block">Direct GST / Sales Bills</span>
                  <span className="text-[11px] text-emerald-700">{salesDocs.length} document(s)</span>
                </div>
                <span className="font-mono font-bold text-emerald-800">{formatCurrency(salesBilled, "INR")}</span>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Production Payment Acknowledgements Table */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-bold text-navy-900">Recent Payment Acknowledgements</h2>
            <p className="text-xs text-slate-400">
              Verified cumulative fee_paid updates with instant authenticated PDF downloads
            </p>
          </div>
          <div className="flex items-center gap-3">
            <div className="relative">
              <Search className="h-3.5 w-3.5 text-slate-400 absolute left-2.5 top-2.5" />
              <input
                type="text"
                value={tableSearch}
                onChange={(e) => setTableSearch(e.target.value)}
                placeholder="Search student or #..."
                className="border border-slate-200 rounded-lg pl-8 pr-3 py-1.5 text-xs focus:outline-none focus:border-blue-500"
              />
            </div>
            <Link href="/billing" className="text-xs font-semibold text-blue-600 hover:underline whitespace-nowrap">
              Open Billing →
            </Link>
          </div>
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
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredAcknowledgements.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-10 text-center text-slate-400">
                    No matching payment acknowledgements recorded yet.
                  </td>
                </tr>
              ) : (
                filteredAcknowledgements.map((r: any) => {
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
                        <div className="inline-flex items-center justify-end gap-1.5">
                          <a
                            href={r.pdf_download_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-navy-900 hover:bg-navy-800 text-white text-[11px] font-semibold"
                          >
                            <Download className="h-3 w-3" /> PDF
                          </a>
                          <button
                            onClick={() => handleRemovePayment(r)}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 text-[11px] font-semibold"
                            title="Remove Payment"
                          >
                            <Trash2 className="h-3 w-3" /> Remove
                          </button>
                        </div>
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
