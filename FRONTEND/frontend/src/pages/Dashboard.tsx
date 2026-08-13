import { useState, useEffect } from "react";
import StatCard from "../components/dashboard/StatCard";
import { dashboardService } from "../services/dashboardService";

import {
  FaUsers,
  FaLaptop,
  FaUserSlash,
  FaChartLine,
} from "react-icons/fa";

const Dashboard = () => {
  const [metrics, setMetrics] = useState({
    totalEmployees: 0,
    activeSystems: 0,
    offlineSystems: 0,
    averagePTOS: 0,
  });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchMetrics = async () => {
      const data = await dashboardService.getDashboardData();
      setMetrics(data);
      setLoading(false);
    };
    fetchMetrics();
    // Poll metrics every 5 seconds
    const interval = setInterval(fetchMetrics, 5000);
    return () => clearInterval(interval);
  }, []);

  return (
    <section className="mt-8">

      {/* Header */}
      <div>
        <h1 className="text-4xl font-bold text-dark">
          Executive Dashboard
        </h1>

        <p className="text-grayText mt-2">
          Organization-wide productivity and system performance overview.
        </p>
      </div>


      {/* KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mt-8">

        <StatCard
          title="Total Employees"
          value={loading ? "..." : metrics.totalEmployees.toString()}
          icon={<FaUsers />}
          color="bg-purple-700"
        />

        <StatCard
          title="Active Systems"
          value={loading ? "..." : metrics.activeSystems.toString()}
          icon={<FaLaptop />}
          color="bg-green-600"
        />

        <StatCard
          title="Offline Systems"
          value={loading ? "..." : metrics.offlineSystems.toString()}
          icon={<FaUserSlash />}
          color="bg-red-600"
        />

        <StatCard
          title="Average PTOS Score"
          value={loading ? "..." : `${metrics.averagePTOS}%`}
          icon={<FaChartLine />}
          color="bg-blue-600"
        />

      </div>

    </section>
  );
};

export default Dashboard;