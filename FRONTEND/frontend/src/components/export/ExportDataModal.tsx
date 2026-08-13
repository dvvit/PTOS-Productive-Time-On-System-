import { useState } from "react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";

import ReportGeneratorModal from "../reports/ReportGeneratorModal";

interface EmployeeDetailsModalProps {
  employee: any;
  onClose: () => void;
}

const EmployeeDetailsModal = ({
  employee,
  onClose,
}: EmployeeDetailsModalProps) => {

  const [showReportModal, setShowReportModal] = useState(false);

  return (
    <>
      {/* Employee Details Modal */}
      <div className="fixed inset-0 bg-black/50 flex justify-center items-center z-50">

        <div className="bg-white w-[900px] max-h-[90vh] overflow-y-auto rounded-2xl shadow-2xl p-8">

          {/* Header */}
          <div className="flex justify-between items-center border-b pb-4">

            <div>
              <h2 className="text-3xl font-bold text-purple-700">
                Employee PTOS Analytics
              </h2>

              <p className="text-gray-500">
                Detailed productivity insights
              </p>
            </div>

            <button
              onClick={onClose}
              className="text-3xl text-gray-400 hover:text-red-600"
            >
              ×
            </button>

          </div>


          {/* Top Cards */}
          <div className="grid grid-cols-2 gap-6 mt-6">

            {/* Employee Information */}
            <div className="bg-gray-50 rounded-xl p-5">

              <h3 className="text-lg font-bold mb-4">
                Employee Information
              </h3>

              <div className="space-y-3">

                <p><strong>ID:</strong> {employee.id}</p>

                <p><strong>Name:</strong> {employee.name}</p>

                <p><strong>Department:</strong> {employee.department}</p>

                <p><strong>Status:</strong> {employee.status}</p>

                <p><strong>Current Software:</strong> {employee.software}</p>

                <p><strong>Last Activity:</strong> {employee.lastActivity}</p>

              </div>

            </div>


            {/* PTOS Score */}
            <div className="bg-purple-50 rounded-xl p-5">

              <h3 className="text-lg font-bold">
                Current PTOS Score
              </h3>

              <div className="text-6xl text-purple-700 font-bold mt-5">
                {employee.ptosScore}%
              </div>

              <p className="mt-4 font-medium">

                {employee.ptosScore >= 90
                  ? "Excellent Performance ⭐⭐⭐⭐⭐"
                  : employee.ptosScore >= 75
                  ? "Good Performance ⭐⭐⭐⭐"
                  : "Needs Improvement ⭐⭐⭐"}

              </p>

            </div>

          </div>


          {/* Activity Summary */}
          <div className="mt-8">

            <h3 className="text-xl font-bold mb-4">
              Activity Summary
            </h3>

            <div className="grid grid-cols-4 gap-4">

              <div className="bg-green-100 rounded-xl p-4 text-center">

                <p className="text-gray-600">
                  Active Time
                </p>

                <p className="text-xl font-bold">
                  {employee.activity.activeTime}
                </p>

              </div>


              <div className="bg-red-100 rounded-xl p-4 text-center">

                <p className="text-gray-600">
                  Idle Time
                </p>

                <p className="text-xl font-bold">
                  {employee.activity.idleTime}
                </p>

              </div>


              <div className="bg-blue-100 rounded-xl p-4 text-center">

                <p className="text-gray-600">
                  Apps Used
                </p>

                <p className="text-xl font-bold">
                  {employee.activity.applicationsUsed}
                </p>

              </div>


              <div className="bg-yellow-100 rounded-xl p-4 text-center">

                <p className="text-gray-600">
                  Tasks Completed
                </p>

                <p className="text-xl font-bold">
                  {employee.activity.tasksCompleted}
                </p>

              </div>

            </div>

          </div>


          {/* Software Usage */}
          <div className="mt-8">

            <h3 className="text-xl font-bold mb-4">
              Software Usage
            </h3>

            <div className="bg-gray-50 rounded-xl p-4">

              <table className="w-full">

                <thead>

                  <tr className="border-b">

                    <th className="text-left pb-2">
                      Application
                    </th>

                    <th className="text-right pb-2">
                      Hours
                    </th>

                  </tr>

                </thead>


                <tbody>

                  {employee.softwareUsage.map(
                    (app: any, index: number) => (

                      <tr
                        key={index}
                        className="border-b"
                      >

                        <td className="py-3">
                          {app.name}
                        </td>

                        <td className="text-right">
                          {app.hours} hrs
                        </td>

                      </tr>

                    )
                  )}

                </tbody>

              </table>

            </div>

          </div>


          {/* Weekly PTOS Graph */}
          <div className="mt-8">

            <h3 className="text-xl font-bold mb-4">
              Weekly PTOS Performance
            </h3>


            <div className="bg-gray-50 rounded-xl p-4 h-72">

              <ResponsiveContainer width="100%" height="100%">

                <LineChart data={employee.weeklyPTOS}>

                  <CartesianGrid strokeDasharray="3 3" />

                  <XAxis dataKey="day" />

                  <YAxis domain={[0, 100]} />

                  <Tooltip />

                  <Line
                    type="monotone"
                    dataKey="score"
                    stroke="#7e22ce"
                    strokeWidth={3}
                  />

                </LineChart>

              </ResponsiveContainer>

            </div>

          </div>


          {/* Generate Report */}
          <div className="flex justify-end mt-8">

            <button
              onClick={() => setShowReportModal(true)}
              className="bg-purple-700 text-white px-6 py-3 rounded-lg hover:bg-purple-800"
            >
              Generate Report
            </button>

          </div>


        </div>

      </div>


      {/* Report Generator Modal */}
      {showReportModal && (
        <ReportGeneratorModal
          employeeName={employee.name}
          onClose={() => setShowReportModal(false)}
        />
      )}

    </>
  );
};

export default EmployeeDetailsModal;