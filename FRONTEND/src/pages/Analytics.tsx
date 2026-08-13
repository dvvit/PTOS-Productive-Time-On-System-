import { useState, useEffect } from "react";
import { employeeService } from "../services/employeeService";

const Analytics = () => {
  const [employeesList, setEmployeesList] = useState<any[]>([]);

  useEffect(() => {
    const fetchEmployees = async () => {
      const data = await employeeService.getEmployees();
      setEmployeesList(data);
    };
    fetchEmployees();
    const interval = setInterval(fetchEmployees, 5000);
    return () => clearInterval(interval);
  }, []);

  // Department average PTOS
  const departmentData = Object.values(
    employeesList.reduce((acc, employee) => {
      if (!acc[employee.department]) {
        acc[employee.department] = {
          name: employee.department,
          totalScore: 0,
          count: 0,
        };
      }

      acc[employee.department].totalScore += employee.ptosScore;
      acc[employee.department].count += 1;

      return acc;
    }, {} as Record<string, {
      name: string;
      totalScore: number;
      count: number;
    }>)
  ) as { name: string; totalScore: number; count: number }[];


  const highPerformers = employeesList.filter(
    employee => employee.ptosScore >= 90
  ).length;


  const averagePerformers = employeesList.filter(
    employee =>
      employee.ptosScore >= 75 &&
      employee.ptosScore < 90
  ).length;


  const lowPerformers = employeesList.filter(
    employee => employee.ptosScore > 0 && employee.ptosScore < 75
  ).length;


  const activeSystems = employeesList.filter(
    employee => employee.status === "Active"
  ).length;


  const offlineSystems = employeesList.filter(
    employee => employee.status === "Offline"
  ).length;


  return (
    <section className="mt-8">

      <h1 className="text-4xl font-bold text-dark">
        Analytics
      </h1>

      <p className="text-grayText mt-2">
        Organization-wide productivity and performance insights.
      </p>


      {/* Department Performance */}
      <div className="bg-white rounded-2xl shadow-md p-6 mt-8">

        <h2 className="text-2xl font-bold mb-4">
          Department Performance
        </h2>


        <div className="space-y-4">

          {departmentData.map((dept) => (
            <div
              key={dept.name}
              className="flex justify-between border-b pb-3"
            >
              <span className="font-medium">
                {dept.name}
              </span>

              <span className="text-purple-700 font-bold">
                {Math.round(dept.totalScore / dept.count)}%
              </span>

            </div>
          ))}

        </div>

      </div>


      {/* Analytics Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 mt-8">


        <div className="bg-white rounded-2xl shadow-md p-6">

          <h3 className="font-bold text-lg">
            Productivity Distribution
          </h3>

          <div className="mt-4 space-y-2">
            <p>
              High Performers: {highPerformers}
            </p>

            <p>
              Average Performers: {averagePerformers}
            </p>

            <p className="text-red-600">
              Require Attention: {lowPerformers}
            </p>
          </div>

        </div>


        <div className="bg-white rounded-2xl shadow-md p-6">

          <h3 className="font-bold text-lg">
            System Status
          </h3>

          <div className="mt-4 space-y-2">
            <p>
              Active Systems: {activeSystems}
            </p>

            <p>
              Offline Systems: {offlineSystems}
            </p>
          </div>

        </div>


        <div className="bg-white rounded-2xl shadow-md p-6">

          <h3 className="font-bold text-lg">
            Productivity Insight
          </h3>

          <p className="mt-4 text-gray-600">
            Performance trends are generated from PTOS activity,
            application usage, active time and productivity metrics.
          </p>

        </div>


      </div>

    </section>
  );
};

export default Analytics;