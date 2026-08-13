import { useState } from "react";
import { employeeService } from "../../services/employeeService";

interface AddEmployeeModalProps {
  onClose: () => void;
  onSuccess: () => void;
}

const AddEmployeeModal = ({ onClose, onSuccess }: AddEmployeeModalProps) => {
  const [formData, setFormData] = useState({
    employee_code: "",
    full_name: "",
    email: "",
    job_title: "",
    department: "other",
    device_id: "",
    notes: "",
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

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

    const success = await employeeService.createEmployee(formData);
    setLoading(false);
    if (success) {
      onSuccess();
      onClose();
    } else {
      setError("Failed to create employee. Make sure Code or Email is unique.");
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex justify-center items-center z-50">
      <div className="bg-white w-[550px] max-h-[90vh] overflow-y-auto rounded-2xl shadow-2xl p-8 animate-in fade-in zoom-in duration-200">
        
        {/* Header */}
        <div className="flex justify-between items-center border-b pb-4 mb-6">
          <div>
            <h2 className="text-2xl font-bold text-purple-700">Add New Employee</h2>
            <p className="text-gray-500 text-sm">Create a new tracked employee profile</p>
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
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-gray-700 text-sm font-semibold mb-1">Employee ID / Code *</label>
              <input
                type="text"
                name="employee_code"
                required
                value={formData.employee_code}
                onChange={handleChange}
                placeholder="e.g. EMP001"
                className="w-full border rounded-lg px-3 py-2 outline-none focus:ring-2 focus:ring-purple-600 transition"
              />
            </div>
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
          </div>

          <div>
            <label className="block text-gray-700 text-sm font-semibold mb-1">Email Address *</label>
            <input
              type="email"
              name="email"
              required
              value={formData.email}
              onChange={handleChange}
              placeholder="e.g. rahul@company.com"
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
            <p className="text-xs text-gray-400 mt-1">Must match the system hostname where agent is running.</p>
          </div>

          <div>
            <label className="block text-gray-700 text-sm font-semibold mb-1">Notes</label>
            <textarea
              name="notes"
              value={formData.notes}
              onChange={handleChange}
              rows={3}
              placeholder="Any additional details..."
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
              {loading ? "Creating..." : "Create Employee"}
            </button>
          </div>
        </form>

      </div>
    </div>
  );
};

export default AddEmployeeModal;
