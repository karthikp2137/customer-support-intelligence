import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./auth/AuthContext";
import { RedirectHome, RequireRole } from "./auth/RequireRole";
import { Layout } from "./components/Layout";
import { AgentTicketPage } from "./pages/agent/AgentTicketPage";
import { DashboardPage } from "./pages/agent/Dashboard";
import { TicketQueuePage } from "./pages/agent/TicketQueue";
import { CustomerTicketPage } from "./pages/customer/CustomerTicketPage";
import { MyTicketsPage } from "./pages/customer/MyTickets";
import { NewTicketPage } from "./pages/customer/NewTicket";
import { LoginPage } from "./pages/Login";
import { RegisterPage } from "./pages/Register";

function NotFound() {
  return (
    <div className="state state-empty">
      <strong>Page not found</strong>
      <Link to="/">Go to your home page</Link>
    </div>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<RedirectHome />} />
            <Route path="login" element={<LoginPage />} />
            <Route path="register" element={<RegisterPage />} />

            <Route path="portal">
              <Route index element={<RedirectHome />} />
              <Route path="tickets" element={<RequireRole area="customer"><MyTicketsPage /></RequireRole>} />
              <Route path="tickets/new" element={<RequireRole area="customer"><NewTicketPage /></RequireRole>} />
              <Route path="tickets/:id" element={<RequireRole area="customer"><CustomerTicketPage /></RequireRole>} />
            </Route>

            <Route path="agent">
              <Route index element={<RedirectHome />} />
              <Route path="tickets" element={<RequireRole area="staff"><TicketQueuePage /></RequireRole>} />
              <Route path="tickets/:id" element={<RequireRole area="staff"><AgentTicketPage /></RequireRole>} />
              <Route path="dashboard" element={<RequireRole area="staff"><DashboardPage /></RequireRole>} />
            </Route>

            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
