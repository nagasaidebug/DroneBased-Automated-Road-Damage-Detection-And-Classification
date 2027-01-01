import { ArrowRight, CheckCircle2, ClipboardList, AlertTriangle, Wrench } from "lucide-react";
import { severityBadgeClass, statusBadgeClass } from "../utils/ui.js";

export default function OverviewTab({
  user,
  complaints,
  inspections,
  analytics,
  onNavigate,
  onOpenInspection,
}) {
  if (user?.role === "user") {
    const total = complaints.length;
    const pending = complaints.filter((c) => ["Submitted", "AI Processing"].includes(c.status)).length;
    const review = complaints.filter((c) => ["Official Review", "Approved"].includes(c.status)).length;
    const inProgress = complaints.filter((c) =>
      ["Maintenance Assigned", "In Progress", "Repair Completed"].includes(c.status)
    ).length;
    const resolved = complaints.filter((c) => c.status === "Resolved").length;

    return (
      <div className="flex flex-col gap-4 sm:gap-5">
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 sm:gap-4">
          {[
            { label: "Total Complaints", val: total, border: "border-t-navy" },
            { label: "Pending", val: pending, border: "border-t-slate-400" },
            { label: "Under Review", val: review, border: "border-t-amber-500" },
            { label: "In Progress", val: inProgress, border: "border-t-blue-500" },
            { label: "Resolved", val: resolved, border: "border-t-emerald-600" },
          ].map((k) => (
            <div key={k.label} className={`card border-t-4 ${k.border} py-3.5 px-4`}>
              <span className="text-xs font-semibold text-slate-600">{k.label}</span>
              <span className="block text-2xl sm:text-3xl font-extrabold text-slate-900 mt-1">
                {k.val}
              </span>
            </div>
          ))}
        </div>

        <div className="card">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
            <div>
              <h2 className="section-title">Recently Submitted Complaints</h2>
              <p className="text-xs text-slate-500">
                Track your road damage reports and AI inspection status in real time.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn btn-sm btn-primary" onClick={() => onNavigate("upload")}>
                Report Road Damage <ArrowRight className="w-3.5 h-3.5" />
              </button>
              <button type="button" className="btn btn-sm btn-outline" onClick={() => onNavigate("complaints")}>
                View All Complaints
              </button>
            </div>
          </div>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Complaint ID</th>
                  <th>Road / Title</th>
                  <th>Severity</th>
                  <th>Status</th>
                  <th>Date</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {!complaints.length ? (
                  <tr>
                    <td colSpan={6} className="text-center text-slate-500 py-8">
                      No complaints submitted yet. Click <strong>Report Road Damage</strong> to upload your first road photo or video.
                    </td>
                  </tr>
                ) : (
                  complaints.slice(0, 6).map((c) => (
                    <tr key={c.id}>
                      <td className="font-mono text-xs font-semibold text-navy">{c.id}</td>
                      <td>
                        <strong className="block text-slate-900">{c.title || c.road_name}</strong>
                        <small className="text-slate-500">{c.location || c.district || "—"}</small>
                      </td>
                      <td>
                        <span className={`badge ${severityBadgeClass(c.severity)}`}>{c.severity}</span>
                      </td>
                      <td>
                        <span className={`badge ${statusBadgeClass(c.status)}`}>{c.status}</span>
                      </td>
                      <td className="text-xs text-slate-600 whitespace-nowrap">{c.created_at}</td>
                      <td>
                        {c.inspection_id && (
                          <button
                            type="button"
                            className="btn btn-sm btn-outline"
                            onClick={() => onOpenInspection(c.inspection_id)}
                          >
                            Results
                          </button>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    );
  }

  // Official / Admin Overview
  const woStatus = analytics?.work_orders_by_status || {};
  const pendingWo = (woStatus["Pending"] || 0) + (woStatus["Assigned"] || 0);
  const ongoingWo = (woStatus["In Progress"] || 0) + (woStatus["Rejected / Rework Required"] || 0);
  const completedWo = (woStatus["Completed"] || 0) + (woStatus["Verified"] || 0);

  return (
    <div className="flex flex-col gap-4 sm:gap-5">
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 sm:gap-4">
        {[
          { label: "Assigned Inspections", val: analytics?.total_inspections ?? inspections.length, border: "border-t-navy" },
          { label: "Pending Verification", val: analytics?.pending_verification ?? 0, border: "border-t-amber-500" },
          { label: "Verified Inspections", val: analytics?.verified_inspections ?? 0, border: "border-t-emerald-600" },
          { label: "Total Complaints", val: analytics?.total_complaints ?? complaints.length, border: "border-t-sky-500" },
          { label: "High / Critical", val: analytics?.high_severity_count ?? 0, border: "border-t-red-600" },
          { label: "Pending Work Orders", val: pendingWo, border: "border-t-slate-400" },
          { label: "Ongoing Repairs", val: ongoingWo, border: "border-t-blue-500" },
          { label: "Completed / Verified", val: completedWo, border: "border-t-emerald-500" },
          { label: "Overdue Tasks", val: analytics?.overdue_work_orders ?? 0, border: "border-t-rose-600" },
        ].map((k) => (
          <div key={k.label} className={`card border-t-4 ${k.border} py-3 px-4`}>
            <span className="text-[11px] font-semibold text-slate-600">{k.label}</span>
            <span className="block text-2xl font-extrabold text-slate-900 mt-1">{k.val}</span>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <button
          type="button"
          onClick={() => onNavigate("workflow")}
          className="card text-left hover:border-blue-400 hover:shadow-md transition cursor-pointer"
        >
          <div className="flex items-center gap-2 text-navy font-bold text-sm mb-1">
            <CheckCircle2 className="w-4 h-4" /> Verify Inspections
          </div>
          <p className="text-xs text-slate-600">
            Review AI detections, approve or reject with remarks, and assign repair teams.
          </p>
        </button>
        <button
          type="button"
          onClick={() => onNavigate("workflow")}
          className="card text-left hover:border-blue-400 hover:shadow-md transition cursor-pointer"
        >
          <div className="flex items-center gap-2 text-navy font-bold text-sm mb-1">
            <Wrench className="w-4 h-4" /> Work Orders &amp; Evidence
          </div>
          <p className="text-xs text-slate-600">
            Track repair status, upload completion evidence, and compare before &amp; after images.
          </p>
        </button>
        <button
          type="button"
          onClick={() => onNavigate("map")}
          className="card text-left hover:border-blue-400 hover:shadow-md transition cursor-pointer"
        >
          <div className="flex items-center gap-2 text-navy font-bold text-sm mb-1">
            <AlertTriangle className="w-4 h-4" /> Damage Map &amp; Reports
          </div>
          <p className="text-xs text-slate-600">
            Filter GPS damage points by severity, damage type, and area with real analytics.
          </p>
        </button>
      </div>

      <div className="card">
        <div className="flex items-center justify-between gap-2 mb-3">
          <div className="flex items-center gap-2">
            <ClipboardList className="w-4 h-4 text-navy" />
            <h2 className="section-title mb-0">Recent Jurisdiction Inspections</h2>
          </div>
          <button type="button" className="btn btn-sm btn-outline" onClick={() => onNavigate("database")}>
            All Inspections
          </button>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Road / File</th>
                <th>Area</th>
                <th>Severity</th>
                <th>AI Verification</th>
                <th>Work Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {!inspections.length ? (
                <tr>
                  <td colSpan={6} className="text-center text-slate-500 py-6">
                    No inspections assigned to your jurisdiction yet.
                  </td>
                </tr>
              ) : (
                inspections.slice(0, 8).map((rec) => (
                  <tr key={rec.id}>
                    <td>
                      <strong className="text-slate-900">{rec.road_name || rec.filename}</strong>
                      <div className="text-xs text-slate-500">{rec.created_at}</div>
                    </td>
                    <td className="text-xs text-slate-600">
                      {[rec.district, rec.mandal, rec.village].filter(Boolean).join(", ") || rec.location || "—"}
                    </td>
                    <td>
                      <span className={`badge ${severityBadgeClass(rec.severity)}`}>{rec.severity}</span>
                    </td>
                    <td>
                      <span className={`badge ${statusBadgeClass(rec.verification_status || "Pending Review")}`}>
                        {rec.verification_status || "Pending Review"}
                      </span>
                    </td>
                    <td>
                      <span className={`badge ${statusBadgeClass(rec.authority_status)}`}>
                        {rec.authority_status}
                      </span>
                    </td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-sm btn-primary"
                        onClick={() => onOpenInspection(rec.id)}
                      >
                        Open
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
