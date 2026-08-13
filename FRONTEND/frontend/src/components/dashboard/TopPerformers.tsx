import { useState, useEffect } from "react";
import { employeeService } from "../../services/employeeService";

const TopPerformers = () => {
  const [topEmployees, setTopEmployees] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchTopEmployees = async () => {
      const data = await employeeService.getEmployees();
      const sorted = [...data]
        .sort((a, b) => b.ptosScore - a.ptosScore)
        .slice(0, 3);
      setTopEmployees(sorted);
      setLoading(false);
    };
    fetchTopEmployees();
    const interval = setInterval(fetchTopEmployees, 5000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div className="bg-white rounded-2xl shadow-md p-6 mt-8">

      <h2 className="text-2xl font-bold mb-5">
        Top Performers This Week
      </h2>

      <div className="space-y-4">
        {loading && topEmployees.length === 0 ? (
          <p className="text-gray-500 text-center py-4">Loading top performers...</p>
        ) : topEmployees.length === 0 ? (
          <p className="text-gray-500 text-center py-4">No employee scores available yet.</p>
        ) : (
          topEmployees.map((employee) => (
            <div
              key={employee.id}
              className="flex justify-between items-center border-b pb-3"
            >

              <div>
                <p className="font-bold text-lg">
                  {employee.name}
                </p>

                <p className="text-gray-500">
                  {employee.department}
                </p>
              </div>


              <div className="text-right">

                <p className="text-2xl font-bold text-purple-700">
                  {employee.ptosScore}%
                </p>

                <p className="text-sm text-gray-500">
                  PTOS Score
                </p>

              </div>

            </div>
          ))
        )}
      </div>

    </div>
  );
};

export default TopPerformers;