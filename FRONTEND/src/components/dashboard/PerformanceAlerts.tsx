import { useState, useEffect } from "react";
import { employeeService } from "../../services/employeeService";

const PerformanceAlerts = () => {
  const [lowPerformanceEmployees, setLowPerformanceEmployees] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchAlerts = async () => {
      const data = await employeeService.getEmployees();
      const filtered = data.filter((employee) => employee.ptosScore > 0 && employee.ptosScore < 75);
      setLowPerformanceEmployees(filtered);
      setLoading(false);
    };
    fetchAlerts();
    const interval = setInterval(fetchAlerts, 5000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div className="bg-white rounded-2xl shadow-md p-6 mt-8">

      <h2 className="text-2xl font-bold mb-5">
        Performance Alerts
      </h2>

      {loading && lowPerformanceEmployees.length === 0 ? (
        <p className="text-gray-500 text-center py-4">Checking performance alerts...</p>
      ) : lowPerformanceEmployees.length === 0 ? (
        <p className="text-green-600">
          No performance concerns detected.
        </p>
      ) : (
        <div className="space-y-4">

          {
            lowPerformanceEmployees.map((employee) => (

              <div
                key={employee.id}
                className="border border-red-200 bg-red-50 rounded-xl p-4"
              >

                <div className="flex justify-between items-center">

                  <div>

                    <h3 className="font-bold text-lg">
                      {employee.name}
                    </h3>

                    <p className="text-gray-600">
                      {employee.department}
                    </p>

                  </div>


                  <div className="text-right">

                    <p className="font-bold text-red-600">
                      PTOS: {employee.ptosScore}%
                    </p>

                    <p className="text-sm text-gray-500">
                      Requires review
                    </p>

                  </div>

                </div>

              </div>

            ))
          }

        </div>
      )}

    </div>
  );
};

export default PerformanceAlerts;