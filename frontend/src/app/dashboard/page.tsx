"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Clock,
  RefreshCw,
  IndianRupee,
  Download,
  FileText,
  PieChart as PieChartIcon,
  BarChart3,
  TrendingUp,
  Search,
  Trash2,
  Receipt,
  CheckCircle2,
  ArrowUpRight,
  Eye,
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
import { BusinessExpense, DocumentListResponse, DocumentSummary, SalesDocument } from "@/types";

const CHART_COLORS = ["#10B981", "#6366F1", "#F59E0B", "#3B82F6", "#EC4899", "#14B8A6"];

function compactInrAxis(val: number): string {
  const n = Number(val || 0);
  if (n >= 100000) return `₹${(n / 100000).toFixed(1)}L`;
  if (n >= 1000) return `₹${(n / 1000).toFixed(0)}k`;
  return `₹${n}`;
}

interface UnifiedActivityRow {
  id: string;
  kind: "DOCUMENT" | "SALES" | "EXPENSE" | "FEE_PAYMENT";
  title: string;
  subtitle: string;
  reference: string;
  badgeLabel: string;
  badgeClass: string;
  amount: number;
  secondaryAmountLabel?: string;
  statusLabel: string;
  statusClass: string;
  dateStr: string;
  sortTs: number;
  href?: string;
  pdfUrl?: string;
  rawReceipt?: any;
}

export default function DashboardPage() {
  const [academyDash, setAcademyDash] = useState<any>(null);
  const [salesDocs, setSalesDocs] = useState<SalesDocument[]>([]);
  const [expenses, setExpenses] = useState<BusinessExpense[]>([]);
  const [recentDocs, setRecentDocs] = useState<DocumentSummary[]>([]);
  const [totalDocsCount, setTotalDocsCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Interactive chart controls
  const [pieMode, setPieMode] = useState<"mix" | "source" | "status">("mix");
  const [barMode, setBarMode] = useState<"accounts" | "monthly">("accounts");
  const [activePieIndex, setActivePieIndex] = useState<number | null>(null);
  const [tableSearch, setTableSearch] = useState("");

  const fetchDashboardData = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    setError(null);
    try {
      const [docsRes, billingRes, expRes, acadRes] = await Promise.all([
        api.get<DocumentListResponse>("/documents?page=1&page_size=50").catch(() => ({
          items: [],
          total: 0,
          page: 1,
          page_size: 50,
          total_pages: 1,
        })),
        api.get<SalesDocument[]>("/billing").catch(() => [] as SalesDocument[]),
        api.get<BusinessExpense[]>("/expenses").catch(() => [] as BusinessExpense[]),
        api.get<any>("/integrations/academy/dashboard?mock_mode=false").catch(() => null),
      ]);
      setRecentDocs(docsRes?.items || []);
      setTotalDocsCount(docsRes?.total || 0);
      setSalesDocs(billingRes || []);
      setExpenses(expRes || []);
      setAcademyDash(acadRes);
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

  // Optional Fee Acknowledgement data (only contributes if org actually uses it)
  const feeAccounts: any[] = academyDash?.students || [];
  const feeReceipts: any[] = academyDash?.recent_receipts || [];
  const hasFeeActivity = feeAccounts.length > 0 || feeReceipts.length > 0;
  const feeCollected = Number(academyDash?.total_collected || 0);
  const feePending = Number(academyDash?.total_outstanding || 0);

  // Track documents already mirrored into SalesDocument / BusinessExpense via [DOC:<id>]
  const linkedDocIds = useMemo(() => {
    const ids = new Set<string>();
    const re = /\[DOC:([^\]]+)\]/;
    salesDocs.forEach((d) => {
      const m = d.notes?.match(re);
      if (m?.[1]) ids.add(m[1]);
    });
    expenses.forEach((e) => {
      const m = e.notes?.match(re);
      if (m?.[1]) ids.add(m[1]);
    });
    return ids;
  }, [salesDocs, expenses]);

  // Legacy already-approved uploaded invoices (approved before Sales/Expense routing existed)
  const legacyApprovedSales = useMemo(
    () =>
      recentDocs.filter(
        (d) =>
          d.status === "APPROVED" &&
          !linkedDocIds.has(d.id) &&
          Number(d.grand_total || 0) > 0 &&
          d.document_type.toLowerCase() === "sales invoice"
      ),
    [recentDocs, linkedDocIds]
  );
  const legacyApprovedExpenses = useMemo(
    () =>
      recentDocs.filter(
        (d) =>
          d.status === "APPROVED" &&
          !linkedDocIds.has(d.id) &&
          Number(d.grand_total || 0) > 0 &&
          d.document_type.toLowerCase() !== "sales invoice"
      ),
    [recentDocs, linkedDocIds]
  );

  // Sales Bills (TAX_INVOICE / BILL_OF_SUPPLY + legacy approved Sales Invoices)
  const salesBills = useMemo(
    () => salesDocs.filter((d) => d.document_type === "TAX_INVOICE" || d.document_type === "BILL_OF_SUPPLY"),
    [salesDocs]
  );
  const salesBillCount = salesBills.length + legacyApprovedSales.length;
  const salesTotalBilled = useMemo(
    () =>
      salesBills.reduce((s, d) => s + Number(d.grand_total || 0), 0) +
      legacyApprovedSales.reduce((s, d) => s + Number(d.grand_total || 0), 0),
    [salesBills, legacyApprovedSales]
  );
  const salesAmountPaid = useMemo(
    () =>
      salesBills.reduce((s, d) => s + Number(d.amount_paid || 0), 0) +
      legacyApprovedSales.reduce((s, d) => s + Number(d.grand_total || 0), 0),
    [salesBills, legacyApprovedSales]
  );
  const salesPending = Math.max(0, salesTotalBilled - salesAmountPaid);
  const salesGst = useMemo(
    () =>
      salesBills.reduce((s, d) => s + Number(d.total_tax || 0), 0) +
      legacyApprovedSales.reduce((s, d) => s + Number(d.total_tax || 0), 0),
    [salesBills, legacyApprovedSales]
  );

  // Expense Bills (BusinessExpense + legacy approved Expense/Purchase Invoices)
  const expenseBillCount = expenses.length + legacyApprovedExpenses.length;
  const totalExpenses = useMemo(
    () =>
      expenses.reduce((s, e) => s + Number(e.total_amount || 0), 0) +
      legacyApprovedExpenses.reduce((s, d) => s + Number(d.grand_total || 0), 0),
    [expenses, legacyApprovedExpenses]
  );
  const expenseGst = useMemo(
    () =>
      expenses.reduce((s, e) => s + Number(e.gst_amount || 0), 0) +
      legacyApprovedExpenses.reduce((s, d) => s + Number(d.total_tax || 0), 0),
    [expenses, legacyApprovedExpenses]
  );

  // Uploaded documents awaiting review / approved
  const pendingReviewDocs = useMemo(
    () => recentDocs.filter((d) => d.status === "NEEDS_REVIEW"),
    [recentDocs]
  );
  const approvedDocsCount = useMemo(
    () => recentDocs.filter((d) => d.status === "APPROVED").length,
    [recentDocs]
  );

  // Totals across universal business profile
  const combinedSalesIncome = salesTotalBilled + feeCollected;
  const combinedCollected = salesAmountPaid + feeCollected;
  const combinedPending = Math.max(0, salesPending + feePending);
  const combinedVolume = combinedSalesIncome + totalExpenses + combinedPending;
  const collectionPct =
    salesTotalBilled + feeCollected + feePending > 0
      ? Math.min(100, (combinedCollected / (salesTotalBilled + feeCollected + feePending)) * 100)
      : 0;

  const totalRecordCount =
    totalDocsCount +
    salesDocs.filter((d) => !(d.notes && d.notes.includes("[DOC:"))).length +
    expenses.filter((e) => !(e.notes && e.notes.includes("[DOC:"))).length +
    feeReceipts.length;

  // Pie / Donut Dataset (zero-value safe — no ₹1.00 dummy!)
  const { pieData, pieHasRealData } = useMemo(() => {
    if (pieMode === "mix") {
      const items = [
        { name: "Sales & Income", value: combinedSalesIncome, color: "#10B981" },
        { name: "Expense Bills", value: totalExpenses, color: "#6366F1" },
        { name: "Pending Balance", value: combinedPending, color: "#F59E0B" },
      ].filter((x) => x.value > 0);
      return { pieData: items, pieHasRealData: items.length > 0 };
    }
    if (pieMode === "source") {
      const uploadedPendingValue = recentDocs
        .filter((d) => d.status === "NEEDS_REVIEW")
        .reduce((s, d) => s + Number(d.grand_total || 0), 0);
      const items = [
        { name: "Sales Bills", value: salesTotalBilled, color: "#10B981" },
        { name: "Expense Bills", value: totalExpenses, color: "#6366F1" },
        { name: "Pending Review Docs", value: uploadedPendingValue, color: "#3B82F6" },
        { name: "Fee Payments", value: feeCollected, color: "#14B8A6" },
      ].filter((x) => x.value > 0);
      return { pieData: items, pieHasRealData: items.length > 0 };
    }
    // Status counts across documents + billing + expenses + fees
    let completed = 0;
    let pending = 0;
    let attention = 0;
    recentDocs.forEach((d) => {
      if (d.status === "APPROVED") completed += 1;
      else if (d.status === "NEEDS_REVIEW" || d.status === "PROCESSING") pending += 1;
      else if (d.status === "REJECTED" || d.status === "FAILED") attention += 1;
    });
    salesBills.forEach((d) => {
      if (d.payment_status === "PAID") completed += 1;
      else pending += 1;
    });
    expenses.forEach(() => {
      completed += 1;
    });
    feeAccounts.forEach((a) => {
      if (Number(a.remaining_balance || 0) <= 0) completed += 1;
      else pending += 1;
    });
    const items = [
      { name: "Approved / Paid", value: completed, color: "#10B981" },
      { name: "Pending / Open", value: pending, color: "#F59E0B" },
      { name: "Rejected / Failed", value: attention, color: "#EF4444" },
    ].filter((x) => x.value > 0);
    return { pieData: items, pieHasRealData: items.length > 0 };
  }, [pieMode, combinedSalesIncome, totalExpenses, combinedPending, salesTotalBilled, feeCollected, recentDocs, salesBills, expenses, feeAccounts]);

  // Bar Chart Dataset
  const barData = useMemo(() => {
    if (barMode === "monthly") {
      const months = new Map<string, { label: string; fullName: string; sales: number; expenses: number; sortKey: string }>();
      const ensure = (rawDate: string) => {
        const d = rawDate ? String(rawDate).slice(0, 7) : new Date().toISOString().slice(0, 7);
        if (!months.has(d)) {
          const parsed = new Date(`${d}-01T00:00:00`);
          const label = Number.isNaN(parsed.getTime())
            ? d
            : parsed.toLocaleDateString("en-IN", { month: "short", year: "2-digit" });
          months.set(d, { label, fullName: label, sales: 0, expenses: 0, sortKey: d });
        }
        return months.get(d)!;
      };
      salesBills.forEach((s) => {
        ensure(s.document_date || s.created_at).sales += Number(s.grand_total || 0);
      });
      legacyApprovedSales.forEach((d) => {
        ensure(d.invoice_date || d.created_at).sales += Number(d.grand_total || 0);
      });
      expenses.forEach((e) => {
        ensure(e.expense_date || e.created_at).expenses += Number(e.total_amount || 0);
      });
      legacyApprovedExpenses.forEach((d) => {
        ensure(d.invoice_date || d.created_at).expenses += Number(d.grand_total || 0);
      });
      feeReceipts.forEach((r) => {
        ensure(r.payment_date || r.payment_detection_timestamp || r.created_at).sales += Number(r.payment_amount || 0);
      });
      return Array.from(months.values()).sort((a, b) => a.sortKey.localeCompare(b.sortKey));
    }

    // By Party / Vendor / Account
    const rows: { label: string; fullName: string; sales: number; expenses: number; pending: number }[] = [];
    salesBills.forEach((d) => {
      rows.push({
        label: d.party_name.slice(0, 14),
        fullName: `${d.party_name} (${d.document_number})`,
        sales: Number(d.amount_paid || 0),
        expenses: 0,
        pending: Math.max(0, Number(d.grand_total || 0) - Number(d.amount_paid || 0)),
      });
    });
    legacyApprovedSales.forEach((d) => {
      const name = d.customer_name || d.supplier_name || d.file_name;
      rows.push({
        label: name.slice(0, 14),
        fullName: `${name} (${d.invoice_number || "Approved Sales"})`,
        sales: Number(d.grand_total || 0),
        expenses: 0,
        pending: 0,
      });
    });
    expenses.forEach((e) => {
      const name = e.vendor_name || e.title;
      rows.push({
        label: name.slice(0, 14),
        fullName: `${name} (${e.reference_no || "Expense"})`,
        sales: 0,
        expenses: Number(e.total_amount || 0),
        pending: 0,
      });
    });
    legacyApprovedExpenses.forEach((d) => {
      const name = d.supplier_name || d.file_name;
      rows.push({
        label: name.slice(0, 14),
        fullName: `${name} (${d.invoice_number || "Approved Expense"})`,
        sales: 0,
        expenses: Number(d.grand_total || 0),
        pending: 0,
      });
    });
    recentDocs
      .filter((d) => d.status === "NEEDS_REVIEW" && Number(d.grand_total || 0) > 0)
      .forEach((d) => {
        const name = d.supplier_name || d.file_name;
        rows.push({
          label: name.slice(0, 14),
          fullName: `${name} (Pending Review)`,
          sales: 0,
          expenses: 0,
          pending: Number(d.grand_total || 0),
        });
      });
    if (rows.length === 0 && feeAccounts.length > 0) {
      feeAccounts.slice(0, 10).forEach((s) => {
        const roll = s.roll_number || s.ia_admission_number || "";
        const firstWord = String(s.student_name || "").split(" ")[0];
        rows.push({
          label: roll ? `${roll} (${firstWord})` : firstWord || "Account",
          fullName: `${s.student_name || "Account"}${roll ? ` · ${roll}` : ""}`,
          sales: Number(s.total_paid_amount || 0),
          expenses: 0,
          pending: Number(s.remaining_balance || 0),
        });
      });
    }
    return rows.slice(0, 10);
  }, [barMode, salesBills, expenses, legacyApprovedSales, legacyApprovedExpenses, feeReceipts, recentDocs, feeAccounts]);

  // Trajectory Area Chart Dataset
  const timelineData = useMemo(() => {
    const events: { ts: number; dateLabel: string; income: number; expense: number; label: string }[] = [];
    salesBills.forEach((d) => {
      const ts = Date.parse(d.document_date || d.created_at) || Date.now();
      events.push({
        ts,
        dateLabel: new Date(ts).toLocaleDateString("en-IN", { day: "2-digit", month: "short" }),
        income: Number(d.grand_total || 0),
        expense: 0,
        label: `Sales: ${d.party_name} (${d.document_number})`,
      });
    });
    legacyApprovedSales.forEach((d) => {
      const ts = Date.parse(d.invoice_date || d.created_at) || Date.now();
      events.push({
        ts,
        dateLabel: new Date(ts).toLocaleDateString("en-IN", { day: "2-digit", month: "short" }),
        income: Number(d.grand_total || 0),
        expense: 0,
        label: `Sales: ${d.customer_name || d.supplier_name || d.file_name} (${d.invoice_number || "Bill"})`,
      });
    });
    expenses.forEach((e) => {
      const ts = Date.parse(e.expense_date || e.created_at) || Date.now();
      events.push({
        ts,
        dateLabel: new Date(ts).toLocaleDateString("en-IN", { day: "2-digit", month: "short" }),
        income: 0,
        expense: Number(e.total_amount || 0),
        label: `Expense: ${e.vendor_name || e.title}`,
      });
    });
    legacyApprovedExpenses.forEach((d) => {
      const ts = Date.parse(d.invoice_date || d.created_at) || Date.now();
      events.push({
        ts,
        dateLabel: new Date(ts).toLocaleDateString("en-IN", { day: "2-digit", month: "short" }),
        income: 0,
        expense: Number(d.grand_total || 0),
        label: `Expense: ${d.supplier_name || d.file_name} (${d.invoice_number || "Bill"})`,
      });
    });
    feeReceipts.forEach((r) => {
      const rawDate = r.payment_detection_timestamp || r.payment_date || r.created_at;
      const ts = rawDate ? Date.parse(String(rawDate).replace(" IST", "+05:30")) || Date.now() : Date.now();
      events.push({
        ts,
        dateLabel: new Date(ts).toLocaleDateString("en-IN", { day: "2-digit", month: "short" }),
        income: Number(r.payment_amount || 0),
        expense: 0,
        label: `Payment: ${r.student_name || r.student_ia_number} (${r.invoice_number})`,
      });
    });

    events.sort((a, b) => a.ts - b.ts);
    let cumIncome = 0;
    let cumExpense = 0;
    return events.map((ev, i) => {
      cumIncome += ev.income;
      cumExpense += ev.expense;
      return {
        step: `${ev.dateLabel} #${i + 1}`,
        salesCumulative: cumIncome,
        expenseCumulative: cumExpense,
        label: ev.label,
      };
    });
  }, [salesBills, expenses, legacyApprovedSales, legacyApprovedExpenses, feeReceipts]);

  // Unified Bottom Activity Table
  const unifiedRows = useMemo<UnifiedActivityRow[]>(() => {
    const list: UnifiedActivityRow[] = [];

    recentDocs.forEach((d) => {
      const isSales = d.document_type.toLowerCase() === "sales invoice";
      const isExp = d.document_type.toLowerCase() === "expense bill";
      const ts = Date.parse(d.created_at) || 0;
      list.push({
        id: `doc-${d.id}`,
        kind: "DOCUMENT",
        title: d.supplier_name || d.file_name,
        subtitle: d.file_name,
        reference: d.invoice_number || `${d.id.slice(0, 8)}...`,
        badgeLabel: isSales ? "Sales Bill" : isExp ? "Expense Bill" : d.document_type || "Uploaded Doc",
        badgeClass: isSales
          ? "bg-emerald-50 text-emerald-700 border-emerald-200"
          : isExp
          ? "bg-indigo-50 text-indigo-700 border-indigo-200"
          : "bg-blue-50 text-blue-700 border-blue-200",
        amount: Number(d.grand_total || 0),
        statusLabel: d.status.replace("_", " "),
        statusClass:
          d.status === "APPROVED"
            ? "bg-emerald-100 text-emerald-800"
            : d.status === "NEEDS_REVIEW"
            ? "bg-amber-100 text-amber-800"
            : d.status === "REJECTED" || d.status === "FAILED"
            ? "bg-rose-100 text-rose-800"
            : "bg-slate-100 text-slate-700",
        dateStr: d.created_at ? new Date(d.created_at).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "—",
        sortTs: ts,
        href: `/documents/view?id=${d.id}`,
      });
    });

    salesBills
      .filter((s) => !(s.notes && s.notes.includes("[DOC:")))
      .forEach((s) => {
        const ts = Date.parse(s.created_at || s.document_date) || 0;
        list.push({
          id: `sales-${s.id}`,
          kind: "SALES",
          title: s.party_name,
          subtitle: s.party_gstin || "Sales Billing",
          reference: s.document_number,
          badgeLabel: s.document_type === "TAX_INVOICE" ? "GST Sales Invoice" : "Bill of Supply",
          badgeClass: "bg-emerald-50 text-emerald-700 border-emerald-200",
          amount: Number(s.grand_total || 0),
          secondaryAmountLabel: `Paid: ${formatCurrency(s.amount_paid, "INR")}`,
          statusLabel: s.payment_status,
          statusClass:
            s.payment_status === "PAID"
              ? "bg-emerald-100 text-emerald-800"
              : s.payment_status === "PARTIAL"
              ? "bg-amber-100 text-amber-800"
              : "bg-rose-100 text-rose-800",
          dateStr: s.document_date || "—",
          sortTs: ts,
          href: "/billing?tab=TAX_INVOICE",
        });
      });

    expenses
      .filter((e) => !(e.notes && e.notes.includes("[DOC:")))
      .forEach((e) => {
        const ts = Date.parse(e.created_at || e.expense_date) || 0;
        list.push({
          id: `exp-${e.id}`,
          kind: "EXPENSE",
          title: e.vendor_name || e.title,
          subtitle: e.category.replace(/_/g, " "),
          reference: e.reference_no || "Expense",
          badgeLabel: "Expense Bill",
          badgeClass: "bg-indigo-50 text-indigo-700 border-indigo-200",
          amount: Number(e.total_amount || 0),
          secondaryAmountLabel: e.gst_amount > 0 ? `GST: ${formatCurrency(e.gst_amount, "INR")}` : undefined,
          statusLabel: "RECORDED",
          statusClass: "bg-indigo-100 text-indigo-800",
          dateStr: e.expense_date || "—",
          sortTs: ts,
          href: "/billing?tab=EXPENSE_BILLS",
        });
      });

    feeReceipts.forEach((r) => {
      const rawDate = r.payment_detection_timestamp || r.payment_date || r.created_at;
      const ts = rawDate ? Date.parse(String(rawDate).replace(" IST", "+05:30")) || 0 : 0;
      const isPaid = Number(r.remaining_balance_snapshot) <= 0;
      list.push({
        id: `fee-${r.id}`,
        kind: "FEE_PAYMENT",
        title: r.student_name || "Account",
        subtitle: `${r.student_ia_number || ""}${r.academic_year ? ` · AY ${r.academic_year}` : ""}`,
        reference: r.invoice_number,
        badgeLabel: r.document_type === "PAYMENT_ACKNOWLEDGEMENT" ? "Payment Acknowledgement" : r.document_type,
        badgeClass: "bg-teal-50 text-teal-700 border-teal-200",
        amount: Number(r.payment_amount || 0),
        secondaryAmountLabel: `Bal: ${formatCurrency(r.remaining_balance_snapshot, "INR")}`,
        statusLabel: isPaid ? "FULLY PAID" : "PARTIAL",
        statusClass: isPaid ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800",
        dateStr: r.payment_detection_timestamp || r.payment_date || (r.created_at ? new Date(r.created_at).toLocaleDateString("en-IN") : "—"),
        sortTs: ts,
        pdfUrl: r.pdf_download_url,
        rawReceipt: r,
      });
    });

    return list.sort((a, b) => b.sortTs - a.sortTs);
  }, [recentDocs, salesBills, expenses, feeReceipts]);

  const filteredRows = unifiedRows.filter((row) => {
    const q = tableSearch.trim().toLowerCase();
    if (!q) return true;
    return (
      row.title.toLowerCase().includes(q) ||
      row.subtitle.toLowerCase().includes(q) ||
      row.reference.toLowerCase().includes(q) ||
      row.badgeLabel.toLowerCase().includes(q)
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

  if (error) {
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
      {/* Primary 4 KPIs (Universal for every company & organization) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Link
          href="/documents"
          className="p-5 bg-white rounded-2xl border border-slate-200 shadow-sm hover:border-blue-300 transition-colors flex items-start justify-between"
        >
          <div>
            <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">Documents &amp; Bills</p>
            <p className="text-2xl font-extrabold text-navy-900 mt-1.5">{totalRecordCount}</p>
            <span className="text-[11px] text-slate-500 mt-1 block">
              {approvedDocsCount} approved · {pendingReviewDocs.length} pending review
            </span>
          </div>
          <div className="p-2.5 rounded-xl bg-blue-50 text-blue-600">
            <FileText className="h-4 w-4" />
          </div>
        </Link>

        <Link
          href="/billing?tab=TAX_INVOICE"
          className="p-5 bg-white rounded-2xl border border-emerald-200 shadow-sm hover:border-emerald-300 transition-colors"
        >
          <div className="flex items-start justify-between">
            <div>
              <p className="text-[11px] font-semibold text-emerald-700 uppercase tracking-wider">Sales &amp; Collections</p>
              <p className="text-2xl font-extrabold text-emerald-700 mt-1.5">
                {formatCurrency(combinedSalesIncome, "INR")}
              </p>
            </div>
            <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-emerald-100 text-emerald-800">
              {collectionPct.toFixed(1)}%
            </span>
          </div>
          <div className="w-full h-1.5 bg-emerald-100 rounded-full overflow-hidden mt-3">
            <div
              className="h-full bg-emerald-500 rounded-full transition-all duration-500"
              style={{ width: `${combinedSalesIncome > 0 ? Math.max(4, collectionPct) : 0}%` }}
            />
          </div>
        </Link>

        <Link
          href="/billing?tab=EXPENSE_BILLS"
          className="p-5 bg-white rounded-2xl border border-indigo-200 shadow-sm hover:border-indigo-300 transition-colors flex items-start justify-between"
        >
          <div>
            <p className="text-[11px] font-semibold text-indigo-700 uppercase tracking-wider">Expenses &amp; Purchases</p>
            <p className="text-2xl font-extrabold text-indigo-900 mt-1.5">
              {formatCurrency(totalExpenses, "INR")}
            </p>
            <span className="text-[11px] text-indigo-600 mt-1 block">
              {expenseBillCount} bill(s) · GST ITC {formatCurrency(expenseGst, "INR")}
            </span>
          </div>
          <div className="p-2.5 rounded-xl bg-indigo-50 text-indigo-600">
            <Receipt className="h-4 w-4" />
          </div>
        </Link>

        <Link
          href={pendingReviewDocs.length > 0 ? "/approvals" : "/billing"}
          className="p-5 bg-white rounded-2xl border border-amber-200 shadow-sm hover:border-amber-300 transition-colors flex items-start justify-between"
        >
          <div>
            <p className="text-[11px] font-semibold text-amber-700 uppercase tracking-wider">Pending Balance</p>
            <p className="text-2xl font-extrabold text-amber-700 mt-1.5">
              {formatCurrency(combinedPending, "INR")}
            </p>
            <span className="text-[11px] text-amber-600 mt-1 block">
              {pendingReviewDocs.length > 0
                ? `${pendingReviewDocs.length} document(s) awaiting approval`
                : combinedPending > 0
                ? "Outstanding receivables to collect"
                : "All caught up"}
            </span>
          </div>
          <div className="p-2.5 rounded-xl bg-amber-50 text-amber-600">
            <Clock className="h-4 w-4" />
          </div>
        </Link>
      </div>

      {/* Interactive Analytics Row 1: Donut / Pie Chart + Account / Monthly Comparison Bar Chart */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="p-5 bg-white rounded-2xl border border-slate-200 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <div className="p-2 rounded-lg bg-emerald-50 text-emerald-600">
                <PieChartIcon className="h-4 w-4" />
              </div>
              <div>
                <h2 className="text-sm font-bold text-navy-900">Financial &amp; Portfolio Mix</h2>
                <p className="text-[11px] text-slate-400">Hover slices to inspect exact breakdown</p>
              </div>
            </div>

            <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-lg text-[11px] font-semibold">
              {[
                { id: "mix", label: "Sales vs Expense" },
                { id: "source", label: "By Source" },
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
                    data={pieHasRealData ? pieData : [{ name: "No Data", value: 1, color: "#E2E8F0" }]}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={58}
                    outerRadius={88}
                    paddingAngle={pieHasRealData ? 3 : 0}
                    onMouseEnter={(_, index) => pieHasRealData && setActivePieIndex(index)}
                    onMouseLeave={() => setActivePieIndex(null)}
                  >
                    {(pieHasRealData ? pieData : [{ name: "No Data", value: 1, color: "#CBD5E1" }]).map((entry, idx) => (
                      <Cell
                        key={`slice-${entry.name}`}
                        fill={entry.color}
                        stroke={activePieIndex === idx ? "#0F172A" : "#FFFFFF"}
                        strokeWidth={activePieIndex === idx ? 2 : 1.5}
                      />
                    ))}
                  </Pie>
                  {pieHasRealData && (
                    <Tooltip
                      formatter={(val: any, name: any) =>
                        pieMode === "status"
                          ? [`${val} record(s)`, name]
                          : [formatCurrency(Number(val), "INR"), name]
                      }
                      contentStyle={{
                        borderRadius: "10px",
                        border: "1px solid #E2E8F0",
                        fontSize: "12px",
                        boxShadow: "0 4px 12px rgba(15, 23, 42, 0.08)",
                      }}
                    />
                  )}
                </PieChart>
              </ResponsiveContainer>
              <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
                <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  {!pieHasRealData ? "No Data" : pieMode === "mix" ? "Sales Share" : pieMode === "status" ? "Records" : "Sources"}
                </span>
                <span className="text-lg font-extrabold text-navy-900">
                  {!pieHasRealData
                    ? "0%"
                    : pieMode === "mix"
                    ? `${combinedVolume > 0 ? ((combinedSalesIncome / combinedVolume) * 100).toFixed(1) : "0.0"}%`
                    : pieMode === "status"
                    ? `${pieTotal}`
                    : `${pieData.length}`}
                </span>
              </div>
            </div>

            <div className="sm:col-span-2 space-y-2.5 text-xs">
              {!pieHasRealData ? (
                <div className="p-3 rounded-xl border border-slate-100 bg-slate-50/60 text-slate-500">
                  <p className="font-semibold text-slate-700">No records yet</p>
                  <p className="text-[11px] mt-1">
                    Upload &amp; approve bills or create a GST invoice to see your live breakdown.
                  </p>
                </div>
              ) : (
                pieData.map((entry, idx) => {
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
                        {pieMode === "status" ? `${entry.value} record(s)` : formatCurrency(entry.value, "INR")}
                      </p>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>

        {/* Interactive Bar Chart Card */}
        <div className="p-5 bg-white rounded-2xl border border-slate-200 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <div className="p-2 rounded-lg bg-blue-50 text-blue-600">
                <BarChart3 className="h-4 w-4" />
              </div>
              <div>
                <h2 className="text-sm font-bold text-navy-900">Bills &amp; Accounts Comparison</h2>
                <p className="text-[11px] text-slate-400">Sales, expenses &amp; pending balances side by side</p>
              </div>
            </div>

            <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-lg text-[11px] font-semibold">
              {[
                { id: "accounts", label: "By Account / Vendor" },
                { id: "monthly", label: "Monthly" },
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
                No bills or account records available yet to plot.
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
                    cursor={{ fill: "rgba(59, 130, 246, 0.08)" }}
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
                  <Bar dataKey="sales" name="Sales / Collected" fill="#10B981" radius={[6, 6, 0, 0]} maxBarSize={40} />
                  <Bar dataKey="expenses" name="Expense Bills" fill="#6366F1" radius={[6, 6, 0, 0]} maxBarSize={40} />
                  {barMode === "accounts" && (
                    <Bar dataKey="pending" name="Pending / Review" fill="#F59E0B" radius={[6, 6, 0, 0]} maxBarSize={40} />
                  )}
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>

      {/* Interactive Analytics Row 2: Cashflow Trajectory + Workspace Summary */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 p-5 bg-white rounded-2xl border border-slate-200 shadow-sm space-y-4">
          <div className="flex items-center gap-2">
            <div className="p-2 rounded-lg bg-indigo-50 text-indigo-600">
              <TrendingUp className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-navy-900">Cumulative Cashflow &amp; Bill Trajectory</h2>
              <p className="text-[11px] text-slate-400">Growth of Sales / Collections vs. approved Expense Bills over time</p>
            </div>
          </div>

          <div className="h-56">
            {timelineData.length === 0 ? (
              <div className="h-full flex items-center justify-center text-xs text-slate-400">
                Timeline will appear once sales bills, expense bills, or payments are recorded.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={timelineData} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
                  <defs>
                    <linearGradient id="salesGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#10B981" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#10B981" stopOpacity={0.02} />
                    </linearGradient>
                    <linearGradient id="expGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#6366F1" stopOpacity={0.3} />
                      <stop offset="95%" stopColor="#6366F1" stopOpacity={0.02} />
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
                    cursor={{ fill: "rgba(59, 130, 246, 0.08)" }}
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
                    dataKey="salesCumulative"
                    name="Cumulative Sales / Income"
                    stroke="#10B981"
                    strokeWidth={2.5}
                    fillOpacity={1}
                    fill="url(#salesGrad)"
                  />
                  <Area
                    type="monotone"
                    dataKey="expenseCumulative"
                    name="Cumulative Expenses"
                    stroke="#6366F1"
                    strokeWidth={2}
                    fillOpacity={1}
                    fill="url(#expGrad)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="p-5 bg-white rounded-2xl border border-slate-200 shadow-sm space-y-3">
          <div>
            <h2 className="text-sm font-bold text-navy-900">Workspace Summary</h2>
            <p className="text-[11px] text-slate-400">Where approved bills and records live</p>
          </div>

          <Link
            href="/approvals"
            className="p-3 rounded-xl bg-amber-50/70 border border-amber-200/80 flex items-center justify-between text-xs hover:bg-amber-50 transition-colors"
          >
            <div>
              <span className="font-bold text-amber-900 block">Pending Approvals Queue</span>
              <span className="text-[11px] text-amber-700">Classify as Sales or Expense Bill</span>
            </div>
            <span className="font-mono font-extrabold text-amber-900">{pendingReviewDocs.length}</span>
          </Link>

          <Link
            href="/billing?tab=TAX_INVOICE"
            className="p-3 rounded-xl bg-emerald-50/70 border border-emerald-200/80 flex items-center justify-between text-xs hover:bg-emerald-50 transition-colors"
          >
            <div>
              <span className="font-bold text-emerald-900 block">Sales Bills (Revenue)</span>
              <span className="text-[11px] text-emerald-700">{salesBillCount} bill(s) · GST {formatCurrency(salesGst, "INR")}</span>
            </div>
            <span className="font-mono font-bold text-emerald-800">{formatCurrency(salesTotalBilled, "INR")}</span>
          </Link>

          <Link
            href="/billing?tab=EXPENSE_BILLS"
            className="p-3 rounded-xl bg-indigo-50/70 border border-indigo-200/80 flex items-center justify-between text-xs hover:bg-indigo-50 transition-colors"
          >
            <div>
              <span className="font-bold text-indigo-900 block">Expense Bills (Purchases)</span>
              <span className="text-[11px] text-indigo-700">{expenseBillCount} bill(s) · ITC {formatCurrency(expenseGst, "INR")}</span>
            </div>
            <span className="font-mono font-bold text-indigo-800">{formatCurrency(totalExpenses, "INR")}</span>
          </Link>

          {hasFeeActivity && (
            <Link
              href="/billing?tab=PAYMENT_ACKNOWLEDGEMENT"
              className="p-3 rounded-xl bg-teal-50/70 border border-teal-200/80 flex items-center justify-between text-xs hover:bg-teal-50 transition-colors"
            >
              <div>
                <span className="font-bold text-teal-900 block">Fee Acknowledgements</span>
                <span className="text-[11px] text-teal-700">{feeAccounts.length} account(s) · {feeReceipts.length} payment(s)</span>
              </div>
              <span className="font-mono font-bold text-teal-800">{formatCurrency(feeCollected, "INR")}</span>
            </Link>
          )}

          <Link
            href="/reports"
            className="pt-1 text-xs font-semibold text-blue-600 hover:underline inline-flex items-center gap-1"
          >
            Open Financial Reports &amp; Exports <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>

      {/* Unified Activity Table */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-bold text-navy-900">Recent Bills, Approvals &amp; Payments</h2>
            <p className="text-xs text-slate-400">
              Latest uploaded documents, approved Sales &amp; Expense bills, and recorded payments
            </p>
          </div>
          <div className="flex items-center gap-3">
            <div className="relative">
              <Search className="h-3.5 w-3.5 text-slate-400 absolute left-2.5 top-2.5" />
              <input
                type="text"
                value={tableSearch}
                onChange={(e) => setTableSearch(e.target.value)}
                placeholder="Search party, doc # or type..."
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
                <th className="py-3 px-4">Party / Account</th>
                <th className="py-3 px-4">Reference &amp; Type</th>
                <th className="py-3 px-4">Date</th>
                <th className="py-3 px-4 text-right">Amount</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredRows.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-10 text-center text-slate-400">
                    No bills, documents, or payments recorded yet. Upload a document or create a bill to begin.
                  </td>
                </tr>
              ) : (
                filteredRows.slice(0, 20).map((row) => (
                  <tr key={row.id} className="hover:bg-slate-50/80">
                    <td className="py-3 px-4">
                      <div className="font-bold text-navy-900">{row.title}</div>
                      <div className="text-[11px] text-slate-500 truncate max-w-[240px]">{row.subtitle}</div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="font-mono font-bold text-navy-900">{row.reference}</div>
                      <span className={`inline-block text-[10px] font-semibold px-1.5 py-0.5 rounded border mt-0.5 ${row.badgeClass}`}>
                        {row.badgeLabel}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-slate-600 whitespace-nowrap">{row.dateStr}</td>
                    <td className="py-3 px-4 text-right font-mono font-bold text-navy-900">
                      {row.amount > 0 ? formatCurrency(row.amount, "INR") : "—"}
                      {row.secondaryAmountLabel && (
                        <span className="block text-[10px] text-slate-500 font-normal">
                          {row.secondaryAmountLabel}
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      <span className={`inline-block text-[10px] font-bold px-2 py-0.5 rounded-full ${row.statusClass}`}>
                        {row.statusLabel}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-right">
                      <div className="inline-flex items-center justify-end gap-1.5">
                        {row.href && (
                          <Link
                            href={row.href}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-[11px] font-semibold"
                          >
                            {row.statusLabel === "NEEDS REVIEW" ? (
                              <>
                                <CheckCircle2 className="h-3 w-3 text-emerald-600" /> Review
                              </>
                            ) : (
                              <>
                                <Eye className="h-3 w-3" /> View
                              </>
                            )}
                          </Link>
                        )}
                        {row.pdfUrl && (
                          <a
                            href={row.pdfUrl}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-navy-900 hover:bg-navy-800 text-white text-[11px] font-semibold"
                          >
                            <Download className="h-3 w-3" /> PDF
                          </a>
                        )}
                        {row.rawReceipt && (
                          <button
                            onClick={() => handleRemovePayment(row.rawReceipt)}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 text-[11px] font-semibold"
                            title="Remove Payment"
                          >
                            <Trash2 className="h-3 w-3" /> Remove
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
