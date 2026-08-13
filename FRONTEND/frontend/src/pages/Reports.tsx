import {
  FaFilePdf,
  FaFileWord,
  FaUserTie,
  FaCalendarWeek,
  FaCalendarAlt,
} from "react-icons/fa";

const Reports = () => {
  return (
    <section className="mt-8">

      {/* Header */}
      <div>
        <h1 className="text-4xl font-bold text-dark">
          Reports Center
        </h1>

        <p className="text-grayText mt-2">
          Generate and manage employee productivity reports.
        </p>
      </div>


      {/* Report Types */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mt-8">


        {/* Employee Report */}
        <div className="bg-white rounded-2xl shadow-md p-6">

          <FaUserTie className="text-3xl text-purple-700" />

          <h2 className="text-xl font-bold mt-4">
            Employee Report
          </h2>

          <p className="text-gray-500 mt-2">
            Generate detailed reports for individual employees including PTOS scores, activity summary, and software usage.
          </p>


          <div className="flex gap-3 mt-6">

            <button className="bg-red-600 text-white px-4 py-2 rounded-lg">
              <FaFilePdf className="inline mr-2"/>
              PDF
            </button>


            <button className="bg-blue-600 text-white px-4 py-2 rounded-lg">
              <FaFileWord className="inline mr-2"/>
              DOCX
            </button>

          </div>

        </div>


        {/* Weekly Report */}
        <div className="bg-white rounded-2xl shadow-md p-6">

          <FaCalendarWeek className="text-3xl text-purple-700"/>

          <h2 className="text-xl font-bold mt-4">
            Weekly Report
          </h2>

          <p className="text-gray-500 mt-2">
            View weekly productivity trends, active time analysis, and department performance.
          </p>


          <div className="flex gap-3 mt-6">

            <button className="bg-red-600 text-white px-4 py-2 rounded-lg">
              <FaFilePdf className="inline mr-2"/>
              PDF
            </button>


            <button className="bg-blue-600 text-white px-4 py-2 rounded-lg">
              <FaFileWord className="inline mr-2"/>
              DOCX
            </button>

          </div>

        </div>


        {/* Monthly Report */}
        <div className="bg-white rounded-2xl shadow-md p-6">

          <FaCalendarAlt className="text-3xl text-purple-700"/>

          <h2 className="text-xl font-bold mt-4">
            Monthly Report
          </h2>

          <p className="text-gray-500 mt-2">
            Generate management-level monthly productivity and system utilization reports.
          </p>


          <div className="flex gap-3 mt-6">

            <button className="bg-red-600 text-white px-4 py-2 rounded-lg">
              <FaFilePdf className="inline mr-2"/>
              PDF
            </button>


            <button className="bg-blue-600 text-white px-4 py-2 rounded-lg">
              <FaFileWord className="inline mr-2"/>
              DOCX
            </button>

          </div>

        </div>

      </div>


      {/* Report History */}
      <div className="bg-white rounded-2xl shadow-md p-6 mt-8">

        <h2 className="text-2xl font-bold">
          Recent Reports
        </h2>


        <div className="mt-4 space-y-3">

          <div className="flex justify-between border-b pb-3">
            <span>Weekly Productivity Report - June 2026</span>
            <span className="text-green-600">
              Generated
            </span>
          </div>


          <div className="flex justify-between border-b pb-3">
            <span>Employee Performance Report - Rahul Sharma</span>
            <span className="text-green-600">
              Generated
            </span>
          </div>


          <div className="flex justify-between">
            <span>Monthly Management Report - May 2026</span>
            <span className="text-green-600">
              Generated
            </span>
          </div>

        </div>

      </div>

    </section>
  );
};

export default Reports;