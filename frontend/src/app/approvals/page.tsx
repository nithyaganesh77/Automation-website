"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  CheckCircle2,
  XCircle,
  Clock,
  AlertTriangle,
  FileText,
  Eye,
  Check,
  X,
  MessageSquare,
  ShieldCheck,
  RefreshCw,
  TrendingUp,
  Receipt,
  ArrowUpRight,
  ArrowRightLeft,
} from "lucide-react";
import { api } from "@/lib/api-client";
import { formatCurrency, formatDate } from "@/lib/utils";
import { ApprovalRequest } from "@/types";

const EXPENSE_CATEGORIES = [
  { id: "VENDOR_BILL", label: "Vendor / Purchase Bill" },
  { id: "OFFICE_SUPPLIES", label: "Office Supplies" },
  { id: "UTILITIES", label: "Utilities & Internet" },
  { id: "SOFTWARE", label: "Software / Subscriptions" },
  { id: "TRAVEL", label: "Travel & Conveyance" },
  { id: "RENT", label: "Rent & Lease" },
  { id: "MARKETING", label: "Marketing & Ads" },
  { id: "SALARY", label: "Payroll / Stipends" },
  { id: "OTHER", label: "Other Expense" },
];

function getApprovedBillType(req: ApprovalRequest): "SALES" | "EXPENSE" | null {
  const dt = (req.document?.document_type || "").toLowerCase();
  if (dt === "sales invoice") return "SALES";
  if (dt === "expense bill") return "EXPENSE";
  const hist = [...(req.history || [])]
    .reverse()
    .find((h) => (h.action === "RECLASSIFY" || h.action === "APPROVE") && h.field_changes?.bill_type);
  if (hist?.field_changes?.bill_type === "SALES") return "SALES";
  if (hist?.field_changes?.bill_type === "EXPENSE") return "EXPENSE";
  return null;
}

export default function ApprovalsPage() {
  const [requests, setRequests] = useState<ApprovalRequest[]>([]);
  const [statusFilter, setStatusFilter] = useState("PENDING");
  const [loading, setLoading] = useState(true);

  // Review Modal State
  const [selectedReq, setSelectedReq] = useState<ApprovalRequest | null>(null);
  const [actionType, setActionType] = useState<"APPROVE" | "REJECT" | "RECLASSIFY" | null>(null);
  const [billType, setBillType] = useState<"SALES" | "EXPENSE" | "">("");
  const [expenseCategory, setExpenseCategory] = useState("VENDOR_BILL");
  const [salesPayStatus, setSalesPayStatus] = useState<"UNPAID" | "PAID">("UNPAID");
  const [comment, setComment] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [toast, setToast] = useState<{ text: string; linkHref: string; linkLabel: string } | null>(null);

  const fetchApprovals = async () => {
    setLoading(true);
    try {
      const data = await api.get<ApprovalRequest[]>(`/approvals?status=${statusFilter}`);
      setRequests(data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchApprovals();
  }, [statusFilter]);

  const handleActionSubmit = async () => {
    if (!selectedReq || !actionType) return;
    if ((actionType === "APPROVE" || actionType === "RECLASSIFY") && !billType) {
      alert("Please choose whether this is a Sales Bill or a Purchase / Expense Bill.");
      return;
    }
    setSubmitting(true);
    try {
      const endpoint =
        actionType === "APPROVE"
          ? "approve"
          : actionType === "RECLASSIFY"
          ? "reclassify"
          : "reject";
      const payload: Record<string, any> = {
        action: actionType,
        comments: comment,
      };
      if (actionType === "APPROVE" || actionType === "RECLASSIFY") {
        payload.bill_type = billType;
        if (billType === "EXPENSE") {
          payload.expense_category = expenseCategory;
        } else {
          payload.payment_status = salesPayStatus;
        }
      }
      await api.post(`/approvals/${selectedReq.id}/${endpoint}`, payload);
      if (actionType === "APPROVE" || actionType === "RECLASSIFY") {
        const destLabel = billType === "SALES" ? "Sales Bills" : "Expense Bills";
        const destHref = billType === "SALES" ? "/billing?tab=TAX_INVOICE" : "/billing?tab=EXPENSE_BILLS";
        setToast({
          text:
            actionType === "RECLASSIFY"
              ? `Moved "${selectedReq.document?.file_name || "Document"}" to Billing → ${destLabel} and updated Dashboard.`
              : `Approved "${selectedReq.document?.file_name || "Document"}" and posted it to Billing → ${destLabel} and Dashboard.`,
          linkHref: destHref,
          linkLabel: `Open ${destLabel}`,
        });
      }
      setSelectedReq(null);
      setActionType(null);
      setBillType("");
      setComment("");
      await fetchApprovals();
    } catch (err: any) {
      alert(err.message || "Failed to process approval action");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-navy-900 tracking-tight">Human Approval Center</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Classify each approved bill as Sales (revenue) or Expense (purchase) so it posts automatically to Billing, Dashboard &amp; Reports.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {["PENDING", "APPROVED", "REJECTED", "ALL"].map((st) => (
            <button
              key={st}
              onClick={() => setStatusFilter(st)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                statusFilter === st
                  ? "bg-blue-600 text-white shadow-sm"
                  : "bg-white border border-slate-200 text-slate-600 hover:bg-slate-50"
              }`}
            >
              {st === "ALL" ? "All Requests" : st.replace("_", " ")}
            </button>
          ))}
          <button
            onClick={fetchApprovals}
            className="p-2 rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
            title="Refresh"
          >
            <RefreshCw className="h-4 w-4" />
          </button>
        </div>
      </div>

      {toast && (
        <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 font-medium">
            <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
            <span>{toast.text}</span>
          </div>
          <div className="flex items-center gap-3">
            <Link href={toast.linkHref} className="font-bold text-emerald-700 hover:underline flex items-center gap-1">
              {toast.linkLabel} <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
            <button onClick={() => setToast(null)} className="text-slate-500 hover:text-slate-800">
              Dismiss
            </button>
          </div>
        </div>
      )}

      {/* Approval Requests Table */}
      <div className="bg-white rounded-xl border border-slate-200/80 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-slate-50/80 border-b border-slate-200 text-slate-500 font-semibold uppercase tracking-wider text-[11px]">
                <th className="py-3 px-4">Priority</th>
                <th className="py-3 px-4">Document / File</th>
                <th className="py-3 px-4">Vendor</th>
                <th className="py-3 px-4">Invoice #</th>
                <th className="py-3 px-4">Amount</th>
                <th className="py-3 px-4">Submitted</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4 text-right">Review Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={8} className="py-12 text-center text-slate-400">
                    <RefreshCw className="h-6 w-6 animate-spin mx-auto text-blue-600 mb-2" />
                    Loading approval queue...
                  </td>
                </tr>
              ) : requests.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-12 text-center text-slate-400">
                    No documents currently awaiting approval.
                  </td>
                </tr>
              ) : (
                requests.map((req) => (
                  <tr key={req.id} className="hover:bg-slate-50/70 transition-colors">
                    {/* Priority */}
                    <td className="py-3.5 px-4">
                      <span
                        className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                          req.priority === "URGENT"
                            ? "bg-rose-100 text-rose-800"
                            : req.priority === "HIGH"
                            ? "bg-amber-100 text-amber-800"
                            : "bg-blue-100 text-blue-800"
                        }`}
                      >
                        {req.priority}
                      </span>
                    </td>

                    {/* Document */}
                    <td className="py-3.5 px-4 font-semibold text-slate-800">
                      <div className="flex items-center gap-2">
                        <FileText className="h-4 w-4 text-blue-600 shrink-0" />
                        <Link
                          href={`/documents/view?id=${req.document_id}`}
                          className="hover:underline hover:text-blue-600 line-clamp-1"
                        >
                          {req.document?.file_name || `Doc ${req.document_id.substring(0, 8)}`}
                        </Link>
                      </div>
                    </td>

                    {/* Vendor */}
                    <td className="py-3.5 px-4 font-medium text-slate-700">
                      {req.document?.supplier_name || "—"}
                    </td>

                    {/* Invoice Number */}
                    <td className="py-3.5 px-4 font-mono text-slate-700">
                      {req.document?.invoice_number || "—"}
                    </td>

                    {/* Amount */}
                    <td className="py-3.5 px-4 font-bold text-slate-900">
                      {req.document?.grand_total ? formatCurrency(req.document.grand_total) : "—"}
                    </td>

                    {/* Submitted At */}
                    <td className="py-3.5 px-4 font-mono text-[11px] text-slate-500">
                      {formatDate(req.created_at)}
                    </td>

                    {/* Status */}
                    <td className="py-3.5 px-4">
                      <div className="flex flex-col gap-1 items-start">
                        <span
                          className={`px-2.5 py-1 rounded-full text-[10px] font-bold ${
                            req.status === "APPROVED"
                              ? "bg-emerald-100 text-emerald-800"
                              : req.status === "REJECTED"
                              ? "bg-rose-100 text-rose-800"
                              : "bg-amber-100 text-amber-800"
                          }`}
                        >
                          {req.status}
                        </span>
                        {req.status === "APPROVED" && (() => {
                          const bt = getApprovedBillType(req);
                          if (!bt) return null;
                          return (
                            <Link
                              href={bt === "SALES" ? "/billing?tab=TAX_INVOICE" : "/billing?tab=EXPENSE_BILLS"}
                              className={`text-[10px] font-semibold px-1.5 py-0.5 rounded border hover:underline ${
                                bt === "SALES"
                                  ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                                  : "bg-indigo-50 text-indigo-700 border-indigo-200"
                              }`}
                            >
                              {bt === "SALES" ? "Sales Bill → Billing" : "Expense Bill → Expenses"}
                            </Link>
                          );
                        })()}
                      </div>
                    </td>

                    {/* Actions */}
                    <td className="py-3.5 px-4 text-right">
                      <div className="flex items-center justify-end gap-1.5">
                        <Link
                          href={`/documents/view?id=${req.document_id}`}
                          className="p-1.5 rounded text-slate-400 hover:text-blue-600 hover:bg-blue-50"
                          title="Inspect Document"
                        >
                          <Eye className="h-4 w-4" />
                        </Link>
                        {req.status === "APPROVED" && (
                          <button
                            onClick={() => {
                              const current = getApprovedBillType(req);
                              const target = current === "SALES" ? "EXPENSE" : "SALES";
                              setSelectedReq(req);
                              setActionType("RECLASSIFY");
                              setBillType(target);
                              setExpenseCategory("VENDOR_BILL");
                              setSalesPayStatus("UNPAID");
                              setComment(
                                `Moved to ${target === "SALES" ? "Sales Bill" : "Purchase / Expense Bill"}.`
                              );
                            }}
                            className="px-2.5 py-1 rounded-md bg-indigo-50 border border-indigo-200 hover:bg-indigo-100 text-indigo-800 font-semibold flex items-center gap-1"
                            title="Switch between Sales and Purchase / Expense"
                          >
                            <ArrowRightLeft className="h-3 w-3" />
                            {getApprovedBillType(req) === "SALES" ? "To Purchase" : "To Sales"}
                          </button>
                        )}
                        {req.status === "PENDING" && (
                          <>
                            <button
                              onClick={() => {
                                setSelectedReq(req);
                                setActionType("APPROVE");
                                setBillType("");
                                setExpenseCategory("VENDOR_BILL");
                                setSalesPayStatus("UNPAID");
                                setComment("Approved following financial inspection.");
                              }}
                              className="px-2.5 py-1 rounded-md bg-emerald-600 hover:bg-emerald-500 text-white font-semibold flex items-center gap-1 shadow-sm"
                            >
                              <Check className="h-3.5 w-3.5" />
                              Approve
                            </button>
                            <button
                              onClick={() => {
                                setSelectedReq(req);
                                setActionType("REJECT");
                                setComment("");
                              }}
                              className="px-2.5 py-1 rounded-md bg-rose-600 hover:bg-rose-500 text-white font-semibold flex items-center gap-1 shadow-sm"
                            >
                              <X className="h-3.5 w-3.5" />
                              Reject
                            </button>
                          </>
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

      {/* Review Confirmation Modal */}
      {selectedReq && actionType && (
        <div className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-2xl max-w-lg w-full p-6 text-left shadow-2xl border border-slate-200">
            <h2 className="text-base font-bold text-navy-900">
              {actionType === "APPROVE"
                ? "Approve & Classify Bill"
                : actionType === "RECLASSIFY"
                ? "Switch Document: Sales or Purchase / Expense"
                : "Reject Invoice"}
            </h2>
            <p className="text-xs text-slate-500 mt-1">
              Document: <span className="font-semibold text-slate-800">{selectedReq.document?.file_name}</span>
              {selectedReq.document?.grand_total ? (
                <span className="ml-2 font-mono font-bold text-navy-900">
                  ({formatCurrency(selectedReq.document.grand_total)})
                </span>
              ) : null}
            </p>

            {(actionType === "APPROVE" || actionType === "RECLASSIFY") && (
              <div className="mt-4 space-y-3">
                <p className="text-xs font-semibold text-slate-700">
                  Classify this bill as Sales or Purchase / Expense: <span className="text-rose-600">*</span>
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <button
                    type="button"
                    onClick={() => setBillType("SALES")}
                    className={`p-3.5 rounded-xl border-2 text-left transition-all ${
                      billType === "SALES"
                        ? "border-emerald-500 bg-emerald-50 shadow-sm"
                        : "border-slate-200 hover:border-emerald-300 bg-white"
                    }`}
                  >
                    <div className="flex items-center gap-2">
                      <TrendingUp className={`h-4 w-4 ${billType === "SALES" ? "text-emerald-600" : "text-slate-400"}`} />
                      <span className="text-xs font-bold text-navy-900">Sales Bill</span>
                    </div>
                    <p className="text-[11px] text-slate-500 mt-1 leading-snug">
                      Revenue / customer invoice. Posts to <strong>Billing → Sales Bills</strong> &amp; Dashboard Sales.
                    </p>
                  </button>

                  <button
                    type="button"
                    onClick={() => setBillType("EXPENSE")}
                    className={`p-3.5 rounded-xl border-2 text-left transition-all ${
                      billType === "EXPENSE"
                        ? "border-indigo-500 bg-indigo-50 shadow-sm"
                        : "border-slate-200 hover:border-indigo-300 bg-white"
                    }`}
                  >
                    <div className="flex items-center gap-2">
                      <Receipt className={`h-4 w-4 ${billType === "EXPENSE" ? "text-indigo-600" : "text-slate-400"}`} />
                      <span className="text-xs font-bold text-navy-900">Purchase / Expense Bill</span>
                    </div>
                    <p className="text-[11px] text-slate-500 mt-1 leading-snug">
                      Purchase / vendor bill. Posts to <strong>Billing → Expense Bills</strong>, Vendor Spend &amp; Reports.
                    </p>
                  </button>
                </div>

                {billType === "EXPENSE" && (
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                      Expense Category
                    </label>
                    <select
                      value={expenseCategory}
                      onChange={(e) => setExpenseCategory(e.target.value)}
                      className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs text-slate-800 focus:outline-none focus:border-indigo-500"
                    >
                      {EXPENSE_CATEGORIES.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.label}
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                {billType === "SALES" && (
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                      Payment Status
                    </label>
                    <div className="flex gap-2">
                      {(["UNPAID", "PAID"] as const).map((ps) => (
                        <button
                          key={ps}
                          type="button"
                          onClick={() => setSalesPayStatus(ps)}
                          className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
                            salesPayStatus === ps
                              ? "bg-emerald-600 text-white border-emerald-600"
                              : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                          }`}
                        >
                          {ps === "PAID" ? "Already Paid" : "Unpaid / Receivable"}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            <div className="mt-4">
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Reviewer Comments (Logged to Audit History)
              </label>
              <textarea
                required={actionType === "REJECT"}
                placeholder={actionType === "REJECT" ? "State exact reason for rejection..." : "Add reviewer notes..."}
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                rows={2}
                className="w-full bg-slate-50 border border-slate-200 rounded-lg p-2.5 text-xs text-slate-800 focus:outline-none focus:border-blue-500"
              />
            </div>

            <div className="mt-6 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => {
                  setSelectedReq(null);
                  setActionType(null);
                  setBillType("");
                }}
                className="px-4 py-2 rounded-lg text-xs font-semibold text-slate-600 hover:bg-slate-100"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={
                  submitting ||
                  (actionType === "REJECT" && !comment.trim()) ||
                  ((actionType === "APPROVE" || actionType === "RECLASSIFY") && !billType)
                }
                onClick={handleActionSubmit}
                className={`px-4 py-2 rounded-lg text-xs font-semibold text-white shadow-sm disabled:opacity-50 ${
                  actionType === "REJECT" ? "bg-rose-600 hover:bg-rose-500" : "bg-emerald-600 hover:bg-emerald-500"
                }`}
              >
                {submitting
                  ? "Submitting..."
                  : actionType === "APPROVE"
                  ? billType
                    ? `Confirm as ${billType === "SALES" ? "Sales Bill" : "Purchase / Expense Bill"}`
                    : "Select Sales or Purchase / Expense"
                  : actionType === "RECLASSIFY"
                  ? billType
                    ? `Move to ${billType === "SALES" ? "Sales Bill" : "Purchase / Expense Bill"}`
                    : "Select Target Type"
                  : "Confirm Rejection"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

