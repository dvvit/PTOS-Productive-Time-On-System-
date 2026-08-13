export const dashboardService = {

  getDashboardData: async () => {
    try {
      const response = await fetch('/api/v1/dashboard/overview');
      if (!response.ok) {
        throw new Error('Network response was not ok');
      }
      const data = await response.json();
      
      return {
        totalEmployees: data.total_employees,
        activeSystems: data.active_systems ?? 0,
        offlineSystems: data.offline_systems ?? 0,
        averagePTOS: Math.round(data.avg_score_today)
      };
    } catch (error) {
      console.error("Failed to fetch dashboard data:", error);
      return {
        totalEmployees: 0,
        activeSystems: 0,
        offlineSystems: 0,
        averagePTOS: 0
      };
    }
  }

};