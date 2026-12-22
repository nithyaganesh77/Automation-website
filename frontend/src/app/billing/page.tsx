"use client";

import { useEffect, useState } from "react";
import {
  Receipt,
  Plus,
  Search,
  Printer,
  Share2,
  Truck,
  QrCode,
  ArrowRightLeft,
  Trash2,
  X,
  RefreshCw,
  FileText,
  Download,
  CheckCircle2,
  IndianRupee,
} from "lucide-react";
import { api } from "@/lib/api-client";
import { formatCurrency } from "@/lib/utils";
import { SalesDocument, Party, InventoryItem, BusinessExpense, DocumentListResponse, DocumentSummary } from "@/types";

const DOC_TYPES = [
  { id: "ALL", label: "All Documents" },
  { id: "TAX_INVOICE", label: "Sales / GST Tax Invoice" },
  { id: "EXPENSE_BILLS", label: "Expense Bills" },
  { id: "PAYMENT_ACKNOWLEDGEMENT", label: "Fee Payments / Acknowledgements" },
  { id: "QUOTATION", label: "Quotation / Estimate" },
  { id: "PROFORMA_INVOICE", label: "Proforma Invoice" },
  { id: "DELIVERY_CHALLAN", label: "Delivery Challan" },
  { id: "PURCHASE_ORDER", label: "Purchase Order" },
  { id: "CREDIT_NOTE", label: "Credit Note" },
  { id: "DEBIT_NOTE", label: "Debit Note" },
  { id: "BILL_OF_SUPPLY", label: "Bill of Supply" },
];

interface DraftItem {
  inventory_item_id?: string;
  item_name: string;
  hsn_sac: string;
  quantity: number;
  unit: string;
  unit_price: number;
  discount_percent: number;
  tax_rate: number;
}

export default function BillingPage() {
  const [docs, setDocs] = useState<SalesDocument[]>([]);
  const [expenses, setExpenses] = useState<BusinessExpense[]>([]);
  const [approvedDocs, setApprovedDocs] = useState<DocumentSummary[]>([]);
  const [academyDash, setAcademyDash] = useState<any>(null);
  const [parties, setParties] = useState<Party[]>([]);
  const [inventory, setInventory] = useState<InventoryItem[]>([]);
  const [activeType, setActiveType] = useState("ALL");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);

  // Modals
  const [createOpen, setCreateOpen] = useState(false);
  const [printDoc, setPrintDoc] = useState<SalesDocument | null>(null);
  const [ewbDoc, setEwbDoc] = useState<SalesDocument | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Create Form State
  const [docType, setDocType] = useState("TAX_INVOICE");
  const [docDate, setDocDate] = useState(new Date().toISOString().slice(0, 10));
  const [dueDate, setDueDate] = useState("");
  const [partyId, setPartyId] = useState("");
  const [partyName, setPartyName] = useState("");
  const [partyGstin, setPartyGstin] = useState("");
  const [partyPhone, setPartyPhone] = useState("");
  const [partyState, setPartyState] = useState("Karnataka");
  const [partyAddress, setPartyAddress] = useState("");
  const [isInterstate, setIsInterstate] = useState(false);
  const [amountPaid, setAmountPaid] = useState(0);
  const [paymentMode, setPaymentMode] = useState("UPI");
  const [notes, setNotes] = useState("Thank you for your business!");
  const [items, setItems] = useState<DraftItem[]>([
    { item_name: "", hsn_sac: "", quantity: 1, unit: "PCS", unit_price: 0, discount_percent: 0, tax_rate: 18 },
  ]);

  // E-Way Bill Form State
  const [transporterName, setTransporterName] = useState("");
  const [vehicleNumber, setVehicleNumber] = useState("");
  const [transportMode, setTransportMode] = useState("ROAD");
  const [fromPincode, setFromPincode] = useState("560001");
  const [toPincode, setToPincode] = useState("400001");
  const [distanceKm, setDistanceKm] = useState("");

  const fetchAll = async () => {
    setLoading(true);
    try {
      const qs = new URLSearchParams();
      if (activeType !== "ALL" && activeType !== "PAYMENT_ACKNOWLEDGEMENT") {
        qs.set("document_type", activeType);
      }
      if (search) qs.set("search", search);
      const [docsData, expData, appDocsRes, acadData, partiesData, invData] = await Promise.all([
        activeType === "PAYMENT_ACKNOWLEDGEMENT" || activeType === "EXPENSE_BILLS"
          ? Promise.resolve([] as SalesDocument[])
          : api.get<SalesDocument[]>(`/billing${qs.toString() ? `?${qs.toString()}` : ""}`),
        activeType === "ALL" || activeType === "EXPENSE_BILLS"
          ? api.get<BusinessExpense[]>(`/expenses${search ? `?search=${encodeURIComponent(search)}` : ""}`).catch(() => [] as BusinessExpense[])
          : Promise.resolve([] as BusinessExpense[]),
        activeType === "ALL" || activeType === "EXPENSE_BILLS" || activeType === "TAX_INVOICE"
          ? api.get<DocumentListResponse>("/documents?status=APPROVED&page=1&page_size=50").catch(() => null)
          : Promise.resolve(null),
        activeType === "ALL" || activeType === "PAYMENT_ACKNOWLEDGEMENT"
          ? api.get<any>("/integrations/academy/dashboard?mock_mode=false").catch(() => null)
          : Promise.resolve(null),
        api.get<Party[]>("/parties"),
        api.get<InventoryItem[]>("/inventory"),
      ]);
      setDocs(docsData);
      setExpenses(expData || []);
      setApprovedDocs(appDocsRes?.items || []);
      setAcademyDash(acadData);
      setParties(partiesData);
      setInventory(invData);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAll();
  }, [activeType, search]);

  useEffect(() => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      if (params.get("new") === "true") {
        setCreateOpen(true);
      }
      const tabParam = params.get("tab");
      if (tabParam && DOC_TYPES.some((t) => t.id === tabParam)) {
        setActiveType(tabParam);
      }
    }
  }, []);

  const handleSelectParty = (id: string) => {
    setPartyId(id);
    const p = parties.find((x) => x.id === id);
    if (p) {
      setPartyName(p.name);
      setPartyGstin(p.gstin || "");
      setPartyPhone(p.phone || "");
      setPartyState(p.state || "Karnataka");
      setPartyAddress(p.address || "");
    }
  };

  const handleSelectInventoryItem = (index: number, invId: string) => {
    const prod = inventory.find((x) => x.id === invId);
    const updated = [...items];
    if (prod) {
      updated[index] = {
        ...updated[index],
        inventory_item_id: prod.id,
        item_name: prod.name,
        hsn_sac: prod.hsn_sac || "",
        unit: prod.unit,
        unit_price: Number(prod.sale_price),
        tax_rate: Number(prod.tax_rate),
      };
    } else {
      updated[index].inventory_item_id = undefined;
    }
    setItems(updated);
  };

  const updateItemField = (index: number, field: keyof DraftItem, value: any) => {
    const updated = [...items];
    (updated[index] as any)[field] = value;
    setItems(updated);
  };

  const addItemRow = () => {
    setItems([
      ...items,
      { item_name: "", hsn_sac: "", quantity: 1, unit: "PCS", unit_price: 0, discount_percent: 0, tax_rate: 18 },
    ]);
  };

  const removeItemRow = (index: number) => {
    if (items.length <= 1) return;
    setItems(items.filter((_, i) => i !== index));
  };

  // Live preview totals
  const liveTotals = items.reduce(
    (acc, it) => {
      const gross = (Number(it.quantity) || 0) * (Number(it.unit_price) || 0);
      const disc = gross * ((Number(it.discount_percent) || 0) / 100);
      const taxable = gross - disc;
      const taxRate = docType === "BILL_OF_SUPPLY" ? 0 : Number(it.tax_rate) || 0;
      const tax = taxable * (taxRate / 100);
      acc.taxable += taxable;
      acc.tax += tax;
      acc.total += taxable + tax;
      return acc;
    },
    { taxable: 0, tax: 0, total: 0 }
  );

  const handleCreateDocument = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!partyName.trim()) {
      alert("Please enter or select a Customer / Party Name.");
      return;
    }
    const validItems = items.filter((i) => i.item_name.trim());
    if (validItems.length === 0) {
      alert("Please add at least one product or service.");
      return;
    }

    setSubmitting(true);
    try {
      await api.post("/billing", {
        document_type: docType,
        document_date: docDate,
        due_date: dueDate || null,
        party_id: partyId || null,
        party_name: partyName,
        party_gstin: partyGstin || null,
        party_address: partyAddress || null,
        party_state: partyState || null,
        party_phone: partyPhone || null,
        place_of_supply: partyState || null,
        is_interstate: isInterstate,
        amount_paid: Number(amountPaid) || 0,
        payment_mode: paymentMode,
        notes,
        items: validItems,
      });
      setCreateOpen(false);
      setPartyId("");
      setPartyName("");
      setPartyGstin("");
      setPartyPhone("");
      setAmountPaid(0);
      setItems([{ item_name: "", hsn_sac: "", quantity: 1, unit: "PCS", unit_price: 0, discount_percent: 0, tax_rate: 18 }]);
      await fetchAll();
    } catch (err: any) {
      alert(err.message || "Failed to create document");
    } finally {
      setSubmitting(false);
    }
  };

  const handleConvertToInvoice = async (id: string) => {
    if (!confirm("Convert this document into an official GST Tax Invoice?")) return;
    try {
      await api.post(`/billing/${id}/convert`, {});
      await fetchAll();
    } catch (err: any) {
      alert(err.message || "Conversion failed");
    }
  };

  const handleGenerateEInvoice = async (id: string) => {
    try {
      const updated = await api.post<SalesDocument>(`/billing/${id}/e-invoice`, {});
      setPrintDoc(updated);
      await fetchAll();
    } catch (err: any) {
      alert(err.message || "Failed to generate E-Invoice IRN");
    }
  };

  const handleGenerateEWayBill = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ewbDoc) return;
    setSubmitting(true);
    try {
      await api.post(`/billing/${ewbDoc.id}/eway-bill`, {
        transporter_name: transporterName || null,
        vehicle_number: vehicleNumber || null,
        transport_mode: transportMode,
        from_pincode: fromPincode,
        to_pincode: toPincode,
        distance_km: distanceKm ? Number(distanceKm) : null,
      });
      setEwbDoc(null);
      await fetchAll();
    } catch (err: any) {
      alert(err.message || "Failed to generate E-Way Bill");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDownloadEwbJson = async (doc: SalesDocument) => {
    try {
      const payload = await api.get<any>(`/billing/${doc.id}/eway-json`);
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `EWayBill_${doc.document_number}.json`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err: any) {
      alert(err.message || "Failed to export E-Way Bill JSON");
    }
  };

  const handleWhatsAppShare = (doc: SalesDocument) => {
    const label = doc.document_type.replace(/_/g, " ");
    const msg = `Hello ${doc.party_name},\n\nHere are the details for your *${label}*:\nDocument No: *${doc.document_number}*\nDate: ${doc.document_date}\nTotal Amount: *${formatCurrency(doc.grand_total)}*\nPayment Status: ${doc.payment_status}${doc.ewb_number ? `\nE-Way Bill No: ${doc.ewb_number}` : ""}\n\nThank you for your business!`;
    const phone = (doc.party_phone || "").replace(/[^0-9]/g, "");
    const url = phone
      ? `https://wa.me/${phone.length === 10 ? `91${phone}` : phone}?text=${encodeURIComponent(msg)}`
      : `https://wa.me/?text=${encodeURIComponent(msg)}`;
    window.open(url, "_blank");
  };

  const handleDeleteDoc = async (id: string) => {
    if (!confirm("Delete this billing document permanently?")) return;
    try {
      await api.delete(`/billing/${id}`);
      await fetchAll();
    } catch (err: any) {
      alert(err.message || "Delete failed");
    }
  };

  const handleDeleteExpense = async (id: string) => {
    if (!confirm("Delete this expense bill permanently?")) return;
    try {
      await api.delete(`/expenses/${id}`);
      await fetchAll();
    } catch (err: any) {
      alert(err.message || "Delete failed");
    }
  };

  const feeReceipts = (
    activeType === "ALL" || activeType === "PAYMENT_ACKNOWLEDGEMENT"
      ? academyDash?.recent_receipts || []
      : []
  ).filter((r: any) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      String(r.invoice_number || "").toLowerCase().includes(q) ||
      String(r.student_name || "").toLowerCase().includes(q) ||
      String(r.student_ia_number || "").toLowerCase().includes(q)
    );
  });

  const handleFeeWhatsAppShare = (r: any) => {
    const label = String(r.document_type || "PAYMENT_ACKNOWLEDGEMENT").replace(/_/g, " ");
    const msg = `Hello,\n\nHere are the fee payment details for *${r.student_name || "Student"}* (${r.student_ia_number || ""}):\nDocument No: *${r.invoice_number}*\nDocument Type: ${label}\nAmount Paid: *${formatCurrency(r.payment_amount)}*\nCumulative Paid: ${formatCurrency(r.total_paid_snapshot)}\nRemaining Balance: ${formatCurrency(r.remaining_balance_snapshot)}`;
    window.open(`https://wa.me/?text=${encodeURIComponent(msg)}`, "_blank");
  };

  const handleRemoveFeePayment = async (r: any) => {
    if (
      !confirm(
        `Remove payment "${r.invoice_number}" (${formatCurrency(r.payment_amount)}) for ${r.student_name || r.student_ia_number}?`
      )
    ) {
      return;
    }
    try {
      await api.delete(`/integrations/academy/payments/${r.id}?confirm_delete=true`);
      await fetchAll();
    } catch (err: any) {
      alert(err.message || "Failed to remove payment");
    }
  };

  const feeCollected =
    activeType === "ALL" || activeType === "PAYMENT_ACKNOWLEDGEMENT"
      ? Number(academyDash?.total_collected || 0)
      : 0;
  const feePending =
    activeType === "ALL" || activeType === "PAYMENT_ACKNOWLEDGEMENT"
      ? Number(academyDash?.total_outstanding || 0)
      : 0;
  const feeGst = (
    activeType === "ALL" || activeType === "PAYMENT_ACKNOWLEDGEMENT"
      ? academyDash?.recent_receipts || []
      : []
  ).reduce(
    (s: number, r: any) =>
      s + (r.is_gst_applicable ? Number(r.cgst || 0) + Number(r.sgst || 0) + Number(r.igst || 0) : 0),
    0
  );

  const linkedDocIds = new Set<string>();
  const docRe = /\[DOC:([^\]]+)\]/;
  docs.forEach((d) => {
    const m = d.notes?.match(docRe);
    if (m?.[1]) linkedDocIds.add(m[1]);
  });
  expenses.forEach((e) => {
    const m = e.notes?.match(docRe);
    if (m?.[1]) linkedDocIds.add(m[1]);
  });
  const legacyApprovedDocs = approvedDocs.filter((d) => {
    if (linkedDocIds.has(d.id) || Number(d.grand_total || 0) <= 0) return false;
    const isSales = d.document_type.toLowerCase() === "sales invoice";
    if (activeType === "TAX_INVOICE" && !isSales) return false;
    if (activeType === "EXPENSE_BILLS" && isSales) return false;
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      String(d.invoice_number || "").toLowerCase().includes(q) ||
      String(d.supplier_name || "").toLowerCase().includes(q) ||
      String(d.customer_name || "").toLowerCase().includes(q) ||
      String(d.file_name || "").toLowerCase().includes(q)
    );
  });
  const legacySalesTotal = legacyApprovedDocs
    .filter((d) => d.document_type.toLowerCase() === "sales invoice")
    .reduce((s, d) => s + Number(d.grand_total || 0), 0);
  const legacyExpenseTotal = legacyApprovedDocs
    .filter((d) => d.document_type.toLowerCase() !== "sales invoice")
    .reduce((s, d) => s + Number(d.grand_total || 0), 0);
  const legacySalesGst = legacyApprovedDocs
    .filter((d) => d.document_type.toLowerCase() === "sales invoice")
    .reduce((s, d) => s + Number(d.total_tax || 0), 0);

  const totalSales =
    docs
      .filter((d) => d.document_type === "TAX_INVOICE" || d.document_type === "BILL_OF_SUPPLY")
      .reduce((s, d) => s + Number(d.grand_total), 0) +
    legacySalesTotal +
    feeCollected;
  const totalExpenses = expenses.reduce((s, e) => s + Number(e.total_amount || 0), 0) + legacyExpenseTotal;
  const totalGstCollected =
    docs
      .filter((d) => d.document_type === "TAX_INVOICE")
      .reduce((s, d) => s + Number(d.total_tax), 0) +
    legacySalesGst +
    feeGst;
  const totalUnpaid =
    docs
      .filter((d) => (d.document_type === "TAX_INVOICE" || d.document_type === "BILL_OF_SUPPLY") && d.payment_status !== "PAID")
      .reduce((s, d) => s + (Number(d.grand_total) - Number(d.amount_paid)), 0) + feePending;

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-5">
        <div>
          <h1 className="text-2xl font-bold text-navy-900 tracking-tight">Sales, Expense Bills &amp; Billing</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Track approved Sales Bills, Expense Bills, Quotations, GST Tax Invoices, E-Way Bills &amp; E-Invoices in one place.
          </p>
        </div>
        <button
          onClick={() => setCreateOpen(true)}
          className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 text-white text-xs font-bold shadow-md shadow-emerald-600/25 hover:-translate-y-0.5 active:scale-95 transition-all"
        >
          <Plus className="h-4 w-4" />
          <span>Create New Bill / Quote</span>
        </button>
      </div>

      {/* KPI Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-5 bg-white rounded-2xl border border-slate-200/90 shadow-sm card-interactive flex items-center justify-between">
          <div>
            <p className="text-xs font-semibold text-slate-500 uppercase">Total Sales Billed</p>
            <p className="text-2xl font-bold text-emerald-700 mt-1">{formatCurrency(totalSales)}</p>
          </div>
          <div className="p-3 rounded-xl bg-emerald-50 text-emerald-600 border border-emerald-100">
            <IndianRupee className="h-5 w-5" />
          </div>
        </div>
        <div className="p-5 bg-white rounded-2xl border border-slate-200/90 shadow-sm card-interactive flex items-center justify-between">
          <div>
            <p className="text-xs font-semibold text-slate-500 uppercase">Total Expense Bills</p>
            <p className="text-2xl font-bold text-indigo-700 mt-1">{formatCurrency(totalExpenses)}</p>
          </div>
          <div className="p-3 rounded-xl bg-indigo-50 text-indigo-600 border border-indigo-100">
            <FileText className="h-5 w-5" />
          </div>
        </div>
        <div className="p-5 bg-white rounded-2xl border border-slate-200/90 shadow-sm card-interactive flex items-center justify-between">
          <div>
            <p className="text-xs font-semibold text-slate-500 uppercase">GST Tax Collected</p>
            <p className="text-2xl font-bold text-blue-700 mt-1">{formatCurrency(totalGstCollected)}</p>
          </div>
          <div className="p-3 rounded-xl bg-blue-50 text-blue-600 border border-blue-100">
            <Receipt className="h-5 w-5" />
          </div>
        </div>
        <div className="p-5 bg-white rounded-2xl border border-slate-200/90 shadow-sm card-interactive flex items-center justify-between">
          <div>
            <p className="text-xs font-semibold text-slate-500 uppercase">Pending Collection</p>
            <p className="text-2xl font-bold text-amber-600 mt-1">{formatCurrency(totalUnpaid)}</p>
          </div>
          <div className="p-3 rounded-xl bg-amber-50 text-amber-600 border border-amber-100">
            <FileText className="h-5 w-5" />
          </div>
        </div>
      </div>

      {/* Document Type Filter Pills & Search */}
      <div className="bg-white p-4 rounded-2xl border border-slate-200/80 shadow-sm space-y-3">
        <div className="flex flex-wrap gap-1.5">
          {DOC_TYPES.map((t) => (
            <button
              key={t.id}
              onClick={() => setActiveType(t.id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                activeType === t.id
                  ? "bg-navy-900 text-white shadow-sm"
                  : "bg-slate-100 text-slate-600 hover:bg-slate-200"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="relative max-w-sm">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search by invoice #, party name, or GSTIN..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full bg-slate-50 border border-slate-200 rounded-lg pl-9 pr-4 py-2 text-xs text-slate-800 focus:outline-none focus:border-blue-500"
          />
        </div>
      </div>

      {/* Documents Table */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold uppercase text-[11px]">
                <th className="py-3 px-4">Doc Number & Type</th>
                <th className="py-3 px-4">Customer / Party</th>
                <th className="py-3 px-4">Date</th>
                <th className="py-3 px-4">E-Way / E-Invoice</th>
                <th className="py-3 px-4 text-right">Grand Total</th>
                <th className="py-3 px-4 text-center">Payment</th>
                <th className="py-3 px-4 text-right">Quick Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-slate-400">
                    <RefreshCw className="h-6 w-6 animate-spin mx-auto text-blue-600 mb-2" />
                    Loading billing documents...
                  </td>
                </tr>
              ) : docs.length === 0 && expenses.length === 0 && legacyApprovedDocs.length === 0 && feeReceipts.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-14 text-center text-slate-400">
                    <Receipt className="h-8 w-8 mx-auto text-slate-300 mb-2" />
                    <p className="font-semibold text-slate-600">No billing, expense, or fee documents yet</p>
                    <p className="text-xs mt-1">Approve an uploaded bill or click &quot;Create New Bill / Quote&quot; to get started.</p>
                  </td>
                </tr>
              ) : (
                <>
                  {legacyApprovedDocs.map((d) => {
                    const isSales = d.document_type.toLowerCase() === "sales invoice";
                    return (
                      <tr key={`legacy-${d.id}`} className="hover:bg-slate-50/80 transition-colors">
                        <td className="py-3.5 px-4">
                          <p className="font-bold text-navy-900">{d.invoice_number || d.file_name}</p>
                          <span
                            className={`inline-block mt-0.5 px-2 py-0.5 rounded border text-[10px] font-bold ${
                              isSales
                                ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                                : "bg-indigo-50 text-indigo-700 border-indigo-200"
                            }`}
                          >
                            {isSales ? "SALES · APPROVED BILL" : "EXPENSE · APPROVED BILL"}
                          </span>
                        </td>
                        <td className="py-3.5 px-4">
                          <p className="font-semibold text-slate-900">
                            {(isSales ? d.customer_name : d.supplier_name) || d.supplier_name || d.file_name}
                          </p>
                          <p className="text-[11px] text-slate-500">{d.file_name}</p>
                        </td>
                        <td className="py-3.5 px-4 text-slate-600">{d.invoice_date || d.created_at.slice(0, 10)}</td>
                        <td className="py-3.5 px-4">
                          <span className="inline-flex items-center px-2 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-semibold">
                            {Number(d.total_tax || 0) > 0 ? "GST Included" : "Non-GST"}
                          </span>
                        </td>
                        <td className="py-3.5 px-4 text-right font-mono font-bold text-navy-900">
                          {formatCurrency(d.grand_total || 0)}
                          <span className="block text-[10px] text-slate-400 font-normal">
                            GST: {formatCurrency(d.total_tax || 0)}
                          </span>
                        </td>
                        <td className="py-3.5 px-4 text-center">
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                              isSales ? "bg-emerald-100 text-emerald-800" : "bg-indigo-100 text-indigo-800"
                            }`}
                          >
                            APPROVED
                          </span>
                        </td>
                        <td className="py-3.5 px-4 text-right">
                          <a
                            href={`/documents/view?id=${d.id}`}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-blue-100 text-slate-700 hover:text-blue-700 text-[11px] font-semibold transition-colors"
                          >
                            View
                          </a>
                        </td>
                      </tr>
                    );
                  })}
                  {expenses.map((exp) => (
                    <tr key={`exp-${exp.id}`} className="hover:bg-slate-50/80 transition-colors">
                      <td className="py-3.5 px-4">
                        <p className="font-bold text-navy-900">{exp.reference_no || exp.title}</p>
                        <span className="inline-block mt-0.5 px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200 text-[10px] font-bold">
                          EXPENSE · {exp.category.replace(/_/g, " ")}
                        </span>
                      </td>
                      <td className="py-3.5 px-4">
                        <p className="font-semibold text-slate-900">{exp.vendor_name || exp.title}</p>
                        <p className="text-[11px] text-slate-500 font-mono">{exp.vendor_gstin || "Purchase / Expense"}</p>
                      </td>
                      <td className="py-3.5 px-4 text-slate-600">{exp.expense_date}</td>
                      <td className="py-3.5 px-4">
                        <span className="inline-flex items-center px-2 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-semibold">
                          {exp.is_gst_eligible ? "ITC Eligible (GST)" : "Non-GST Expense"}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 text-right font-mono font-bold text-indigo-900">
                        {formatCurrency(exp.total_amount)}
                        <span className="block text-[10px] text-slate-400 font-normal">
                          GST: {formatCurrency(exp.gst_amount)}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 text-center">
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-indigo-100 text-indigo-800">
                          EXPENSE
                        </span>
                      </td>
                      <td className="py-3.5 px-4">
                        <div className="flex items-center justify-end gap-1.5">
                          <button
                            onClick={() => handleDeleteExpense(exp.id)}
                            className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors"
                            title="Delete Expense Bill"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                  {feeReceipts.map((r: any) => {
                    const isFeePaid = Number(r.remaining_balance_snapshot) <= 0;
                    const gstAmt = r.is_gst_applicable
                      ? Number(r.cgst || 0) + Number(r.sgst || 0) + Number(r.igst || 0)
                      : 0;
                    const displayDate =
                      r.payment_date ||
                      (r.payment_detection_timestamp ? String(r.payment_detection_timestamp).slice(0, 10) : "") ||
                      (r.created_at ? String(r.created_at).slice(0, 10) : "—");
                    return (
                      <tr key={`fee-${r.id}`} className="hover:bg-slate-50/80 transition-colors">
                        <td className="py-3.5 px-4">
                          <p className="font-bold text-navy-900">{r.invoice_number}</p>
                          <span className="inline-block mt-0.5 px-2 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200 text-[10px] font-bold">
                            {String(r.document_type || "PAYMENT_ACKNOWLEDGEMENT").replace(/_/g, " ")}
                          </span>
                        </td>
                        <td className="py-3.5 px-4">
                          <p className="font-semibold text-slate-900">{r.student_name || "Student"}</p>
                          <p className="text-[11px] text-slate-500 font-mono">
                            {r.student_ia_number || "—"}
                            {r.academic_year ? ` · AY ${r.academic_year}` : ""}
                          </p>
                        </td>
                        <td className="py-3.5 px-4 text-slate-600">{displayDate}</td>
                        <td className="py-3.5 px-4">
                          <span className="inline-flex items-center px-2 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-semibold">
                            Fee Payment · {r.is_gst_applicable ? "GST" : "Non-GST"}
                          </span>
                        </td>
                        <td className="py-3.5 px-4 text-right font-mono font-bold text-navy-900">
                          {formatCurrency(r.payment_amount)}
                          <span className="block text-[10px] text-slate-500 font-normal">
                            Paid: {formatCurrency(r.total_paid_snapshot)} · Bal: {formatCurrency(r.remaining_balance_snapshot)}
                            {gstAmt > 0 ? ` · GST: ${formatCurrency(gstAmt)}` : ""}
                          </span>
                        </td>
                        <td className="py-3.5 px-4 text-center">
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                              isFeePaid ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"
                            }`}
                          >
                            {isFeePaid ? "PAID" : "PARTIAL"}
                          </span>
                        </td>
                        <td className="py-3.5 px-4">
                          <div className="flex items-center justify-end gap-1.5">
                            <a
                              href={r.pdf_download_url}
                              target="_blank"
                              rel="noreferrer"
                              className="p-1.5 rounded-lg bg-slate-100 hover:bg-blue-100 text-slate-700 hover:text-blue-700 transition-colors"
                              title="Download Fee Document PDF"
                            >
                              <Download className="h-3.5 w-3.5" />
                            </a>
                            <button
                              onClick={() => handleFeeWhatsAppShare(r)}
                              className="p-1.5 rounded-lg bg-emerald-50 hover:bg-emerald-100 text-emerald-700 transition-colors"
                              title="Share on WhatsApp"
                            >
                              <Share2 className="h-3.5 w-3.5" />
                            </button>
                            <button
                              onClick={() => handleRemoveFeePayment(r)}
                              className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors"
                              title="Remove Payment"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                  {docs.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-3.5 px-4">
                      <p className="font-bold text-navy-900">{doc.document_number}</p>
                      <span className="inline-block mt-0.5 px-2 py-0.5 rounded bg-blue-50 text-blue-700 text-[10px] font-bold">
                        {doc.document_type.replace(/_/g, " ")}
                      </span>
                    </td>
                    <td className="py-3.5 px-4">
                      <p className="font-semibold text-slate-900">{doc.party_name}</p>
                      <p className="text-[11px] text-slate-500 font-mono">{doc.party_gstin || "Unregistered / B2C"}</p>
                    </td>
                    <td className="py-3.5 px-4 text-slate-600">{doc.document_date}</td>
                    <td className="py-3.5 px-4 space-y-1">
                      {doc.ewb_number ? (
                        <div className="flex items-center gap-1 text-[10px] font-semibold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded w-fit">
                          <Truck className="h-3 w-3" /> EWB: {doc.ewb_number}
                        </div>
                      ) : (
                        <button
                          onClick={() => setEwbDoc(doc)}
                          className="text-[10px] font-semibold text-indigo-600 hover:underline flex items-center gap-1"
                        >
                          <Truck className="h-3 w-3" /> + Generate E-Way Bill
                        </button>
                      )}
                      {doc.irn_number ? (
                        <div className="flex items-center gap-1 text-[10px] font-semibold text-blue-700 bg-blue-50 px-2 py-0.5 rounded w-fit">
                          <QrCode className="h-3 w-3" /> IRN Active
                        </div>
                      ) : doc.document_type === "TAX_INVOICE" ? (
                        <button
                          onClick={() => handleGenerateEInvoice(doc.id)}
                          className="text-[10px] font-semibold text-slate-500 hover:text-blue-600 flex items-center gap-1"
                        >
                          <QrCode className="h-3 w-3" /> + Generate E-Invoice
                        </button>
                      ) : null}
                    </td>
                    <td className="py-3.5 px-4 text-right font-mono font-bold text-navy-900">
                      {formatCurrency(doc.grand_total)}
                      <span className="block text-[10px] text-slate-400 font-normal">
                        GST: {formatCurrency(doc.total_tax)}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-center">
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                          doc.payment_status === "PAID"
                            ? "bg-emerald-100 text-emerald-800"
                            : doc.payment_status === "PARTIAL"
                            ? "bg-amber-100 text-amber-800"
                            : "bg-rose-100 text-rose-700"
                        }`}
                      >
                        {doc.payment_status}
                      </span>
                    </td>
                    <td className="py-3.5 px-4">
                      <div className="flex items-center justify-end gap-1.5">
                        <button
                          onClick={() => setPrintDoc(doc)}
                          className="p-1.5 rounded-lg bg-slate-100 hover:bg-blue-100 text-slate-700 hover:text-blue-700 transition-colors"
                          title="Print / Save PDF Invoice"
                        >
                          <Printer className="h-3.5 w-3.5" />
                        </button>
                        <button
                          onClick={() => handleWhatsAppShare(doc)}
                          className="p-1.5 rounded-lg bg-emerald-50 hover:bg-emerald-100 text-emerald-700 transition-colors"
                          title="Share on WhatsApp"
                        >
                          <Share2 className="h-3.5 w-3.5" />
                        </button>
                        {doc.ewb_number && (
                          <button
                            onClick={() => handleDownloadEwbJson(doc)}
                            className="p-1.5 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-700 transition-colors"
                            title="Download GST Portal E-Way Bill JSON"
                          >
                            <Download className="h-3.5 w-3.5" />
                          </button>
                        )}
                        {doc.document_type !== "TAX_INVOICE" && doc.status !== "CONVERTED" && (
                          <button
                            onClick={() => handleConvertToInvoice(doc.id)}
                            className="px-2 py-1 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-[10px] font-semibold flex items-center gap-1"
                            title="Convert to GST Tax Invoice"
                          >
                            <ArrowRightLeft className="h-3 w-3" /> To Invoice
                          </button>
                        )}
                        <button
                          onClick={() => handleDeleteDoc(doc.id)}
                          className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors"
                          title="Delete"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                </>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* CREATE DOCUMENT MODAL */}
      {createOpen && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4 z-50 overflow-y-auto">
          <div className="bg-white rounded-2xl max-w-4xl w-full max-h-[92vh] overflow-y-auto shadow-2xl border border-slate-200">
            <div className="sticky top-0 bg-white px-6 py-4 border-b border-slate-200 flex items-center justify-between z-10">
              <div>
                <h2 className="text-lg font-bold text-navy-900">Create GST Bill or Business Document</h2>
                <p className="text-xs text-slate-500">Auto-calculates CGST, SGST, IGST & updates your Stock & Party Khata</p>
              </div>
              <button onClick={() => setCreateOpen(false)} className="p-2 rounded-lg hover:bg-slate-100 text-slate-500">
                <X className="h-5 w-5" />
              </button>
            </div>

            <form onSubmit={handleCreateDocument} className="p-6 space-y-6">
              {/* Row 1: Doc Type & Dates */}
              <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Document Type</label>
                  <select
                    value={docType}
                    onChange={(e) => setDocType(e.target.value)}
                    className="w-full border border-slate-300 rounded-lg px-3 py-2 text-xs font-semibold text-navy-900 bg-slate-50"
                  >
                    {DOC_TYPES.filter((t) => t.id !== "ALL" && t.id !== "EXPENSE_BILLS" && t.id !== "PAYMENT_ACKNOWLEDGEMENT").map((t) => (
                      <option key={t.id} value={t.id}>{t.label}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Document Date</label>
                  <input
                    type="date"
                    required
                    value={docDate}
                    onChange={(e) => setDocDate(e.target.value)}
                    className="w-full border border-slate-300 rounded-lg px-3 py-2 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Due Date (Optional)</label>
                  <input
                    type="date"
                    value={dueDate}
                    onChange={(e) => setDueDate(e.target.value)}
                    className="w-full border border-slate-300 rounded-lg px-3 py-2 text-xs"
                  />
                </div>
              </div>

              {/* Row 2: Party Details */}
              <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <span className="text-xs font-bold text-navy-900 uppercase">Customer / Party Details</span>
                  <select
                    value={partyId}
                    onChange={(e) => handleSelectParty(e.target.value)}
                    className="border border-slate-300 rounded-lg px-3 py-1.5 text-xs bg-white"
                  >
                    <option value="">-- Select Saved Customer / Party --</option>
                    {parties.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} {p.gstin ? `(${p.gstin})` : ""}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                  <input
                    type="text"
                    required
                    placeholder="Customer / Business Name *"
                    value={partyName}
                    onChange={(e) => setPartyName(e.target.value)}
                    className="border border-slate-300 rounded-lg px-3 py-2 text-xs bg-white"
                  />
                  <input
                    type="text"
                    placeholder="GSTIN (15-digit optional)"
                    value={partyGstin}
                    onChange={(e) => setPartyGstin(e.target.value.toUpperCase())}
                    maxLength={15}
                    className="border border-slate-300 rounded-lg px-3 py-2 text-xs bg-white font-mono"
                  />
                  <input
                    type="text"
                    placeholder="Phone / WhatsApp"
                    value={partyPhone}
                    onChange={(e) => setPartyPhone(e.target.value)}
                    className="border border-slate-300 rounded-lg px-3 py-2 text-xs bg-white"
                  />
                  <input
                    type="text"
                    placeholder="Place of Supply (State)"
                    value={partyState}
                    onChange={(e) => setPartyState(e.target.value)}
                    className="border border-slate-300 rounded-lg px-3 py-2 text-xs bg-white"
                  />
                </div>
                <div className="flex items-center gap-2 pt-1">
                  <input
                    id="interstate"
                    type="checkbox"
                    checked={isInterstate}
                    onChange={(e) => setIsInterstate(e.target.checked)}
                    className="rounded border-slate-300 text-blue-600"
                  />
                  <label htmlFor="interstate" className="text-xs text-slate-700 font-medium">
                    Inter-State Supply (Apply <strong>IGST</strong> instead of CGST + SGST)
                  </label>
                </div>
              </div>

              {/* Row 3: Line Items */}
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-navy-900 uppercase">Products & Services</span>
                  <button
                    type="button"
                    onClick={addItemRow}
                    className="text-xs font-semibold text-blue-600 hover:underline flex items-center gap-1"
                  >
                    <Plus className="h-3.5 w-3.5" /> Add Another Item
                  </button>
                </div>

                <div className="space-y-2">
                  {items.map((it, idx) => (
                    <div key={idx} className="grid grid-cols-12 gap-2 items-center p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                      <div className="col-span-12 sm:col-span-4 space-y-1">
                        {inventory.length > 0 && (
                          <select
                            value={it.inventory_item_id || ""}
                            onChange={(e) => handleSelectInventoryItem(idx, e.target.value)}
                            className="w-full border border-blue-200 bg-blue-50/50 rounded px-2 py-1 text-[11px] text-blue-900"
                          >
                            <option value="">Pick from Stock & Inventory...</option>
                            {inventory.map((prod) => (
                              <option key={prod.id} value={prod.id}>
                                {prod.name} (₹{prod.sale_price} | Stock: {prod.current_stock} {prod.unit})
                              </option>
                            ))}
                          </select>
                        )}
                        <input
                          type="text"
                          required
                          placeholder="Item / Service Name"
                          value={it.item_name}
                          onChange={(e) => updateItemField(idx, "item_name", e.target.value)}
                          className="w-full border border-slate-300 rounded px-2.5 py-1.5 text-xs bg-white"
                        />
                      </div>
                      <input
                        type="text"
                        placeholder="HSN/SAC"
                        value={it.hsn_sac}
                        onChange={(e) => updateItemField(idx, "hsn_sac", e.target.value)}
                        className="col-span-4 sm:col-span-2 border border-slate-300 rounded px-2 py-1.5 text-xs bg-white font-mono"
                      />
                      <input
                        type="number"
                        step="0.01"
                        min="0.01"
                        placeholder="Qty"
                        value={it.quantity}
                        onChange={(e) => updateItemField(idx, "quantity", Number(e.target.value))}
                        className="col-span-4 sm:col-span-1 border border-slate-300 rounded px-2 py-1.5 text-xs bg-white"
                      />
                      <input
                        type="number"
                        step="0.01"
                        min="0"
                        placeholder="Rate ₹"
                        value={it.unit_price}
                        onChange={(e) => updateItemField(idx, "unit_price", Number(e.target.value))}
                        className="col-span-4 sm:col-span-2 border border-slate-300 rounded px-2 py-1.5 text-xs bg-white"
                      />
                      <select
                        value={it.tax_rate}
                        onChange={(e) => updateItemField(idx, "tax_rate", Number(e.target.value))}
                        className="col-span-6 sm:col-span-2 border border-slate-300 rounded px-2 py-1.5 text-xs bg-white"
                      >
                        <option value={0}>0% GST</option>
                        <option value={5}>5% GST</option>
                        <option value={12}>12% GST</option>
                        <option value={18}>18% GST</option>
                        <option value={28}>28% GST</option>
                      </select>
                      <div className="col-span-6 sm:col-span-1 flex justify-end">
                        <button
                          type="button"
                          onClick={() => removeItemRow(idx)}
                          className="p-1.5 text-slate-400 hover:text-rose-600"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Row 4: Payment & Live Summary */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2 border-t border-slate-200">
                <div className="space-y-3">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Amount Received Now (₹)</label>
                    <div className="flex gap-2">
                      <input
                        type="number"
                        min="0"
                        step="0.01"
                        value={amountPaid}
                        onChange={(e) => setAmountPaid(Number(e.target.value))}
                        className="flex-1 border border-slate-300 rounded-lg px-3 py-2 text-xs"
                      />
                      <select
                        value={paymentMode}
                        onChange={(e) => setPaymentMode(e.target.value)}
                        className="border border-slate-300 rounded-lg px-3 py-2 text-xs bg-slate-50"
                      >
                        <option value="UPI">UPI</option>
                        <option value="CASH">Cash</option>
                        <option value="BANK_TRANSFER">Bank / NEFT</option>
                        <option value="CHEQUE">Cheque</option>
                      </select>
                    </div>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Notes / Bank Terms</label>
                    <input
                      type="text"
                      value={notes}
                      onChange={(e) => setNotes(e.target.value)}
                      className="w-full border border-slate-300 rounded-lg px-3 py-2 text-xs"
                    />
                  </div>
                </div>

                <div className="p-4 rounded-xl bg-navy-950 text-white space-y-2 text-xs">
                  <div className="flex justify-between text-slate-300">
                    <span>Taxable Subtotal</span>
                    <span className="font-mono">{formatCurrency(liveTotals.taxable)}</span>
                  </div>
                  {isInterstate ? (
                    <div className="flex justify-between text-slate-300">
                      <span>IGST</span>
                      <span className="font-mono">{formatCurrency(liveTotals.tax)}</span>
                    </div>
                  ) : (
                    <>
                      <div className="flex justify-between text-slate-300">
                        <span>CGST</span>
                        <span className="font-mono">{formatCurrency(liveTotals.tax / 2)}</span>
                      </div>
                      <div className="flex justify-between text-slate-300">
                        <span>SGST</span>
                        <span className="font-mono">{formatCurrency(liveTotals.tax / 2)}</span>
                      </div>
                    </>
                  )}
                  <div className="flex justify-between text-base font-bold pt-2 border-t border-navy-800 text-emerald-400">
                    <span>Grand Total</span>
                    <span className="font-mono">{formatCurrency(Math.round(liveTotals.total))}</span>
                  </div>
                </div>
              </div>

              <div className="flex justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setCreateOpen(false)}
                  className="px-4 py-2 rounded-xl border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="px-6 py-2.5 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-600 text-white text-xs font-bold shadow-md hover:opacity-95 disabled:opacity-50"
                >
                  {submitting ? "Saving Document..." : "Save & Issue Document"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* E-WAY BILL GENERATOR MODAL */}
      {ewbDoc && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl border border-slate-200 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <h3 className="font-bold text-navy-900 flex items-center gap-2">
                  <Truck className="h-5 w-5 text-indigo-600" /> Generate E-Way Bill
                </h3>
                <p className="text-xs text-slate-500">Part A auto-filled from {ewbDoc.document_number}</p>
              </div>
              <button onClick={() => setEwbDoc(null)} className="p-1 text-slate-400 hover:text-slate-700">
                <X className="h-4 w-4" />
              </button>
            </div>
            <form onSubmit={handleGenerateEWayBill} className="space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">From PIN Code *</label>
                  <input
                    type="text"
                    required
                    maxLength={6}
                    value={fromPincode}
                    onChange={(e) => setFromPincode(e.target.value)}
                    className="w-full border border-slate-300 rounded-lg px-3 py-2 font-mono"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">To PIN Code *</label>
                  <input
                    type="text"
                    required
                    maxLength={6}
                    value={toPincode}
                    onChange={(e) => setToPincode(e.target.value)}
                    className="w-full border border-slate-300 rounded-lg px-3 py-2 font-mono"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Transport Mode</label>
                  <select
                    value={transportMode}
                    onChange={(e) => setTransportMode(e.target.value)}
                    className="w-full border border-slate-300 rounded-lg px-3 py-2 bg-slate-50"
                  >
                    <option value="ROAD">Road</option>
                    <option value="RAIL">Rail</option>
                    <option value="AIR">Air</option>
                    <option value="SHIP">Ship</option>
                  </select>
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Distance (km, auto if blank)</label>
                  <input
                    type="number"
                    placeholder="Auto from PIN"
                    value={distanceKm}
                    onChange={(e) => setDistanceKm(e.target.value)}
                    className="w-full border border-slate-300 rounded-lg px-3 py-2"
                  />
                </div>
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Vehicle Number (Part B)</label>
                <input
                  type="text"
                  placeholder="e.g. KA01AB1234"
                  value={vehicleNumber}
                  onChange={(e) => setVehicleNumber(e.target.value.toUpperCase())}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2 font-mono uppercase"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Transporter Name</label>
                <input
                  type="text"
                  placeholder="e.g. VRL Logistics / BlueDart"
                  value={transporterName}
                  onChange={(e) => setTransporterName(e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2"
                />
              </div>
              <div className="flex justify-end gap-2 pt-3">
                <button type="button" onClick={() => setEwbDoc(null)} className="px-4 py-2 rounded-lg border text-slate-600">
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="px-5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-bold"
                >
                  {submitting ? "Generating..." : "Generate E-Way Bill"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* PRINTABLE GST TAX INVOICE PREVIEW MODAL */}
      {printDoc && (
        <div className="fixed inset-0 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4 z-50 overflow-y-auto">
          <div className="bg-white rounded-2xl max-w-3xl w-full p-8 shadow-2xl space-y-6">
            <div className="flex items-center justify-between border-b border-slate-200 pb-4 print:hidden">
              <span className="text-xs font-bold text-slate-500 uppercase">Tax Invoice Print Preview</span>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => window.print()}
                  className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold"
                >
                  <Printer className="h-4 w-4" /> Print / Save PDF
                </button>
                <button onClick={() => setPrintDoc(null)} className="p-2 rounded-lg hover:bg-slate-100 text-slate-500">
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            {/* Invoice Header */}
            <div className="flex justify-between items-start border-b-2 border-navy-900 pb-4">
              <div>
                <h2 className="text-xl font-extrabold text-navy-900">{printDoc.document_type.replace(/_/g, " ")}</h2>
                <p className="text-xs text-slate-600 mt-1">Document No: <strong className="font-mono">{printDoc.document_number}</strong></p>
                <p className="text-xs text-slate-600">Date: <strong>{printDoc.document_date}</strong></p>
                {printDoc.ewb_number && (
                  <p className="text-xs text-emerald-700 font-semibold mt-1">
                    E-Way Bill: {printDoc.ewb_number} (Valid: {printDoc.ewb_valid_upto})
                  </p>
                )}
              </div>
              <div className="text-right text-xs">
                <p className="font-bold text-slate-900 text-sm">Bill To: {printDoc.party_name}</p>
                {printDoc.party_gstin && <p className="font-mono text-slate-700">GSTIN: {printDoc.party_gstin}</p>}
                {printDoc.place_of_supply && <p className="text-slate-600">Place of Supply: {printDoc.place_of_supply}</p>}
                {printDoc.party_phone && <p className="text-slate-600">Phone: {printDoc.party_phone}</p>}
              </div>
            </div>

            {printDoc.irn_number && (
              <div className="p-3 rounded-lg bg-blue-50 border border-blue-200 text-[11px] flex items-center justify-between">
                <div>
                  <p className="font-bold text-blue-900 flex items-center gap-1">
                    <CheckCircle2 className="h-3.5 w-3.5" /> GST E-Invoice Verified (IRN)
                  </p>
                  <p className="font-mono text-blue-800 break-all mt-0.5">IRN: {printDoc.irn_number}</p>
                  <p className="text-blue-700">Ack No: {printDoc.ack_number} | Date: {printDoc.ack_date}</p>
                </div>
                <QrCode className="h-12 w-12 text-navy-900 shrink-0 ml-3" />
              </div>
            )}

            {/* Items Table */}
            <table className="w-full text-left text-xs border border-slate-200">
              <thead className="bg-slate-100 text-slate-700 font-bold">
                <tr>
                  <th className="p-2 border-b">#</th>
                  <th className="p-2 border-b">Item Description</th>
                  <th className="p-2 border-b">HSN/SAC</th>
                  <th className="p-2 border-b text-right">Qty</th>
                  <th className="p-2 border-b text-right">Rate</th>
                  <th className="p-2 border-b text-right">GST %</th>
                  <th className="p-2 border-b text-right">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {printDoc.items.map((it) => (
                  <tr key={it.line_number}>
                    <td className="p-2">{it.line_number}</td>
                    <td className="p-2 font-semibold">{it.item_name}</td>
                    <td className="p-2 font-mono">{it.hsn_sac || "—"}</td>
                    <td className="p-2 text-right">{it.quantity} {it.unit}</td>
                    <td className="p-2 text-right font-mono">{formatCurrency(it.unit_price)}</td>
                    <td className="p-2 text-right">{it.tax_rate}%</td>
                    <td className="p-2 text-right font-mono font-bold">{formatCurrency(it.line_total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            {/* Totals */}
            <div className="flex justify-end">
              <div className="w-64 space-y-1.5 text-xs">
                <div className="flex justify-between">
                  <span className="text-slate-600">Taxable Value:</span>
                  <span className="font-mono font-semibold">{formatCurrency(printDoc.taxable_amount)}</span>
                </div>
                {printDoc.is_interstate ? (
                  <div className="flex justify-between">
                    <span className="text-slate-600">IGST:</span>
                    <span className="font-mono">{formatCurrency(printDoc.igst)}</span>
                  </div>
                ) : (
                  <>
                    <div className="flex justify-between">
                      <span className="text-slate-600">CGST:</span>
                      <span className="font-mono">{formatCurrency(printDoc.cgst)}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-600">SGST:</span>
                      <span className="font-mono">{formatCurrency(printDoc.sgst)}</span>
                    </div>
                  </>
                )}
                <div className="flex justify-between text-sm font-extrabold text-navy-900 border-t border-slate-300 pt-2">
                  <span>Grand Total:</span>
                  <span className="font-mono">{formatCurrency(printDoc.grand_total)}</span>
                </div>
              </div>
            </div>

            {printDoc.notes && (
              <p className="text-xs text-slate-500 border-t border-slate-100 pt-3">
                <strong>Notes:</strong> {printDoc.notes}
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
