import { useState } from "react";

interface ReportGeneratorModalProps {
  employeeName: string;
  onClose: () => void;
}

const ReportGeneratorModal = ({
  employeeName,
  onClose,
}: ReportGeneratorModalProps) => {

  const [period, setPeriod] = useState("Last 7 Days");
  const [format, setFormat] = useState("PDF");


  const generateReport = () => {

    alert(
      `${employeeName} ${period} report generated successfully as ${format}.`
    );

    onClose();
  };


  return (
    <div className="fixed inset-0 bg-black/50 flex justify-center items-center z-50">

      <div className="bg-white w-full max-w-2xl rounded-2xl p-8">

        {/* Header */}
        <div className="flex justify-between items-center">

          <h2 className="text-2xl font-bold">
            Generate Employee Report
          </h2>

          <button
            onClick={onClose}
            className="text-2xl font-bold text-gray-500"
          >
            ×
          </button>

        </div>


        <p className="mt-2 text-gray-500">
          Generate productivity report for <b>{employeeName}</b>
        </p>


        {/* Time Period */}
        <div className="mt-6">

          <label className="font-semibold">
            Select Time Period
          </label>


          <select
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
            className="w-full mt-2 border rounded-lg p-3"
          >
            <option>Today</option>
            <option>Last 7 Days</option>
            <option>Last 30 Days</option>
            <option>Last 3 Months</option>
            <option>Custom Range</option>
          </select>

        </div>


        {/* Include Data */}
        <div className="mt-6">

          <h3 className="font-semibold">
            Include Information
          </h3>


          <div className="mt-2 space-y-2">

            <label className="block">
              <input type="checkbox" defaultChecked />
              <span className="ml-2">
                PTOS Trend
              </span>
            </label>


            <label className="block">
              <input type="checkbox" defaultChecked />
              <span className="ml-2">
                Software Usage
              </span>
            </label>


            <label className="block">
              <input type="checkbox" defaultChecked />
              <span className="ml-2">
                Active & Idle Time
              </span>
            </label>


            <label className="block">
              <input type="checkbox" defaultChecked />
              <span className="ml-2">
                Productivity Summary
              </span>
            </label>

          </div>

        </div>


        {/* Format */}
        <div className="mt-6">

          <label className="font-semibold">
            Export Format
          </label>


          <select
            value={format}
            onChange={(e) => setFormat(e.target.value)}
            className="w-full mt-2 border rounded-lg p-3"
          >
            <option>PDF</option>
            <option>Excel</option>
            <option>Word</option>
          </select>

        </div>


        {/* Buttons */}
        <div className="mt-8 flex justify-end gap-3">

          <button
            onClick={onClose}
            className="px-5 py-2 border rounded-lg"
          >
            Cancel
          </button>


          <button
            onClick={generateReport}
            className="bg-purple-700 text-white px-5 py-2 rounded-lg hover:bg-purple-800"
          >
            Generate Report
          </button>

        </div>

      </div>

    </div>
  );
};


export default ReportGeneratorModal;