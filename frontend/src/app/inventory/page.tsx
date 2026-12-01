"use client";

import { useEffect, useState } from "react";
import {
  Package,
  Plus,
  Search,
  AlertTriangle,
  RefreshCw,
  Trash2,
  X,
  ArrowUpDown,
  IndianRupee,
  Layers,
} from "lucide-react";
import { api } from "@/lib/api-client";
import { formatCurrency } from "@/lib/utils";
import { InventoryItem } from "@/types";

export default function InventoryPage() {
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [search, setSearch] = useState("");
  const [lowStockOnly, setLowStockOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [createOpen, setCreateOpen] = useState(false);
  const [adjustItem, setAdjustItem] = useState<InventoryItem | null>(null);
  const [adjustQty, setAdjustQty] = useState(0);
  const [adjustReason, setAdjustReason] = useState("Restock / Purchase");
  const [submitting, setSubmitting] = useState(false);

  // New Product Form
  const [name, setName] = useState("");
  const [sku, setSku] = useState("");
  const [hsnSac, setHsnSac] = useState("");
  const [category, setCategory] = useState("General");
  const [unit, setUnit] = useState("PCS");
  const [itemType, setItemType] = useState<"GOODS" | "SERVICE">("GOODS");
  const [salePrice, setSalePrice] = useState(0);
  const [purchasePrice, setPurchasePrice] = useState(0);
  const [taxRate, setTaxRate] = useState(18);
  const [currentStock, setCurrentStock] = useState(10);
  const [lowStockThreshold, setLowStockThreshold] = useState(5);

  const fetchItems = async () => {
    setLoading(true);
    try {
      const qs = new URLSearchParams();
      if (search) qs.set("search", search);
      if (lowStockOnly) qs.set("low_stock_only", "true");
      const data = await api.get<InventoryItem[]>(`/inventory${qs.toString() ? `?${qs.toString()}` : ""}`);
      setItems(data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchItems();
  }, [search, lowStockOnly]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await api.post("/inventory", {
        name,
        sku: sku || null,
        hsn_sac: hsnSac || null,
        category,
        unit,
        item_type: itemType,
        sale_price: Number(salePrice),
        purchase_price: Number(purchasePrice),
        tax_rate: Number(taxRate),
        current_stock: itemType === "SERVICE" ? 0 : Number(currentStock),
        low_stock_threshold: Number(lowStockThreshold),
      });
      setCreateOpen(false);
      setName("");
      setSku("");
      setHsnSac("");
      setSalePrice(0);
      setPurchasePrice(0);
      setCurrentStock(10);
      await fetchItems();
    } catch (err: any) {
      alert(err.message || "Failed to add item");
    } finally {
      setSubmitting(false);
    }
  };

  const handleStockAdjust = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!adjustItem) return;
    setSubmitting(true);
    try {
      await api.post(`/inventory/${adjustItem.id}/adjust-stock`, {
        adjustment: Number(adjustQty),
        reason: adjustReason,
      });
      setAdjustItem(null);
      setAdjustQty(0);
      await fetchItems();
    } catch (err: any) {
      alert(err.message || "Stock adjustment failed");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm("Delete this item from Stock & Inventory?")) return;
    try {
      await api.delete(`/inventory/${id}`);
      await fetchItems();
    } catch (err: any) {
      alert(err.message || "Failed to delete item");
    }
  };

  const lowStockCount = items.filter(
    (i) => i.item_type === "GOODS" && Number(i.current_stock) <= Number(i.low_stock_threshold)
  ).length;
  const totalStockValue = items.reduce(
    (sum, i) => sum + (i.item_type === "GOODS" ? Number(i.current_stock) * Number(i.purchase_price || i.sale_price) : 0),
    0
  );

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-5">
        <div>
          <h1 className="text-2xl font-bold text-navy-900 tracking-tight">Stock & Inventory Manager</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Track products, HSN/SAC codes, GST tax slabs, real-time stock quantities, and low-stock alerts.
          </p>
        </div>
        <button
          onClick={() => setCreateOpen(true)}
          className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 text-white text-xs font-bold shadow-md transition-all"
        >
          <Plus className="h-4 w-4" />
          <span>Add Product / Service</span>
        </button>
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="p-5 bg-white rounded-2xl border border-slate-200/90 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs font-semibold text-slate-500 uppercase">Total Catalog Items</p>
            <p className="text-2xl font-bold text-navy-900 mt-1">{items.length}</p>
          </div>
          <div className="p-3 rounded-xl bg-blue-50 text-blue-600"><Layers className="h-5 w-5" /></div>
        </div>
        <div className="p-5 bg-white rounded-2xl border border-slate-200/90 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs font-semibold text-slate-500 uppercase">Low Stock Alerts</p>
            <p className={`text-2xl font-bold mt-1 ${lowStockCount > 0 ? "text-amber-600" : "text-emerald-600"}`}>
              {lowStockCount}
            </p>
          </div>
          <div className="p-3 rounded-xl bg-amber-50 text-amber-600"><AlertTriangle className="h-5 w-5" /></div>
        </div>
        <div className="p-5 bg-white rounded-2xl border border-slate-200/90 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs font-semibold text-slate-500 uppercase">Inventory Stock Value</p>
            <p className="text-2xl font-bold text-emerald-700 mt-1">{formatCurrency(totalStockValue)}</p>
          </div>
          <div className="p-3 rounded-xl bg-emerald-50 text-emerald-600"><IndianRupee className="h-5 w-5" /></div>
        </div>
      </div>

      {/* Search & Filter */}
      <div className="bg-white p-4 rounded-2xl border border-slate-200/80 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div className="relative w-80">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search by item name, HSN/SAC, or SKU..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full bg-slate-50 border border-slate-200 rounded-lg pl-9 pr-4 py-2 text-xs focus:outline-none focus:border-blue-500"
          />
        </div>
        <button
          onClick={() => setLowStockOnly(!lowStockOnly)}
          className={`px-3.5 py-2 rounded-lg text-xs font-semibold border transition-all flex items-center gap-1.5 ${
            lowStockOnly
              ? "bg-amber-100 border-amber-300 text-amber-900"
              : "bg-white border-slate-200 text-slate-600 hover:bg-slate-50"
          }`}
        >
          <AlertTriangle className="h-3.5 w-3.5 text-amber-500" />
          {lowStockOnly ? "Showing Low Stock Only" : "Filter Low Stock"}
        </button>
      </div>

      {/* Inventory Table */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold uppercase text-[11px]">
                <th className="py-3 px-4">Item / Product Name</th>
                <th className="py-3 px-4">HSN / SAC</th>
                <th className="py-3 px-4 text-right">Sale Price</th>
                <th className="py-3 px-4 text-right">Purchase Price</th>
                <th className="py-3 px-4 text-center">GST Slab</th>
                <th className="py-3 px-4 text-right">In Stock</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-slate-400">
                    <RefreshCw className="h-6 w-6 animate-spin mx-auto text-blue-600 mb-2" />
                    Loading inventory...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-slate-400">
                    <Package className="h-8 w-8 mx-auto text-slate-300 mb-2" />
                    No products or services found. Add your first catalog item for 1-click GST billing!
                  </td>
                </tr>
              ) : (
                items.map((item) => {
                  const isLow = item.item_type === "GOODS" && Number(item.current_stock) <= Number(item.low_stock_threshold);
                  return (
                    <tr key={item.id} className="hover:bg-slate-50/70 transition-colors">
                      <td className="py-3.5 px-4">
                        <p className="font-bold text-slate-900">{item.name}</p>
                        <p className="text-[11px] text-slate-500">
                          {item.category} • {item.item_type} {item.sku ? `• SKU: ${item.sku}` : ""}
                        </p>
                      </td>
                      <td className="py-3.5 px-4 font-mono text-slate-700">{item.hsn_sac || "—"}</td>
                      <td className="py-3.5 px-4 text-right font-mono font-bold text-navy-900">
                        {formatCurrency(item.sale_price)}
                      </td>
                      <td className="py-3.5 px-4 text-right font-mono text-slate-600">
                        {formatCurrency(item.purchase_price)}
                      </td>
                      <td className="py-3.5 px-4 text-center">
                        <span className="px-2 py-0.5 rounded bg-blue-50 text-blue-700 font-bold text-[10px]">
                          {item.tax_rate}% GST
                        </span>
                      </td>
                      <td className="py-3.5 px-4 text-right">
                        {item.item_type === "SERVICE" ? (
                          <span className="text-slate-400 text-[11px]">Service</span>
                        ) : (
                          <span
                            className={`px-2 py-0.5 rounded-full font-bold text-[11px] ${
                              isLow ? "bg-rose-100 text-rose-700" : "bg-emerald-100 text-emerald-800"
                            }`}
                          >
                            {item.current_stock} {item.unit}
                          </span>
                        )}
                      </td>
                      <td className="py-3.5 px-4">
                        <div className="flex items-center justify-end gap-1.5">
                          {item.item_type === "GOODS" && (
                            <button
                              onClick={() => {
                                setAdjustItem(item);
                                setAdjustQty(5);
                              }}
                              className="px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-blue-100 text-slate-700 hover:text-blue-700 font-semibold text-[11px] flex items-center gap-1"
                            >
                              <ArrowUpDown className="h-3 w-3" /> Adjust Stock
                            </button>
                          )}
                          <button
                            onClick={() => handleDelete(item.id)}
                            className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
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

      {/* ADD ITEM MODAL */}
      {createOpen && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-2xl max-w-lg w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between border-b pb-3">
              <h2 className="text-base font-bold text-navy-900">Add Product or Service</h2>
              <button onClick={() => setCreateOpen(false)} className="text-slate-400 hover:text-slate-700">
                <X className="h-4 w-4" />
              </button>
            </div>
            <form onSubmit={handleCreate} className="space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-3">
                <button
                  type="button"
                  onClick={() => setItemType("GOODS")}
                  className={`py-2 rounded-lg font-bold border ${itemType === "GOODS" ? "bg-blue-600 text-white border-blue-600" : "bg-slate-50 text-slate-600"}`}
                >
                  Physical Product (Goods)
                </button>
                <button
                  type="button"
                  onClick={() => setItemType("SERVICE")}
                  className={`py-2 rounded-lg font-bold border ${itemType === "SERVICE" ? "bg-blue-600 text-white border-blue-600" : "bg-slate-50 text-slate-600"}`}
                >
                  Service (SAC)
                </button>
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Item / Service Name *</label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. HP LaserJet Printer / GST Consulting"
                  className="w-full border border-slate-300 rounded-lg px-3 py-2"
                />
              </div>
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">HSN / SAC Code</label>
                  <input
                    type="text"
                    value={hsnSac}
                    onChange={(e) => setHsnSac(e.target.value)}
                    placeholder="8443"
                    className="w-full border border-slate-300 rounded-lg px-3 py-2 font-mono"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Unit</label>
                  <select value={unit} onChange={(e) => setUnit(e.target.value)} className="w-full border border-slate-300 rounded-lg px-3 py-2 bg-slate-50">
                    <option value="PCS">PCS</option>
                    <option value="NOS">NOS</option>
                    <option value="BOX">BOX</option>
                    <option value="KG">KG</option>
                    <option value="LTR">LTR</option>
                    <option value="MTR">MTR</option>
                    <option value="HRS">HRS</option>
                  </select>
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">GST Rate</label>
                  <select value={taxRate} onChange={(e) => setTaxRate(Number(e.target.value))} className="w-full border border-slate-300 rounded-lg px-3 py-2 bg-slate-50">
                    <option value={0}>0%</option>
                    <option value={5}>5%</option>
                    <option value={12}>12%</option>
                    <option value={18}>18%</option>
                    <option value={28}>28%</option>
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Sale Price (₹) *</label>
                  <input
                    type="number"
                    required
                    min="0"
                    step="0.01"
                    value={salePrice}
                    onChange={(e) => setSalePrice(Number(e.target.value))}
                    className="w-full border border-slate-300 rounded-lg px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Purchase Price (₹)</label>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    value={purchasePrice}
                    onChange={(e) => setPurchasePrice(Number(e.target.value))}
                    className="w-full border border-slate-300 rounded-lg px-3 py-2"
                  />
                </div>
              </div>
              {itemType === "GOODS" && (
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block font-semibold text-slate-700 mb-1">Opening Stock</label>
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      value={currentStock}
                      onChange={(e) => setCurrentStock(Number(e.target.value))}
                      className="w-full border border-slate-300 rounded-lg px-3 py-2"
                    />
                  </div>
                  <div>
                    <label className="block font-semibold text-slate-700 mb-1">Low-Stock Alert At</label>
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      value={lowStockThreshold}
                      onChange={(e) => setLowStockThreshold(Number(e.target.value))}
                      className="w-full border border-slate-300 rounded-lg px-3 py-2"
                    />
                  </div>
                </div>
              )}
              <div className="flex justify-end gap-2 pt-3">
                <button type="button" onClick={() => setCreateOpen(false)} className="px-4 py-2 rounded-lg border text-slate-600">
                  Cancel
                </button>
                <button type="submit" disabled={submitting} className="px-5 py-2 rounded-lg bg-blue-600 text-white font-bold">
                  {submitting ? "Saving..." : "Save Item"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ADJUST STOCK MODAL */}
      {adjustItem && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-2xl max-w-sm w-full p-6 shadow-2xl space-y-4 text-xs">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-navy-900 text-sm">Adjust Stock: {adjustItem.name}</h3>
              <button onClick={() => setAdjustItem(null)}><X className="h-4 w-4 text-slate-400" /></button>
            </div>
            <p className="text-slate-500">Current Stock: <strong>{adjustItem.current_stock} {adjustItem.unit}</strong></p>
            <form onSubmit={handleStockAdjust} className="space-y-3">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Quantity Change (+ to Add, - to Reduce)</label>
                <input
                  type="number"
                  step="0.01"
                  required
                  value={adjustQty}
                  onChange={(e) => setAdjustQty(Number(e.target.value))}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2 font-mono"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Reason</label>
                <input
                  type="text"
                  value={adjustReason}
                  onChange={(e) => setAdjustReason(e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setAdjustItem(null)} className="px-3 py-1.5 rounded-lg border">Cancel</button>
                <button type="submit" disabled={submitting} className="px-4 py-1.5 rounded-lg bg-blue-600 text-white font-bold">
                  Update Stock
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
