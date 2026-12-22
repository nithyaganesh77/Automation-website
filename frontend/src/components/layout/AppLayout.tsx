"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter, usePathname } from "next/navigation";
import { Sidebar } from "@/components/layout/Sidebar";
import { Navbar } from "@/components/layout/Navbar";

const PUBLIC_ROUTES = ["/", "/privacy", "/terms", "/login", "/register"];

export function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [mounted, setMounted] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [sidebarHovered, setSidebarHovered] = useState(false);
  const hoverCloseTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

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
    return () => {
      if (hoverCloseTimer.current) clearTimeout(hoverCloseTimer.current);
    };
  }, [pathname, isPublicPage, router]);

  const cancelHoverClose = () => {
    if (hoverCloseTimer.current) {
      clearTimeout(hoverCloseTimer.current);
      hoverCloseTimer.current = null;
    }
  };

  const handleHoverEnter = () => {
    if (sidebarOpen) return;
    cancelHoverClose();
    setSidebarHovered(true);
  };

  const handleHoverLeave = () => {
    if (sidebarOpen) return;
    cancelHoverClose();
    hoverCloseTimer.current = setTimeout(() => {
      setSidebarHovered(false);
    }, 180);
  };

  const handleToggleSidebar = () => {
    cancelHoverClose();
    setSidebarHovered(false);
    setSidebarOpen((prev) => {
      const next = !prev;
      localStorage.setItem("documind_sidebar_open", String(next));
      return next;
    });
  };

  const handleCloseSidebar = () => {
    cancelHoverClose();
    setSidebarHovered(false);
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

  const isOverlayOpen = !sidebarOpen && sidebarHovered;

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50 relative">
      {/* Slim left-edge hover hotspot to slide menu open automatically when collapsed */}
      {!sidebarOpen && (
        <div
          onMouseEnter={handleHoverEnter}
          onMouseLeave={handleHoverLeave}
          className="fixed left-0 top-0 bottom-0 w-3 z-40 cursor-pointer"
          title="Move mouse here to open menu"
          aria-hidden="true"
        />
      )}

      <Sidebar
        isOpen={sidebarOpen}
        isHovered={isOverlayOpen}
        onClose={handleCloseSidebar}
        onMouseEnter={handleHoverEnter}
        onMouseLeave={handleHoverLeave}
      />

      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <Navbar
          sidebarOpen={sidebarOpen}
          onToggleSidebar={handleToggleSidebar}
          onMenuHoverEnter={handleHoverEnter}
          onMenuHoverLeave={handleHoverLeave}
        />
        <main className="flex-1 overflow-y-auto p-6 sm:p-8">{children}</main>
      </div>
    </div>
  );
}
