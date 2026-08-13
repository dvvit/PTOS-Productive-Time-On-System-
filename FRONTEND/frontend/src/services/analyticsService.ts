import { employeeService } from "./employeeService";

export const analyticsService = {

  getAnalyticsData: async () => {
    try {
      const employees = await employeeService.getEmployees();
      return {
        employees
      };
    } catch (error) {
      console.error(error);
      return { employees: [] };
    }
  }

};