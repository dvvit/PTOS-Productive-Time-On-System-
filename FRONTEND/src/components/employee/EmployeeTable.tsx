import { useState, useEffect } from "react";
import { employeeService } from "../../services/employeeService";
import EmployeeDetailsModal from "./EmployeeDetailsModal";
import AddEmployeeModal from "./AddEmployeeModal";
import EditEmployeeModal from "./EditEmployeeModal";

interface EmployeeTableProps {
  search: string;
}

const EmployeeTable = ({ search }: EmployeeTableProps) => {
  const [statusFilter, setStatusFilter] = useState("All");
  const [departmentFilter, setDepartmentFilter] = useState("All");
  const [selectedEmployee, setSelectedEmployee] = useState<any>(null);
  const [employeesList, setEmployeesList] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  
  const [showAddModal, setShowAddModal] = useState(false);
  const [editingEmployee, setEditingEmployee] = useState<any>(null);
  const [refreshTrigger, setRefreshTrigger] = useState(0);

  const triggerRefresh = () => {
    setRefreshTrigger((prev) => prev + 1);
  };

  useEffect(() => {
    const fetchEmployees = async () => {
      const data = await employeeService.getEmployees();
      setEmployeesList(data);
      setLoading(false);
    };
    fetchEmployees();
    // Poll every 5 seconds for real-time status and application updates
    const interval = setInterval(fetchEmployees, 5000);
    return () => clearInterval(interval);
  }, [refreshTrigger]);

  const handleDelete = async (id: string, name: string) => {
    if (window.confirm(`Are you sure you want to deactivate/delete ${name}?`)) {
      const success = await employeeService.deleteEmployee(id);
      if (success) {
        triggerRefresh();
      } else {
        alert("Failed to delete employee.");
      }
    }
  };

  const departments = [
    "All",
    ...new Set(employeesList.map((emp) => emp.department)),
  ];

  const filteredEmployees = employeesList.filter((emp) => {
    const matchesSearch =
      emp.name.toLowerCase().includes(search.toLowerCase()) ||
      emp.id.toLowerCase().includes(search.toLowerCase()) ||
      emp.department.toLowerCase().includes(search.toLowerCase());

    const matchesStatus =
      statusFilter === "All" || emp.status === statusFilter;

    const matchesDepartment =
      departmentFilter === "All" ||
      emp.department === departmentFilter;

    return (
      matchesSearch &&
      matchesStatus &&
      matchesDepartment
    );
  });

  return (
    <>
      <div className="bg-white rounded-2xl shadow-md p-6 mt-8">

        {/* Header */}
        <div className="flex justify-between items-center mb-6">
          <div>
            <h2 className="text-2xl font-bold">
              Employee Activity
            </h2>

            <p className="text-gray-500 text-sm">
              Showing {filteredEmployees.length} employee(s)
            </p>
          </div>

          <div className="flex gap-3">
            <button
              onClick={() => setShowAddModal(true)}
              className="bg-purple-700 text-white px-4 py-2 rounded-lg hover:bg-purple-800 transition font-medium"
            >
              + Add Employee
            </button>
            <button className="bg-gray-800 text-white px-4 py-2 rounded-lg hover:bg-black transition font-medium">
              Export Data
            </button>
          </div>
        </div>

        {/* Filters */}
        <div className="flex gap-4 mb-6">

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="border rounded-lg px-4 py-2"
          >
            <option value="All">All Status</option>
            <option value="Active">Active</option>
            <option value="Offline">Offline</option>
          </select>

          <select
            value={departmentFilter}
            onChange={(e) => setDepartmentFilter(e.target.value)}
            className="border rounded-lg px-4 py-2"
          >
            {departments.map((dept) => (
              <option
                key={dept}
                value={dept}
              >
                {dept}
              </option>
            ))}
          </select>

        </div>

        {/* Table */}
        <div className="overflow-x-auto">

          <table className="w-full text-left">

            <thead>
              <tr className="border-b text-gray-500">
                <th className="py-3">Employee ID</th>
                <th>Name</th>
                <th>Department</th>
                <th>Status</th>
                <th>Current Software</th>
                <th>PTOS Score</th>
                <th>Last Activity</th>
                <th>Actions</th>
              </tr>
            </thead>

            <tbody>

              {loading && employeesList.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-4 text-center text-gray-500">
                    Loading employee data from server...
                  </td>
                </tr>
              ) : filteredEmployees.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-4 text-center text-gray-500">
                    No employees found
                  </td>
                </tr>
              ) : (
                filteredEmployees.map((emp) => (

                  <tr
                    key={emp.id}
                    className="border-b hover:bg-purple-50 transition"
                  >

                    <td className="py-4 font-medium">
                      {emp.id}
                    </td>

                    <td>{emp.name}</td>

                    <td>{emp.department}</td>

                    <td>
                      <span
                        className={
                          emp.status === "Active"
                            ? "bg-green-100 text-green-700 px-3 py-1 rounded-full text-sm"
                            : "bg-red-100 text-red-700 px-3 py-1 rounded-full text-sm"
                        }
                      >
                        {emp.status}
                      </span>
                    </td>

                    <td>{emp.software}</td>

                    <td className="font-bold text-purple-700">
                      {emp.ptosScore}%
                    </td>

                    <td>{emp.lastActivity}</td>

                    <td>
                      <div className="flex items-center gap-3">
                        <button
                          onClick={async () => {
                            const details = await employeeService.getEmployeeById(emp.id);
                            setSelectedEmployee(details || {
                              ...emp,
                              weeklyPTOS: [],
                              softwareUsage: [],
                              activity: { activeTime: "Unknown", idleTime: "Unknown", applicationsUsed: 0, tasksCompleted: 0 }
                            });
                          }}
                          className="text-purple-700 hover:text-purple-900 hover:underline font-medium"
                        >
                          View
                        </button>
                        <button
                          onClick={() => setEditingEmployee(emp)}
                          className="text-blue-600 hover:text-blue-800 hover:underline font-medium"
                        >
                          Edit
                        </button>
                        <button
                          onClick={() => handleDelete(emp.id, emp.name)}
                          className="text-red-600 hover:text-red-800 hover:underline font-medium"
                        >
                          Delete
                        </button>
                      </div>
                    </td>

                  </tr>

                ))
              )}

            </tbody>

          </table>

        </div>

      </div>

      {/* Employee Details Popup */}
      {selectedEmployee && (
        <EmployeeDetailsModal
          employee={selectedEmployee}
          onClose={() => setSelectedEmployee(null)}
        />
      )}

      {/* Add Employee Modal */}
      {showAddModal && (
        <AddEmployeeModal
          onClose={() => setShowAddModal(false)}
          onSuccess={triggerRefresh}
        />
      )}

      {/* Edit Employee Modal */}
      {editingEmployee && (
        <EditEmployeeModal
          employee={editingEmployee}
          onClose={() => setEditingEmployee(null)}
          onSuccess={triggerRefresh}
        />
      )}
    </>
  );
};

export default EmployeeTable;