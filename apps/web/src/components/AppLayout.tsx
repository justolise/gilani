import React, { useState, useEffect } from "react";
import { Link, useLocation, Outlet } from "react-router-dom";
import {
  BookOpen,
  MessageSquare,
  FileText,
  Calendar,
  Settings,
  LogOut,
  ChevronLeft,
  ChevronRight,
  ShieldCheck,
  ClipboardList,
  GraduationCap,
  Bell,
  CreditCard,
  User,
  Users,
  Sun,
  Moon,
  Laptop,
  Menu,
  LayoutDashboard,
  Mail,
  LibraryBig,
  School,
  Activity,
} from "lucide-react";
import { useAuth } from "../context/useAuth";
import { useTheme } from "../context/useTheme";
import { cn } from "./ui/cn";
import { Drawer } from "./ui/Drawer";
import { ErrorBoundary } from "./ErrorBoundary";

export const AppLayout: React.FC = () => {
  const { user, signOut, api } = useAuth();
  const { theme, setTheme } = useTheme();
  const location = useLocation();

  // Desktop sidebar collapse preference
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem("gilani_sidebar_collapsed") === "true";
    } catch {
      return false;
    }
  });

  // Mobile drawer state tracked with last known path
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [mobileDrawerPath, setMobileDrawerPath] = useState(location.pathname);
  const [unreadNotificationCount, setUnreadNotificationCount] = useState(0);
  const isMobileDrawerOpen = mobileDrawerOpen && mobileDrawerPath === location.pathname;

  useEffect(() => {
    let active = true;
    const refreshUnreadCount = async () => {
      try {
        const response = await api.listNotifications(1);
        if (active) setUnreadNotificationCount(response.unread_count ?? 0);
      } catch {
        // Keep the last known count when notifications are temporarily unavailable.
      }
    };

    const handleNotificationsUpdated = () => {
      void refreshUnreadCount();
    };

    void refreshUnreadCount();
    const intervalId = window.setInterval(refreshUnreadCount, 30_000);
    window.addEventListener("gilani:notifications-updated", handleNotificationsUpdated);

    return () => {
      active = false;
      window.clearInterval(intervalId);
      window.removeEventListener("gilani:notifications-updated", handleNotificationsUpdated);
    };
  }, [api, user?.id, location.pathname]);

  useEffect(() => {
    try {
      localStorage.setItem("gilani_sidebar_collapsed", String(collapsed));
    } catch {
      // Ignore
    }
  }, [collapsed]);

  const primaryRole = user?.role ?? "student";

  const studentLinks = [
    { label: "Overview", to: "/app", icon: LayoutDashboard, section: "Main" },
    { label: "AI Tutor", to: "/app/chat", icon: MessageSquare, section: "Main" },
    { label: "My Notes", to: "/app/notes", icon: FileText, section: "Study tools" },
    { label: "Quizzes", to: "/app/quizzes", icon: BookOpen, section: "Study tools" },
    { label: "Study Planner", to: "/app/planner", icon: Calendar, section: "Study tools" },
    { label: "Teacher Review", to: "/app/escalations", icon: GraduationCap, section: "Account" },
    { label: "My Teachers", to: "/app/teachers", icon: GraduationCap, section: "Account" },
    { label: "My School", to: "/app/school", icon: School, section: "Account" },
    { label: "Become a teacher", to: "/app/teacher-application", icon: GraduationCap, section: "Account" },
    { label: "Notifications", to: "/app/notifications", icon: Bell, section: "Account" },
    { label: "Subscription", to: "/app/billing", icon: CreditCard, section: "Account" },
    { label: "Profile", to: "/app/profile", icon: User, section: "Account" },
    { label: "Settings", to: "/app/settings", icon: Settings, section: "Account" },
  ];

  const teacherLinks = [
    { label: "Overview", to: "/teacher", icon: LayoutDashboard, section: "Workspace" },
    { label: "Escalations", to: "/teacher/escalations", icon: GraduationCap, section: "Workspace" },
    { label: "My Learners", to: "/teacher/learners", icon: Users, section: "Workspace" },
    { label: "Affiliation", to: "/teacher/affiliation", icon: GraduationCap, section: "Workspace" },
    { label: "Notifications", to: "/teacher/notifications", icon: Bell, section: "Workspace" },
    { label: "Profile", to: "/teacher/profile", icon: User, section: "Account" },
    { label: "Settings", to: "/teacher/settings", icon: Settings, section: "Account" },
  ];

  const adminLinks = [
    { label: "Dashboard", to: "/admin", icon: LayoutDashboard, section: "Overview" },
    { label: "Users & Roles", to: "/admin/users", icon: ShieldCheck, section: "People" },
    { label: "Audit Log", to: "/admin/audit", icon: ClipboardList, section: "Controls" },
    { label: "Teacher Applications", to: "/admin/teachers", icon: GraduationCap, section: "People" },
    { label: "Escalations", to: "/admin/escalations", icon: GraduationCap, section: "Operations" },
    { label: "Payments", to: "/admin/payments", icon: CreditCard, section: "Operations" },
    { label: "AI Billing", to: "/admin/ai-billing", icon: Activity, section: "Operations" },
    { label: "Communications", to: "/admin/communications", icon: Mail, section: "Operations" },
    { label: "Learning Resources", to: "/admin/resources", icon: LibraryBig, section: "Operations" },
    { label: "Settings", to: "/admin/settings", icon: Settings, section: "Controls" },
  ];

  const activeLinks =
    primaryRole === "admin" ? adminLinks : primaryRole === "teacher" ? teacherLinks : studentLinks;

  const isRouteActive = (to: string) => {
    if (to === "/app" || to === "/teacher" || to === "/admin") {
      return location.pathname === to;
    }
    return location.pathname === to || location.pathname.startsWith(`${to}/`);
  };

  const currentBreadcrumb = activeLinks.find((l) => isRouteActive(l.to))?.label || "Workspace";

  const sections = Array.from(new Set(activeLinks.map((l) => l.section)));

  const cycleTheme = () => {
    if (theme === "system") setTheme("light");
    else if (theme === "light") setTheme("dark");
    else setTheme("system");
  };

  return (
    <div className="flex h-dvh w-full overflow-hidden bg-background text-foreground">
      {/* ─── Desktop Collapsible Sidebar ─────────────────────────────── */}
      <aside
        className={cn(
          "hidden md:flex flex-col border-r border-border bg-sidebar transition-all duration-200 ease-out select-none",
          collapsed ? "w-18" : "w-64",
        )}
      >
        {/* Brand Header */}
        <div className="flex h-16 items-center justify-between border-b border-sidebar-border px-4">
          {!collapsed ? (
            <div className="flex items-center gap-2.5 overflow-hidden">
              <img
                src="/icons/icon-192.png"
                alt="GilaniAI"
                className="h-9 w-9 shrink-0 rounded-xl shadow-xs"
              />
              <div className="leading-tight truncate">
                <span className="font-serif font-bold tracking-tight text-primary text-sm block">
                  GilaniAI
                </span>
                <span className="text-[10px] text-foreground-muted capitalize">
                  {primaryRole} Workspace
                </span>
              </div>
            </div>
          ) : (
            <img
              src="/icons/icon-192.png"
              alt="GilaniAI"
              className="mx-auto h-9 w-9 rounded-xl shadow-xs"
            />
          )}

          <button
            onClick={() => setCollapsed(!collapsed)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className={cn(
              "rounded-lg p-1.5 text-foreground-muted hover:bg-sidebar-accent hover:text-foreground transition-colors",
              collapsed && "hidden",
            )}
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
        </div>

        {/* Collapsed Expand Trigger */}
        {collapsed && (
          <div className="pt-2 flex justify-center">
            <button
              onClick={() => setCollapsed(false)}
              aria-label="Expand sidebar"
              className="rounded-lg p-1.5 text-foreground-muted hover:bg-sidebar-accent hover:text-foreground transition-colors"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        )}

        {/* Navigation Items */}
        <nav className="flex-1 space-y-4 overflow-y-auto p-3">
          {sections.map((section) => (
            <div key={section} className="space-y-1">
              {!collapsed && (
                <p className="px-3 text-[10px] font-semibold uppercase tracking-wider text-foreground-muted">
                  {section}
                </p>
              )}
              {activeLinks
                .filter((l) => l.section === section)
                .map((link) => {
                  const Icon = link.icon;
                  const isActive = isRouteActive(link.to);

                  return (
                    <Link
                      key={link.to}
                      to={link.to}
                      title={collapsed ? link.label : undefined}
                      className={cn(
                        "flex items-center gap-3 rounded-xl px-3 py-2 text-xs font-semibold transition-all duration-150 group",
                        isActive
                          ? "bg-primary text-primary-foreground shadow-xs"
                          : "text-foreground-muted hover:bg-sidebar-accent hover:text-foreground",
                        collapsed && "justify-center px-0",
                        link.label === "Notifications" && "relative",
                      )}
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      {!collapsed && <span className="truncate">{link.label}</span>}
                      {link.label === "Notifications" && unreadNotificationCount > 0 && (
                        <span
                          className={cn(
                            "ml-auto rounded-full bg-danger px-1.5 py-0.5 text-[9px] font-bold leading-none text-white",
                            collapsed && "absolute -right-1 -top-1 ml-0 min-w-4 text-center",
                          )}
                        >
                          {unreadNotificationCount > 99 ? "99+" : unreadNotificationCount}
                        </span>
                      )}
                    </Link>
                  );
                })}
            </div>
          ))}
        </nav>

        {/* Bottom User Profile & Theme Toggle */}
        <div className="border-t border-sidebar-border p-3 space-y-2">
          {/* Theme Quick Switcher */}
          <button
            onClick={cycleTheme}
            title={`Current theme: ${theme} (click to cycle)`}
            className={cn(
              "w-full flex items-center gap-3 rounded-xl px-3 py-2 text-xs font-medium text-foreground-muted hover:bg-sidebar-accent hover:text-foreground transition-colors",
              collapsed && "justify-center px-0",
            )}
          >
            {theme === "dark" ? (
              <Moon className="h-4 w-4 shrink-0 text-primary" />
            ) : theme === "light" ? (
              <Sun className="h-4 w-4 shrink-0 text-amber-500" />
            ) : (
              <Laptop className="h-4 w-4 shrink-0" />
            )}
            {!collapsed && <span className="capitalize truncate text-[11px]">Theme: {theme}</span>}
          </button>

          {/* User Signout */}
          <button
            onClick={() => signOut()}
            title="Sign out"
            className={cn(
              "w-full flex items-center gap-3 rounded-xl px-3 py-2 text-xs font-medium text-danger hover:bg-danger/10 transition-colors",
              collapsed && "justify-center px-0",
            )}
          >
            <LogOut className="h-4 w-4 shrink-0" />
            {!collapsed && <span className="truncate">Sign out</span>}
          </button>
        </div>
      </aside>

      {/* ─── Main Content Area ────────────────────────────────────────── */}
      <div className="flex flex-1 min-w-0 min-h-0 flex-col overflow-hidden">
        {/* Top bar */}
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-border bg-surface px-4 md:px-6">
          <div className="flex items-center gap-3">
            <button
              onClick={() => {
                setMobileDrawerPath(location.pathname);
                setMobileDrawerOpen(true);
              }}
              className="md:hidden rounded-lg p-1.5 text-foreground-muted hover:bg-surface-muted hover:text-foreground"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-foreground-muted uppercase tracking-wider">
                {primaryRole}
              </span>
              <span className="text-xs text-border">/</span>
              <span className="text-xs font-medium text-foreground truncate max-w-40 sm:max-w-none">
                {currentBreadcrumb}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {primaryRole !== "admin" && (
              <Link
                to={primaryRole === "teacher" ? "/teacher/notifications" : "/app/notifications"}
                aria-label={"Notifications" + (unreadNotificationCount > 0 ? ", " + unreadNotificationCount + " unread" : "")}
                className="relative rounded-lg p-1.5 text-foreground-muted hover:bg-surface-muted hover:text-foreground transition-colors"
              >
                <Bell className="h-4 w-4" />
                {unreadNotificationCount > 0 && (
                  <span className="absolute -right-1 -top-1 min-w-4 rounded-full bg-danger px-1 py-0.5 text-center text-[9px] font-bold leading-none text-white">
                    {unreadNotificationCount > 99 ? "99+" : unreadNotificationCount}
                  </span>
                )}
              </Link>
            )}
            <Link
              to={
                primaryRole === "admin"
                  ? "/admin/settings"
                  : primaryRole === "teacher"
                    ? "/teacher/profile"
                    : "/app/profile"
              }
              className="flex items-center gap-2 rounded-full hover:opacity-80 transition-opacity"
              title="Account Profile"
            >
              <span className="hidden sm:inline-block text-xs text-foreground-muted truncate max-w-48">
                {user?.display_name || user?.email || "Active Session"}
              </span>
              <div className="h-7 w-7 rounded-full bg-primary/10 text-primary border border-primary/20 flex items-center justify-center text-xs font-bold font-serif">
                {(user?.display_name?.[0] || user?.email?.[0] || "U").toUpperCase()}
              </div>
            </Link>
          </div>
        </header>

        {/* Workspace Route Viewport */}
        <main className="flex-1 min-h-0 overflow-y-auto p-4 md:p-6 lg:p-8 bg-background">
          <ErrorBoundary key={location.pathname} inline sectionName="This page">
            <Outlet />
          </ErrorBoundary>
        </main>

        {/* ─── Mobile Bottom Navigation ───────────────────────────────── */}
        <nav className="md:hidden shrink-0 border-t border-border bg-surface flex items-center justify-around py-2 px-1 z-30 select-none">
          {activeLinks.slice(0, 3).map((link) => {
            const Icon = link.icon;
            const isActive = isRouteActive(link.to);

            return (
              <Link
                key={link.to}
                to={link.to}
                className={cn(
                  "flex flex-col items-center gap-0.5 px-3 py-1 text-[10px] font-medium transition-colors",
                  isActive
                    ? "text-primary font-bold"
                    : "text-foreground-muted hover:text-foreground",
                )}
              >
                <Icon className="h-5 w-5" />
                <span>{link.label}</span>
              </Link>
            );
          })}
          <button
            onClick={() => {
              setMobileDrawerPath(location.pathname);
              setMobileDrawerOpen(true);
            }}
            className="flex flex-col items-center gap-0.5 px-3 py-1 text-[10px] font-medium text-foreground-muted hover:text-foreground"
          >
            <Menu className="h-5 w-5" />
            <span>More</span>
          </button>
        </nav>
      </div>

      {/* ─── Mobile Contextual Drawer ("More") ────────────────────────── */}
      <Drawer
        isOpen={isMobileDrawerOpen}
        onClose={() => setMobileDrawerOpen(false)}
        title="Workspace menu"
        description={"Your " + primaryRole + " tools and account"}
        position="left"
      >
        <div className="space-y-4">
          <div className="p-3 bg-surface-muted rounded-xl">
            <p className="text-xs font-semibold text-foreground">
              {user?.display_name || user?.email || "Account"}
            </p>
            <p className="text-[10px] text-foreground-muted capitalize mt-0.5">
              Role: {primaryRole}
            </p>
          </div>

          <div className="space-y-1">
            {sections.map((section) => (
              <section key={section} className="space-y-1">
                <h3 className="px-3 pt-2 text-[10px] font-semibold uppercase tracking-wider text-foreground-muted">
                  {section}
                </h3>
                {activeLinks.filter((link) => link.section === section).map((link) => {
                  const Icon = link.icon;
                  const isActive = isRouteActive(link.to);
                  return (
                    <Link
                      key={link.to}
                      to={link.to}
                      onClick={() => setMobileDrawerOpen(false)}
                      aria-current={isActive ? "page" : undefined}
                      className={cn(
                        "flex items-center gap-3 rounded-xl px-3 py-2.5 text-xs font-semibold transition-colors",
                        isActive
                          ? "bg-primary text-primary-foreground"
                          : "text-foreground-muted hover:bg-surface-muted hover:text-foreground",
                      )}
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      <span>{link.label}</span>
                      {link.label === "Notifications" && unreadNotificationCount > 0 && (
                        <span className="ml-auto rounded-full bg-danger px-1.5 py-0.5 text-[9px] font-bold leading-none text-white">
                          {unreadNotificationCount > 99 ? "99+" : unreadNotificationCount}
                        </span>
                      )}
                    </Link>
                  );
                })}
              </section>
            ))}
          </div>

          <div className="border-t border-border pt-3 space-y-2">
            <button
              onClick={cycleTheme}
              className="w-full flex items-center justify-between rounded-xl px-3 py-2 text-xs font-medium text-foreground-muted hover:bg-surface-muted"
            >
              <span>Appearance:</span>
              <span className="capitalize font-semibold text-foreground">{theme}</span>
            </button>

            <button
              onClick={() => {
                setMobileDrawerOpen(false);
                void signOut();
              }}
              className="w-full flex items-center gap-3 rounded-xl px-3 py-2 text-xs font-medium text-danger hover:bg-danger/10"
            >
              <LogOut className="h-4 w-4" />
              <span>Sign out</span>
            </button>
          </div>
        </div>
      </Drawer>
    </div>
  );
};
