import { NavLink, useNavigate } from "react-router-dom";
import {
  FaChartPie,
  FaUsers,
  FaChartLine,
  FaFileAlt,
  FaSignOutAlt,
} from "react-icons/fa";

const Sidebar = () => {
  const navigate = useNavigate();
  const menuItems = [
    {
      name: "Dashboard",
      path: "/",
      icon: <FaChartPie />,
    },
    {
      name: "Employees",
      path: "/employees",
      icon: <FaUsers />,
    },
    {
      name: "Analytics",
      path: "/analytics",
      icon: <FaChartLine />,
    },
    {
      name: "Reports",
      path: "/reports",
      icon: <FaFileAlt />,
    },
  ];

  const handleLogout = () => {
    localStorage.removeItem("token");
    localStorage.removeItem("refresh_token");
    localStorage.removeItem("user");
    navigate("/login");
  };

  return (
    <aside className="w-64 h-screen bg-purple-800 text-white fixed left-0 top-0">

      {/* Logo / Company Name */}
      <div className="p-6 border-b border-purple-600">

        <h1 className="text-2xl font-bold">
          PTOS
        </h1>

        <p className="text-sm text-purple-200">
          Productivity Monitoring
        </p>

      </div>


      {/* Navigation */}
      <nav className="mt-6">

        {menuItems.map((item) => (
          <NavLink
            key={item.name}
            to={item.path}
            className={({ isActive }) =>
              `flex items-center gap-3 mx-4 mb-3 px-4 py-3 rounded-xl transition 
              ${
                isActive
                  ? "bg-white text-purple-800 font-semibold"
                  : "hover:bg-purple-700"
              }`
            }
          >
            <span className="text-lg">
              {item.icon}
            </span>

            <span>
              {item.name}
            </span>

          </NavLink>
        ))}

      </nav>


      {/* Footer */}
      <div className="absolute bottom-6 left-6 right-6 flex flex-col gap-4 text-sm text-purple-200">
        <button
          onClick={handleLogout}
          className="flex items-center gap-3 w-full px-4 py-2.5 bg-purple-700/50 hover:bg-purple-600/50 active:bg-purple-900 rounded-xl transition text-white border border-purple-600/30"
        >
          <FaSignOutAlt />
          <span>Log Out</span>
        </button>
        <div>Version 1.0</div>
      </div>

    </aside>
  );
};

export default Sidebar;