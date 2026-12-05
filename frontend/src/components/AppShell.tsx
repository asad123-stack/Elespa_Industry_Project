import { useState } from "react";
import { Link, NavLink, Outlet, useParams } from "react-router-dom";
import { Icon } from "./Icon";
import { useSession } from "../context/SessionContext";

export function AppShell() {
  const [menuOpen, setMenuOpen] = useState(false);
  const { id } = useParams<{ id: string }>();
  const { sessionId, vehicleId } = useSession();
  const activeSessionId = id ?? sessionId;

  function closeMenu() {
    setMenuOpen(false);
  }

  return (
    <div className="app-shell">
      {menuOpen && (
        <button
          aria-label="Close navigation"
          className="sidebar-backdrop"
          onClick={closeMenu}
          type="button"
        />
      )}
      <aside className={`app-sidebar${menuOpen ? " is-open" : ""}`}>
        <div>
          <div className="brand-bar">
            <Link aria-label="Elespa diagnostics home" className="brand" onClick={closeMenu} to="/">
              <span className="brand-pulse" />
              <span>ELESPA AI TECHNICIAN</span>
            </Link>
            <span className="brand-mark">HEV</span>
          </div>

          <section aria-label="Current workspace" className="sidebar-status">
            <div className="status-heading">
              <span>WORKSPACE</span>
              <span className="status-indicator"><i />READY</span>
            </div>
            <div className="status-title">Technician console</div>
            <div className="status-caption">HYBRID TWO-WHEELER</div>
          </section>

          <div className="nav-caption">WORKSPACE VIEWS</div>
          <nav aria-label="Main navigation" className="sidebar-nav">
            <NavLink className={({ isActive }) => `nav-link${isActive ? " is-active" : ""}`} onClick={closeMenu} to="/dashboard">
              <Icon name="monitoring" />
              <span>Vehicle dashboard</span>
            </NavLink>
            <NavLink className={({ isActive }) => `nav-link${isActive ? " is-active" : ""}`} end onClick={closeMenu} to="/">
              <Icon name="add_circle" />
              <span>Start session</span>
            </NavLink>
            {activeSessionId && (
              <NavLink
                className={({ isActive }) => `nav-link${isActive ? " is-active" : ""}`}
                onClick={closeMenu}
                to={`/session/${activeSessionId}`}
              >
                <Icon name="smart_toy" />
                <span>Diagnostic assistant</span>
              </NavLink>
            )}
            {vehicleId && (
              <NavLink
                className={({ isActive }) => `nav-link${isActive ? " is-active" : ""}`}
                onClick={closeMenu}
                to={`/telemetry/${vehicleId}`}
              >
                <Icon name="monitoring" />
                <span>Vehicle telemetry</span>
              </NavLink>
            )}
            <NavLink className={({ isActive }) => `nav-link${isActive ? " is-active" : ""}`} onClick={closeMenu} to="/history">
              <Icon name="history" />
              <span>Session history</span>
            </NavLink>
          </nav>
        </div>

        <section className="sidebar-session">
          <div className="status-heading">
            <span>ACTIVE TARGET</span>
            <span className={`status-indicator${activeSessionId ? "" : " is-muted"}`}><i />{activeSessionId ? "ROUTE" : "NONE"}</span>
          </div>
          <div className="session-target">{vehicleId ?? "No vehicle selected"}</div>
          {activeSessionId && <div className="session-id">SESSION // {activeSessionId}</div>}
          <Link className="sidebar-history-link" onClick={closeMenu} to="/history">
            Browse saved sessions <span aria-hidden="true">→</span>
          </Link>
        </section>
      </aside>

      <div className="app-content">
        <header className="app-header">
          <button
            aria-expanded={menuOpen}
            aria-label={menuOpen ? "Close navigation" : "Open navigation"}
            className="menu-toggle"
            onClick={() => setMenuOpen((open) => !open)}
            type="button"
          >
            <Icon name={menuOpen ? "close" : "menu"} />
          </button>
          <div className="header-target">
            <span className="eyebrow">ACTIVE TARGET PROFILE</span>
            <strong>{vehicleId ?? "ELESPA HEV // SERVICE CONSOLE"}</strong>
          </div>
          <div className="header-meta">
            <span className="header-divider" />
            <div>
              <span className="eyebrow">DIAGNOSTIC MODE</span>
              <strong>TECHNICIAN ASSIST</strong>
            </div>
            {activeSessionId && (
              <Link className="header-action" to={`/session/${activeSessionId}`}>
                <Icon name="forum" />
                <span>Open chat</span>
              </Link>
            )}
          </div>
        </header>

        <main className="app-main"><Outlet /></main>
        <footer className="app-footer">
          <span>ELESPA HEV <span className="footer-separator">//</span> TECHNICIAN ASSISTANT</span>
          <span>DIAGNOSTICS WORKSPACE</span>
        </footer>
      </div>
    </div>
  );
}
