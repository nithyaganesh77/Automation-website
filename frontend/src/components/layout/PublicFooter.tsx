import Link from "next/link";
import { ShieldCheck } from "lucide-react";

export function PublicFooter() {
  return (
    <footer className="bg-slate-900 text-slate-400 text-xs border-t border-slate-800">
      <div className="max-w-5xl mx-auto px-4 sm:px-6 py-6 flex flex-col sm:flex-row items-center justify-between gap-4">
        <div className="flex items-center gap-2">
          <div className="h-6 w-6 rounded-md bg-blue-600 flex items-center justify-center text-white">
            <ShieldCheck className="h-3.5 w-3.5" />
          </div>
          <span className="font-semibold text-white">DocuMind AI</span>
          <span className="text-slate-500">&middot; Receipt &amp; Document Automation</span>
        </div>

        <div className="flex items-center gap-5">
          <Link href="/privacy" className="hover:text-white transition-colors">
            Privacy Policy
          </Link>
          <Link href="/terms" className="hover:text-white transition-colors">
            Terms of Service
          </Link>
          <Link href="/login" className="hover:text-white transition-colors">
            Workspace Sign In
          </Link>
        </div>
      </div>
    </footer>
  );
}
