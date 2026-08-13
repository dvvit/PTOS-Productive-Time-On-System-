import Sidebar from "./components/layout/Sidebar";
import Navbar from "./components/layout/Navbar";

import Dashboard from "./pages/Dashboard";
import Employees from "./pages/Employees";
import Analytics from "./pages/Analytics";
import Reports from "./pages/Reports";

import {
  BrowserRouter,
  Routes,
  Route,
} from "react-router-dom";

function App() {
  return (
    <BrowserRouter>

      <div className="flex">

        {/* Sidebar */}
        <Sidebar />

        {/* Main Content */}
        <main className="ml-64 p-6 bg-gray-50 min-h-screen w-full">

          {/* Navbar */}
          <Navbar />

          {/* Application Routes */}
          <Routes>

            <Route 
              path="/" 
              element={<Dashboard />} 
            />

            <Route 
              path="/employees" 
              element={<Employees />} 
            />

            <Route 
              path="/analytics" 
              element={<Analytics />} 
            />

            <Route 
              path="/reports" 
              element={<Reports />} 
            />

          </Routes>

        </main>

      </div>

    </BrowserRouter>
  );
}

export default App;