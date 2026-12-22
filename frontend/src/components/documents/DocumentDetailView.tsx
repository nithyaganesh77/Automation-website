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
  ArrowRightLeft,
  Plus,
  Trash2,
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

interface EditableLineItem {
  line_number: number;
  description: string;
  hsn_sac: string;
  quantity: number;
  unit: string;
  unit_price: number;
  discount: number;
  tax_rate: number;
  tax_amount: number;
  line_total: number;
}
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
  const [reviewAction, setReviewAction] = useState<"APPROVE" | "REJECT" | "RECLASSIFY" | null>(null);
  const [billType, setBillType] = useState<"SALES" | "EXPENSE" | "">("");
  const [expenseCategory, setExpenseCategory] = useState("VENDOR_BILL");
  const [salesPayStatus, setSalesPayStatus] = useState<"UNPAID" | "PAID">("UNPAID");
  const [reviewComment, setReviewComment] = useState("");
  const [reviewSubmitting, setReviewSubmitting] = useState(false);
  const [selectedPage, setSelectedPage] = useState(1);
  const [showLayoutPanel, setShowLayoutPanel] = useState(true);
  const [editMode, setEditMode] = useState(false);
  const [editLinesMode, setEditLinesMode] = useState(false);
  const [editTaxMode, setEditTaxMode] = useState(false);
  const [editingFieldId, setEditingFieldId] = useState<string | null>(null);
  const [editingFieldValue, setEditingFieldValue] = useState("");

  // Editable Invoice Form State (all fields)
  const [invoiceNumber, setInvoiceNumber] = useState("");
  const [invoiceDate, setInvoiceDate] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [purchaseOrderNumber, setPurchaseOrderNumber] = useState("");
  const [paymentTerms, setPaymentTerms] = useState("");
  const [currency, setCurrency] = useState("INR");
  const [supplierName, setSupplierName] = useState("");
  const [supplierGstin, setSupplierGstin] = useState("");
  const [supplierAddress, setSupplierAddress] = useState("");
  const [customerName, setCustomerName] = useState("");
  const [customerGstin, setCustomerGstin] = useState("");
  const [customerAddress, setCustomerAddress] = useState("");
  const [subtotal, setSubtotal] = useState<number>(0);
  const [taxableAmount, setTaxableAmount] = useState<number>(0);
  const [cgst, setCgst] = useState<number>(0);
  const [sgst, setSgst] = useState<number>(0);
  const [igst, setIgst] = useState<number>(0);
  const [totalTax, setTotalTax] = useState<number>(0);
  const [discount, setDiscount] = useState<number>(0);
  const [otherCharges, setOtherCharges] = useState<number>(0);
  const [grandTotal, setGrandTotal] = useState<number>(0);
  const [editableLines, setEditableLines] = useState<EditableLineItem[]>([]);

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
        const inv = data.invoice;
        setInvoiceNumber(inv.invoice_number || "");
        setInvoiceDate(inv.invoice_date || "");
        setDueDate(inv.due_date || "");
        setPurchaseOrderNumber(inv.purchase_order_number || "");
        setPaymentTerms(inv.payment_terms || "");
        setCurrency(inv.currency || "INR");
        setSupplierName(inv.supplier_name_raw || "");
        setSupplierGstin(inv.supplier_gstin_raw || "");
        setSupplierAddress(inv.supplier_address_raw || "");
        setCustomerName(inv.customer_name_raw || "");
        setCustomerGstin(inv.customer_gstin_raw || "");
        setCustomerAddress(inv.customer_address_raw || "");
        setSubtotal(Number(inv.subtotal || 0));
        setTaxableAmount(Number(inv.taxable_amount || 0));
        setCgst(Number(inv.cgst || 0));
        setSgst(Number(inv.sgst || 0));
        setIgst(Number(inv.igst || 0));
        setTotalTax(Number(inv.total_tax || 0));
        setDiscount(Number(inv.discount || 0));
        setOtherCharges(Number(inv.other_charges || 0));
        setGrandTotal(Number(inv.grand_total || 0));
        setEditableLines(
          (inv.line_items || []).map((li, idx) => ({
            line_number: li.line_number || idx + 1,
            description: li.description || "",
            hsn_sac: li.hsn_sac || "",
            quantity: Number(li.quantity || 1),
            unit: li.unit || "Nos",
            unit_price: Number(li.unit_price || 0),
            discount: Number(li.discount || 0),
            tax_rate: Number(li.tax_rate || 0),
            tax_amount: Number(li.tax_amount || 0),
            line_total: Number(li.line_total || 0),
          }))
        );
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
        due_date: dueDate || null,
        purchase_order_number: purchaseOrderNumber || null,
        payment_terms: paymentTerms || null,
        currency: currency || "INR",
        supplier_name_raw: supplierName,
        supplier_gstin_raw: supplierGstin,
        supplier_address_raw: supplierAddress || null,
        customer_name_raw: customerName,
        customer_gstin_raw: customerGstin || null,
        customer_address_raw: customerAddress || null,
        subtotal,
        taxable_amount: taxableAmount,
        cgst,
        sgst,
        igst,
        total_tax: totalTax,
        discount,
        other_charges: otherCharges,
        grand_total: grandTotal,
      });
      setEditMode(false);
      setEditTaxMode(false);
      await fetchDocument(documentId);
    } catch (err: any) {
      alert(err.message || "Failed to save edits");
    } finally {
      setSaving(false);
    }
  };

  const handleSaveLineItems = async () => {
    if (!doc?.invoice) return;
    setSaving(true);
    try {
      const normalized = editableLines.map((li, idx) => ({
        line_number: idx + 1,
        description: li.description.trim() || `Item ${idx + 1}`,
        hsn_sac: li.hsn_sac || null,
        quantity: Number(li.quantity || 0),
        unit: li.unit || "Nos",
        unit_price: Number(li.unit_price || 0),
        discount: Number(li.discount || 0),
        tax_rate: Number(li.tax_rate || 0),
        tax_amount: Number(li.tax_amount || 0),
        line_total: Number(li.line_total || 0),
      }));
      await api.patch(`/invoices/${doc.invoice.id}`, { line_items: normalized });
      setEditLinesMode(false);
      await fetchDocument(documentId);
    } catch (err: any) {
      alert(err.message || "Failed to save line items");
    } finally {
      setSaving(false);
    }
  };

  const updateEditableLine = (index: number, field: keyof EditableLineItem, raw: any, recalc = false) => {
    setEditableLines((prev) => {
      const next = [...prev];
      const row = { ...next[index], [field]: raw };
      if (recalc) {
        const base = Math.max(0, Number(row.quantity || 0) * Number(row.unit_price || 0) - Number(row.discount || 0));
        const taxAmt = Number((base * (Number(row.tax_rate || 0) / 100)).toFixed(2));
        row.tax_amount = taxAmt;
        row.line_total = Number((base + taxAmt).toFixed(2));
      }
      next[index] = row;
      return next;
    });
  };

  const addEditableLine = () => {
    setEditableLines((prev) => [
      ...prev,
      {
        line_number: prev.length + 1,
        description: "",
        hsn_sac: "",
        quantity: 1,
        unit: "Nos",
        unit_price: 0,
        discount: 0,
        tax_rate: 18,
        tax_amount: 0,
        line_total: 0,
      },
    ]);
  };

  const removeEditableLine = (index: number) => {
    setEditableLines((prev) => prev.filter((_, i) => i !== index));
  };

  const handleSaveExtractedField = async (fieldId: string) => {
    if (!doc) return;
    setSaving(true);
    try {
      await api.patch(`/documents/${doc.id}/fields/${fieldId}`, {
        field_value: editingFieldValue,
      });
      setEditingFieldId(null);
      await fetchDocument(doc.id);
    } catch (err: any) {
      alert(err.message || "Failed to save field");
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
    if ((reviewAction === "APPROVE" || reviewAction === "RECLASSIFY") && !billType) {
      alert("Please choose whether this is a Sales Bill or a Purchase / Expense Bill.");
      return;
    }
    setReviewSubmitting(true);
    try {
      const endpoint =
        reviewAction === "APPROVE"
          ? "approve"
          : reviewAction === "RECLASSIFY"
          ? "reclassify"
          : "reject";
      const payload: Record<string, any> = {
        action: reviewAction,
        comments: reviewComment,
      };
      if (reviewAction === "APPROVE" || reviewAction === "RECLASSIFY") {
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

        <div className="flex flex-wrap items-center gap-2">
          {!showLayoutPanel && (
            <button
              onClick={() => setShowLayoutPanel(true)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-blue-200 bg-blue-50 text-xs font-semibold text-blue-700 hover:bg-blue-100 shadow-sm"
              title="Reopen Document Text & Layout panel"
            >
              <FileText className="h-3.5 w-3.5" />
              Show Text &amp; Layout
            </button>
          )}
          <button
            onClick={handleReprocess}
            disabled={reprocessing || !doc.file_path || doc.file_path.startsWith("purged:")}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50 shadow-sm disabled:opacity-50 hidden sm:flex"
            title={
              !doc.file_path || doc.file_path.startsWith("purged:")
                ? "Raw PDF deleted after extraction to save storage"
                : "Re-run OCR & AI extraction"
            }
          >
            <RotateCcw className={`h-3.5 w-3.5 ${reprocessing ? "animate-spin" : ""}`} />
            {reprocessing ? "Reprocessing..." : "Reprocess"}
          </button>
          {!doc.file_path || doc.file_path.startsWith("purged:") ? (
            <span
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-emerald-200 bg-emerald-50 text-[11px] font-semibold text-emerald-700"
              title="Raw PDF was automatically deleted after extraction to keep hosting storage at $0. All extracted text, fields, line items, and totals are saved."
            >
              Raw PDF cleaned (data saved)
            </span>
          ) : (
            <button
              onClick={handleDownloadOriginal}
              disabled={downloading}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50 shadow-sm disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" />
              {downloading ? "Downloading..." : "Download Original"}
            </button>
          )}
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
            <>
              <button
                onClick={() => {
                  const isCurrentlySales = doc.document_type.toLowerCase() === "sales invoice";
                  setReviewAction("RECLASSIFY");
                  setBillType(isCurrentlySales ? "EXPENSE" : "SALES");
                  setExpenseCategory("VENDOR_BILL");
                  setSalesPayStatus("UNPAID");
                  setReviewComment(
                    `Switched from ${isCurrentlySales ? "Sales Bill" : "Purchase / Expense Bill"} to ${
                      isCurrentlySales ? "Purchase / Expense Bill" : "Sales Bill"
                    }.`
                  );
                }}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-50 border border-indigo-200 text-indigo-800 text-xs font-semibold hover:bg-indigo-100"
                title="Change classification between Sales and Purchase / Expense"
              >
                <ArrowRightLeft className="h-3.5 w-3.5" />
                {doc.document_type.toLowerCase() === "sales invoice"
                  ? "Move to Purchase / Expense"
                  : "Move to Sales"}
              </button>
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
            </>
          )}
          <button
            onClick={() => {
              if (typeof window !== "undefined" && window.history.length > 1) {
                router.back();
              } else {
                router.push("/documents");
              }
            }}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-slate-700 hover:bg-slate-100 shadow-sm"
            title="Close document view"
          >
            <X className="h-3.5 w-3.5" />
            Close
          </button>
        </div>
      </div>

      {/* Main Two-Column View */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left Column: Original Document / OCR Viewer (5 Columns) */}
        {showLayoutPanel && (
          <div className="lg:col-span-5 bg-white rounded-xl border border-slate-200/80 shadow-sm p-4 flex flex-col h-[750px]">
            <div className="flex items-center justify-between gap-2 pb-3 border-b border-slate-100 text-xs">
              <span className="font-bold text-slate-800 flex items-center gap-1.5">
                <FileText className="h-4 w-4 text-blue-600" />
                Document Text &amp; Layout
              </span>
              <div className="flex items-center gap-2">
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
                <button
                  onClick={() => setShowLayoutPanel(false)}
                  className="p-1 rounded-md border border-slate-200 text-slate-500 hover:text-slate-800 hover:bg-slate-100"
                  title="Close Text & Layout panel"
                  aria-label="Close Text & Layout panel"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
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
        )}

        {/* Right Column: Tabbed Data & Intelligence Suite (7 or 12 Columns) */}
        <div
          className={`${
            showLayoutPanel ? "lg:col-span-7" : "lg:col-span-12"
          } bg-white rounded-xl border border-slate-200/80 shadow-sm flex flex-col h-[750px] overflow-hidden`}
        >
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
                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Invoice Number</label>
                        <input
                          type="text"
                          value={invoiceNumber}
                          onChange={(e) => setInvoiceNumber(e.target.value)}
                          className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs font-mono"
                        />
                      </div>
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Invoice Date</label>
                        <input
                          type="date"
                          value={invoiceDate}
                          onChange={(e) => setInvoiceDate(e.target.value)}
                          className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs"
                        />
                      </div>
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Due Date</label>
                        <input
                          type="date"
                          value={dueDate}
                          onChange={(e) => setDueDate(e.target.value)}
                          className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs"
                        />
                      </div>
                    </div>

                    <div className="grid grid-cols-3 gap-3">
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">PO / LPO Number</label>
                        <input
                          type="text"
                          value={purchaseOrderNumber}
                          onChange={(e) => setPurchaseOrderNumber(e.target.value)}
                          className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs"
                        />
                      </div>
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Payment Terms</label>
                        <input
                          type="text"
                          value={paymentTerms}
                          onChange={(e) => setPaymentTerms(e.target.value)}
                          className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs"
                        />
                      </div>
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Currency</label>
                        <input
                          type="text"
                          value={currency}
                          onChange={(e) => setCurrency(e.target.value.toUpperCase())}
                          className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs font-mono"
                        />
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-3">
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
                          onChange={(e) => setSupplierGstin(e.target.value.toUpperCase())}
                          className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs font-mono"
                        />
                      </div>
                    </div>
                    <div>
                      <label className="font-semibold text-slate-700 block mb-1">Supplier Address</label>
                      <textarea
                        rows={2}
                        value={supplierAddress}
                        onChange={(e) => setSupplierAddress(e.target.value)}
                        className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-1.5 text-xs"
                      />
                    </div>

                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Customer (Billed To)</label>
                        <input
                          type="text"
                          value={customerName}
                          onChange={(e) => setCustomerName(e.target.value)}
                          className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs"
                        />
                      </div>
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Customer GSTIN</label>
                        <input
                          type="text"
                          value={customerGstin}
                          onChange={(e) => setCustomerGstin(e.target.value.toUpperCase())}
                          className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs font-mono"
                        />
                      </div>
                    </div>
                    <div>
                      <label className="font-semibold text-slate-700 block mb-1">Customer Address</label>
                      <textarea
                        rows={2}
                        value={customerAddress}
                        onChange={(e) => setCustomerAddress(e.target.value)}
                        className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-1.5 text-xs"
                      />
                    </div>

                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2 border-t border-slate-100">
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Subtotal (₹)</label>
                        <input type="number" step="0.01" value={subtotal} onChange={(e) => setSubtotal(Number(e.target.value))} className="w-full bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-2 text-xs font-mono" />
                      </div>
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Taxable (₹)</label>
                        <input type="number" step="0.01" value={taxableAmount} onChange={(e) => setTaxableAmount(Number(e.target.value))} className="w-full bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-2 text-xs font-mono" />
                      </div>
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">CGST (₹)</label>
                        <input type="number" step="0.01" value={cgst} onChange={(e) => setCgst(Number(e.target.value))} className="w-full bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-2 text-xs font-mono" />
                      </div>
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">SGST (₹)</label>
                        <input type="number" step="0.01" value={sgst} onChange={(e) => setSgst(Number(e.target.value))} className="w-full bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-2 text-xs font-mono" />
                      </div>
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">IGST (₹)</label>
                        <input type="number" step="0.01" value={igst} onChange={(e) => setIgst(Number(e.target.value))} className="w-full bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-2 text-xs font-mono" />
                      </div>
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Total Tax (₹)</label>
                        <input type="number" step="0.01" value={totalTax} onChange={(e) => setTotalTax(Number(e.target.value))} className="w-full bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-2 text-xs font-mono" />
                      </div>
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Discount (₹)</label>
                        <input type="number" step="0.01" value={discount} onChange={(e) => setDiscount(Number(e.target.value))} className="w-full bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-2 text-xs font-mono" />
                      </div>
                      <div>
                        <label className="font-semibold text-slate-700 block mb-1">Round Off / Other (₹)</label>
                        <input type="number" step="0.01" value={otherCharges} onChange={(e) => setOtherCharges(Number(e.target.value))} className="w-full bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-2 text-xs font-mono" />
                      </div>
                    </div>
                    <div>
                      <label className="font-semibold text-slate-700 block mb-1">Grand Total (₹)</label>
                      <input type="number" step="0.01" value={grandTotal} onChange={(e) => setGrandTotal(Number(e.target.value))} className="w-full sm:w-56 bg-emerald-50 border border-emerald-300 rounded-lg px-3 py-2 text-sm font-bold text-emerald-900 font-mono" />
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
                      <span className="text-slate-400 font-medium">Due Date / PO #</span>
                      <p className="text-sm font-bold text-navy-900 mt-1">
                        {invoice?.due_date ? formatDate(invoice.due_date) : "—"} {invoice?.purchase_order_number ? `· PO: ${invoice.purchase_order_number}` : ""}
                      </p>
                    </div>

                    <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200/80">
                      <span className="text-slate-400 font-medium">Payment Terms</span>
                      <p className="text-sm font-bold text-navy-900 mt-1">
                        {invoice?.payment_terms || "—"}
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
                    {doc.extracted_fields?.map((f) => {
                      const isEditing = editingFieldId === f.id;
                      return (
                        <div
                          key={f.id}
                          className="flex items-center justify-between gap-2 p-2 rounded bg-slate-50 text-xs border border-slate-100"
                        >
                          <span className="font-semibold text-slate-700 shrink-0">{f.field_name}</span>
                          <div className="flex items-center gap-2 min-w-0 flex-1 justify-end">
                            {isEditing ? (
                              <>
                                <input
                                  type="text"
                                  value={editingFieldValue}
                                  onChange={(e) => setEditingFieldValue(e.target.value)}
                                  className="bg-white border border-blue-400 rounded px-2 py-1 text-xs font-mono text-slate-900 w-48 max-w-full focus:outline-none"
                                />
                                <button
                                  onClick={() => handleSaveExtractedField(f.id)}
                                  disabled={saving}
                                  className="px-2 py-1 rounded bg-blue-600 text-white text-[10px] font-semibold hover:bg-blue-500"
                                >
                                  Save
                                </button>
                                <button
                                  onClick={() => setEditingFieldId(null)}
                                  className="px-2 py-1 rounded text-slate-500 text-[10px] hover:bg-slate-200"
                                >
                                  Cancel
                                </button>
                              </>
                            ) : (
                              <>
                                <span className="text-slate-900 font-mono truncate max-w-[240px]">
                                  {f.field_value || "null"}
                                </span>
                                <span
                                  className={`px-2 py-0.5 rounded text-[10px] font-semibold shrink-0 ${
                                    f.confidence >= 0.9
                                      ? "bg-emerald-100 text-emerald-800"
                                      : "bg-amber-100 text-amber-800"
                                  }`}
                                >
                                  {(f.confidence * 100).toFixed(0)}%
                                </span>
                                <button
                                  onClick={() => {
                                    setEditingFieldId(f.id);
                                    setEditingFieldValue(f.field_value || "");
                                  }}
                                  className="p-1 rounded text-slate-400 hover:text-blue-600 hover:bg-blue-50 shrink-0"
                                  title={`Edit ${f.field_name}`}
                                >
                                  <Edit3 className="h-3 w-3" />
                                </button>
                              </>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>
            )}

            {/* TAB 2: Line Items */}
            {activeTab === "lines" && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-bold text-navy-900">Extracted Line Items</h2>
                    <span className="text-xs text-slate-500">
                      {(editLinesMode ? editableLines.length : invoice?.line_items?.length) || 0} items
                    </span>
                  </div>
                  {invoice && !editLinesMode ? (
                    <button
                      onClick={() => setEditLinesMode(true)}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-50 text-xs font-semibold"
                    >
                      <Edit3 className="h-3.5 w-3.5 text-blue-600" />
                      Edit Line Items
                    </button>
                  ) : editLinesMode ? (
                    <div className="flex items-center gap-2">
                      <button
                        onClick={addEditableLine}
                        className="flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100 text-xs font-semibold"
                      >
                        <Plus className="h-3.5 w-3.5" /> Add Row
                      </button>
                      <button
                        onClick={() => {
                          setEditLinesMode(false);
                          if (doc.invoice) {
                            setEditableLines(
                              (doc.invoice.line_items || []).map((li, idx) => ({
                                line_number: li.line_number || idx + 1,
                                description: li.description || "",
                                hsn_sac: li.hsn_sac || "",
                                quantity: Number(li.quantity || 1),
                                unit: li.unit || "Nos",
                                unit_price: Number(li.unit_price || 0),
                                discount: Number(li.discount || 0),
                                tax_rate: Number(li.tax_rate || 0),
                                tax_amount: Number(li.tax_amount || 0),
                                line_total: Number(li.line_total || 0),
                              }))
                            );
                          }
                        }}
                        className="px-2.5 py-1.5 rounded-lg text-slate-500 hover:bg-slate-100 text-xs font-semibold"
                      >
                        Cancel
                      </button>
                      <button
                        onClick={handleSaveLineItems}
                        disabled={saving}
                        className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold disabled:opacity-50"
                      >
                        <Save className="h-3.5 w-3.5" />
                        {saving ? "Saving..." : "Save Line Items"}
                      </button>
                    </div>
                  ) : null}
                </div>

                <div className="overflow-x-auto border border-slate-200 rounded-lg">
                  <table className="w-full text-left text-xs border-collapse">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold text-[11px]">
                      <tr>
                        <th className="p-2">#</th>
                        <th className="p-2">Description</th>
                        <th className="p-2">HSN/SAC</th>
                        <th className="p-2 text-right">Qty</th>
                        <th className="p-2 text-right">Unit Price</th>
                        <th className="p-2 text-right">Tax %</th>
                        <th className="p-2 text-right">Line Total</th>
                        <th className="p-2 text-right">{editLinesMode ? "Del" : "Edit"}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {editLinesMode ? (
                        editableLines.map((item, idx) => (
                          <tr key={idx} className="bg-blue-50/20">
                            <td className="p-1.5 font-mono text-slate-500">{idx + 1}</td>
                            <td className="p-1.5">
                              <input
                                type="text"
                                value={item.description}
                                onChange={(e) => updateEditableLine(idx, "description", e.target.value)}
                                className="w-44 bg-white border border-slate-300 rounded px-1.5 py-1 text-xs"
                              />
                            </td>
                            <td className="p-1.5">
                              <input
                                type="text"
                                value={item.hsn_sac}
                                onChange={(e) => updateEditableLine(idx, "hsn_sac", e.target.value)}
                                className="w-20 bg-white border border-slate-300 rounded px-1.5 py-1 text-xs font-mono"
                              />
                            </td>
                            <td className="p-1.5 text-right">
                              <input
                                type="number"
                                step="0.01"
                                value={item.quantity}
                                onChange={(e) => updateEditableLine(idx, "quantity", Number(e.target.value), true)}
                                className="w-16 bg-white border border-slate-300 rounded px-1.5 py-1 text-xs font-mono text-right"
                              />
                            </td>
                            <td className="p-1.5 text-right">
                              <input
                                type="number"
                                step="0.01"
                                value={item.unit_price}
                                onChange={(e) => updateEditableLine(idx, "unit_price", Number(e.target.value), true)}
                                className="w-20 bg-white border border-slate-300 rounded px-1.5 py-1 text-xs font-mono text-right"
                              />
                            </td>
                            <td className="p-1.5 text-right">
                              <input
                                type="number"
                                step="0.01"
                                value={item.tax_rate}
                                onChange={(e) => updateEditableLine(idx, "tax_rate", Number(e.target.value), true)}
                                className="w-14 bg-white border border-slate-300 rounded px-1.5 py-1 text-xs font-mono text-right"
                              />
                            </td>
                            <td className="p-1.5 text-right">
                              <input
                                type="number"
                                step="0.01"
                                value={item.line_total}
                                onChange={(e) => updateEditableLine(idx, "line_total", Number(e.target.value), false)}
                                className="w-24 bg-white border border-slate-300 rounded px-1.5 py-1 text-xs font-mono font-bold text-right"
                              />
                            </td>
                            <td className="p-1.5 text-right">
                              <button
                                onClick={() => removeEditableLine(idx)}
                                className="p-1 rounded text-rose-500 hover:bg-rose-50"
                                title="Remove Row"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </td>
                          </tr>
                        ))
                      ) : (
                        invoice?.line_items?.map((item) => (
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
                            <td className="p-2.5 text-right">
                              <button
                                onClick={() => setEditLinesMode(true)}
                                className="p-1 rounded text-slate-400 hover:text-blue-600 hover:bg-blue-50"
                                title="Edit Line Items"
                              >
                                <Edit3 className="h-3 w-3" />
                              </button>
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* TAB 3: Tax Reconciliation */}
            {activeTab === "tax" && (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="text-sm font-bold text-navy-900">Tax Breakdown &amp; Arithmetic Audit</h2>
                    <p className="text-xs text-slate-400">Strict decimal verification of CGST, SGST, IGST totals</p>
                  </div>
                  {invoice && !editTaxMode ? (
                    <button
                      onClick={() => setEditTaxMode(true)}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-50 text-xs font-semibold"
                    >
                      <Edit3 className="h-3.5 w-3.5 text-blue-600" />
                      Edit Taxes &amp; Totals
                    </button>
                  ) : editTaxMode ? (
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => setEditTaxMode(false)}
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
                        {saving ? "Saving..." : "Save & Revalidate"}
                      </button>
                    </div>
                  ) : null}
                </div>

                {editTaxMode ? (
                  <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 grid grid-cols-2 gap-3 text-xs">
                    {[
                      { label: "Subtotal (₹)", value: subtotal, set: setSubtotal },
                      { label: "Taxable Subtotal (₹)", value: taxableAmount, set: setTaxableAmount },
                      { label: "Central GST (CGST) (₹)", value: cgst, set: setCgst },
                      { label: "State GST (SGST) (₹)", value: sgst, set: setSgst },
                      { label: "Integrated GST (IGST) (₹)", value: igst, set: setIgst },
                      { label: "Total Tax (₹)", value: totalTax, set: setTotalTax },
                      { label: "Discount (₹)", value: discount, set: setDiscount },
                      { label: "Round Off / Other Charges (₹)", value: otherCharges, set: setOtherCharges },
                    ].map((row) => (
                      <div key={row.label}>
                        <label className="font-semibold text-slate-700 block mb-1">{row.label}</label>
                        <input
                          type="number"
                          step="0.01"
                          value={row.value}
                          onChange={(e) => row.set(Number(e.target.value))}
                          className="w-full bg-white border border-slate-300 rounded-lg px-3 py-2 text-xs font-mono"
                        />
                      </div>
                    ))}
                    <div className="col-span-2 pt-2 border-t border-slate-200">
                      <label className="font-bold text-navy-900 block mb-1">Reconciled Grand Total (₹)</label>
                      <input
                        type="number"
                        step="0.01"
                        value={grandTotal}
                        onChange={(e) => setGrandTotal(Number(e.target.value))}
                        className="w-full sm:w-56 bg-emerald-50 border border-emerald-300 rounded-lg px-3 py-2 text-sm font-bold text-emerald-900 font-mono"
                      />
                    </div>
                  </div>
                ) : (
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
                    <div className="flex justify-between py-1">
                      <span className="text-slate-600">Discount</span>
                      <span className="font-mono text-slate-800">{formatCurrency(invoice?.discount)}</span>
                    </div>
                    <div className="flex justify-between py-1">
                      <span className="text-slate-600">Round Off / Other Charges</span>
                      <span className="font-mono text-slate-800">{formatCurrency(invoice?.other_charges)}</span>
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
                )}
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
              {reviewAction === "APPROVE"
                ? "Approve & Classify Bill"
                : reviewAction === "RECLASSIFY"
                ? "Switch Document: Sales or Purchase / Expense"
                : "Reject Document"}
            </h2>
            <p className="text-xs text-slate-500 mt-1">
              Document: <span className="font-semibold text-slate-800">{doc.file_name}</span>
              {doc.invoice?.grand_total ? (
                <span className="ml-2 font-mono font-bold text-navy-900">
                  ({formatCurrency(doc.invoice.grand_total)})
                </span>
              ) : null}
            </p>

            {(reviewAction === "APPROVE" || reviewAction === "RECLASSIFY") && (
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
                  ((reviewAction === "APPROVE" || reviewAction === "RECLASSIFY") && !billType)
                }
                onClick={handleReviewSubmit}
                className={`px-4 py-2 rounded-lg text-xs font-semibold text-white shadow-sm disabled:opacity-50 ${
                  reviewAction === "REJECT"
                    ? "bg-rose-600 hover:bg-rose-500"
                    : "bg-emerald-600 hover:bg-emerald-500"
                }`}
              >
                {reviewSubmitting
                  ? "Submitting..."
                  : reviewAction === "APPROVE"
                  ? billType
                    ? `Confirm as ${billType === "SALES" ? "Sales Bill" : "Purchase / Expense Bill"}`
                    : "Select Sales or Purchase / Expense"
                  : reviewAction === "RECLASSIFY"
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
