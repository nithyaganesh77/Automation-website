"use client";

import { useEffect, useState } from "react";
import {
  BookOpen,
  Plus,
  Search,
  ArrowDownLeft,
  ArrowUpRight,
  MessageCircle,
  FileText,
  RefreshCw,
  Trash2,
  X,
  DownloadCloud,
} from "lucide-react";
import { api } from "@/lib/api-client";
import { formatCurrency } from "@/lib/utils";
import { Party, PartyTransaction } from "@/types";

export default function LedgersPage() {
  const [parties, setParties] = useState<Party[]>([]);
  const [filterType, setFilterType] = useState("ALL");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [createOpen, setCreateOpen] = useState(false);
  const [payParty, setPayParty] = useState<Party | null>(null);
  const [payType, setPayType] = useState<"PAYMENT_IN" | "PAYMENT_OUT">("PAYMENT_IN");
  const [statement, setStatement] = useState<{
    party: Party;
    transactions: PartyTransaction[];
    total_billed: number;
    total_paid_in: number;
    total_paid_out: number;
  } | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // New Party Form
  const [name, setName] = useState("");
  const [partyType, setPartyType] = useState<"CUSTOMER" | "SUPPLIER" | "BOTH">("CUSTOMER");
  const [gstin, setGstin] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [state, setState] = useState("Karnataka");
  const [openingBalance, setOpeningBalance] = useState(0);

  // Payment Form
  const [payAmount, setPayAmount] = useState(0);
  const [payMode, setPayMode] = useState("UPI");
  const [payRef, setPayRef] = useState("");
  const [payNotes, setPayNotes] = useState("");

  const fetchParties = async () => {
    setLoading(true);
    try {
      const qs = new URLSearchParams();
      if (filterType !== "ALL") qs.set("party_type", filterType);
      if (search) qs.set("search", search);
      const data = await api.get<Party[]>(`/parties${qs.toString() ? `?${qs.toString()}` : ""}`);
      setParties(data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchParties();
  }, [filterType, search]);

  const handleCreateParty = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await api.post("/parties", {
        name,
        party_type: partyType,
        gstin: gstin || null,
        phone: phone || null,
        email: email || null,
        state: state || null,
        opening_balance: Number(openingBalance) || 0,
      });
      setCreateOpen(false);
      setName("");
      setGstin("");
      setPhone("");
      setEmail("");
      setOpeningBalance(0);
      await fetchParties();
    } catch (err: any) {
      alert(err.message || "Failed to create party");
    } finally {
      setSubmitting(false);
    }
  };

  const handleRecordPayment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!payParty) return;
    setSubmitting(true);
    try {
      await api.post(`/parties/${payParty.id}/transactions`, {
        transaction_type: payType,
        amount: Number(payAmount),
        payment_mode: payMode,
        reference_number: payRef || null,
        notes: payNotes || null,
      });
      setPayParty(null);
      setPayAmount(0);
      setPayRef("");
      setPayNotes("");
      await fetchParties();
    } catch (err: any) {
      alert(err.message || "Payment recording failed");
    } finally {
      setSubmitting(false);
    }
  };

  const handleOpenStatement = async (partyId: string) => {
    try {
      const data = await api.get<any>(`/parties/${partyId}/statement`);
      setStatement(data);
    } catch (err: any) {
      alert(err.message || "Failed to load statement");
    }
  };

  const handleSyncSuppliers = async () => {
    try {
      const res = await api.post<{ synced: number }>("/parties/sync-suppliers", {});
      alert(`Imported ${res.synced} existing supplier(s) into Party Khata.`);
      await fetchParties();
    } catch (err: any) {
      alert(err.message || "Sync failed");
    }
  };

  const handleWhatsAppReminder = (p: Party) => {
    const due = Math.abs(Number(p.current_balance));
    const msg = `Dear ${p.name},\n\nThis is a friendly payment reminder for your pending balance of *${formatCurrency(due)}*.\nKindly arrange the payment via UPI / Bank Transfer at your earliest convenience.\n\nThank you!`;
    const phoneNum = (p.phone || "").replace(/[^0-9]/g, "");
    const url = phoneNum
      ? `https://wa.me/${phoneNum.length === 10 ? `91${phoneNum}` : phoneNum}?text=${encodeURIComponent(msg)}`
      : `https://wa.me/?text=${encodeURIComponent(msg)}`;
    window.open(url, "_blank");
  };

  const handleDeleteParty = async (id: string) => {
    if (!confirm("Delete this party and its transaction history?")) return;
    try {
      await api.delete(`/parties/${id}`);
      await fetchParties();
    } catch (err: any) {
      alert(err.message || "Delete failed");
    }
  };

  const totalToCollect = parties
    .filter((p) => Number(p.current_balance) > 0)
    .reduce((s, p) => s + Number(p.current_balance), 0);
  const totalToPay = parties
    .filter((p) => Number(p.current_balance) < 0)
    .reduce((s, p) => s + Math.abs(Number(p.current_balance)), 0);

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-5">
        <div>
          <h1 className="text-2xl font-bold text-navy-900 tracking-tight">Party Khata & Payment Ledger</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Track customer receivables (&quot;To Collect&quot;), supplier payables (&quot;To Pay&quot;), record UPI/Cash payments & send WhatsApp reminders.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleSyncSuppliers}
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold shadow-sm"
          >
            <DownloadCloud className="h-3.5 w-3.5 text-blue-600" />
            Sync Vendors
          </button>
          <button
            onClick={() => setCreateOpen(true)}
            className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 text-white text-xs font-bold shadow-md"
          >
            <Plus className="h-4 w-4" />
            Add Customer / Supplier
          </button>
        </div>
      </div>

      {/* Khata Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="p-5 bg-white rounded-2xl border border-emerald-200/80 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs font-bold text-emerald-700 uppercase">You Will Get (Receivables)</p>
            <p className="text-2xl font-extrabold text-emerald-700 mt-1">{formatCurrency(totalToCollect)}</p>
          </div>
          <div className="p-3 rounded-xl bg-emerald-50 text-emerald-600"><ArrowDownLeft className="h-5 w-5" /></div>
        </div>
        <div className="p-5 bg-white rounded-2xl border border-rose-200/80 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs font-bold text-rose-700 uppercase">You Will Give (Payables)</p>
            <p className="text-2xl font-extrabold text-rose-700 mt-1">{formatCurrency(totalToPay)}</p>
          </div>
          <div className="p-3 rounded-xl bg-rose-50 text-rose-600"><ArrowUpRight className="h-5 w-5" /></div>
        </div>
        <div className="p-5 bg-white rounded-2xl border border-slate-200/80 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs font-bold text-slate-500 uppercase">Active Parties</p>
            <p className="text-2xl font-extrabold text-navy-900 mt-1">{parties.length}</p>
          </div>
          <div className="p-3 rounded-xl bg-blue-50 text-blue-600"><BookOpen className="h-5 w-5" /></div>
        </div>
      </div>

      {/* Filter & Search */}
      <div className="bg-white p-4 rounded-2xl border border-slate-200/80 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-1.5">
          {[
            { id: "ALL", label: "All Parties" },
            { id: "CUSTOMER", label: "Customers (Buyers)" },
            { id: "SUPPLIER", label: "Suppliers (Vendors)" },
          ].map((t) => (
            <button
              key={t.id}
              onClick={() => setFilterType(t.id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold ${
                filterType === t.id ? "bg-navy-900 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
        <div className="relative w-72">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search name, GSTIN, or phone..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full bg-slate-50 border border-slate-200 rounded-lg pl-9 pr-4 py-2 text-xs focus:outline-none focus:border-blue-500"
          />
        </div>
      </div>

      {/* Parties Table */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold uppercase text-[11px]">
                <th className="py-3 px-4">Party Name & Type</th>
                <th className="py-3 px-4">GSTIN & State</th>
                <th className="py-3 px-4">Phone</th>
                <th className="py-3 px-4 text-right">Current Balance</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={5} className="py-12 text-center text-slate-400">
                    <RefreshCw className="h-6 w-6 animate-spin mx-auto text-blue-600 mb-2" />
                    Loading party khata...
                  </td>
                </tr>
              ) : parties.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-12 text-center text-slate-400">
                    No customers or suppliers added yet. Click &quot;Add Customer / Supplier&quot; to start tracking balances.
                  </td>
                </tr>
              ) : (
                parties.map((p) => {
                  const bal = Number(p.current_balance);
                  return (
                    <tr key={p.id} className="hover:bg-slate-50/70">
                      <td className="py-3.5 px-4">
                        <p className="font-bold text-slate-900">{p.name}</p>
                        <span className="inline-block mt-0.5 px-2 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-bold">
                          {p.party_type}
                        </span>
                      </td>
                      <td className="py-3.5 px-4">
                        <p className="font-mono text-slate-700">{p.gstin || "—"}</p>
                        <p className="text-[11px] text-slate-400">{p.state || "—"}</p>
                      </td>
                      <td className="py-3.5 px-4 text-slate-600">{p.phone || "—"}</td>
                      <td className="py-3.5 px-4 text-right font-mono font-bold">
                        {bal > 0 ? (
                          <span className="text-emerald-700">
                            {formatCurrency(bal)} <span className="block text-[10px] font-sans font-semibold">To Collect</span>
                          </span>
                        ) : bal < 0 ? (
                          <span className="text-rose-700">
                            {formatCurrency(Math.abs(bal))} <span className="block text-[10px] font-sans font-semibold">To Pay</span>
                          </span>
                        ) : (
                          <span className="text-slate-400">Settled (₹0)</span>
                        )}
                      </td>
                      <td className="py-3.5 px-4">
                        <div className="flex items-center justify-end gap-1.5">
                          <button
                            onClick={() => {
                              setPayParty(p);
                              setPayType("PAYMENT_IN");
                              setPayAmount(bal > 0 ? bal : 0);
                            }}
                            className="px-2.5 py-1 rounded-lg bg-emerald-50 hover:bg-emerald-100 text-emerald-700 font-bold text-[11px]"
                          >
                            + In
                          </button>
                          <button
                            onClick={() => {
                              setPayParty(p);
                              setPayType("PAYMENT_OUT");
                              setPayAmount(bal < 0 ? Math.abs(bal) : 0);
                            }}
                            className="px-2.5 py-1 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 font-bold text-[11px]"
                          >
                            - Out
                          </button>
                          {bal > 0 && (
                            <button
                              onClick={() => handleWhatsAppReminder(p)}
                              className="p-1.5 rounded-lg bg-green-50 hover:bg-green-100 text-green-700"
                              title="Send WhatsApp Payment Reminder"
                            >
                              <MessageCircle className="h-3.5 w-3.5" />
                            </button>
                          )}
                          <button
                            onClick={() => handleOpenStatement(p.id)}
                            className="p-1.5 rounded-lg bg-slate-100 hover:bg-blue-100 text-slate-700 hover:text-blue-700"
                            title="View Khata Statement"
                          >
                            <FileText className="h-3.5 w-3.5" />
                          </button>
                          <button
                            onClick={() => handleDeleteParty(p.id)}
                            className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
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

      {/* ADD PARTY MODAL */}
      {createOpen && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4 text-xs">
            <div className="flex items-center justify-between border-b pb-3">
              <h2 className="text-base font-bold text-navy-900">Add Customer or Supplier</h2>
              <button onClick={() => setCreateOpen(false)}><X className="h-4 w-4 text-slate-400" /></button>
            </div>
            <form onSubmit={handleCreateParty} className="space-y-3">
              <div className="grid grid-cols-3 gap-2">
                {(["CUSTOMER", "SUPPLIER", "BOTH"] as const).map((t) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => setPartyType(t)}
                    className={`py-2 rounded-lg font-bold border ${partyType === t ? "bg-blue-600 text-white border-blue-600" : "bg-slate-50 text-slate-600"}`}
                  >
                    {t}
                  </button>
                ))}
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Business / Party Name *</label>
                <input type="text" required value={name} onChange={(e) => setName(e.target.value)} className="w-full border border-slate-300 rounded-lg px-3 py-2" />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">GSTIN</label>
                  <input type="text" maxLength={15} value={gstin} onChange={(e) => setGstin(e.target.value.toUpperCase())} className="w-full border border-slate-300 rounded-lg px-3 py-2 font-mono" />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Phone / WhatsApp</label>
                  <input type="text" value={phone} onChange={(e) => setPhone(e.target.value)} className="w-full border border-slate-300 rounded-lg px-3 py-2" />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">State</label>
                  <input type="text" value={state} onChange={(e) => setState(e.target.value)} className="w-full border border-slate-300 rounded-lg px-3 py-2" />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Opening Balance (₹)</label>
                  <input type="number" step="0.01" value={openingBalance} onChange={(e) => setOpeningBalance(Number(e.target.value))} placeholder="+ Receivable / - Payable" className="w-full border border-slate-300 rounded-lg px-3 py-2" />
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-3">
                <button type="button" onClick={() => setCreateOpen(false)} className="px-4 py-2 rounded-lg border">Cancel</button>
                <button type="submit" disabled={submitting} className="px-5 py-2 rounded-lg bg-blue-600 text-white font-bold">
                  {submitting ? "Saving..." : "Save Party"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* RECORD PAYMENT MODAL */}
      {payParty && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-2xl max-w-sm w-full p-6 shadow-2xl space-y-4 text-xs">
            <div className="flex items-center justify-between border-b pb-3">
              <h3 className="font-bold text-navy-900 text-sm">
                {payType === "PAYMENT_IN" ? "Record Payment Received" : "Record Payment Made"}
              </h3>
              <button onClick={() => setPayParty(null)}><X className="h-4 w-4 text-slate-400" /></button>
            </div>
            <p className="text-slate-600">Party: <strong>{payParty.name}</strong></p>
            <form onSubmit={handleRecordPayment} className="space-y-3">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Amount (₹) *</label>
                <input type="number" required min="0.01" step="0.01" value={payAmount} onChange={(e) => setPayAmount(Number(e.target.value))} className="w-full border border-slate-300 rounded-lg px-3 py-2 font-mono font-bold" />
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Payment Mode</label>
                <select value={payMode} onChange={(e) => setPayMode(e.target.value)} className="w-full border border-slate-300 rounded-lg px-3 py-2 bg-slate-50">
                  <option value="UPI">UPI (GPay / PhonePe / Paytm)</option>
                  <option value="BANK_TRANSFER">Bank Transfer (NEFT / IMPS / RTGS)</option>
                  <option value="CASH">Cash</option>
                  <option value="CHEQUE">Cheque</option>
                </select>
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">UTR / Reference No.</label>
                <input type="text" value={payRef} onChange={(e) => setPayRef(e.target.value)} className="w-full border border-slate-300 rounded-lg px-3 py-2" />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setPayParty(null)} className="px-3 py-1.5 rounded-lg border">Cancel</button>
                <button type="submit" disabled={submitting} className={`px-4 py-1.5 rounded-lg text-white font-bold ${payType === "PAYMENT_IN" ? "bg-emerald-600" : "bg-rose-600"}`}>
                  Save Entry
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* KHATA STATEMENT MODAL */}
      {statement && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-2xl max-w-2xl w-full max-h-[85vh] overflow-y-auto p-6 shadow-2xl space-y-4 text-xs">
            <div className="flex items-center justify-between border-b pb-3">
              <div>
                <h3 className="text-base font-bold text-navy-900">Khata Ledger Statement: {statement.party.name}</h3>
                <p className="text-slate-500">GSTIN: {statement.party.gstin || "N/A"}</p>
              </div>
              <button onClick={() => setStatement(null)}><X className="h-5 w-5 text-slate-400" /></button>
            </div>
            <div className="grid grid-cols-3 gap-3">
              <div className="p-3 rounded-lg bg-slate-50 border">
                <span className="text-slate-500">Total Billed</span>
                <p className="font-bold text-navy-900 text-sm mt-0.5">{formatCurrency(statement.total_billed)}</p>
              </div>
              <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200">
                <span className="text-emerald-700">Total Received</span>
                <p className="font-bold text-emerald-800 text-sm mt-0.5">{formatCurrency(statement.total_paid_in)}</p>
              </div>
              <div className="p-3 rounded-lg bg-rose-50 border border-rose-200">
                <span className="text-rose-700">Total Paid Out</span>
                <p className="font-bold text-rose-800 text-sm mt-0.5">{formatCurrency(statement.total_paid_out)}</p>
              </div>
            </div>
            <table className="w-full text-left border border-slate-200">
              <thead className="bg-slate-50 text-slate-600 font-bold">
                <tr>
                  <th className="p-2 border-b">Date</th>
                  <th className="p-2 border-b">Type</th>
                  <th className="p-2 border-b">Mode / Ref</th>
                  <th className="p-2 border-b text-right">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {statement.transactions.length === 0 ? (
                  <tr><td colSpan={4} className="p-6 text-center text-slate-400">No ledger transactions yet.</td></tr>
                ) : (
                  statement.transactions.map((t) => (
                    <tr key={t.id}>
                      <td className="p-2">{t.transaction_date}</td>
                      <td className="p-2 font-semibold">{t.transaction_type.replace(/_/g, " ")}</td>
                      <td className="p-2 text-slate-500">{t.payment_mode} {t.reference_number ? `(${t.reference_number})` : ""}</td>
                      <td className="p-2 text-right font-mono font-bold">{formatCurrency(t.amount)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
