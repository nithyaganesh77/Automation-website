"use client";

import { useEffect, useState } from "react";
import {
  FileSpreadsheet,
  Download,
  RefreshCw,
  IndianRupee,
  CheckCircle2,
  TrendingUp,
  Scale,
  Calendar,
} from "lucide-react";
import { api } from "@/lib/api-client";
import { formatCurrency } from "@/lib/utils";

export default function GstReturnsPage() {
  const [data, setData] = useState<any>(null);
  const [month, setMonth] = useState("");
  const [activeTab, setActiveTab] = useState<"gstr3b" | "gstr1" | "gstr2b" | "pnl">("gstr3b");
  const [loading, setLoading] = useState(true);

  const fetchSummary = async () => {
    setLoading(true);
    try {
      const url = month ? `/gst/summary?month=${month}` : "/gst/summary";
      const res = await api.get<any>(url);
      setData(res);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchSummary();
  }, [month]);

  const handleDownloadGstr1Json = () => {
    if (!data) return;
    const payload = {
      gstin: data.gstin,
      fp: month ? month.replace("-", "") : "ALL",
      b2b: data.gstr1.b2b_invoices,
      b2cs: { taxable: data.gstr1.b2c_taxable, tax: data.gstr1.b2c_tax },
      hsn: data.gstr1.hsn_summary,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `GSTR1_${data.period}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (loading || !data) {
    return (
      <div className="flex flex-col items-center justify-center h-96 text-slate-400 gap-3">
        <RefreshCw className="h-8 w-8 animate-spin text-blue-600" />
        <p className="text-sm font-medium">Calculating live GSTR-1, GSTR-2B ITC & Profit/Loss...</p>
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-5">
        <div>
          <h1 className="text-2xl font-bold text-navy-900 tracking-tight">GST Return Filing & Profit/Loss</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Filing-ready GSTR-1 (Sales), GSTR-2B (Input Tax Credit), GSTR-3B Net Liability, and Business P&amp;L Statement.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <div className="flex items-center gap-1.5 bg-white border border-slate-200 rounded-xl px-3 py-1.5">
            <Calendar className="h-4 w-4 text-slate-400" />
            <input
              type="month"
              value={month}
              onChange={(e) => setMonth(e.target.value)}
              className="text-xs font-semibold text-slate-700 focus:outline-none"
            />
            {month && (
              <button onClick={() => setMonth("")} className="text-[10px] text-blue-600 font-bold ml-1">
                All
              </button>
            )}
          </div>
          <button
            onClick={handleDownloadGstr1Json}
            className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 text-white text-xs font-bold shadow-md"
          >
            <Download className="h-4 w-4" />
            Export GSTR-1 JSON
          </button>
        </div>
      </div>

      {/* Top GSTR-3B Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <div className="p-5 bg-white rounded-2xl border border-slate-200 shadow-sm">
          <p className="text-xs font-semibold text-slate-500 uppercase">Outward GST (Sales)</p>
          <p className="text-2xl font-extrabold text-navy-900 mt-1">{formatCurrency(data.gstr3b.outward_tax_liability)}</p>
          <p className="text-[11px] text-slate-400 mt-1">{data.gstr1.total_sales_invoices} sales bills</p>
        </div>
        <div className="p-5 bg-white rounded-2xl border border-emerald-200 shadow-sm">
          <p className="text-xs font-semibold text-emerald-700 uppercase">Eligible ITC (Purchases)</p>
          <p className="text-2xl font-extrabold text-emerald-700 mt-1">{formatCurrency(data.gstr3b.input_tax_credit_claimed)}</p>
          <p className="text-[11px] text-emerald-600 mt-1">{data.gstr2b.purchase_bill_count} bills + GST expenses</p>
        </div>
        <div className="p-5 bg-white rounded-2xl border border-blue-200 shadow-sm">
          <p className="text-xs font-semibold text-blue-700 uppercase">Net GST Payable (3B)</p>
          <p className="text-2xl font-extrabold text-blue-700 mt-1">{formatCurrency(data.gstr3b.net_gst_payable)}</p>
          <p className="text-[11px] text-slate-500 mt-1">
            Excess ITC Credit: {formatCurrency(data.gstr3b.excess_itc_carryforward)}
          </p>
        </div>
        <div className="p-5 bg-white rounded-2xl border border-indigo-200 shadow-sm">
          <p className="text-xs font-semibold text-indigo-700 uppercase">Net Business Profit</p>
          <p className={`text-2xl font-extrabold mt-1 ${data.profit_and_loss.net_profit >= 0 ? "text-emerald-700" : "text-rose-700"}`}>
            {formatCurrency(data.profit_and_loss.net_profit)}
          </p>
          <p className="text-[11px] text-slate-500 mt-1">Revenue minus Costs</p>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        {[
          { id: "gstr3b", label: "GSTR-3B Monthly Summary", icon: Scale },
          { id: "gstr1", label: "GSTR-1 (Sales & HSN)", icon: FileSpreadsheet },
          { id: "gstr2b", label: "GSTR-2B (Input Tax Credit)", icon: CheckCircle2 },
          { id: "pnl", label: "Profit & Loss Statement", icon: TrendingUp },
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
            <t.icon className="h-3.5 w-3.5" />
            {t.label}
          </button>
        ))}
      </div>

      {/* TAB: GSTR-3B */}
      {activeTab === "gstr3b" && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-5">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-bold text-navy-900">GSTR-3B Tax Liability Offset Summary</h2>
              <p className="text-xs text-slate-500">GSTIN: <span className="font-mono font-semibold">{data.gstin}</span> • Period: {data.period}</p>
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 text-xs">
            <div className="p-5 rounded-xl bg-slate-50 border border-slate-200 space-y-2.5">
              <h3 className="font-bold text-navy-900 uppercase">3.1 Outward Taxable Supplies (Sales)</h3>
              <div className="flex justify-between"><span>Taxable Value</span><span className="font-mono font-bold">{formatCurrency(data.gstr1.total_taxable_outward)}</span></div>
              <div className="flex justify-between"><span>CGST Collected</span><span className="font-mono">{formatCurrency(data.gstr1.cgst)}</span></div>
              <div className="flex justify-between"><span>SGST Collected</span><span className="font-mono">{formatCurrency(data.gstr1.sgst)}</span></div>
              <div className="flex justify-between"><span>IGST Collected</span><span className="font-mono">{formatCurrency(data.gstr1.igst)}</span></div>
              <div className="flex justify-between pt-2 border-t font-bold text-navy-900"><span>Total Output Tax</span><span className="font-mono">{formatCurrency(data.gstr1.total_outward_tax)}</span></div>
            </div>
            <div className="p-5 rounded-xl bg-emerald-50/50 border border-emerald-200 space-y-2.5">
              <h3 className="font-bold text-emerald-900 uppercase">4. Eligible Input Tax Credit (ITC)</h3>
              <div className="flex justify-between"><span>CGST Credit</span><span className="font-mono">{formatCurrency(data.gstr2b.cgst_itc)}</span></div>
              <div className="flex justify-between"><span>SGST Credit</span><span className="font-mono">{formatCurrency(data.gstr2b.sgst_itc)}</span></div>
              <div className="flex justify-between"><span>IGST Credit</span><span className="font-mono">{formatCurrency(data.gstr2b.igst_itc)}</span></div>
              <div className="flex justify-between"><span>From Business Expenses</span><span className="font-mono">{formatCurrency(data.gstr2b.expense_itc)}</span></div>
              <div className="flex justify-between pt-2 border-t font-bold text-emerald-900"><span>Total Eligible ITC</span><span className="font-mono">{formatCurrency(data.gstr2b.total_itc_available)}</span></div>
            </div>
          </div>
        </div>
      )}

      {/* TAB: GSTR-1 */}
      {activeTab === "gstr1" && (
        <div className="space-y-6">
          <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4">
            <h2 className="text-sm font-bold text-navy-900">B2B Registered Customer Invoices ({data.gstr1.b2b_count})</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-50 border-b text-slate-500 uppercase text-[11px]">
                    <th className="py-2.5 px-3">Invoice No.</th>
                    <th className="py-2.5 px-3">Date</th>
                    <th className="py-2.5 px-3">Customer</th>
                    <th className="py-2.5 px-3">Customer GSTIN</th>
                    <th className="py-2.5 px-3 text-right">Taxable</th>
                    <th className="py-2.5 px-3 text-right">Total GST</th>
                    <th className="py-2.5 px-3 text-right">Invoice Value</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.gstr1.b2b_invoices.length === 0 ? (
                    <tr><td colSpan={7} className="py-8 text-center text-slate-400">No B2B sales invoices found for this period.</td></tr>
                  ) : (
                    data.gstr1.b2b_invoices.map((inv: any, i: number) => (
                      <tr key={i}>
                        <td className="py-2.5 px-3 font-bold">{inv.invoice_number}</td>
                        <td className="py-2.5 px-3">{inv.invoice_date}</td>
                        <td className="py-2.5 px-3">{inv.customer_name}</td>
                        <td className="py-2.5 px-3 font-mono">{inv.customer_gstin}</td>
                        <td className="py-2.5 px-3 text-right font-mono">{formatCurrency(inv.taxable_value)}</td>
                        <td className="py-2.5 px-3 text-right font-mono">{formatCurrency(inv.total_tax)}</td>
                        <td className="py-2.5 px-3 text-right font-mono font-bold">{formatCurrency(inv.invoice_value)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4">
            <h2 className="text-sm font-bold text-navy-900">HSN / SAC Wise Summary (Table 12)</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-50 border-b text-slate-500 uppercase text-[11px]">
                    <th className="py-2.5 px-3">HSN / SAC</th>
                    <th className="py-2.5 px-3">Description</th>
                    <th className="py-2.5 px-3 text-right">Qty</th>
                    <th className="py-2.5 px-3 text-right">Taxable Value</th>
                    <th className="py-2.5 px-3 text-right">Total Tax</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.gstr1.hsn_summary.length === 0 ? (
                    <tr><td colSpan={5} className="py-8 text-center text-slate-400">No HSN data available yet.</td></tr>
                  ) : (
                    data.gstr1.hsn_summary.map((h: any, i: number) => (
                      <tr key={i}>
                        <td className="py-2.5 px-3 font-mono font-bold">{h.hsn_sac}</td>
                        <td className="py-2.5 px-3">{h.description}</td>
                        <td className="py-2.5 px-3 text-right">{h.total_qty} {h.uqc}</td>
                        <td className="py-2.5 px-3 text-right font-mono">{formatCurrency(h.taxable_value)}</td>
                        <td className="py-2.5 px-3 text-right font-mono font-bold">{formatCurrency(h.total_tax)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB: GSTR-2B */}
      {activeTab === "gstr2b" && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4">
          <h2 className="text-sm font-bold text-navy-900">GSTR-2B Eligible Purchase Bills & ITC Reconciliation</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-50 border-b text-slate-500 uppercase text-[11px]">
                  <th className="py-2.5 px-3">Bill No.</th>
                  <th className="py-2.5 px-3">Date</th>
                  <th className="py-2.5 px-3">Supplier</th>
                  <th className="py-2.5 px-3">Supplier GSTIN</th>
                  <th className="py-2.5 px-3 text-right">Taxable</th>
                  <th className="py-2.5 px-3 text-right">Eligible ITC</th>
                  <th className="py-2.5 px-3 text-right">Bill Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.gstr2b.purchase_records.length === 0 ? (
                  <tr><td colSpan={7} className="py-8 text-center text-slate-400">Upload supplier purchase bills to populate GSTR-2B ITC.</td></tr>
                ) : (
                  data.gstr2b.purchase_records.map((p: any, i: number) => (
                    <tr key={i}>
                      <td className="py-2.5 px-3 font-bold">{p.invoice_number}</td>
                      <td className="py-2.5 px-3">{p.invoice_date}</td>
                      <td className="py-2.5 px-3">{p.supplier_name}</td>
                      <td className="py-2.5 px-3 font-mono">{p.supplier_gstin}</td>
                      <td className="py-2.5 px-3 text-right font-mono">{formatCurrency(p.taxable_value)}</td>
                      <td className="py-2.5 px-3 text-right font-mono font-bold text-emerald-700">{formatCurrency(p.itc_eligible)}</td>
                      <td className="py-2.5 px-3 text-right font-mono">{formatCurrency(p.grand_total)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB: PROFIT & LOSS */}
      {activeTab === "pnl" && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm max-w-2xl space-y-4 text-xs">
          <h2 className="text-base font-bold text-navy-900">Business Profit &amp; Loss Statement</h2>
          <div className="space-y-2.5">
            <div className="flex justify-between p-3 rounded-lg bg-emerald-50 border border-emerald-200">
              <span className="font-bold text-emerald-900">Total Sales Revenue (Excl. GST)</span>
              <span className="font-mono font-extrabold text-emerald-800">{formatCurrency(data.profit_and_loss.total_sales_revenue)}</span>
            </div>
            <div className="flex justify-between p-3 rounded-lg bg-slate-50 border">
              <span className="text-slate-700">Less: Verified Purchase Bills</span>
              <span className="font-mono font-semibold text-rose-700">({formatCurrency(data.profit_and_loss.purchase_bills_cost)})</span>
            </div>
            <div className="flex justify-between p-3 rounded-lg bg-slate-50 border">
              <span className="text-slate-700">Less: Operating Expenses (Rent, Salary, Utilities, etc.)</span>
              <span className="font-mono font-semibold text-rose-700">({formatCurrency(data.profit_and_loss.operating_expenses)})</span>
            </div>
            <div className="flex justify-between p-4 rounded-xl bg-navy-950 text-white text-sm font-extrabold">
              <span>Net Profit / (Loss)</span>
              <span className={`font-mono ${data.profit_and_loss.net_profit >= 0 ? "text-emerald-400" : "text-rose-400"}`}>
                {formatCurrency(data.profit_and_loss.net_profit)}
              </span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
