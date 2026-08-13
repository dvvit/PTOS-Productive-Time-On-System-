export interface PTOSHistory {
  day: string;
  score: number;
}

export interface SoftwareUsage {
  name: string;
  hours: number;
}

export interface ActivitySummary {
  activeTime: string;
  idleTime: string;
  applicationsUsed: number;
  tasksCompleted: number;
}

export interface Employee {
  id: string;
  name: string;
  department: string;
  status: "Active" | "Offline";
  software: string;
  ptosScore: number;
  lastActivity: string;
  weeklyPTOS: PTOSHistory[];
  softwareUsage: SoftwareUsage[];
  activity: ActivitySummary;
}