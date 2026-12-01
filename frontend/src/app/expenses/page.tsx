"use client";

import { useEffect, useState } from "react";
import {
  Wallet,
  Plus,
  Search,
  RefreshCw,
  Trash2,
  X,
  IndianRupee,
  ShieldCheck,
  CreditCard,
} from "lucide-react";
import { api } from "@/lib/api-client";
import { formatCurrency } from "@/lib/utils";
import { BusinessExpense } from "@/types";

const CATEGORIES = [
  "ALL",
  "RENT",
  "UTILITIES",
  "SALARIES",
  "TRAVEL",
  "OFFICE_SUPPLIES",
  "FREIGHT",
  "MARKETING",
  "MAINTENANCE",
  "RAW_MATERIAL",
  "OTHER",
];

export default function ExpensesPage() {
  const [expenses, setExpenses] = useState<BusinessExpense[]>([]);
  const [category, setCategory] = useState("ALL");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [createOpen, setCreateOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  // Form
  const [title, setTitle] = useState("");
  const [expCategory, setExpCategory] = useState("OFFICE_SUPPLIES");
  const [vendorName, setVendorName] = useState("");
  const [vendorGstin, setVendorGstin] = useState("");
  const [expenseDate, setExpenseDate] = useState(new Date().toISOString().slice(0, 10));
  const [amount, setAmount] = useState(0);
  const [isGstEligible, setIsGstEligible] = useState(false);
  const [gstRate, setGstRate] = useState(18);
  const [paymentMode, setPaymentMode] = useState("UPI");
  const [referenceNo, setReferenceNo] = useState("");

  const fetchExpenses = async () => {
    setLoading(true);
    try {
      const qs = new URLSearchParams();
      if (category !== "ALL") qs.set("category", category);
      if (search) qs.set("search", search);
      const data = await api.get<BusinessExpense[]>(`/expenses${qs.toString() ? `?${qs.toString()}` : ""}`);
      setExpenses(data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchExpenses();
  }, [category, search]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await api.post("/expenses", {
        title,
        category: expCategory,
        vendor_name: vendorName || null,
        vendor_gstin: vendorGstin || null,
        expense_date: expenseDate,
        amount: Number(amount),
        gst_rate: isGstEligible ? Number(gstRate) : 0,
        is_gst_eligible: isGstEligible,
        payment_mode: paymentMode,
        reference_no: referenceNo || null,
      });
      setCreateOpen(false);
      setTitle("");
      setVendorName("");
      setVendorGstin("");
      setAmount(0);
      setReferenceNo("");
      await fetchExpenses();
    } catch (err: any) {
      alert(err.message || "Failed to save expense");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm("Delete this expense record?")) return;
    try {
      await api.delete(`/expenses/${id}`);
      await fetchExpenses();
    } catch (err: any) {
      alert(err.message || "Delete failed");
    }
  };

  const totalSpend = expenses.reduce((s, e) => s + Number(e.total_amount), 0);
  const totalItc = expenses.filter((e) => e.is_gst_eligible).reduce((s, e) => s + Number(e.gst_amount), 0);
  const digitalSpend = expenses.filter((e) => e.payment_mode !== "CASH").reduce((s, e) => s + Number(e.total_amount), 0);

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-5">
        <div>
          <h1 className="text-2xl font-bold text-navy-900 tracking-tight">Business Expenses & Cashbook</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Track daily GST and non-GST operating expenses, claim Input Tax Credit (ITC), and monitor Cash vs UPI spend.
          </p>
        </div>
        <button
          onClick={() => setCreateOpen(true)}
          className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 text-white text-xs font-bold shadow-md"
        >
          <Plus className="h-4 w-4" />
          Record Expense
        </button>
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="p-5 bg-white rounded-2xl border border-slate-200/90 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs font-semibold text-slate-500 uppercase">Total Expenses</p>
            <p className="text-2xl font-bold text-navy-900 mt-1">{formatCurrency(totalSpend)}</p>
          </div>
          <div className="p-3 rounded-xl bg-rose-50 text-rose-600"><IndianRupee className="h-5 w-5" /></div>
        </div>
        <div className="p-5 bg-white rounded-2xl border border-slate-200/90 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs font-semibold text-slate-500 uppercase">Claimable GST Credit (ITC)</p>
            <p className="text-2xl font-bold text-emerald-700 mt-1">{formatCurrency(totalItc)}</p>
          </div>
          <div className="p-3 rounded-xl bg-emerald-50 text-emerald-600"><ShieldCheck className="h-5 w-5" /></div>
        </div>
        <div className="p-5 bg-white rounded-2xl border border-slate-200/90 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs font-semibold text-slate-500 uppercase">UPI / Bank / Card Spend</p>
            <p className="text-2xl font-bold text-blue-700 mt-1">{formatCurrency(digitalSpend)}</p>
          </div>
          <div className="p-3 rounded-xl bg-blue-50 text-blue-600"><CreditCard className="h-5 w-5" /></div>
        </div>
      </div>

      {/* Category Pills & Search */}
      <div className="bg-white p-4 rounded-2xl border border-slate-200/80 shadow-sm space-y-3">
        <div className="flex flex-wrap gap-1.5">
          {CATEGORIES.map((c) => (
            <button
              key={c}
              onClick={() => setCategory(c)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold ${
                category === c ? "bg-navy-900 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"
              }`}
            >
              {c.replace(/_/g, " ")}
            </button>
          ))}
        </div>
        <div className="relative max-w-sm">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search expenses or vendor..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full bg-slate-50 border border-slate-200 rounded-lg pl-9 pr-4 py-2 text-xs focus:outline-none focus:border-blue-500"
          />
        </div>
      </div>

      {/* Expenses Table */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold uppercase text-[11px]">
                <th className="py-3 px-4">Date</th>
                <th className="py-3 px-4">Expense & Vendor</th>
                <th className="py-3 px-4">Category</th>
                <th className="py-3 px-4">Mode</th>
                <th className="py-3 px-4 text-right">GST (ITC)</th>
                <th className="py-3 px-4 text-right">Total Paid</th>
                <th className="py-3 px-4 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-slate-400">
                    <RefreshCw className="h-6 w-6 animate-spin mx-auto text-blue-600 mb-2" />
                    Loading cashbook...
                  </td>
                </tr>
              ) : expenses.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-slate-400">
                    <Wallet className="h-8 w-8 mx-auto text-slate-300 mb-2" />
                    No expenses recorded yet.
                  </td>
                </tr>
              ) : (
                expenses.map((e) => (
                  <tr key={e.id} className="hover:bg-slate-50/70">
                    <td className="py-3.5 px-4 text-slate-600">{e.expense_date}</td>
                    <td className="py-3.5 px-4">
                      <p className="font-bold text-slate-900">{e.title}</p>
                      <p className="text-[11px] text-slate-500">
                        {e.vendor_name || "Direct Expense"} {e.vendor_gstin ? `• ${e.vendor_gstin}` : ""}
                      </p>
                    </td>
                    <td className="py-3.5 px-4">
                      <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 text-[10px] font-bold">
                        {e.category.replace(/_/g, " ")}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-slate-600">{e.payment_mode}</td>
                    <td className="py-3.5 px-4 text-right font-mono">
                      {e.is_gst_eligible ? (
                        <span className="text-emerald-700 font-semibold">{formatCurrency(e.gst_amount)}</span>
                      ) : (
                        <span className="text-slate-400">Non-GST</span>
                      )}
                    </td>
                    <td className="py-3.5 px-4 text-right font-mono font-bold text-navy-900">
                      {formatCurrency(e.total_amount)}
                    </td>
                    <td className="py-3.5 px-4 text-right">
                      <button onClick={() => handleDelete(e.id)} className="p-1.5 text-slate-400 hover:text-rose-600">
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* CREATE EXPENSE MODAL */}
      {createOpen && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4 text-xs">
            <div className="flex items-center justify-between border-b pb-3">
              <h2 className="text-base font-bold text-navy-900">Record Business Expense</h2>
              <button onClick={() => setCreateOpen(false)}><X className="h-4 w-4 text-slate-400" /></button>
            </div>
            <form onSubmit={handleCreate} className="space-y-3">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Expense Description *</label>
                <input type="text" required placeholder="e.g. Office Electricity Bill" value={title} onChange={(e) => setTitle(e.target.value)} className="w-full border border-slate-300 rounded-lg px-3 py-2" />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Category</label>
                  <select value={expCategory} onChange={(e) => setExpCategory(e.target.value)} className="w-full border border-slate-300 rounded-lg px-3 py-2 bg-slate-50">
                    {CATEGORIES.filter((c) => c !== "ALL").map((c) => (
                      <option key={c} value={c}>{c.replace(/_/g, " ")}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Date *</label>
                  <input type="date" required value={expenseDate} onChange={(e) => setExpenseDate(e.target.value)} className="w-full border border-slate-300 rounded-lg px-3 py-2" />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Base Amount (₹) *</label>
                  <input type="number" required min="0.01" step="0.01" value={amount} onChange={(e) => setAmount(Number(e.target.value))} className="w-full border border-slate-300 rounded-lg px-3 py-2 font-mono" />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Payment Mode</label>
                  <select value={paymentMode} onChange={(e) => setPaymentMode(e.target.value)} className="w-full border border-slate-300 rounded-lg px-3 py-2 bg-slate-50">
                    <option value="UPI">UPI</option>
                    <option value="CASH">Cash</option>
                    <option value="BANK_TRANSFER">Bank Transfer</option>
                    <option value="CARD">Card</option>
                  </select>
                </div>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 space-y-2">
                <div className="flex items-center gap-2">
                  <input id="gst-itc" type="checkbox" checked={isGstEligible} onChange={(e) => setIsGstEligible(e.target.checked)} />
                  <label htmlFor="gst-itc" className="font-semibold text-slate-700">GST Bill (Claim Input Tax Credit)</label>
                </div>
                {isGstEligible && (
                  <div className="grid grid-cols-2 gap-2">
                    <select value={gstRate} onChange={(e) => setGstRate(Number(e.target.value))} className="border border-slate-300 rounded px-2 py-1.5 bg-white">
                      <option value={5}>5% GST</option>
                      <option value={12}>12% GST</option>
                      <option value={18}>18% GST</option>
                      <option value={28}>28% GST</option>
                    </select>
                    <input type="text" placeholder="Vendor GSTIN" maxLength={15} value={vendorGstin} onChange={(e) => setVendorGstin(e.target.value.toUpperCase())} className="border border-slate-300 rounded px-2 py-1.5 bg-white font-mono" />
                  </div>
                )}
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Vendor / Payee</label>
                  <input type="text" value={vendorName} onChange={(e) => setVendorName(e.target.value)} className="w-full border border-slate-300 rounded-lg px-3 py-2" />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Bill / Ref No.</label>
                  <input type="text" value={referenceNo} onChange={(e) => setReferenceNo(e.target.value)} className="w-full border border-slate-300 rounded-lg px-3 py-2" />
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-3">
                <button type="button" onClick={() => setCreateOpen(false)} className="px-4 py-2 rounded-lg border">Cancel</button>
                <button type="submit" disabled={submitting} className="px-5 py-2 rounded-lg bg-blue-600 text-white font-bold">
                  {submitting ? "Saving..." : "Save Expense"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
