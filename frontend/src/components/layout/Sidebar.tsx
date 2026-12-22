"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  UploadCloud,
  FileText,
  CheckCircle2,
  BarChart3,
  Settings,
  Receipt,
  ShieldCheck,
  Server,
  ChevronLeft,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { api } from "@/lib/api-client";

const primaryNavigation = [
  { name: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
  { name: "Documents", href: "/documents", icon: FileText },
  { name: "Upload", href: "/upload", icon: UploadCloud },
  { name: "Billing", href: "/billing", icon: Receipt },
  { name: "Approvals", href: "/approvals", icon: CheckCircle2 },
  { name: "Reports", href: "/reports", icon: BarChart3 },
];

interface SidebarProps {
  isOpen?: boolean;
  isHovered?: boolean;
  onClose?: () => void;
  onMouseEnter?: () => void;
  onMouseLeave?: () => void;
}

export function Sidebar({
  isOpen = true,
  isHovered = false,
  onClose,
  onMouseEnter,
  onMouseLeave,
}: SidebarProps) {
  const pathname = usePathname();
  const [isSuperuser, setIsSuperuser] = useState(false);

  useEffect(() => {
    try {
      const stored = localStorage.getItem("documind_user");
      if (stored) {
        const parsed = JSON.parse(stored);
        if (parsed?.is_superuser) setIsSuperuser(true);
      }
    } catch {}

    api
      .get<any>("/auth/me")
      .then((me) => {
        setIsSuperuser(Boolean(me?.is_superuser));
      })
      .catch(() => {});
  }, [pathname]);

  const isVisible = isOpen || isHovered;
  const isOverlay = !isOpen && isHovered;

  return (
    <aside
      onMouseEnter={onMouseEnter}
      onMouseLeave={onMouseLeave}
      className={cn(
        "w-60 bg-navy-950 text-slate-300 flex flex-col border-r border-navy-800 shrink-0 select-none z-50 transition-transform duration-200 ease-out",
        isOpen
          ? "relative translate-x-0"
          : "fixed inset-y-0 left-0 shadow-2xl",
        !isOpen && (isOverlay ? "translate-x-0" : "-translate-x-full pointer-events-none")
      )}
      aria-hidden={!isVisible}
    >
      {/* Brand Header */}
      <div className="h-16 flex items-center justify-between px-5 border-b border-navy-800/80">
        <Link href="/dashboard" className="flex items-center gap-2.5 group">
          <div className="h-8 w-8 rounded-lg bg-blue-600 flex items-center justify-center text-white shadow-sm">
            <ShieldCheck className="h-4 w-4" />
          </div>
          <div>
            <div className="flex items-center gap-1.5">
              <span className="font-bold text-white text-sm tracking-tight">DocuMind</span>
              <span className="text-blue-400 font-bold text-[10px] px-1.5 py-0.5 rounded bg-blue-500/15 border border-blue-500/25">
                AI
              </span>
            </div>
            <p className="text-[10px] text-slate-400">Invoice &amp; Receipt Platform</p>
          </div>
        </Link>

        {onClose && (
          <button
            onClick={onClose}
            className="flex items-center justify-center h-7 w-7 text-slate-400 hover:text-white hover:bg-white/10 rounded-lg transition-colors"
            title="Collapse Sidebar"
            aria-label="Close Sidebar"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Primary Menu */}
      <nav className="flex-1 py-4 px-3 space-y-1 overflow-y-auto">
        {isSuperuser && (
          <Link
            href="/super-admin"
            className={cn(
              "flex items-center gap-3 px-3.5 py-2.5 mb-2 rounded-xl text-xs font-semibold transition-colors border",
              pathname.startsWith("/super-admin")
                ? "bg-indigo-600 text-white border-indigo-400 shadow-sm"
                : "bg-indigo-500/15 text-indigo-300 border-indigo-500/30 hover:bg-indigo-500/25 hover:text-white"
            )}
          >
            <Server className="h-4 w-4 shrink-0" />
            <span>Platform Control</span>
          </Link>
        )}
        {primaryNavigation.map((item) => {
          const isActive = pathname === item.href || (item.href !== "/dashboard" && pathname.startsWith(item.href));
          return (
            <Link
              key={item.name}
              href={item.href}
              className={cn(
                "flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-medium transition-colors",
                isActive
                  ? "bg-blue-600 text-white font-semibold shadow-sm"
                  : "text-slate-300 hover:bg-navy-800/80 hover:text-white"
              )}
            >
              <item.icon className={cn("h-4 w-4 shrink-0", isActive ? "text-white" : "text-slate-400")} />
              <span>{item.name}</span>
            </Link>
          );
        })}
      </nav>

      {/* Bottom Settings & Collapse */}
      <div className="p-3 border-t border-navy-800/80 space-y-1">
        <Link
          href="/settings"
          className={cn(
            "flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-medium transition-colors",
            pathname.startsWith("/settings") || pathname.startsWith("/users") || pathname.startsWith("/integrations")
              ? "bg-blue-600 text-white font-semibold"
              : "text-slate-300 hover:bg-navy-800/80 hover:text-white"
          )}
        >
          <Settings className={cn("h-4 w-4 shrink-0", pathname.startsWith("/settings") || pathname.startsWith("/users") || pathname.startsWith("/integrations") ? "text-white" : "text-slate-400")} />
          <span>Settings</span>
        </Link>

        {onClose && (
          <button
            onClick={onClose}
            className="w-full flex items-center gap-3 px-3.5 py-2 rounded-xl text-xs font-medium text-slate-400 hover:text-white hover:bg-navy-800/60 transition-colors"
          >
            <ChevronLeft className="h-4 w-4 shrink-0" />
            <span>Hide Menu</span>
          </button>
        )}
      </div>
    </aside>
  );
}
