import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth";
import Layout from "./components/Layout";
import Account from "./pages/Account";
import Customers from "./pages/Customers";
import Data from "./pages/Data";
import Dashboard from "./pages/Dashboard";
import File from "./pages/File";
import Files from "./pages/Files";
import Login from "./pages/Login";
import Reports from "./pages/Reports";
import Stock from "./pages/Stock";
import Team from "./pages/Team";

export default function App() {
  const { user, loading } = useAuth();
  if (loading) return <div className="splash" aria-busy="true"><img src="/logo.png" alt="Kamershoes" /></div>;
  if (!user) return <Login />;
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="stock" element={<Stock />} />
        <Route path="clients" element={<Customers />} />
        <Route path="rapports" element={<Reports />} />
        <Route path="fichiers" element={<Files />} />
        <Route path="fichiers/:id" element={<File />} />
        <Route path="donnees" element={<Data />} />
        {/* Le serveur vérifie aussi ce droit : masquer un écran ne suffit pas */}
        {user.role === "admin" && <Route path="equipe" element={<Team />} />}
        <Route path="compte" element={<Account />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
