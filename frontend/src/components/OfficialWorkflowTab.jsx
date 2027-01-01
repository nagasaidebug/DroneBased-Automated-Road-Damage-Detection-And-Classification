import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, ImagePlus, RefreshCw, Users, Wrench } from "lucide-react";
import { severityBadgeClass, statusBadgeClass } from "../utils/ui.js";

export default function OfficialWorkflowTab({
  user,
  inspections,
  onStatsRefresh,
  onOpenInspection,
  onToast,
}) {
  const isAdmin = user?.role === "admin";
  const [selectedInspId, setSelectedInspId] = useState(inspections[0]?.id || "");
  const [inspDetail, setInspDetail] = useState(null);
  const [verifyStatus, setVerifyStatus] = useState("Approved");
  const [verifyRemarks, setVerifyRemarks] = useState("");

  const [teams, setTeams] = useState([]);
  const [teamForm, setTeamForm] = useState({ name: "", department: "PWD", contact_email: "", contact_phone: "", district: "", mandal: "" });

  const [workOrders, setWorkOrders] = useState([]);
  const [woForm, setWoForm] = useState({
    inspection_id: "",
    team_id: "",
    assigned_team: "",
    department: user?.department || "PWD",
    priority: "High",
    deadline: "",
    instructions: "",
  });

  const [selectedWo, setSelectedWo] = useState(null);
  const [woDetail, setWoDetail] = useState(null);
  const [evFile, setEvFile] = useState(null);
  const [evNotes, setEvNotes] = useState("");
  const [uploadingEv, setUploadingEv] = useState(false);
  const [reworkNote, setReworkNote] = useState("");

  const loadData = useCallback(async () => {
    try {
      const [tR, wR] = await Promise.all([
        fetch("/api/maintenance-teams"),
        fetch("/api/work-orders"),
      ]);
      if (tR.ok) {
        const td = await tR.json();
        setTeams(td.teams || []);
      }
      if (wR.ok) {
        const wd = await wR.json();
        setWorkOrders(wd.work_orders || []);
      }
    } catch (_) {}
  }, []);

  const loadInspDetail = useCallback(async (id) => {
    if (!id) return;
    try {
      const r = await fetch(`/api/inspections/${id}`);
      if (r.ok) {
        const d = await r.json();
        setInspDetail(d);
        setVerifyStatus(d.verification_status === "Rejected" ? "Rejected" : "Approved");
        setVerifyRemarks(d.verification_remarks || "");
        setWoForm((prev) => ({ ...prev, inspection_id: d.id }));
      }
    } catch (_) {}
  }, []);

  const loadWoDetail = useCallback(async (woId) => {
    if (!woId) return;
    setSelectedWo(woId);
    try {
      const r = await fetch(`/api/work-orders/${woId}`);
      if (r.ok) {
        const d = await r.json();
        setWoDetail(d.work_order);
        setReworkNote(d.work_order?.rework_reason || "");
      }
    } catch (_) {}
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    if (!inspections.length) return;
    const id = selectedInspId && inspections.some((x) => x.id === selectedInspId)
      ? selectedInspId
      : inspections[0].id;
    setSelectedInspId(id);
    loadInspDetail(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [inspections.length]);

  async function handleVerify(statusOverride) {
    if (!selectedInspId) return;
    const st = statusOverride || verifyStatus;
    try {
      const r = await fetch(`/api/inspections/${selectedInspId}/verify`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          verification_status: st,
          verification_remarks: verifyRemarks.trim(),
        }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || "Verification failed");
      setInspDetail(d);
      onStatsRefresh?.();
      onToast(`Inspection marked as ${st}.`);
    } catch (err) {
      onToast(`Error: ${err.message}`);
    }
  }

  async function handleCreateTeam(e) {
    e.preventDefault();
    try {
      const r = await fetch("/api/maintenance-teams", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(teamForm),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || "Failed to create team");
      setTeams(d.teams || []);
      setTeamForm({ name: "", department: "PWD", contact_email: "", contact_phone: "", district: "", mandal: "" });
      onToast("Maintenance team added.");
    } catch (err) {
      onToast(`Error: ${err.message}`);
    }
  }

  async function handleDeleteTeam(id) {
    const r = await fetch(`/api/maintenance-teams/${id}`, { method: "DELETE" });
    if (r.ok) {
      const d = await r.json();
      setTeams(d.teams || []);
      onToast("Team removed.");
    }
  }

  async function handleCreateWorkOrder(e) {
    e.preventDefault();
    if (!woForm.inspection_id) {
      onToast("Select an inspection first.");
      return;
    }
    try {
      const r = await fetch("/api/work-orders", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(woForm),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || "Failed to create work order");
      setWoForm((prev) => ({ ...prev, assigned_team: "", instructions: "", deadline: "" }));
      await loadData();
      await loadWoDetail(d.work_order.id);
      onStatsRefresh?.();
      onToast(`Work order ${d.work_order.id} created!`);
    } catch (err) {
      onToast(`Error: ${err.message}`);
    }
  }

  async function handleWoStatus(woId, status) {
    const reason = status === "Rejected / Rework Required" ? reworkNote.trim() : "";
    if (status === "Rejected / Rework Required" && !reason) {
      onToast("Enter a rework reason first.");
      return;
    }
    try {
      const r = await fetch(`/api/work-orders/${woId}/status`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status, rework_reason: reason }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || "Status update failed");
      setWoDetail(d.work_order);
      loadData();
      onStatsRefresh?.();
      onToast(`Work order ${woId} updated to ${status}.`);
    } catch (err) {
      onToast(`Error: ${err.message}`);
    }
  }

  async function handleUploadEvidence(e) {
    e.preventDefault();
    if (!woDetail || !evFile) {
      onToast("Choose a repair image or video file.");
      return;
    }
    const fd = new FormData();
    fd.append("file", evFile);
    fd.append("notes", evNotes.trim());
    setUploadingEv(true);
    try {
      const r = await fetch(`/api/work-orders/${woDetail.id}/evidence`, {
        method: "POST",
        body: fd,
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || "Evidence upload failed");
      setWoDetail(d.work_order);
      setEvFile(null);
      setEvNotes("");
      loadData();
      onToast("Repair evidence uploaded!");
    } catch (err) {
      onToast(`Error: ${err.message}`);
    } finally {
      setUploadingEv(false);
    }
  }

  async function handleReviewEvidence(evId, reviewStatus) {
    const remarks =
      reviewStatus === "Rejected"
        ? window.prompt("Reason for rejecting this repair evidence:") || ""
        : reworkNote.trim();
    if (reviewStatus === "Rejected" && !remarks.trim()) return;
    try {
      const r = await fetch(`/api/evidence/${evId}/review`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ review_status: reviewStatus, review_remarks: remarks }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || "Review failed");
      setWoDetail(d.work_order);
      loadData();
      onStatsRefresh?.();
      onToast(`Repair evidence ${reviewStatus.toLowerCase()}.`);
    } catch (err) {
      onToast(`Error: ${err.message}`);
    }
  }

  return (
    <div className="flex flex-col gap-4 sm:gap-5">
      {/* Row 1: AI Inspection Verification + Create Work Order */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 sm:gap-5">
        <div className="card lg:col-span-6 space-y-3.5">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-5 h-5 text-navy" />
            <h2 className="section-title mb-0">Inspection Verification (AI Review)</h2>
          </div>
          <p className="text-xs text-slate-500">
            Review AI detections before creating maintenance work orders. Work orders are never auto-created.
          </p>

          <div>
            <label className="label">Select Inspection</label>
            <select
              className="input"
              value={selectedInspId}
              onChange={(e) => {
                setSelectedInspId(e.target.value);
                loadInspDetail(e.target.value);
              }}
            >
              {!inspections.length ? (
                <option value="">No inspections available</option>
              ) : (
                inspections.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.road_name || r.filename} — {r.severity} ({r.verification_status || "Pending Review"})
                  </option>
                ))
              )}
            </select>
          </div>

          {inspDetail && (
            <>
              <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-xs space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <strong>{inspDetail.road_name || inspDetail.filename}</strong>
                  <div className="flex gap-1.5">
                    <span className={`badge ${severityBadgeClass(inspDetail.severity)}`}>
                      {inspDetail.severity}
                    </span>
                    <span className={`badge ${statusBadgeClass(inspDetail.verification_status || "Pending Review")}`}>
                      {inspDetail.verification_status || "Pending Review"}
                    </span>
                  </div>
                </div>
                <div className="text-slate-600">
                  PH: <strong>{inspDetail.pothole_count}</strong> &bull; LC:{" "}
                  <strong>{inspDetail.longitudinal_count}</strong> &bull; TC:{" "}
                  <strong>{inspDetail.transverse_count}</strong> &bull; AC:{" "}
                  <strong>{inspDetail.alligator_count}</strong>
                </div>
                <div className="text-slate-500">
                  Location: {[inspDetail.district, inspDetail.mandal, inspDetail.village].filter(Boolean).join(", ") || inspDetail.location || "—"}
                </div>
                <button
                  type="button"
                  onClick={() => onOpenInspection(inspDetail.id)}
                  className="text-xs font-semibold text-navy hover:underline cursor-pointer"
                >
                  Open full AI detection images &amp; report →
                </button>
              </div>

              <div>
                <label className="label">Verification Remarks</label>
                <textarea
                  rows={2}
                  className="input text-xs"
                  placeholder="Confirm damage details or explain why AI detections are inaccurate..."
                  value={verifyRemarks}
                  onChange={(e) => setVerifyRemarks(e.target.value)}
                />
              </div>

              <div className="flex flex-wrap gap-2">
                <button type="button" className="btn btn-sm btn-primary" onClick={() => handleVerify("Approved")}>
                  Approve Inspection
                </button>
                <button type="button" className="btn btn-sm btn-danger" onClick={() => handleVerify("Rejected")}>
                  Reject Detections
                </button>
              </div>
            </>
          )}
        </div>

        <div className="card lg:col-span-6 space-y-3.5">
          <div className="flex items-center gap-2">
            <Wrench className="w-5 h-5 text-navy" />
            <h2 className="section-title mb-0">Create Maintenance Work Order</h2>
          </div>
          <form onSubmit={handleCreateWorkOrder} className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="label">Inspection</label>
                <select
                  className="input"
                  value={woForm.inspection_id}
                  onChange={(e) => setWoForm({ ...woForm, inspection_id: e.target.value })}
                  required
                >
                  <option value="">Select inspection...</option>
                  {inspections.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.road_name || r.filename} ({r.severity})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label">Select Team (Optional)</label>
                <select
                  className="input"
                  value={woForm.team_id}
                  onChange={(e) => setWoForm({ ...woForm, team_id: e.target.value })}
                >
                  <option value="">Manual / Unassigned</option>
                  {teams.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name} ({t.department})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label">Team Name (if manual)</label>
                <input
                  type="text"
                  className="input"
                  placeholder="e.g., PWD Zone 2 Crew"
                  value={woForm.assigned_team}
                  onChange={(e) => setWoForm({ ...woForm, assigned_team: e.target.value })}
                />
              </div>
              <div>
                <label className="label">Responsible Department</label>
                <input
                  type="text"
                  className="input"
                  value={woForm.department}
                  onChange={(e) => setWoForm({ ...woForm, department: e.target.value })}
                />
              </div>
              <div>
                <label className="label">Repair Priority</label>
                <select
                  className="input"
                  value={woForm.priority}
                  onChange={(e) => setWoForm({ ...woForm, priority: e.target.value })}
                >
                  <option value="Critical">Critical</option>
                  <option value="High">High</option>
                  <option value="Medium">Medium</option>
                  <option value="Low">Low</option>
                </select>
              </div>
              <div>
                <label className="label">Repair Deadline</label>
                <input
                  type="date"
                  className="input"
                  value={woForm.deadline}
                  onChange={(e) => setWoForm({ ...woForm, deadline: e.target.value })}
                />
              </div>
            </div>
            <div>
              <label className="label">Instructions</label>
              <textarea
                rows={2}
                className="input text-xs"
                placeholder="Patching spec, safety cones, traffic diversion, material notes..."
                value={woForm.instructions}
                onChange={(e) => setWoForm({ ...woForm, instructions: e.target.value })}
              />
            </div>
            <button type="submit" className="btn btn-primary btn-sm">
              Create Work Order
            </button>
          </form>
        </div>
      </div>

      {/* Row 2: Work Orders Table */}
      <div className="card space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="section-title mb-0">Work Orders &amp; Repair Progress</h2>
          <button type="button" className="btn btn-sm btn-outline" onClick={loadData}>
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>

        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Work Order</th>
                <th>Road / Location</th>
                <th>Team &amp; Dept</th>
                <th>Priority</th>
                <th>Deadline</th>
                <th>Status</th>
                <th>Evidence</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {!workOrders.length ? (
                <tr>
                  <td colSpan={8} className="text-center text-slate-500 py-6">
                    No maintenance work orders created yet.
                  </td>
                </tr>
              ) : (
                workOrders.map((w) => (
                  <tr key={w.id} className={selectedWo === w.id ? "bg-blue-50/60" : ""}>
                    <td className="font-mono text-xs font-bold text-navy">{w.id}</td>
                    <td>
                      <strong className="block text-slate-900">{w.road_location || w.road_name}</strong>
                      <small className="text-slate-500">{w.damage_type}</small>
                    </td>
                    <td className="text-xs">
                      {w.assigned_team || "Unassigned"}
                      <div className="text-slate-500">{w.department}</div>
                    </td>
                    <td>
                      <span className={`badge ${severityBadgeClass(w.priority)}`}>{w.priority}</span>
                    </td>
                    <td className="text-xs whitespace-nowrap">{w.deadline || "—"}</td>
                    <td>
                      <span className={`badge ${statusBadgeClass(w.status)}`}>{w.status}</span>
                    </td>
                    <td className="text-xs font-semibold">{w.evidence_count || 0}</td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-sm btn-primary"
                        onClick={() => loadWoDetail(w.id)}
                      >
                        Manage
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Row 3: Selected Work Order Status + Repair Evidence & Before/After */}
      {woDetail && (
        <div className="card space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="section-title mb-0">
                Manage Work Order: {woDetail.id} ({woDetail.road_location || woDetail.road_name})
              </h3>
              <p className="text-xs text-slate-500">
                Status: <strong>{woDetail.status}</strong> &bull; Team:{" "}
                <strong>{woDetail.assigned_team || "Unassigned"}</strong>
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {["Pending", "Assigned", "In Progress", "Completed", "Verified"].map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => handleWoStatus(woDetail.id, st)}
                  className={`btn btn-sm ${woDetail.status === st ? "btn-primary" : "btn-outline"}`}
                >
                  {st}
                </button>
              ))}
              <button
                type="button"
                onClick={() => handleWoStatus(woDetail.id, "Rejected / Rework Required")}
                className="btn btn-sm btn-danger"
              >
                Rework Required
              </button>
            </div>
          </div>

          <div>
            <label className="label">Verification / Rework Remarks</label>
            <input
              type="text"
              className="input text-xs"
              placeholder="Remarks for approval or required rework..."
              value={reworkNote}
              onChange={(e) => setReworkNote(e.target.value)}
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 pt-2 border-t border-slate-200">
            <form onSubmit={handleUploadEvidence} className="space-y-2.5">
              <div className="flex items-center gap-2 font-bold text-sm text-navy-dark">
                <ImagePlus className="w-4 h-4" /> Upload Repair Completion Evidence
              </div>
              <input
                type="file"
                accept="image/*,video/*"
                className="input text-xs"
                onChange={(e) => setEvFile(e.target.files?.[0] || null)}
              />
              <input
                type="text"
                className="input text-xs"
                placeholder="Notes about completed repair..."
                value={evNotes}
                onChange={(e) => setEvNotes(e.target.value)}
              />
              <button type="submit" className="btn btn-sm btn-primary" disabled={uploadingEv}>
                {uploadingEv ? "Uploading..." : "Upload Evidence"}
              </button>
            </form>

            <div className="space-y-2">
              <h4 className="font-bold text-sm text-navy-dark">Before &amp; After Comparison</h4>
              <div className="grid grid-cols-2 gap-2">
                <div className="rounded-lg overflow-hidden border border-slate-200 bg-slate-900">
                  <div className="bg-slate-800 text-white text-[10px] font-bold px-2 py-1">Before (AI)</div>
                  <img
                    src={`/api/media/${woDetail.inspection_id}/annotated`}
                    alt="Before"
                    className="w-full h-36 object-contain"
                  />
                </div>
                {woDetail.evidence?.[0] ? (
                  <div className="rounded-lg overflow-hidden border border-emerald-300 bg-slate-900">
                    <div className="bg-emerald-700 text-white text-[10px] font-bold px-2 py-1">
                      After ({woDetail.evidence[0].review_status})
                    </div>
                    <img
                      src={`/api/evidence/${woDetail.evidence[0].id}`}
                      alt="After"
                      className="w-full h-36 object-contain"
                    />
                  </div>
                ) : (
                  <div className="rounded-lg border border-dashed border-slate-300 flex items-center justify-center text-xs text-slate-400 h-[168px]">
                    No evidence yet
                  </div>
                )}
              </div>
            </div>
          </div>

          {woDetail.evidence?.length > 0 && (
            <div className="space-y-2">
              <h4 className="font-bold text-sm text-navy-dark">Uploaded Evidence Files</h4>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {woDetail.evidence.map((ev) => (
                  <div key={ev.id} className="rounded-xl border border-slate-200 p-2.5 text-xs space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <strong className="truncate">{ev.filename}</strong>
                      <span className={`badge ${statusBadgeClass(ev.review_status)}`}>{ev.review_status}</span>
                    </div>
                    <div className="text-slate-500">{ev.notes || "—"}</div>
                    <div className="flex flex-wrap gap-1.5">
                      <a href={`/api/evidence/${ev.id}`} target="_blank" rel="noreferrer" className="btn btn-sm btn-outline">
                        View
                      </a>
                      <button
                        type="button"
                        onClick={() => handleReviewEvidence(ev.id, "Approved")}
                        className="btn btn-sm btn-primary"
                      >
                        Approve
                      </button>
                      <button
                        type="button"
                        onClick={() => handleReviewEvidence(ev.id, "Rejected")}
                        className="btn btn-sm btn-danger"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Row 4: Maintenance Teams */}
      <div className="card space-y-3">
        <div className="flex items-center gap-2">
          <Users className="w-5 h-5 text-navy" />
          <h2 className="section-title mb-0">Maintenance Teams</h2>
        </div>

        <form onSubmit={handleCreateTeam} className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 bg-slate-50 p-3 rounded-xl border border-slate-200">
          <input
            type="text"
            className="input py-1.5 text-xs"
            placeholder="Team name *"
            required
            value={teamForm.name}
            onChange={(e) => setTeamForm({ ...teamForm, name: e.target.value })}
          />
          <input
            type="text"
            className="input py-1.5 text-xs"
            placeholder="Department"
            value={teamForm.department}
            onChange={(e) => setTeamForm({ ...teamForm, department: e.target.value })}
          />
          <input
            type="text"
            className="input py-1.5 text-xs"
            placeholder="Email"
            value={teamForm.contact_email}
            onChange={(e) => setTeamForm({ ...teamForm, contact_email: e.target.value })}
          />
          <input
            type="text"
            className="input py-1.5 text-xs"
            placeholder="Phone"
            value={teamForm.contact_phone}
            onChange={(e) => setTeamForm({ ...teamForm, contact_phone: e.target.value })}
          />
          <input
            type="text"
            className="input py-1.5 text-xs"
            placeholder="District"
            value={teamForm.district}
            onChange={(e) => setTeamForm({ ...teamForm, district: e.target.value })}
          />
          <button type="submit" className="btn btn-sm btn-primary">
            Add Team
          </button>
        </form>

        <div className="table-wrap">
          <table className="data-table min-w-[480px]">
            <thead>
              <tr>
                <th>Team</th>
                <th>Department</th>
                <th>Contact</th>
                <th>District / Mandal</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {!teams.length ? (
                <tr>
                  <td colSpan={5} className="text-center text-slate-500 py-4 text-xs">
                    No maintenance teams registered yet.
                  </td>
                </tr>
              ) : (
                teams.map((t) => (
                  <tr key={t.id}>
                    <td className="font-semibold">{t.name}</td>
                    <td className="text-xs">{t.department}</td>
                    <td className="text-xs">
                      {t.contact_email || "—"} {t.contact_phone ? `• ${t.contact_phone}` : ""}
                    </td>
                    <td className="text-xs">
                      {[t.district, t.mandal].filter(Boolean).join(", ") || "All"}
                    </td>
                    <td>
                      {isAdmin && (
                        <button
                          type="button"
                          onClick={() => handleDeleteTeam(t.id)}
                          className="btn btn-sm btn-danger"
                        >
                          Del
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
