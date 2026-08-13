import { useState } from "react";
import TopPerformers from "../components/dashboard/TopPerformers";
import PerformanceAlerts from "../components/dashboard/PerformanceAlerts";
import EmployeeTable from "../components/employee/EmployeeTable";

const Employees = () => {
  const [search, setSearch] = useState("");

  return (
    <section className="mt-8">

      {/* Page Header */}
      <div>
        <h1 className="text-4xl font-bold text-dark">
          Employee Management
        </h1>

        <p className="text-grayText mt-2">
          Monitor employee performance, activity and productivity.
        </p>
      </div>


      {/* Search Bar */}
      <div className="mt-6">

        <input
          type="text"
          placeholder="Search by employee name, ID or department..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="
            w-full 
            p-3 
            border 
            rounded-xl 
            outline-none 
            focus:ring-2 
            focus:ring-purple-600
          "
        />

      </div>


      {/* Performance Summary */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mt-8">

        <TopPerformers />

        <PerformanceAlerts />

      </div>


      {/* Employee Table */}
      <EmployeeTable 
        search={search}
      />

    </section>
  );
};

export default Employees;