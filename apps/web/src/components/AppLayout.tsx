import React from "react";
import { Link, Outlet, useNavigate, useLocation } from "react-router-dom";
import { useAuth } from "../context/useAuth";
import {
  MessageSquare,
  BookOpen,
  Calendar,
  CheckSquare,
  Settings,
  Shield,
  LogOut,
  GraduationCap,
} from "lucide-react";

export const AppLayout: React.FC = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const navItems = [
    { label: "AI Tutor", path: "/tutor", icon: MessageSquare },
    { label: "Notes & RAG", path: "/notes", icon: BookOpen },
    { label: "Quizzes", path: "/quizzes", icon: CheckSquare },
    { label: "Study Planner", path: "/planner", icon: Calendar },
    { label: "Settings", path: "/settings", icon: Settings },
  ];

  const isAdmin = user?.roles?.includes("admin");
  const isTeacher = user?.roles?.includes("teacher") || isAdmin;

  return (
    <div className="flex h-screen w-full bg-background font-sans text-foreground">
      {/* Sidebar: Scholarly Hearth Warm Parchment/Terracotta */}
      <aside className="flex flex-col w-64 bg-sidebar border-r border-sidebar-border text-sidebar-foreground shrink-0">
        <div className="flex items-center gap-3 p-5 border-b border-sidebar-border">
          <div className="p-2 bg-primary text-primary-foreground rounded-xl shadow-xs">
            <GraduationCap className="size-6" />
          </div>
          <div>
            <h1 className="text-base font-bold font-serif tracking-tight text-sidebar-foreground leading-tight">
              GilaniAI
            </h1>
            <p className="text-xs text-muted-foreground">KCSE & CBC AI Tutor</p>
          </div>
        </div>

        <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = location.pathname.startsWith(item.path);
            return (
              <Link
                key={item.path}
                to={item.path}
                className={`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-colors ${
                  active
                    ? "bg-sidebar-primary text-sidebar-primary-foreground font-semibold shadow-xs"
                    : "text-sidebar-foreground hover:bg-sidebar-accent"
                }`}
              >
                <Icon className="size-4.5 shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}

          {isTeacher && (
            <Link
              to="/teacher/escalations"
              className={`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-colors ${
                location.pathname.startsWith("/teacher")
                  ? "bg-amber-600/15 text-amber-700 dark:text-amber-400 font-semibold"
                  : "text-sidebar-foreground hover:bg-sidebar-accent"
              }`}
            >
              <Shield className="size-4.5 shrink-0 text-amber-600 dark:text-amber-400" />
              <span>Teacher Review</span>
            </Link>
          )}

          {isAdmin && (
            <Link
              to="/admin/users"
              className={`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-colors ${
                location.pathname.startsWith("/admin")
                  ? "bg-rose-600/15 text-rose-700 dark:text-rose-400 font-semibold"
                  : "text-sidebar-foreground hover:bg-sidebar-accent"
              }`}
            >
              <Shield className="size-4.5 shrink-0 text-rose-600 dark:text-rose-400" />
              <span>Admin Console</span>
            </Link>
          )}
        </nav>

        {/* User Footer */}
        <div className="p-4 border-t border-sidebar-border bg-(--sidebar)/80">
          <div className="text-xs font-semibold text-sidebar-foreground truncate">
            {user?.email || user?.display_name || "Student"}
          </div>
          <div className="text-[11px] text-muted-foreground capitalize">
            {user?.roles?.join(", ") || "student"}
          </div>
          <button
            onClick={handleLogout}
            className="flex items-center gap-2 mt-3 text-xs text-destructive hover:opacity-80 cursor-pointer transition-opacity"
          >
            <LogOut className="size-3.5" />
            <span>Sign Out</span>
          </button>
        </div>
      </aside>

      {/* Main View Area */}
      <main className="flex-1 overflow-y-auto p-6 md:p-8">
        <Outlet />
      </main>
    </div>
  );
};
