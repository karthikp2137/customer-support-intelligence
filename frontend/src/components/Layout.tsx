import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { isStaffRole } from "../auth/token";

export function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const staff = user ? isStaffRole(user.role) : false;

  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar-inner">
          <span className="brand">Support Intelligence</span>
          {user && (
            <nav className="nav" aria-label="Main">
              {staff ? (
                <>
                  <NavLink to="/agent/tickets">Tickets</NavLink>
                  <NavLink to="/agent/dashboard">Dashboard</NavLink>
                </>
              ) : (
                <>
                  <NavLink to="/portal/tickets" end>
                    My tickets
                  </NavLink>
                  <NavLink to="/portal/tickets/new">New ticket</NavLink>
                </>
              )}
            </nav>
          )}
          {user && (
            <div className="userbox">
              <span className="muted" title={user.email}>
                {user.full_name} · {staff ? "Agent" : "Customer"}
              </span>
              <button
                type="button"
                className="btn btn-small"
                onClick={() => {
                  logout();
                  navigate("/login", { replace: true });
                }}
              >
                Log out
              </button>
            </div>
          )}
        </div>
      </header>
      <main className="content">
        <Outlet />
      </main>
    </div>
  );
}
