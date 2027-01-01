import { Bell } from "lucide-react";
import DroneIcon from "./DroneIcon.jsx";
import { roleBadgeClass } from "../utils/ui.js";

export default function Topbar({ user, stats, unreadCount, activeTab, onSelectTab, onLogout }) {
  const isCitizen = user.role === "user";

  const tabs = [
    { id: "overview", label: "Overview", roles: ["user", "official", "admin"] },
    { id: "upload", label: isCitizen ? "Report Damage" : "Upload & Pipeline", roles: ["user", "official", "admin"] },
    { id: "results", label: "Results & Reports", roles: ["user", "official", "admin"] },
    { id: "complaints", label: "My Complaints", roles: ["user"] },
    { id: "database", label: isCitizen ? "History" : "Inspections", roles: ["official", "admin"] },
    { id: "workflow", label: "Verify & Work Orders", roles: ["official", "admin"] },
    { id: "map", label: "Map & Analytics", roles: ["official", "admin"] },
    { id: "authority", label: "Authority Dispatch", roles: ["official", "admin"] },
    { id: "admin", label: "Admin Console", roles: ["admin"] },
    { id: "profile", label: "Profile", roles: ["user", "official", "admin"] },
  ].filter((t) => t.roles.includes(user.role));

  const jurisdiction = [user.district, user.mandal, user.village].filter(Boolean).join(" / ");
  const roleText =
    user.role === "official" && (jurisdiction || user.area_keyword)
      ? `OFFICIAL • ${jurisdiction || user.area_keyword}`
      : user.role.toUpperCase();

  const totalCracks =
    (stats.total_longitudinal || 0) +
    (stats.total_transverse || 0) +
    (stats.total_alligator || 0);

  return (
    <header className="bg-gradient-to-br from-navy to-navy-light text-white shadow-md">
      <div className="max-w-[1360px] mx-auto px-4 sm:px-6 pt-4 pb-3 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="flex items-start sm:items-center gap-3 min-w-0">
          <div className="w-11 h-11 shrink-0 rounded-xl bg-white/15 flex items-center justify-center">
            <DroneIcon className="w-6 h-6" />
          </div>
          <div className="min-w-0">
            <h1 className="text-base sm:text-xl font-bold tracking-tight leading-snug">
              Drone-Based Automated Road Damage Detection and Classification
            </h1>
            <p className="text-xs text-blue-100/90 mt-0.5">
              AI Pipeline &bull; Classification &amp; Sizing &bull; SQLite Database &bull; Authority Reporting
            </p>
          </div>
        </div>

        <div className="flex flex-col sm:flex-row sm:items-center gap-3 lg:shrink-0">
          <div className="grid grid-cols-4 gap-2">
            {[
              { label: "Inspections", value: stats.total_inspections || 0 },
              { label: "Potholes", value: stats.total_potholes || 0 },
              { label: "Cracks", value: totalCracks },
              { label: "Dispatched", value: stats.dispatched_count || 0 },
            ].map((kpi) => (
              <div
                key={kpi.label}
                className="bg-white/15 border border-white/20 rounded-lg px-2.5 sm:px-3.5 py-1.5 text-center min-w-[66px]"
              >
                <span className="block text-base sm:text-lg font-bold leading-tight">
                  {kpi.value}
                </span>
                <small className="block text-[9px] sm:text-[10px] text-blue-100 uppercase tracking-wider">
                  {kpi.label}
                </small>
              </div>
            ))}
          </div>

          <div className="flex items-center justify-between sm:justify-end gap-2 bg-white/10 border border-white/20 rounded-xl px-3 py-2">
            <button
              type="button"
              onClick={() => onSelectTab("profile")}
              title="Notifications & Profile"
              className="relative p-1.5 rounded-lg hover:bg-white/15 transition cursor-pointer"
            >
              <Bell className="w-4 h-4" />
              {unreadCount > 0 && (
                <span className="absolute -top-0.5 -right-0.5 min-w-[16px] h-4 px-1 rounded-full bg-amber-400 text-navy-dark text-[10px] font-bold flex items-center justify-center">
                  {unreadCount}
                </span>
              )}
            </button>
            <div className="flex flex-col items-start sm:items-end min-w-0">
              <strong className="text-xs sm:text-sm font-semibold truncate max-w-[150px]">
                {user.name}
              </strong>
              <span
                className={`mt-0.5 inline-flex rounded-full px-2 py-0.5 text-[10px] font-bold max-w-[190px] truncate ${roleBadgeClass(
                  user.role
                )}`}
              >
                {roleText}
              </span>
            </div>
            <button
              type="button"
              onClick={onLogout}
              className="rounded-lg bg-white/15 hover:bg-white/25 border border-white/25 text-white text-xs font-semibold px-3 py-1.5 transition cursor-pointer shrink-0"
            >
              Logout
            </button>
          </div>
        </div>
      </div>

      <nav
        role="tablist"
        aria-label="Main sections"
        className="max-w-[1360px] mx-auto px-2 sm:px-6 flex gap-1 overflow-x-auto no-scrollbar"
      >
        {tabs.map((tab) => {
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => onSelectTab(tab.id)}
              className={`px-3 sm:px-3.5 py-2.5 sm:py-3 text-xs sm:text-sm font-semibold border-b-[3px] whitespace-nowrap transition cursor-pointer ${
                active
                  ? "text-white border-amber-400 bg-white/10"
                  : "text-blue-100 border-transparent hover:text-white hover:bg-white/10"
              }`}
            >
              {tab.label}
            </button>
          );
        })}
      </nav>
    </header>
  );
}
