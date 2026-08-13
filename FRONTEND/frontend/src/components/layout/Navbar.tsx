const Navbar = () => {
  return (
    <div className="flex justify-between items-center bg-white rounded-xl shadow-sm px-6 py-4">

      {/* System Title */}
      <div>
        <h2 className="text-xl font-bold text-purple-700">
          PTOS Management System
        </h2>

        <p className="text-sm text-gray-500">
          Executive Productivity Control Panel
        </p>
      </div>


      {/* MD Profile */}
      <div className="flex items-center gap-4">

        <div className="text-right">
          <p className="font-semibold">
            Managing Director
          </p>

          <p className="text-sm text-gray-500">
            Administrator
          </p>
        </div>


        <div className="w-10 h-10 bg-purple-700 rounded-full">
        </div>

      </div>

    </div>
  );
};

export default Navbar;