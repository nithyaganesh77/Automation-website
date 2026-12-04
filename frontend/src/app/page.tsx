import Link from "next/link";
import { PublicNav } from "@/components/layout/PublicNav";
import { PublicFooter } from "@/components/layout/PublicFooter";
import { ArrowRight, FileCheck2, GraduationCap, ShieldCheck } from "lucide-react";

export default function HomePage() {
  return (
    <div className="min-h-screen flex flex-col bg-slate-50 dark:bg-navy-950 text-slate-900 dark:text-white">
      <PublicNav />

      <main className="flex-1 flex flex-col justify-center">
        <section className="py-16 sm:py-24 px-4 sm:px-6">
          <div className="max-w-4xl mx-auto text-center space-y-6">
            <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight leading-tight">
              Automated Financial Documents &amp;{" "}
              <span className="text-blue-600 dark:text-blue-400">Fee Receipt Management</span>
            </h1>

            <p className="text-base text-slate-600 dark:text-slate-300 max-w-2xl mx-auto leading-relaxed">
              Generate tamper-resistant PDF fee receipts and invoices, verify document totals and GST math, and manage scoped external API integrations from one clean workspace.
            </p>

            <div className="flex flex-col sm:flex-row items-center justify-center gap-3 pt-2">
              <Link
                href="/login"
                className="w-full sm:w-auto px-7 py-3 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold text-sm flex items-center justify-center gap-2 shadow-md shadow-blue-500/20 transition-colors"
              >
                <span>Sign In to Workspace</span>
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                href="/register"
                className="w-full sm:w-auto px-7 py-3 rounded-xl border border-slate-300 dark:border-navy-700 bg-white dark:bg-navy-900 text-slate-700 dark:text-slate-200 font-semibold text-sm hover:bg-slate-100 dark:hover:bg-navy-800 transition-colors"
              >
                Create Organization
              </Link>
            </div>
          </div>

          <div className="max-w-5xl mx-auto mt-16 grid grid-cols-1 md:grid-cols-3 gap-5">
            <div className="p-6 rounded-2xl bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-800 shadow-sm space-y-2.5">
              <div className="h-10 w-10 rounded-xl bg-blue-50 dark:bg-blue-950 text-blue-600 dark:text-blue-400 flex items-center justify-center">
                <GraduationCap className="h-5 w-5" />
              </div>
              <h2 className="font-bold text-sm">Intellekt Academy Receipts</h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                Installment tracking, cumulative balances, idempotent webhooks, and SHA-256 verified downloadable PDF receipts.
              </p>
            </div>

            <div className="p-6 rounded-2xl bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-800 shadow-sm space-y-2.5">
              <div className="h-10 w-10 rounded-xl bg-emerald-50 dark:bg-emerald-950 text-emerald-600 dark:text-emerald-400 flex items-center justify-center">
                <FileCheck2 className="h-5 w-5" />
              </div>
              <h2 className="font-bold text-sm">Document &amp; Billing Review</h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                Upload bills for structured extraction, decimal tax verification, duplicate checks, approvals, and spreadsheet exports.
              </p>
            </div>

            <div className="p-6 rounded-2xl bg-white dark:bg-navy-900 border border-slate-200 dark:border-navy-800 shadow-sm space-y-2.5">
              <div className="h-10 w-10 rounded-xl bg-indigo-50 dark:bg-indigo-950 text-indigo-600 dark:text-indigo-400 flex items-center justify-center">
                <ShieldCheck className="h-5 w-5" />
              </div>
              <h2 className="font-bold text-sm">Persistent Cloud Storage</h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                Scoped API keys, multi-tenant isolation, expiring signed PDF links, and Neon PostgreSQL persistence.
              </p>
            </div>
          </div>
        </section>
      </main>

      <PublicFooter />
    </div>
  );
}
