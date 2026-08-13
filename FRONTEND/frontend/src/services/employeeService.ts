import type { Employee } from "../types/employee";

const getAuthHeaders = (): Record<string, string> => {
  const token = localStorage.getItem('token');
  const headers: Record<string, string> = {};
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  return headers;
};

export const employeeService = {

  // Get all employees
  getEmployees: async (department?: string, search?: string): Promise<Employee[]> => {
    try {
      let url = '/api/v1/employees?page_size=100';
      if (department && department !== 'All') {
        url += `&department=${department.toLowerCase()}`;
      }
      if (search) {
        url += `&search=${encodeURIComponent(search)}`;
      }
      const response = await fetch(url, {
        headers: getAuthHeaders()
      });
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
      const empResponse = await fetch(`/api/v1/employees/${id}`, {
        headers: getAuthHeaders()
      });
      if (!empResponse.ok) throw new Error('Failed to fetch employee');
      const emp = await empResponse.json();

      // Fetch daily score history (last 7 days) for stats
      let dailyScores: any[] = [];
      try {
        const historyResponse = await fetch(`/api/v1/scores/employees/${id}/daily?days=7`, {
          headers: getAuthHeaders()
        });
        if (historyResponse.ok) {
          dailyScores = await historyResponse.json();
        }
      } catch (e) {
        console.warn("Failed to fetch score history: ", e);
      }

      const latestScore = dailyScores[0]; // array is ordered desc (latest first)

      const weeklyPTOS = dailyScores.length > 0
        ? dailyScores.map((score: any) => ({
            day: new Date(score.date).toLocaleDateString(undefined, { weekday: 'short' }),
            score: Math.round(score.daily_score)
          })).reverse()
        : [{ day: "Today", score: Math.round(emp.ptos_score || 0) }];

      const softwareUsage = latestScore && latestScore.top_applications
        ? Object.entries(latestScore.top_applications).map(([name, sec]: any) => ({
            name,
            hours: Math.round((sec / 3600) * 10) / 10
          }))
        : (emp.current_app ? [{ name: emp.current_app, hours: 0.1 }] : []);

      const formatSeconds = (totalSec: number) => {
        const h = Math.floor(totalSec / 3600);
        const m = Math.floor((totalSec % 3600) / 60);
        return `${h}h ${m}m`;
      };

      const activity = {
        activeTime: latestScore ? formatSeconds(latestScore.total_active_seconds) : "0h 0m",
        idleTime: latestScore ? formatSeconds(latestScore.idle_seconds) : "0h 0m",
        applicationsUsed: latestScore && latestScore.top_applications ? Object.keys(latestScore.top_applications).length : (emp.current_app ? 1 : 0),
        tasksCompleted: 0
      };

      return {
        id: emp.id,
        name: emp.full_name,
        department: emp.department,
        status: emp.realtime_status === 'Active' ? 'Active' : 'Offline',
        software: emp.current_app || "None",
        ptosScore: Math.round(emp.ptos_score || 0),
        lastActivity: emp.last_active_time ? new Date(emp.last_active_time).toLocaleTimeString() : "Never",
        weeklyPTOS,
        softwareUsage,
        activity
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
    // Fetch matching employees from backend using server-side search and department filtering
    const matchingEmployees = await employeeService.getEmployees(department, search);
    
    // Filter by realtime status client-side
    return matchingEmployees.filter(employee => {
      const matchesStatus =
        status === "All" ||
        employee.status === status;

      return matchesStatus;
    });
  },

  // Create a new employee
  createEmployee: async (data: any): Promise<boolean> => {
    try {
      const response = await fetch('/api/v1/employees', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...getAuthHeaders()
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
          ...getAuthHeaders()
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
        headers: getAuthHeaders()
      });
      if (!response.ok) throw new Error('Failed to delete employee');
      return true;
    } catch (error) {
      console.error(error);
      return false;
    }
  }

};