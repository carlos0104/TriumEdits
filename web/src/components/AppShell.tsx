import { FolderKanban, Home, Images, LogOut, Mic, Sparkles, Wand2 } from "lucide-react";
import { NavLink, Outlet } from "react-router";
import { useAuth } from "../auth";
import { Logo, Wordmark } from "./Logo";
import { ActiveJobs, useActiveJobs } from "./ActiveJobs";
import { ThemeToggle } from "./ThemeToggle";

const NAV = [
  { to: "/", label: "Início", icon: Home, end: true },
  { to: "/criar", label: "Criar", icon: Wand2, end: false },
  { to: "/projetos", label: "Projetos", icon: FolderKanban, end: false },
  { to: "/biblioteca", label: "Biblioteca", icon: Images, end: false },
  { to: "/reels", label: "Reels", icon: Sparkles, end: false },
  { to: "/voz", label: "Voz", icon: Mic, end: false },
];

export function AppShell() {
  const { user, logout } = useAuth();
  const jobs = useActiveJobs();
  return (
    <div className="app">
      <aside className="sidebar" aria-label="Navegação principal">
        <div className="sidebar__brand">
          <Logo size={28} />
          <span className="sidebar__wordmark"><Wordmark height={18} /></span>
        </div>
        <nav className="nav">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end} className="nav__item" title={label}>
              <Icon size={20} strokeWidth={1.8} aria-hidden="true" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <ActiveJobs list={jobs} />
        <div className="sidebar__footer">
          <span className="avatar" aria-hidden="true">{(user?.display_name ?? "?").slice(0, 1).toUpperCase()}</span>
          <span className="sidebar__user" title={user?.email}>{user?.display_name}</span>
          <ThemeToggle />
          <button type="button" className="icon-button" onClick={() => void logout()} aria-label="Sair" title="Sair">
            <LogOut size={18} />
          </button>
        </div>
      </aside>
      <main className="content">
        <header className="topbar">
          <Logo size={26} />
          <span className="topbar__title"><Wordmark height={16} /></span>
          <ActiveJobs list={jobs} compact />
          <ThemeToggle />
          <button type="button" className="icon-button" onClick={() => void logout()} aria-label="Sair">
            <LogOut size={18} />
          </button>
        </header>
        <Outlet />
      </main>
    </div>
  );
}
