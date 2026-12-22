"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  FileText,
  ArrowLeft,
  Cpu,
  Edit3,
  Save,
  Download,
  Check,
  X,
  TrendingUp,
  Receipt,
  ExternalLink,
  RefreshCw,
  RotateCcw,
} from "lucide-react";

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
import { api, API_BASE } from "@/lib/api-client";
import { formatCurrency, formatDate } from "@/lib/utils";
import { DocumentDetail } from "@/types";

interface DocumentDetailViewProps {
  initialId?: string;
}

export function DocumentDetailView({ initialId }: DocumentDetailViewProps) {
  const router = useRouter();
  const [documentId, setDocumentId] = useState<string>("");
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [activeTab, setActiveTab] = useState<"fields" | "lines" | "tax" | "validation" | "duplicates" | "agents">("fields");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [reprocessing, setReprocessing] = useState(false);
  const [reviewAction, setReviewAction] = useState<"APPROVE" | "REJECT" | null>(null);
  const [billType, setBillType] = useState<"SALES" | "EXPENSE" | "">("");
  const [expenseCategory, setExpenseCategory] = useState("VENDOR_BILL");
  const [salesPayStatus, setSalesPayStatus] = useState<"UNPAID" | "PAID">("UNPAID");
  const [reviewComment, setReviewComment] = useState("");
  const [reviewSubmitting, setReviewSubmitting] = useState(false);
  const [selectedPage, setSelectedPage] = useState(1);
  const [editMode, setEditMode] = useState(false);

  // Editable Form State
  const [invoiceNumber, setInvoiceNumber] = useState("");
  const [invoiceDate, setInvoiceDate] = useState("");
  const [supplierName, setSupplierName] = useState("");
  const [supplierGstin, setSupplierGstin] = useState("");
  const [subtotal, setSubtotal] = useState<number>(0);
  const [totalTax, setTotalTax] = useState<number>(0);
  const [grandTotal, setGrandTotal] = useState<number>(0);

  useEffect(() => {
    let resolved = initialId && initialId !== "[id]" ? initialId : "";
    if (typeof window !== "undefined") {
      const qsId = new URLSearchParams(window.location.search).get("id");
      if (qsId) {
        resolved = qsId;
      } else if (!resolved && window.location.pathname.startsWith("/documents/")) {
        const seg = window.location.pathname.replace(/\/+$/, "").split("/").pop() || "";
        if (seg && seg !== "view" && seg !== "documents") {
          resolved = decodeURIComponent(seg);
        }
      }
    }
    setDocumentId(resolved);
    if (!resolved) {
      setLoading(false);
    }
  }, [initialId]);

  const fetchDocument = async (targetId: string) => {
    if (!targetId) return;
    setLoading(true);
    try {
      const data = await api.get<DocumentDetail>(`/documents/${targetId}`);
      setDoc(data);

      if (data.invoice) {
        setInvoiceNumber(data.invoice.invoice_number || "");
        setInvoiceDate(data.invoice.invoice_date || "");
        setSupplierName(data.invoice.supplier_name_raw || "");
        setSupplierGstin(data.invoice.supplier_gstin_raw || "");
        setSubtotal(data.invoice.subtotal || 0);
        setTotalTax(data.invoice.total_tax || 0);
        setGrandTotal(data.invoice.grand_total || 0);
      }
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (documentId) {
      fetchDocument(documentId);
    }
  }, [documentId]);

  const handleSaveInvoiceEdits = async () => {
    if (!doc?.invoice) return;
    setSaving(true);
    try {
      await api.patch(`/invoices/${doc.invoice.id}`, {
        invoice_number: invoiceNumber,
        invoice_date: invoiceDate,
        supplier_name_raw: supplierName,
        supplier_gstin_raw: supplierGstin,
        subtotal,
        total_tax: totalTax,
        grand_total: grandTotal,
      });
      setEditMode(false);
      await fetchDocument(documentId);
    } catch (err: any) {
      alert(err.message || "Failed to save edits");
    } finally {
      setSaving(false);
    }
  };

  const handleDownloadOriginal = async () => {
    if (!doc) return;
    setDownloading(true);
    try {
      const token = typeof window !== "undefined" ? localStorage.getItem("documind_token") : null;
      const resp = await fetch(`${API_BASE}/documents/${doc.id}/download`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!resp.ok) {
        let detail = `Download failed (HTTP ${resp.status})`;
        try {
          const j = await resp.json();
          if (j?.detail) detail = j.detail;
        } catch {}
        throw new Error(detail);
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = doc.file_name || `document_${doc.id}.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err: any) {
      alert(err.message || "Failed to download original document");
    } finally {
      setDownloading(false);
    }
  };

  const handleReprocess = async () => {
    if (!doc) return;
    setReprocessing(true);
    try {
      await api.post(`/documents/${doc.id}/reprocess`, {});
      await fetchDocument(doc.id);
    } catch (err: any) {
      alert(err.message || "Failed to reprocess document");
    } finally {
      setReprocessing(false);
    }
  };

  const handleReviewSubmit = async () => {
    if (!doc || !reviewAction) return;
    if (reviewAction === "APPROVE" && !billType) {
      alert("Please choose whether this is a Sales Bill or an Expense Bill.");
      return;
    }
    setReviewSubmitting(true);
    try {
      const endpoint = reviewAction === "APPROVE" ? "approve" : "reject";
      const payload: Record<string, any> = {
        action: reviewAction,
        comments: reviewComment,
      };
      if (reviewAction === "APPROVE") {
        payload.bill_type = billType;
        if (billType === "EXPENSE") {
          payload.expense_category = expenseCategory;
        } else {
          payload.payment_status = salesPayStatus;
        }
      }
      await api.post(`/approvals/${doc.id}/${endpoint}`, payload);
      setReviewAction(null);
      setBillType("");
      setReviewComment("");
      await fetchDocument(doc.id);
    } catch (err: any) {
      alert(err.message || "Failed to submit approval action");
    } finally {
      setReviewSubmitting(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center h-96 text-slate-400 gap-3">
        <RefreshCw className="h-8 w-8 animate-spin text-blue-600" />
        <p className="text-sm font-medium">Loading document intelligence dossier...</p>
      </div>
    );
  }

  if (!doc) {
    return (
      <div className="p-8 text-center text-slate-500">
        <p className="font-semibold">Document not found</p>
        <Link href="/documents" className="text-blue-600 text-xs mt-2 inline-block hover:underline">
          Return to Documents Repository
        </Link>
      </div>
    );
  }

  const invoice = doc.invoice;
  const validation = doc.validations?.[0];
  const currentPageText = doc.pages?.find((p) => p.page_number === selectedPage)?.extracted_text || "No text extracted for this page.";

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Top Bar with Navigation & Actions */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-4">
        <div className="flex items-center gap-3">
          <button
            onClick={() => router.back()}
            className="p-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-600 shadow-sm"
          >
            <ArrowLeft className="h-4 w-4" />
          </button>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold text-navy-900 tracking-tight">{doc.file_name}</h1>
              <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-blue-100 text-blue-800">
                {doc.document_type}
              </span>
              <span
                className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                  doc.status === "APPROVED"
                    ? "bg-emerald-100 text-emerald-800"
                    : doc.status === "NEEDS_REVIEW"
                    ? "bg-amber-100 text-amber-800"
                    : "bg-slate-100 text-slate-700"
                }`}
              >
                {doc.status}
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-0.5 font-mono">
              Document ID: {doc.id} • SHA-256: {doc.file_hash_sha256?.substring(0, 16)}...
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={handleReprocess}
            disabled={reprocessing}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50 shadow-sm disabled:opacity-50"
            title="Re-run OCR & AI extraction"
          >
            <RotateCcw className={`h-3.5 w-3.5 ${reprocessing ? "animate-spin" : ""}`} />
            {reprocessing ? "Reprocessing..." : "Reprocess"}
          </button>
          <button
            onClick={handleDownloadOriginal}
            disabled={downloading}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50 shadow-sm disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" />
            {downloading ? "Downloading..." : "Download Original"}
          </button>
          {doc.status === "NEEDS_REVIEW" && (
            <>
              <button
                onClick={() => {
                  setReviewAction("APPROVE");
                  setBillType("");
                  setExpenseCategory("VENDOR_BILL");
                  setSalesPayStatus("UNPAID");
                  setReviewComment("Approved following financial inspection.");
                }}
                className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-500 shadow-sm"
              >
                <Check className="h-3.5 w-3.5" />
                Approve
              </button>
              <button
                onClick={() => {
                  setReviewAction("REJECT");
                  setReviewComment("");
                }}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-600 text-white text-xs font-semibold hover:bg-rose-500 shadow-sm"
              >
                <X className="h-3.5 w-3.5" />
                Reject
              </button>
            </>
          )}
          {doc.status === "APPROVED" && (
            <Link
              href={
                doc.document_type.toLowerCase() === "sales invoice"
                  ? "/billing?tab=TAX_INVOICE"
                  : "/billing?tab=EXPENSE_BILLS"
              }
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-semibold hover:bg-emerald-100"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              {doc.document_type.toLowerCase() === "sales invoice"
                ? "View in Sales Bills"
                : doc.document_type.toLowerCase() === "expense bill"
                ? "View in Expense Bills"
                : "View in Billing"}
            </Link>
          )}
        </div>
      </div>

      {/* Main Two-Column View */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left Column: Original Document / OCR Viewer (5 Columns) */}
        <div className="lg:col-span-5 bg-white rounded-xl border border-slate-200/80 shadow-sm p-4 flex flex-col h-[750px]">
          <div className="flex items-center justify-between pb-3 border-b border-slate-100 text-xs">
            <span className="font-bold text-slate-800 flex items-center gap-1.5">
              <FileText className="h-4 w-4 text-blue-600" />
              Document Text &amp; Layout
            </span>
            {/* Page Selector */}
            {doc.pages && doc.pages.length > 1 && (
              <div className="flex items-center gap-1">
                {doc.pages.map((p) => (
                  <button
                    key={p.page_number}
                    onClick={() => setSelectedPage(p.page_number)}
                    className={`px-2 py-0.5 rounded text-[11px] font-semibold ${
                      selectedPage === p.page_number
                        ? "bg-blue-600 text-white"
                        : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                    }`}
                  >
                    P{p.page_number}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* OCR Content Box */}
          <div className="flex-1 overflow-y-auto mt-3 p-4 rounded-lg bg-slate-900 text-slate-200 font-mono text-xs leading-relaxed whitespace-pre-wrap select-text">
            {currentPageText}
          </div>

          <div className="pt-3 border-t border-slate-100 flex items-center justify-between text-[11px] text-slate-400">
            <span>OCR Engine: {doc.pages?.[0]?.ocr_engine || "PyMuPDF"}</span>
            <span>Total Pages: {doc.pages?.length || 1}</span>
          </div>
        </div>

        {/* Right Column: Tabbed Data & Intelligence Suite (7 Columns) */}
        <div className="lg:col-span-7 bg-white rounded-xl border border-slate-200/80 shadow-sm flex flex-col h-[750px] overflow-hidden">
          {/* Navigation Tabs Header */}
          <div className="flex border-b border-slate-200 bg-slate-50/70 px-4 pt-2 overflow-x-auto text-xs shrink-0">
            <button
              onClick={() => setActiveTab("fields")}
              className={`px-4 py-2.5 font-semibold border-b-2 transition-colors whitespace-nowrap ${
                activeTab === "fields"
                  ? "border-blue-600 text-blue-600 bg-white rounded-t-lg"
                  : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
            >
              Extracted Fields
            </button>
            <button
              onClick={() => setActiveTab("lines")}
              className={`px-4 py-2.5 font-semibold border-b-2 transition-colors whitespace-nowrap ${
                activeTab === "lines"
                  ? "border-blue-600 text-blue-600 bg-white rounded-t-lg"
                  : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
            >
              Line Items ({invoice?.line_items?.length || 0})
            </button>
            <button
              onClick={() => setActiveTab("tax")}
              className={`px-4 py-2.5 font-semibold border-b-2 transition-colors whitespace-nowrap ${
                activeTab === "tax"
                  ? "border-blue-600 text-blue-600 bg-white rounded-t-lg"
                  : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
            >
              Tax Reconciliation
            </button>
            <button
              onClick={() => setActiveTab("validation")}
              className={`px-4 py-2.5 font-semibold border-b-2 transition-colors whitespace-nowrap flex items-center gap-1.5 ${
                activeTab === "validation"
                  ? "border-blue-600 text-blue-600 bg-white rounded-t-lg"
                  : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
            >
              Validations
              {validation?.errors?.length ? (
                <span className="h-4 w-4 rounded-full bg-rose-500 text-white text-[9px] flex items-center justify-center font-bold">
                  {validation.errors.length}
                </span>
              ) : null}
            </button>
            <button
              onClick={() => setActiveTab("duplicates")}
              className={`px-4 py-2.5 font-semibold border-b-2 transition-colors whitespace-nowrap flex items-center gap-1.5 ${
                activeTab === "duplicates"
                  ? "border-blue-600 text-blue-600 bg-white rounded-t-lg"
                  : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
            >
              Duplicates &amp; Anomalies
              {(doc.duplicates?.length || 0) + (doc.anomalies?.length || 0) > 0 && (
                <span className="h-4 w-4 rounded-full bg-amber-500 text-white text-[9px] flex items-center justify-center font-bold">
                  {(doc.duplicates?.length || 0) + (doc.anomalies?.length || 0)}
                </span>
              )}
            </button>
            <button
              onClick={() => setActiveTab("agents")}
              className={`px-4 py-2.5 font-semibold border-b-2 transition-colors whitespace-nowrap ${
                activeTab === "agents"
                  ? "border-blue-600 text-blue-600 bg-white rounded-t-lg"
                  : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
            >
              Agent Execution Traces
            </button>
          </div>

          {/* Tab Body */}
          <div className="p-6 flex-1 overflow-y-auto">
            {/* TAB 1: Extracted Fields */}
            {activeTab === "fields" && (
              <div className="space-y-6">
                <div className="flex items-center justify-between pb-3 border-b border-slate-100">
                  <div>
                    <h2 className="text-sm font-bold text-navy-900">Extracted Commercial Entities</h2>
                    <p className="text-xs text-slate-400">Structured data extracted with confidence scores</p>
                  </div>
                  {invoice && !editMode ? (
                    <button
                      onClick={() => setEditMode(true)}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-50 text-xs font-semibold"
                    >
                      <Edit3 className="h-3.5 w-3.5 text-blue-600" />
                      Correct Values
                    </button>
                  ) : editMode ? (
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => setEditMode(false)}
                        className="px-3 py-1.5 rounded-lg text-slate-500 hover:bg-slate-100 text-xs font-semibold"
                      >
                        Cancel
                      </button>
                      <button
                        onClick={handleSaveInvoiceEdits}
                        disabled={saving}
                        className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold"
                      >
                        <Save className="h-3.5 w-3.5" />
                        {saving ? "Revalidating..." : "Save & Revalidate"}
                      </button>
                    </div>
                  ) : null}
                </div>

                {editMode ? (
                  <div className="space-y-4 text-xs">
                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Invoice Number</label>
                        <input
                          type="text"
                          value={invoiceNumber}
                          onChange={(e) => setInvoiceNumber(e.target.value)}
                          className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs"
                        />
                      </div>
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Invoice Date (YYYY-MM-DD)</label>
                        <input
                          type="date"
                          value={invoiceDate}
                          onChange={(e) => setInvoiceDate(e.target.value)}
                          className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs"
                        />
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Supplier / Vendor Name</label>
                        <input
                          type="text"
                          value={supplierName}
                          onChange={(e) => setSupplierName(e.target.value)}
                          className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs"
                        />
                      </div>
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Supplier GSTIN</label>
                        <input
                          type="text"
                          value={supplierGstin}
                          onChange={(e) => setSupplierGstin(e.target.value)}
                          className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs font-mono"
                        />
                      </div>
                    </div>

                    <div className="grid grid-cols-3 gap-3">
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Subtotal (₹)</label>
                        <input
                          type="number"
                          step="0.01"
                          value={subtotal}
                          onChange={(e) => setSubtotal(Number(e.target.value))}
                          className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs"
                        />
                      </div>
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Total Tax (₹)</label>
                        <input
                          type="number"
                          step="0.01"
                          value={totalTax}
                          onChange={(e) => setTotalTax(Number(e.target.value))}
                          className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs"
                        />
                      </div>
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Grand Total (₹)</label>
                        <input
                          type="number"
                          step="0.01"
                          value={grandTotal}
                          onChange={(e) => setGrandTotal(Number(e.target.value))}
                          className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs font-bold"
                        />
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="grid grid-cols-2 gap-4 text-xs">
                    <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200/80">
                      <span className="text-slate-400 font-medium">Invoice Number</span>
                      <p className="text-sm font-bold text-navy-900 mt-1 font-mono">
                        {invoice?.invoice_number || "—"}
                      </p>
                    </div>

                    <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200/80">
                      <span className="text-slate-400 font-medium">Invoice Date</span>
                      <p className="text-sm font-bold text-navy-900 mt-1">
                        {formatDate(invoice?.invoice_date)}
                      </p>
                    </div>

                    <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200/80">
                      <span className="text-slate-400 font-medium">Supplier Name</span>
                      <p className="text-sm font-bold text-navy-900 mt-1">
                        {invoice?.supplier_name_raw || "—"}
                      </p>
                    </div>

                    <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200/80">
                      <span className="text-slate-400 font-medium">Supplier GSTIN</span>
                      <p className="text-sm font-bold text-navy-900 mt-1 font-mono">
                        {invoice?.supplier_gstin_raw || "—"}
                      </p>
                    </div>

                    <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200/80">
                      <span className="text-slate-400 font-medium">Customer (Billed To)</span>
                      <p className="text-sm font-bold text-navy-900 mt-1">
                        {invoice?.customer_name_raw || "—"}
                      </p>
                    </div>

                    <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200/80">
                      <span className="text-slate-400 font-medium">Grand Total</span>
                      <p className="text-sm font-bold text-emerald-700 mt-1">
                        {invoice?.grand_total ? formatCurrency(invoice.grand_total, invoice.currency) : "—"}
                      </p>
                    </div>
                  </div>
                )}

                {/* Extracted Fields Table */}
                <div className="pt-4 border-t border-slate-100">
                  <h3 className="text-xs font-bold mb-2 uppercase tracking-wider text-slate-500">
                    Field-Level Confidence &amp; Evidence
                  </h3>
                  <div className="space-y-1.5">
                    {doc.extracted_fields?.map((f) => (
                      <div
                        key={f.id}
                        className="flex items-center justify-between p-2 rounded bg-slate-50 text-xs border border-slate-100"
                      >
                        <span className="font-semibold text-slate-700">{f.field_name}</span>
                        <div className="flex items-center gap-3">
                          <span className="text-slate-900 font-mono">{f.field_value || "null"}</span>
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-semibold ${
                              f.confidence >= 0.9
                                ? "bg-emerald-100 text-emerald-800"
                                : "bg-amber-100 text-amber-800"
                            }`}
                          >
                            {(f.confidence * 100).toFixed(0)}%
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {/* TAB 2: Line Items */}
            {activeTab === "lines" && (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-bold text-navy-900">Extracted Line Items</h2>
                  <span className="text-xs text-slate-500">
                    {invoice?.line_items?.length || 0} items identified
                  </span>
                </div>

                <div className="overflow-x-auto border border-slate-200 rounded-lg">
                  <table className="w-full text-left text-xs border-collapse">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold text-[11px]">
                      <tr>
                        <th className="p-2.5">#</th>
                        <th className="p-2.5">Description</th>
                        <th className="p-2.5">HSN/SAC</th>
                        <th className="p-2.5 text-right">Qty</th>
                        <th className="p-2.5 text-right">Unit Price</th>
                        <th className="p-2.5 text-right">Tax Rate</th>
                        <th className="p-2.5 text-right">Line Total</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {invoice?.line_items?.map((item) => (
                        <tr key={item.id || item.line_number} className="hover:bg-slate-50">
                          <td className="p-2.5 font-mono text-slate-500">{item.line_number}</td>
                          <td className="p-2.5 font-medium text-slate-800">{item.description}</td>
                          <td className="p-2.5 font-mono text-slate-600">{item.hsn_sac || "—"}</td>
                          <td className="p-2.5 text-right font-mono">{Number(item.quantity).toFixed(1)}</td>
                          <td className="p-2.5 text-right font-mono">{formatCurrency(item.unit_price)}</td>
                          <td className="p-2.5 text-right font-mono">{Number(item.tax_rate).toFixed(0)}%</td>
                          <td className="p-2.5 text-right font-bold text-slate-900 font-mono">
                            {formatCurrency(item.line_total)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* TAB 3: Tax Reconciliation */}
            {activeTab === "tax" && (
              <div className="space-y-4">
                <div>
                  <h2 className="text-sm font-bold text-navy-900">Tax Breakdown &amp; Arithmetic Audit</h2>
                  <p className="text-xs text-slate-400">Strict decimal verification of CGST, SGST, IGST totals</p>
                </div>

                <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3 text-xs">
                  <div className="flex justify-between py-1">
                    <span className="text-slate-600">Taxable Subtotal</span>
                    <span className="font-mono font-semibold text-slate-800">
                      {formatCurrency(invoice?.taxable_amount)}
                    </span>
                  </div>
                  <div className="flex justify-between py-1">
                    <span className="text-slate-600">Central GST (CGST)</span>
                    <span className="font-mono text-slate-800">{formatCurrency(invoice?.cgst)}</span>
                  </div>
                  <div className="flex justify-between py-1">
                    <span className="text-slate-600">State GST (SGST)</span>
                    <span className="font-mono text-slate-800">{formatCurrency(invoice?.sgst)}</span>
                  </div>
                  <div className="flex justify-between py-1">
                    <span className="text-slate-600">Integrated GST (IGST)</span>
                    <span className="font-mono text-slate-800">{formatCurrency(invoice?.igst)}</span>
                  </div>
                  <div className="flex justify-between py-1.5 border-t border-slate-200">
                    <span className="font-semibold text-slate-700">Total Tax Calculated</span>
                    <span className="font-mono font-bold text-slate-900">{formatCurrency(invoice?.total_tax)}</span>
                  </div>
                  <div className="flex justify-between py-2 border-t border-slate-200 text-sm">
                    <span className="font-bold text-navy-900">Reconciled Grand Total</span>
                    <span className="font-mono font-bold text-emerald-700">
                      {formatCurrency(invoice?.grand_total)}
                    </span>
                  </div>
                </div>
              </div>
            )}

            {/* TAB 4: Validations */}
            {activeTab === "validation" && (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="text-sm font-bold text-navy-900">Deterministic Validation Engine</h2>
                    <p className="text-xs text-slate-400">Mathematical rules &amp; GST compliance verification</p>
                  </div>
                  <span
                    className={`px-2.5 py-1 rounded-full text-xs font-bold ${
                      validation?.status === "PASSED"
                        ? "bg-emerald-100 text-emerald-800"
                        : validation?.status === "WARNING"
                        ? "bg-amber-100 text-amber-800"
                        : "bg-rose-100 text-rose-800"
                    }`}
                  >
                    {validation?.status || "UNKNOWN"}
                  </span>
                </div>

                {/* Errors */}
                {validation?.errors && validation.errors.length > 0 && (
                  <div className="space-y-2">
                    <p className="text-xs font-bold text-rose-700 uppercase">Validation Errors ({validation.errors.length})</p>
                    {validation.errors.map((err, i) => (
                      <div key={i} className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800">
                        <span className="font-bold">{err.field}:</span> {err.message}
                      </div>
                    ))}
                  </div>
                )}

                {/* Warnings */}
                {validation?.warnings && validation.warnings.length > 0 && (
                  <div className="space-y-2">
                    <p className="text-xs font-bold text-amber-700 uppercase">Validation Warnings ({validation.warnings.length})</p>
                    {validation.warnings.map((w, i) => (
                      <div key={i} className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800">
                        <span className="font-bold">{w.field}:</span> {w.message}
                      </div>
                    ))}
                  </div>
                )}

                {/* Explanations */}
                <div className="pt-2 border-t border-slate-100">
                  <p className="text-xs font-bold text-slate-700 uppercase mb-2">Field Reconciliation Explanations</p>
                  <div className="space-y-1.5 text-xs text-slate-600">
                    {validation?.field_explanations &&
                      Object.entries(validation.field_explanations).map(([k, v]) => (
                        <div key={k} className="p-2 rounded bg-slate-50 border border-slate-100">
                          <span className="font-semibold text-slate-800">{k}:</span> {String(v)}
                        </div>
                      ))}
                  </div>
                </div>
              </div>
            )}

            {/* TAB 5: Duplicates & Anomalies */}
            {activeTab === "duplicates" && (
              <div className="space-y-6">
                <div>
                  <h2 className="text-sm font-bold text-navy-900">Duplicate Matching &amp; Anomaly Detection</h2>
                  <p className="text-xs text-slate-400">Cryptographic hashes and statistical anomaly findings</p>
                </div>

                {/* Duplicates */}
                <div>
                  <h3 className="text-xs font-bold text-slate-700 uppercase mb-2">Duplicate Matches Detected</h3>
                  {doc.duplicates && doc.duplicates.length > 0 ? (
                    <div className="space-y-2">
                      {doc.duplicates.map((m) => (
                        <div key={m.id} className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs">
                          <div className="flex items-center justify-between font-bold text-amber-900">
                            <span>Match Type: {m.match_type}</span>
                            <span>Score: {(m.match_score * 100).toFixed(0)}%</span>
                          </div>
                          <p className="text-amber-800 mt-1">{m.match_details?.reason || "Duplicate detected"}</p>
                          <Link
                            href={`/documents/view?id=${m.matched_document_id}`}
                            className="text-[11px] text-blue-600 hover:underline mt-1 inline-flex items-center gap-1 font-semibold"
                          >
                            View Conflicting Document <ExternalLink className="h-3 w-3" />
                          </Link>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-emerald-600 bg-emerald-50 p-3 rounded-lg border border-emerald-200">
                      ✓ No duplicate invoices or cryptographic hash collisions detected.
                    </p>
                  )}
                </div>

                {/* Anomalies */}
                <div>
                  <h3 className="text-xs font-bold text-slate-700 uppercase mb-2">Statistical Anomalies</h3>
                  {doc.anomalies && doc.anomalies.length > 0 ? (
                    <div className="space-y-2">
                      {doc.anomalies.map((a) => (
                        <div key={a.id} className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs">
                          <div className="flex items-center justify-between font-bold text-rose-900">
                            <span>{a.anomaly_type}</span>
                            <span className="px-2 py-0.5 rounded bg-rose-200 text-rose-900 text-[10px]">
                              {a.severity}
                            </span>
                          </div>
                          <p className="text-rose-800 mt-1">{a.description}</p>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-emerald-600 bg-emerald-50 p-3 rounded-lg border border-emerald-200">
                      ✓ No statistical deviations or tax slab anomalies detected.
                    </p>
                  )}
                </div>
              </div>
            )}

            {/* TAB 6: Agents Timeline */}
            {activeTab === "agents" && (
              <div className="space-y-4">
                <div>
                  <h2 className="text-sm font-bold text-navy-900">Multi-Agent Execution Timeline</h2>
                  <p className="text-xs text-slate-400">Step-by-step trace of LangGraph node execution</p>
                </div>

                <div className="space-y-3">
                  {doc.agent_executions?.map((exec) => (
                    <div key={exec.id} className="p-3.5 rounded-lg bg-slate-50 border border-slate-200 text-xs">
                      <div className="flex items-center justify-between font-bold text-navy-900">
                        <span className="flex items-center gap-2">
                          <Cpu className="h-4 w-4 text-blue-600" />
                          {exec.agent_name}
                        </span>
                        <span className="px-2 py-0.5 rounded bg-emerald-100 text-emerald-800 text-[10px]">
                          {exec.status}
                        </span>
                      </div>
                      <div className="grid grid-cols-3 gap-2 mt-2 pt-2 border-t border-slate-200/80 text-[11px] text-slate-500 font-mono">
                        <span>Latency: {exec.latency_ms} ms</span>
                        <span>Tokens: {exec.tokens_used}</span>
                        <span>Cost: ${Number(exec.cost_usd).toFixed(6)}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Approve (Sales vs Expense) / Reject Modal */}
      {reviewAction && (
        <div className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-2xl max-w-lg w-full p-6 text-left shadow-2xl border border-slate-200">
            <h2 className="text-base font-bold text-navy-900">
              {reviewAction === "APPROVE" ? "Approve & Classify Bill" : "Reject Document"}
            </h2>
            <p className="text-xs text-slate-500 mt-1">
              Document: <span className="font-semibold text-slate-800">{doc.file_name}</span>
              {doc.invoice?.grand_total ? (
                <span className="ml-2 font-mono font-bold text-navy-900">
                  ({formatCurrency(doc.invoice.grand_total)})
                </span>
              ) : null}
            </p>

            {reviewAction === "APPROVE" && (
              <div className="mt-4 space-y-3">
                <p className="text-xs font-semibold text-slate-700">
                  Is this a Sales Bill or an Expense Bill? <span className="text-rose-600">*</span>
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
                      <span className="text-xs font-bold text-navy-900">Expense Bill</span>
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
                required={reviewAction === "REJECT"}
                placeholder={reviewAction === "REJECT" ? "State exact reason for rejection..." : "Add reviewer notes..."}
                value={reviewComment}
                onChange={(e) => setReviewComment(e.target.value)}
                rows={2}
                className="w-full bg-slate-50 border border-slate-200 rounded-lg p-2.5 text-xs text-slate-800 focus:outline-none focus:border-blue-500"
              />
            </div>

            <div className="mt-6 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => {
                  setReviewAction(null);
                  setBillType("");
                }}
                className="px-4 py-2 rounded-lg text-xs font-semibold text-slate-600 hover:bg-slate-100"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={
                  reviewSubmitting ||
                  (reviewAction === "REJECT" && !reviewComment.trim()) ||
                  (reviewAction === "APPROVE" && !billType)
                }
                onClick={handleReviewSubmit}
                className={`px-4 py-2 rounded-lg text-xs font-semibold text-white shadow-sm disabled:opacity-50 ${
                  reviewAction === "APPROVE" ? "bg-emerald-600 hover:bg-emerald-500" : "bg-rose-600 hover:bg-rose-500"
                }`}
              >
                {reviewSubmitting
                  ? "Submitting..."
                  : reviewAction === "APPROVE"
                  ? billType
                    ? `Confirm as ${billType === "SALES" ? "Sales Bill" : "Expense Bill"}`
                    : "Select Sales or Expense Bill"
                  : "Confirm Rejection"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
