import { useState, useEffect } from "react";
import { employeeService } from "../../services/employeeService";

interface EditEmployeeModalProps {
  employee: any;
  onClose: () => void;
  onSuccess: () => void;
}

const EditEmployeeModal = ({ employee, onClose, onSuccess }: EditEmployeeModalProps) => {
  const [formData, setFormData] = useState({
    full_name: "",
    job_title: "",
    department: "other",
    status: "active",
    device_id: "",
    notes: "",
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // Map employee.department string (which might be Capitalized or lowercase) to lowercase backend enum
  const getBackendDept = (dept: string) => {
    if (!dept) return "other";
    const d = dept.toLowerCase();
    if (d === "development" || d === "engineering") return "engineering";
    return d;
  };

  useEffect(() => {
    if (employee) {
      setFormData({
        full_name: employee.name || "",
        job_title: employee.job_title || "",
        department: getBackendDept(employee.department),
        status: employee.status?.toLowerCase() === "active" ? "active" : (employee.status?.toLowerCase() || "inactive"),
        device_id: employee.device_id || "",
        notes: employee.notes || "",
      });
    }
  }, [employee]);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value,
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");

    const success = await employeeService.updateEmployee(employee.id, formData);
    setLoading(false);
    if (success) {
      onSuccess();
      onClose();
    } else {
      setError("Failed to update employee details.");
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex justify-center items-center z-50">
      <div className="bg-white w-[550px] max-h-[90vh] overflow-y-auto rounded-2xl shadow-2xl p-8 animate-in fade-in zoom-in duration-200">
        
        {/* Header */}
        <div className="flex justify-between items-center border-b pb-4 mb-6">
          <div>
            <h2 className="text-2xl font-bold text-purple-700">Edit Employee</h2>
            <p className="text-gray-500 text-sm">Update details for {employee.name}</p>
          </div>
          <button onClick={onClose} className="text-3xl text-gray-400 hover:text-red-600 transition">
            &times;
          </button>
        </div>

        {/* Error Message */}
        {error && (
          <div className="bg-red-50 text-red-700 p-3 rounded-lg text-sm mb-4 font-medium border border-red-200">
            {error}
          </div>
        )}

        {/* Form */}
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-gray-700 text-sm font-semibold mb-1">Full Name *</label>
            <input
              type="text"
              name="full_name"
              required
              value={formData.full_name}
              onChange={handleChange}
              placeholder="e.g. Rahul Sharma"
              className="w-full border rounded-lg px-3 py-2 outline-none focus:ring-2 focus:ring-purple-600 transition"
            />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-gray-700 text-sm font-semibold mb-1">Job Title</label>
              <input
                type="text"
                name="job_title"
                value={formData.job_title}
                onChange={handleChange}
                placeholder="e.g. Software Engineer"
                className="w-full border rounded-lg px-3 py-2 outline-none focus:ring-2 focus:ring-purple-600 transition"
              />
            </div>
            <div>
              <label className="block text-gray-700 text-sm font-semibold mb-1">Department</label>
              <select
                name="department"
                value={formData.department}
                onChange={handleChange}
                className="w-full border rounded-lg px-3 py-2 outline-none focus:ring-2 focus:ring-purple-600 transition"
              >
                <option value="engineering">Engineering</option>
                <option value="design">Design</option>
                <option value="marketing">Marketing</option>
                <option value="sales">Sales</option>
                <option value="hr">HR</option>
                <option value="finance">Finance</option>
                <option value="operations">Operations</option>
                <option value="management">Management</option>
                <option value="other">Other</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-gray-700 text-sm font-semibold mb-1">Device Hostname (ID)</label>
              <input
                type="text"
                name="device_id"
                value={formData.device_id}
                onChange={handleChange}
                placeholder="e.g. LAPTOP-X1234"
                className="w-full border rounded-lg px-3 py-2 outline-none focus:ring-2 focus:ring-purple-600 transition"
              />
            </div>
            <div>
              <label className="block text-gray-700 text-sm font-semibold mb-1">Employment Status</label>
              <select
                name="status"
                value={formData.status}
                onChange={handleChange}
                className="w-full border rounded-lg px-3 py-2 outline-none focus:ring-2 focus:ring-purple-600 transition"
              >
                <option value="active">Active</option>
                <option value="inactive">Inactive</option>
                <option value="on_leave">On Leave</option>
                <option value="terminated">Terminated</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-gray-700 text-sm font-semibold mb-1">Notes</label>
            <textarea
              name="notes"
              value={formData.notes}
              onChange={handleChange}
              rows={3}
              placeholder="Any additional notes..."
              className="w-full border rounded-lg px-3 py-2 outline-none focus:ring-2 focus:ring-purple-600 transition"
            />
          </div>

          <div className="flex justify-end gap-4 mt-6 pt-4 border-t">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 border rounded-lg hover:bg-gray-50 transition"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={loading}
              className="px-4 py-2 bg-purple-700 text-white rounded-lg hover:bg-purple-800 transition disabled:opacity-50"
            >
              {loading ? "Saving..." : "Save Changes"}
            </button>
          </div>
        </form>

      </div>
    </div>
  );
};

export default EditEmployeeModal;
