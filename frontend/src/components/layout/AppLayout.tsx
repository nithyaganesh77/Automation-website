"use client";

import { useEffect, useState } from "react";
import { useRouter, usePathname } from "next/navigation";
import { Sidebar } from "@/components/layout/Sidebar";
import { Navbar } from "@/components/layout/Navbar";

const PUBLIC_ROUTES = ["/", "/privacy", "/terms", "/login", "/register"];

export function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [mounted, setMounted] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(true);

  const isPublicPage = PUBLIC_ROUTES.some(
    (route) => pathname === route || (route !== "/" && pathname.startsWith(route))
  );

  useEffect(() => {
    setMounted(true);
    const token = typeof window !== "undefined" ? localStorage.getItem("documind_token") : null;
    if (!token && !isPublicPage) {
      const currentTarget = typeof window !== "undefined" ? window.location.pathname + window.location.search : "";
      const nextQuery = currentTarget && currentTarget !== "/" ? `?next=${encodeURIComponent(currentTarget)}` : "";
      router.push(`/login${nextQuery}`);
    }

    const saved = typeof window !== "undefined" ? localStorage.getItem("documind_sidebar_open") : null;
    if (saved !== null) {
      setSidebarOpen(saved === "true");
    }
  }, [pathname, isPublicPage, router]);

  const handleToggleSidebar = () => {
    setSidebarOpen((prev) => {
      const next = !prev;
      localStorage.setItem("documind_sidebar_open", String(next));
      return next;
    });
  };

  const handleCloseSidebar = () => {
    setSidebarOpen(false);
    localStorage.setItem("documind_sidebar_open", "false");
  };

  if (isPublicPage) {
    return <main className="min-h-screen">{children}</main>;
  }

  if (!mounted) {
    return (
      <div className="min-h-screen bg-slate-950 flex flex-col items-center justify-center text-white gap-3">
        <div className="w-8 h-8 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
        <p className="text-xs font-medium text-slate-400">Loading DocuMind AI...</p>
      </div>
    );
  }

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50">
      <Sidebar isOpen={sidebarOpen} onClose={handleCloseSidebar} />
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <Navbar sidebarOpen={sidebarOpen} onToggleSidebar={handleToggleSidebar} />
        <main className="flex-1 overflow-y-auto p-6 sm:p-8">{children}</main>
      </div>
    </div>
  );
}
