import { useState } from "react";
import { RefreshCw, Star } from "lucide-react";
import { severityBadgeClass, statusBadgeClass } from "../utils/ui.js";

const TIMELINE_STAGES = [
  "Submitted",
  "AI Processing",
  "Official Review",
  "Approved",
  "Maintenance Assigned",
  "In Progress",
  "Repair Completed",
  "Official Verified",
  "Resolved",
];

function stageIndex(status) {
  const idx = TIMELINE_STAGES.indexOf(status);
  return idx >= 0 ? idx : 0;
}

export default function CitizenComplaintsTab({
  complaints,
  onRefresh,
  onOpenInspection,
  onToast,
}) {
  const [selected, setSelected] = useState(null);
  const [detail, setDetail] = useState(null);
  const [rating, setRating] = useState(5);
  const [feedback, setFeedback] = useState("");
  const [reopenReason, setReopenReason] = useState("");

  async function selectComplaint(c) {
    setSelected(c.id);
    setRating(c.rating || 5);
    setFeedback(c.feedback || "");
    setReopenReason("");
    try {
      const r = await fetch(`/api/complaints/${c.id}`);
      if (r.ok) {
        const d = await r.json();
        setDetail(d.complaint);
      }
    } catch (_) {}
  }

  async function submitFeedback(e) {
    e.preventDefault();
    if (!detail) return;
    try {
      const r = await fetch(`/api/complaints/${detail.id}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ rating: Number(rating), feedback: feedback.trim() }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || "Failed to save feedback");
      setDetail({ ...detail, ...d.complaint });
      onRefresh?.();
      onToast("Thank you for your feedback!");
    } catch (err) {
      onToast(`Error: ${err.message}`);
    }
  }

  async function submitReopen(e) {
    e.preventDefault();
    if (!detail) return;
    try {
      const r = await fetch(`/api/complaints/${detail.id}/reopen`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reason: reopenReason.trim() }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || "Failed to reopen");
      setDetail({ ...detail, ...d.complaint });
      setReopenReason("");
      onRefresh?.();
      onToast("Complaint reopened for official review.");
    } catch (err) {
      onToast(`Error: ${err.message}`);
    }
  }

  const curStage = detail ? stageIndex(detail.status) : -1;

  return (
    <div className="flex flex-col gap-4 sm:gap-5">
      <div className="card">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h2 className="section-title">My Complaints &amp; Tracking</h2>
            <p className="text-xs sm:text-sm text-slate-500">
              Showing only complaints submitted by your account. Click a complaint to track its status timeline.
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
                <th>Complaint ID</th>
                <th>Inspection</th>
                <th>Damage / Road</th>
                <th>Location</th>
                <th>Severity</th>
                <th>Status</th>
                <th>Submitted</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {!complaints.length ? (
                <tr>
                  <td colSpan={8} className="text-center text-slate-500 py-8">
                    You have not submitted any complaints yet.
                  </td>
                </tr>
              ) : (
                complaints.map((c) => (
                  <tr
                    key={c.id}
                    className={selected === c.id ? "bg-blue-50/60" : ""}
                  >
                    <td className="font-mono text-xs font-bold text-navy">{c.id}</td>
                    <td className="font-mono text-xs text-slate-500">
                      {c.inspection_id ? c.inspection_id.slice(0, 8) : "—"}
                    </td>
                    <td>
                      <strong className="block text-slate-900">{c.title || c.road_name}</strong>
                      <small className="text-slate-500">{c.damage_category || "Auto-classified by AI"}</small>
                    </td>
                    <td className="text-xs text-slate-600">
                      {[c.district, c.mandal, c.village].filter(Boolean).join(", ") || c.location || "—"}
                    </td>
                    <td>
                      <span className={`badge ${severityBadgeClass(c.severity)}`}>{c.severity}</span>
                    </td>
                    <td>
                      <span className={`badge ${statusBadgeClass(c.status)}`}>{c.status}</span>
                    </td>
                    <td className="text-xs text-slate-500 whitespace-nowrap">{c.created_at}</td>
                    <td>
                      <div className="flex flex-wrap gap-1.5">
                        <button
                          type="button"
                          className="btn btn-sm btn-primary"
                          onClick={() => selectComplaint(c)}
                        >
                          Track
                        </button>
                        {c.inspection_id && (
                          <button
                            type="button"
                            className="btn btn-sm btn-outline"
                            onClick={() => onOpenInspection(c.inspection_id)}
                          >
                            Results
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

      {detail && (
        <div className="card space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h3 className="section-title">
                Complaint Timeline: {detail.id} — {detail.title}
              </h3>
              <p className="text-xs text-slate-500">
                Current status: <strong>{detail.status}</strong> &bull; Severity:{" "}
                <strong>{detail.severity}</strong>
              </p>
            </div>
            {detail.inspection_id && (
              <div className="flex flex-wrap gap-2">
                <a
                  href={`/api/media/${detail.inspection_id}/pdf`}
                  target="_blank"
                  rel="noreferrer"
                  className="btn btn-sm btn-outline"
                >
                  Download PDF
                </a>
                <a
                  href={`/api/media/${detail.inspection_id}/csv`}
                  className="btn btn-sm btn-outline"
                >
                  Download CSV
                </a>
              </div>
            )}
          </div>

          <div className="grid grid-cols-3 sm:grid-cols-5 lg:grid-cols-9 gap-1.5">
            {TIMELINE_STAGES.map((stage, i) => {
              const done = i <= curStage;
              const current = i === curStage;
              return (
                <div
                  key={stage}
                  className={`rounded-lg border px-2 py-2 text-center text-[10px] font-semibold leading-tight ${
                    current
                      ? "bg-blue-50 border-blue-500 text-blue-700 ring-2 ring-blue-500/20"
                      : done
                      ? "bg-emerald-50 border-emerald-300 text-emerald-800"
                      : "bg-slate-50 border-slate-200 text-slate-400"
                  }`}
                >
                  <div className="mb-0.5 text-[11px] font-bold">{i + 1}</div>
                  {stage}
                </div>
              );
            })}
          </div>

          {detail.evidence?.filter((e) => e.review_status === "Approved").length > 0 && (
            <div className="space-y-2">
              <h4 className="text-sm font-bold text-navy-dark">
                Approved Repair Evidence (Before &amp; After)
              </h4>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {detail.inspection_id && (
                  <div className="rounded-xl border border-slate-200 overflow-hidden bg-slate-900">
                    <div className="bg-slate-800 text-white text-xs font-semibold px-3 py-1.5">
                      Before (Reported Damage)
                    </div>
                    <img
                      src={`/api/media/${detail.inspection_id}/annotated`}
                      alt="Before repair"
                      className="w-full h-52 object-contain"
                    />
                  </div>
                )}
                {detail.evidence
                  .filter((e) => e.review_status === "Approved")
                  .slice(0, 1)
                  .map((ev) => (
                    <div key={ev.id} className="rounded-xl border border-emerald-300 overflow-hidden bg-slate-900">
                      <div className="bg-emerald-700 text-white text-xs font-semibold px-3 py-1.5">
                        After (Verified Repair)
                      </div>
                      <img
                        src={`/api/evidence/${ev.id}`}
                        alt="After repair"
                        className="w-full h-52 object-contain"
                      />
                    </div>
                  ))}
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2 border-t border-slate-200">
            <form onSubmit={submitFeedback} className="space-y-2.5">
              <h4 className="text-sm font-bold text-navy-dark">Feedback &amp; Rating</h4>
              <div className="flex items-center gap-1">
                {[1, 2, 3, 4, 5].map((n) => (
                  <button
                    key={n}
                    type="button"
                    onClick={() => setRating(n)}
                    className="p-1 cursor-pointer"
                    title={`${n} star${n > 1 ? "s" : ""}`}
                  >
                    <Star
                      className={`w-5 h-5 ${
                        n <= rating
                          ? "fill-amber-400 text-amber-400"
                          : "text-slate-300"
                      }`}
                    />
                  </button>
                ))}
                <span className="text-xs text-slate-600 ml-1">{rating}/5</span>
              </div>
              <textarea
                rows={2}
                className="input text-xs"
                placeholder="Share your feedback on the inspection or repair quality..."
                value={feedback}
                onChange={(e) => setFeedback(e.target.value)}
              />
              <button type="submit" className="btn btn-sm btn-primary">
                Save Feedback
              </button>
            </form>

            <form onSubmit={submitReopen} className="space-y-2.5">
              <h4 className="text-sm font-bold text-navy-dark">Reopen Complaint</h4>
              <p className="text-[11px] text-slate-500">
                If the damage persists or the repair is incomplete, explain below to reopen for official review.
              </p>
              <textarea
                rows={2}
                className="input text-xs"
                placeholder="Explain why this complaint should be reopened..."
                value={reopenReason}
                onChange={(e) => setReopenReason(e.target.value)}
                required
              />
              <button type="submit" className="btn btn-sm btn-outline">
                Reopen Complaint
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
