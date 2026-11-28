import { BrowserRouter, Route, Routes } from "react-router-dom";
import { UserProvider } from "./context/UserContext";
import Navbar from "./components/Navbar";
import Dashboard from "./pages/Dashboard";
import DocumentPage from "./pages/DocumentPage";

export default function App() {
  return (
    <UserProvider>
      <BrowserRouter>
        <div className="app-shell">
          <Navbar />
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/document/:id" element={<DocumentPage />} />
          </Routes>
        </div>
      </BrowserRouter>
    </UserProvider>
  );
}
