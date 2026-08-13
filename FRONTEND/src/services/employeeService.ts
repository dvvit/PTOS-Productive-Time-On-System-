import type { Employee } from "../types/employee";

export const employeeService = {

  // Get all employees
  getEmployees: async (): Promise<Employee[]> => {
    try {
      const response = await fetch('/api/v1/employees?page_size=100');
      if (!response.ok) throw new Error('Failed to fetch employees');
      const data = await response.json();
      return data.items.map((emp: any) => ({
        id: emp.id,
        name: emp.full_name,
        department: emp.department,
        status: emp.realtime_status === 'Active' ? 'Active' : 'Offline',
        software: emp.current_app || "None",
        ptosScore: Math.round(emp.ptos_score || 0),
        lastActivity: emp.last_active_time ? new Date(emp.last_active_time).toLocaleTimeString() : 'Never'
      }));
    } catch (error) {
      console.error(error);
      return [];
    }
  },


  // Get single employee
  getEmployeeById: async (
    id: string
  ): Promise<Employee | undefined> => {
    try {
      const response = await fetch(`/api/v1/employees/${id}`);
      if (!response.ok) throw new Error('Failed to fetch employee');
      const emp = await response.json();
      return {
        id: emp.id,
        name: emp.full_name,
        department: emp.department,
        status: emp.realtime_status === 'Active' ? 'Active' : 'Offline',
        software: emp.current_app || "None",
        ptosScore: Math.round(emp.ptos_score || 0),
        lastActivity: emp.last_active_time ? new Date(emp.last_active_time).toLocaleTimeString() : "Never",
        weeklyPTOS: [{day: "Today", score: Math.round(emp.ptos_score || 0)}],
        softwareUsage: [{name: emp.current_app || "None", hours: 1}],
        activity: {
          activeTime: "Recent",
          idleTime: "None",
          applicationsUsed: emp.current_app ? 1 : 0,
          tasksCompleted: 0
        }
      } as any;
    } catch (error) {
      console.error(error);
      return undefined;
    }
  },


  // Search and filter employees
  getFilteredEmployees: async (
    search: string,
    department: string,
    status: string
  ): Promise<Employee[]> => {
    
    // Fetch all then filter client-side for simplicity in demo
    const allEmployees = await employeeService.getEmployees();
    
    return allEmployees.filter(employee => {
      const matchesSearch =
        employee.name.toLowerCase().includes(search.toLowerCase()) ||
        employee.id.toLowerCase().includes(search.toLowerCase());

      const matchesDepartment =
        department === "All" ||
        employee.department === department;

      const matchesStatus =
        status === "All" ||
        employee.status === status;

      return (
        matchesSearch &&
        matchesDepartment &&
        matchesStatus
      );
    });
  },

  // Create a new employee
  createEmployee: async (data: any): Promise<boolean> => {
    try {
      const response = await fetch('/api/v1/employees', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(data),
      });
      if (!response.ok) throw new Error('Failed to create employee');
      return true;
    } catch (error) {
      console.error(error);
      return false;
    }
  },

  // Update employee details
  updateEmployee: async (id: string, data: any): Promise<boolean> => {
    try {
      const response = await fetch(`/api/v1/employees/${id}`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(data),
      });
      if (!response.ok) throw new Error('Failed to update employee');
      return true;
    } catch (error) {
      console.error(error);
      return false;
    }
  },

  // Deactivate/delete employee
  deleteEmployee: async (id: string): Promise<boolean> => {
    try {
      const response = await fetch(`/api/v1/employees/${id}`, {
        method: 'DELETE',
      });
      if (!response.ok) throw new Error('Failed to delete employee');
      return true;
    } catch (error) {
      console.error(error);
      return false;
    }
  }

};