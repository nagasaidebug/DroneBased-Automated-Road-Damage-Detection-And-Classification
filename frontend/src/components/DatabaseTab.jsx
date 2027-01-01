import { RefreshCw } from "lucide-react";
import { severityBadgeClass, statusBadgeClass } from "../utils/ui.js";

export default function DatabaseTab({
  inspections,
  user,
  onRefresh,
  onOpen,
  onDelete,
}) {
  return (
    <div className="card">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div>
          <h2 className="section-title">SQLite Inspection Database</h2>
          <p className="text-xs sm:text-sm text-slate-500">
            All uploaded media, detections, measurements, and generated PDF/CSV reports.
          </p>
        </div>
        <button type="button" className="btn btn-sm btn-outline" onClick={onRefresh}>
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      <div className="table-wrap">
        <table className="data-table">
          <thead>
            <tr>
              <th>Date</th>
              <th>File &amp; Road</th>
              <th>Type</th>
              <th>Counts (PH / LC / TC / AC)</th>
              <th>Severity</th>
              <th>Authority Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {!inspections.length ? (
              <tr>
                <td colSpan={7} className="text-center text-slate-500 py-8">
                  Database is empty. Upload an image or video to create the first inspection record.
                </td>
              </tr>
            ) : (
              inspections.map((rec) => (
                <tr key={rec.id}>
                  <td className="text-xs text-slate-600 whitespace-nowrap">
                    {rec.created_at}
                  </td>
                  <td className="max-w-[260px]">
                    <strong className="block text-slate-900 truncate">
                      {rec.road_name || rec.filename}
                    </strong>
                    <small className="block text-xs text-slate-500 truncate">
                      {rec.filename}
                    </small>
                  </td>
                  <td className="text-xs font-semibold text-slate-700">
                    {rec.media_type.toUpperCase()}
                  </td>
                  <td className="whitespace-nowrap text-xs sm:text-sm">
                    <strong>{rec.pothole_count || 0}</strong> /{" "}
                    {rec.longitudinal_count || 0} / {rec.transverse_count || 0} /{" "}
                    {rec.alligator_count || 0}
                  </td>
                  <td>
                    <span className={`badge ${severityBadgeClass(rec.severity || "low")}`}>
                      {rec.severity || "Low"}
                    </span>
                  </td>
                  <td>
                    <span
                      className={`badge ${statusBadgeClass(
                        rec.authority_status || "pending-review"
                      )}`}
                    >
                      {rec.authority_status || "Pending Review"}
                    </span>
                  </td>
                  <td>
                    <div className="flex flex-wrap gap-1.5">
                      <button
                        type="button"
                        className="btn btn-sm btn-primary"
                        onClick={() => onOpen(rec.id)}
                      >
                        View
                      </button>
                      {rec.status === "completed" && (
                        <a
                          className="btn btn-sm btn-outline"
                          href={`/api/media/${rec.id}/pdf`}
                          target="_blank"
                          rel="noreferrer"
                        >
                          PDF
                        </a>
                      )}
                      {user?.role === "admin" && (
                        <button
                          type="button"
                          className="btn btn-sm btn-danger"
                          onClick={() => onDelete(rec.id)}
                        >
                          Delete
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
