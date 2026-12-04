import React, { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  ArrowLeftRight,
  BatteryCharging,
  Bell,
  Bot,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Database,
  FileBarChart2,
  GitBranch,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  PlayCircle,
  QrCode,
  Recycle,
  RefreshCw,
  Search,
  Settings,
  ShieldCheck,
  Sliders,
  Sparkles,
  Sun,
  TrendingDown,
  User,
  Users,
  Wifi,
  WifiOff,
  Wrench,
} from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { useTheme } from "@/contexts/ThemeContext";
import { usePwaStatus } from "@/hooks/usePwaStatus";
import { api } from "@/services/api";
import type { AlertItem, UserRole } from "@/types/api";
import { Badge, Button } from "@/components/ui/Primitives";
import { cn } from "@/utils/cn";

interface NavItem {
  to: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  roles?: UserRole[];
}

const NAV_SECTIONS: { heading: string; items: NavItem[] }[] = [
  {
    heading: "Monitoring",
    items: [
      { to: "/dashboard", label: "Overview Dashboard", icon: LayoutDashboard },
      { to: "/monitoring", label: "Live Monitoring", icon: Activity },
      { to: "/alerts", label: "Alerts & Notifications", icon: Bell },
    ],
  },
  {
    heading: "Battery & Passport",
    items: [
      { to: "/batteries", label: "Battery Inventory", icon: BatteryCharging },
      { to: "/passport", label: "Digital Passport", icon: ShieldCheck },
      { to: "/qr-rfid", label: "QR & RFID Manager", icon: QrCode },
      { to: "/lifecycle", label: "Lifecycle Timeline", icon: GitBranch },
      { to: "/ownership", label: "Ownership Transfer", icon: ArrowLeftRight },
    ],
  },
  {
    heading: "AI & Diagnostics",
    items: [
      { to: "/ai-analytics", label: "AI Analytics", icon: Sparkles },
      { to: "/health-analysis", label: "Battery Health (SOH)", icon: Bot },
      { to: "/degradation", label: "Degradation Forecast", icon: TrendingDown },
      { to: "/predictive-maintenance", label: "Predictive Maint.", icon: Wrench },
      { to: "/maintenance", label: "Maintenance Records", icon: Sliders },
    ],
  },
  {
    heading: "End-of-Life",
    items: [
      {
        to: "/second-life",
        label: "Second-Life Assess.",
        icon: RefreshCw,
        roles: ["administrator", "service_centre", "recycler", "ev_owner"],
      },
      {
        to: "/recycling",
        label: "Recycling Mgmt.",
        icon: Recycle,
        roles: ["administrator", "recycler", "service_centre"],
      },
    ],
  },
  {
    heading: "Simulation & Tools",
    items: [
      { to: "/simulator", label: "Battery Simulator", icon: PlayCircle },
      { to: "/replay", label: "Historical Replay", icon: History },
      { to: "/devices", label: "IoT Devices", icon: Cpu },
      { to: "/reports", label: "Reports & Exports", icon: FileBarChart2 },
    ],
  },
  {
    heading: "ML & Admin",
    items: [
      { to: "/ml-models", label: "ML Models", icon: Bot },
      { to: "/dataset", label: "Dataset Info", icon: Database },
      { to: "/admin/users", label: "User Management", icon: Users, roles: ["administrator"] },
      { to: "/admin/audit-logs", label: "Audit Logs", icon: ShieldCheck, roles: ["administrator"] },
      { to: "/settings", label: "System Settings", icon: Settings },
    ],
  },
];

export function AppLayout() {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const { isOnline, updateReady } = usePwaStatus();
  const navigate = useNavigate();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [notifOpen, setNotifOpen] = useState(false);

  const { data: alerts } = useQuery<AlertItem[]>({
    queryKey: ["topbar-alerts"],
    queryFn: async () => (await api.get("/api/v1/alerts?alert_status=open&limit=6")).data,
    refetchInterval: 15000,
    enabled: Boolean(user),
  });

  const handleGlobalSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    navigate(`/batteries?search=${encodeURIComponent(searchQuery.trim())}`);
  };

  const openAlerts = alerts ?? [];

  return (
    <div className="min-h-screen flex bg-background text-foreground">
      {/* Mobile backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/50 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex flex-col border-r bg-surface transition-all duration-200 lg:static",
          collapsed ? "w-16" : "w-64",
          mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        )}
      >
        <div className="flex h-14 items-center justify-between border-b px-3">
          {!collapsed && (
            <div className="flex items-center gap-2 overflow-hidden">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-primary/15 text-primary font-bold">
                BC
              </div>
              <div className="truncate">
                <p className="text-sm font-bold leading-none">BatteryChain AI</p>
                <p className="text-[10px] text-muted-foreground truncate">Lifecycle Management</p>
              </div>
            </div>
          )}
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            className="hidden lg:inline-flex h-8 w-8 items-center justify-center rounded-md hover:bg-accent"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-2 py-3 space-y-4" aria-label="Primary Navigation">
          {NAV_SECTIONS.map((sec) => {
            const visibleItems = sec.items.filter(
              (item) => !item.roles || (user && item.roles.includes(user.role))
            );
            if (visibleItems.length === 0) return null;
            return (
              <div key={sec.heading}>
                {!collapsed && (
                  <p className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                    {sec.heading}
                  </p>
                )}
                <div className="space-y-0.5">
                  {visibleItems.map((item) => {
                    const Icon = item.icon;
                    return (
                      <NavLink
                        key={item.to}
                        to={item.to}
                        onClick={() => setMobileOpen(false)}
                        className={({ isActive }) =>
                          cn(
                            "flex items-center gap-2.5 rounded-md px-2.5 py-2 text-xs font-medium transition-colors",
                            isActive
                              ? "bg-primary/15 text-primary"
                              : "text-muted-foreground hover:bg-accent hover:text-foreground"
                          )
                        }
                        title={collapsed ? item.label : undefined}
                      >
                        <Icon className="h-4 w-4 shrink-0" />
                        {!collapsed && <span className="truncate">{item.label}</span>}
                      </NavLink>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </nav>

        <div className="border-t p-2">
          <NavLink
            to="/profile"
            className="flex items-center gap-2.5 rounded-md px-2.5 py-2 text-xs hover:bg-accent"
          >
            <User className="h-4 w-4 shrink-0 text-secondary" />
            {!collapsed && (
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">{user?.full_name}</p>
                <p className="truncate text-[10px] text-muted-foreground capitalize">
                  {user?.role.replace("_", " ")}
                </p>
              </div>
            )}
          </NavLink>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex flex-1 flex-col min-w-0">
        {/* Top Bar */}
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-3 border-b bg-surface/95 px-4 backdrop-blur">
          <div className="flex items-center gap-2 flex-1 max-w-md">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden inline-flex h-9 w-9 items-center justify-center rounded-md border hover:bg-accent"
              aria-label="Open menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            <form onSubmit={handleGlobalSearch} className="relative flex-1">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search battery ID, serial, RFID..."
                className="h-9 w-full rounded-md border bg-background pl-8 pr-3 text-xs focus:outline-none focus:ring-1 focus:ring-ring"
              />
            </form>
          </div>

          <div className="flex items-center gap-2">
            {/* Network / PWA Status */}
            <Badge variant={isOnline ? "success" : "critical"} className="hidden sm:inline-flex">
              {isOnline ? <Wifi className="h-3 w-3" /> : <WifiOff className="h-3 w-3" />}
              {isOnline ? "Online" : "Offline (Cached Shell)"}
            </Badge>

            {/* Notifications */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setNotifOpen((o) => !o)}
                className="relative inline-flex h-9 w-9 items-center justify-center rounded-md border hover:bg-accent"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4" />
                {openAlerts.length > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-destructive px-1 text-[10px] font-bold text-white">
                    {openAlerts.length}
                  </span>
                )}
              </button>
              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 rounded-lg border bg-card p-3 shadow-xl z-50">
                  <div className="flex items-center justify-between pb-2 border-b">
                    <span className="text-xs font-semibold">Open Alerts ({openAlerts.length})</span>
                    <button
                      type="button"
                      onClick={() => {
                        setNotifOpen(false);
                        navigate("/alerts");
                      }}
                      className="text-xs text-secondary hover:underline"
                    >
                      View all
                    </button>
                  </div>
                  <div className="mt-2 space-y-2 max-h-64 overflow-y-auto">
                    {openAlerts.length === 0 ? (
                      <p className="text-xs text-muted-foreground py-4 text-center">No open alerts.</p>
                    ) : (
                      openAlerts.map((a) => (
                        <div key={a.id} className="rounded-md border p-2 text-xs">
                          <div className="flex items-center justify-between">
                            <span className="font-semibold">{a.alert_type}</span>
                            <Badge variant={a.severity === "critical" ? "critical" : a.severity === "warning" ? "warning" : "info"}>
                              {a.severity}
                            </Badge>
                          </div>
                          <p className="mt-1 text-muted-foreground">{a.message}</p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Theme Toggle */}
            <button
              type="button"
              onClick={toggleTheme}
              className="inline-flex h-9 w-9 items-center justify-center rounded-md border hover:bg-accent"
              aria-label="Toggle theme"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            {/* Logout */}
            <Button
              variant="outline"
              size="sm"
              onClick={async () => {
                await logout();
                navigate("/login");
              }}
            >
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden md:inline">Logout</span>
            </Button>
          </div>
        </header>

        {!isOnline && (
          <div className="bg-warning/15 border-b border-warning/30 px-4 py-1.5 text-xs text-warning">
            Offline mode active: cached interface loaded. Live telemetry and lifecycle modifications require network connectivity.
          </div>
        )}

        {updateReady && (
          <div className="flex items-center justify-between bg-secondary/15 border-b border-secondary/30 px-4 py-1.5 text-xs">
            <span>A new BatteryChain AI update is available.</span>
            <Button size="sm" variant="secondary" onClick={() => window.location.reload()}>
              Reload App
            </Button>
          </div>
        )}

        <main className="flex-1 p-4 md:p-6 max-w-7xl w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
