import { useCallback, useEffect, useRef, useState } from "react";
import { Paperclip, X } from "lucide-react";
import {
  formatFileSize,
  severityBadgeClass,
  statusBadgeClass,
} from "../utils/ui.js";
import EmailPreviewModal from "./EmailPreviewModal.jsx";
import PasswordInput from "./PasswordInput.jsx";

function computeDefaultSubject(rec, tpl) {
  if (!rec) {
    return tpl === "resolved"
      ? "[RESOLVED] Road Maintenance Complaint Closed"
      : "Road Maintenance Update";
  }
  const sev = (rec.severity || "Low").toUpperCase();
  const road = rec.road_name || rec.filename || "Road Segment";
  const loc = rec.location ? ` (${rec.location})` : "";
  if (tpl === "resolved")
    return `[RESOLVED] Road Damage Complaint Closed — ${road}${loc}`;
  if (tpl === "custom") return `Road Maintenance Update — ${road}${loc}`;
  return `[${sev} PRIORITY] Road Damage Inspection Report — ${road}${loc}`;
}

export default function AuthorityTab({
  user,
  inspections,
  activeInspectionId,
  onSelectInspection,
  onStatsRefresh,
  onPipelineUpdate,
  onToast,
}) {
  const isAdmin = user?.role === "admin";
  const attachRef = useRef(null);

  const [selectedId, setSelectedId] = useState(activeInspectionId || "");
  const [detail, setDetail] = useState(null);

  // Work order update form
  const [authStatus, setAuthStatus] = useState("Pending Review");
  const [authAssignee, setAuthAssignee] = useState("");
  const [authNote, setAuthNote] = useState("");

  // Email dispatch form
  const [templateType, setTemplateType] = useState("report");
  const [emailTo, setEmailTo] = useState("");
  const [emailCc, setEmailCc] = useState("");
  const [emailSubject, setEmailSubject] = useState("");
  const [emailNote, setEmailNote] = useState("");
  const [attPdf, setAttPdf] = useState(true);
  const [attCsv, setAttCsv] = useState(true);
  const [attAnnotated, setAttAnnotated] = useState(true);
  const [attOriginal, setAttOriginal] = useState(false);
  const [markResolved, setMarkResolved] = useState(false);
  const [extraFiles, setExtraFiles] = useState([]);
  const [dragOver, setDragOver] = useState(false);
  const [sendingEmail, setSendingEmail] = useState(false);
  const [savingEml, setSavingEml] = useState(false);
  const [previewHtml, setPreviewHtml] = useState("");

  // Logs & officials & SMTP
  const [emailLogs, setEmailLogs] = useState([]);
  const [officials, setOfficials] = useState([]);
  const [offForm, setOffForm] = useState({
    area_keyword: "",
    name: "",
    department: "",
    email: "",
    cc_emails: "",
    is_default: false,
  });

  const [smtpPresets, setSmtpPresets] = useState({});
  const [smtpCfg, setSmtpCfg] = useState({
    smtp_host: "",
    smtp_port: 587,
    smtp_security: "starttls",
    smtp_from_name: "Drone-Based Automated Road Damage Detection and Classification",
    smtp_from_email: "",
    smtp_user: "",
    smtp_pass: "",
    smtp_auto_send: false,
    has_password: false,
    configured: false,
  });
  const [smtpPresetSel, setSmtpPresetSel] = useState("");
  const [smtpTestRecipient, setSmtpTestRecipient] = useState("");
  const [testingSmtp, setTestingSmtp] = useState(false);

  const loadEmailLogs = useCallback(async (inspId) => {
    try {
      const url = inspId
        ? `/api/email/logs?inspection_id=${encodeURIComponent(inspId)}`
        : "/api/email/logs";
      const r = await fetch(url);
      if (r.ok) {
        const d = await r.json();
        setEmailLogs(d.logs || []);
      }
    } catch (_) {}
  }, []);

  const loadOfficials = useCallback(async () => {
    try {
      const r = await fetch("/api/officials");
      if (r.ok) {
        const d = await r.json();
        setOfficials(d.officials || []);
      }
    } catch (_) {}
  }, []);

  const loadSmtpConfig = useCallback(async () => {
    if (!isAdmin) return;
    try {
      const r = await fetch("/api/email/config");
      if (r.ok) {
        const d = await r.json();
        setSmtpPresets(d.presets || {});
        const c = d.config || {};
        setSmtpCfg({
          smtp_host: c.smtp_host || "",
          smtp_port: c.smtp_port || 587,
          smtp_security: c.smtp_security || "starttls",
          smtp_from_name:
            c.smtp_from_name ||
            "Drone-Based Automated Road Damage Detection and Classification",
          smtp_from_email: c.smtp_from_email || "",
          smtp_user: c.smtp_user || "",
          smtp_pass: "",
          smtp_auto_send: !!c.smtp_auto_send,
          has_password: !!c.has_password,
          configured: !!c.configured,
        });
        setSmtpPresetSel("");
      }
    } catch (_) {}
  }, [isAdmin]);

  const loadDetail = useCallback(
    async (id, tplOverride) => {
      if (!id) {
        setDetail(null);
        return;
      }
      try {
        const r = await fetch(`/api/inspections/${id}`);
        if (!r.ok) return;
        const rec = await r.json();
        setDetail(rec);
        onSelectInspection?.(rec.id);
        setAuthStatus(rec.authority_status || "Pending Review");
        setAuthAssignee(rec.authority_assignee || "");
        setAuthNote("");

        const matched = rec.matched_officials || [];
        if (matched.length) {
          setEmailTo(matched.map((o) => o.email).join(", "));
          setEmailCc(matched.map((o) => o.cc_emails).filter(Boolean).join(", "));
        }
        setEmailSubject(computeDefaultSubject(rec, tplOverride ?? templateType));
        loadEmailLogs(id);
      } catch (_) {}
    },
    [loadEmailLogs, onSelectInspection, templateType]
  );

  useEffect(() => {
    loadOfficials();
    loadEmailLogs();
    if (isAdmin) loadSmtpConfig();
  }, [isAdmin, loadOfficials, loadEmailLogs, loadSmtpConfig]);

  useEffect(() => {
    if (!inspections.length) {
      setSelectedId("");
      setDetail(null);
      return;
    }
    const target =
      activeInspectionId && inspections.some((x) => x.id === activeInspectionId)
        ? activeInspectionId
        : inspections[0].id;
    setSelectedId(target);
    loadDetail(target);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [inspections.length, activeInspectionId]);

  function handleTemplateChange(tpl) {
    setTemplateType(tpl);
    setMarkResolved(tpl === "resolved");
    setEmailSubject(computeDefaultSubject(detail, tpl));
  }

  function addFiles(fileList) {
    setExtraFiles((prev) => {
      const next = [...prev];
      for (const f of fileList) {
        if (!next.some((x) => x.name === f.name && x.size === f.size)) {
          next.push(f);
        }
      }
      return next;
    });
  }

  async function handleSaveAuthority(e) {
    e.preventDefault();
    if (!selectedId) {
      onToast("Select an inspection first.");
      return;
    }
    try {
      const r = await fetch(`/api/inspections/${selectedId}/authority`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          status: authStatus,
          assignee: authAssignee.trim(),
          note: authNote.trim(),
        }),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Failed to update");
      onToast("Authority dispatch status saved to SQLite.");
      setDetail((prev) => ({
        ...data,
        matched_officials: data.matched_officials ?? prev?.matched_officials ?? [],
      }));
      setAuthNote("");
      onPipelineUpdate?.(data);
      onStatsRefresh?.();
    } catch (err) {
      onToast(`Error: ${err.message}`);
    }
  }

  async function submitEmail(saveEmlOnly) {
    const to = emailTo.trim();
    if (!to) {
      onToast("Enter at least one recipient email address.");
      return;
    }
    if (saveEmlOnly) setSavingEml(true);
    else setSendingEmail(true);

    try {
      const fd = new FormData();
      fd.append("inspection_id", selectedId || "");
      fd.append("to", to);
      fd.append("cc", emailCc.trim());
      fd.append("subject", emailSubject.trim());
      fd.append("note", emailNote.trim());
      fd.append("template_type", templateType);
      fd.append("attach_pdf", attPdf ? "1" : "0");
      fd.append("attach_csv", attCsv ? "1" : "0");
      fd.append("attach_annotated", attAnnotated ? "1" : "0");
      fd.append("attach_original", attOriginal ? "1" : "0");
      fd.append("mark_resolved", markResolved ? "1" : "0");
      fd.append("save_eml_only", saveEmlOnly ? "1" : "0");
      for (const f of extraFiles) {
        fd.append("attachments", f, f.name);
      }
      const endpoint = selectedId
        ? `/api/inspections/${selectedId}/send-email`
        : "/api/email/compose";
      const r = await fetch(endpoint, { method: "POST", body: fd });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Email dispatch failed");

      if (saveEmlOnly) {
        onToast("EML draft saved! Click Download .EML in the Email Log.");
      } else {
        const extraTxt = extraFiles.length
          ? ` (+${extraFiles.length} attachment${extraFiles.length === 1 ? "" : "s"})`
          : "";
        onToast(`Email sent successfully to ${data.recipients.join(", ")}${extraTxt}!`);
        setExtraFiles([]);
        onStatsRefresh?.();
        if (selectedId) loadDetail(selectedId, templateType);
      }
      loadEmailLogs(selectedId || undefined);
    } catch (err) {
      onToast(`Email Error: ${err.message}`);
      loadEmailLogs(selectedId || undefined);
    } finally {
      setSendingEmail(false);
      setSavingEml(false);
    }
  }

  async function handlePreviewEmail() {
    if (!selectedId) {
      onToast("Select an inspection to preview the HTML report email.");
      return;
    }
    const q = new URLSearchParams({
      note: emailNote.trim(),
      template: templateType,
      subject: emailSubject.trim(),
      attach_annotated: attAnnotated ? "1" : "0",
      extra_names: extraFiles.map((f) => f.name).join("|"),
    });
    try {
      const r = await fetch(`/api/inspections/${selectedId}/email-preview?${q.toString()}`);
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Preview failed");
      setPreviewHtml(data.html);
    } catch (err) {
      onToast(`Preview error: ${err.message}`);
    }
  }

  async function handleAddOfficial(e) {
    e.preventDefault();
    try {
      const r = await fetch("/api/officials", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(offForm),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Failed to add official");
      setOffForm({
        area_keyword: "",
        name: "",
        department: "",
        email: "",
        cc_emails: "",
        is_default: false,
      });
      setOfficials(data.officials || []);
      onToast("Area official saved to SQLite directory.");
      if (selectedId) loadDetail(selectedId, templateType);
    } catch (err) {
      onToast(`Error: ${err.message}`);
    }
  }

  async function handleDeleteOfficial(id) {
    try {
      const r = await fetch(`/api/officials/${id}`, { method: "DELETE" });
      if (r.ok) {
        onToast("Official removed.");
        loadOfficials();
        if (selectedId) loadDetail(selectedId, templateType);
      }
    } catch (_) {}
  }

  async function handleSaveSmtp(e) {
    e.preventDefault();
    try {
      const r = await fetch("/api/email/config", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(smtpCfg),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Failed to save SMTP settings");
      onToast("SMTP settings saved.");
      loadSmtpConfig();
    } catch (err) {
      onToast(`Error: ${err.message}`);
    }
  }

  async function handleTestSmtp() {
    if (!smtpTestRecipient.trim()) {
      onToast("Enter a test email recipient first.");
      return;
    }
    setTestingSmtp(true);
    try {
      const r = await fetch("/api/email/test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recipient: smtpTestRecipient.trim() }),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "SMTP test failed");
      onToast(`Test email sent to ${smtpTestRecipient.trim()}!`);
      loadEmailLogs(selectedId || undefined);
    } catch (err) {
      onToast(`SMTP Test Failed: ${err.message}`);
      loadEmailLogs(selectedId || undefined);
    } finally {
      setTestingSmtp(false);
    }
  }

  const smtpBadge = isAdmin ? (
    smtpCfg.configured ? (
      <span className="badge bg-emerald-100 text-emerald-800 border border-emerald-200">
        Connected: {smtpCfg.smtp_user} ({smtpCfg.smtp_security === "ssl" ? `SSL ${smtpCfg.smtp_port}` : `TLS ${smtpCfg.smtp_port}`})
        {smtpCfg.smtp_auto_send ? " • Auto-Send ON" : ""}
      </span>
    ) : (
      <span className="badge bg-slate-100 text-slate-700 border border-slate-200">
        SMTP Not Configured
      </span>
    )
  ) : user?.smtp_configured ? (
    <span className="badge bg-emerald-100 text-emerald-800 border border-emerald-200">
      Email Service Ready
    </span>
  ) : (
    <span className="badge bg-slate-100 text-slate-700 border border-slate-200">
      SMTP Pending (Admin Setup)
    </span>
  );

  const matchedOfficials = detail?.matched_officials || [];

  return (
    <div className="flex flex-col gap-4 sm:gap-5">
      {/* Row 1: Work Order + Audit Log */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 sm:gap-5">
        <div className="card lg:col-span-7 space-y-3.5">
          <div>
            <h2 className="section-title">Authority Dispatch &amp; Work Order Update</h2>
            <p className="text-xs sm:text-sm text-slate-500">
              Select an inspection to assign road maintenance teams and track repair resolution.
            </p>
          </div>

          <div>
            <label className="label" htmlFor="authSelect">Select Inspection</label>
            <select
              id="authSelect"
              className="input"
              value={selectedId}
              onChange={(e) => {
                setSelectedId(e.target.value);
                loadDetail(e.target.value);
              }}
            >
              {!inspections.length ? (
                <option value="">No inspections available</option>
              ) : (
                inspections.map((rec) => (
                  <option key={rec.id} value={rec.id}>
                    {rec.road_name || rec.filename} — {rec.severity} ({rec.authority_status})
                  </option>
                ))
              )}
            </select>
          </div>

          <div className="rounded-lg bg-slate-50 border border-slate-200 px-3.5 py-2.5 text-xs sm:text-sm text-slate-700">
            {detail ? (
              <>
                <strong>{detail.road_name || detail.filename}</strong> &bull; Location:{" "}
                {detail.location || "Not specified"}
                <div className="mt-1 flex flex-wrap items-center gap-2">
                  <span className={`badge ${severityBadgeClass(detail.severity)}`}>
                    {detail.severity}
                  </span>
                  <span>
                    PH: <strong>{detail.pothole_count}</strong>, LC:{" "}
                    <strong>{detail.longitudinal_count}</strong>, TC:{" "}
                    <strong>{detail.transverse_count}</strong>, AC:{" "}
                    <strong>{detail.alligator_count}</strong>
                  </span>
                </div>
              </>
            ) : (
              "Upload and analyze road media first."
            )}
          </div>

          <form onSubmit={handleSaveAuthority} className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="label" htmlFor="authStatus">Action / Status</label>
                <select
                  id="authStatus"
                  className="input"
                  value={authStatus}
                  onChange={(e) => setAuthStatus(e.target.value)}
                >
                  <option value="Pending Review">Pending Review</option>
                  <option value="Dispatched">Dispatched</option>
                  <option value="Scheduled">Scheduled</option>
                  <option value="In Repair">In Repair</option>
                  <option value="Resolved">Resolved</option>
                </select>
              </div>
              <div>
                <label className="label" htmlFor="authAssignee">Department / Team</label>
                <input
                  id="authAssignee"
                  type="text"
                  className="input"
                  placeholder="e.g., PWD Zone 3 Crew A"
                  value={authAssignee}
                  onChange={(e) => setAuthAssignee(e.target.value)}
                />
              </div>
            </div>
            <div>
              <label className="label" htmlFor="authNote">Authority Action Note</label>
              <textarea
                id="authNote"
                rows={3}
                className="input"
                placeholder="Dispatch instructions, budget code, expected completion date..."
                value={authNote}
                onChange={(e) => setAuthNote(e.target.value)}
              />
            </div>
            <div className="flex flex-wrap gap-2">
              <button type="submit" className="btn btn-primary btn-sm">
                Save Authority Update
              </button>
              {detail && (
                <a
                  className="btn btn-outline btn-sm"
                  href={`/api/media/${detail.id}/pdf`}
                  target="_blank"
                  rel="noreferrer"
                >
                  Open PDF Report
                </a>
              )}
            </div>
          </form>
        </div>

        <div className="card lg:col-span-5 flex flex-col">
          <h2 className="section-title">Authority Audit Log</h2>
          <p className="text-xs sm:text-sm text-slate-500 mb-3">
            Timestamped dispatch and maintenance actions recorded in SQLite.
          </p>
          <div className="space-y-2.5 max-h-[360px] overflow-y-auto pr-1">
            {!detail?.authority_logs?.length ? (
              <p className="text-xs text-slate-500">
                Select an inspection to view its log.
              </p>
            ) : (
              detail.authority_logs.map((l) => (
                <div
                  key={l.id}
                  className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs"
                >
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <span className={`badge ${statusBadgeClass(l.status)}`}>
                      {l.status}
                    </span>
                    <small className="text-slate-500">{l.created_at}</small>
                  </div>
                  <div className="text-slate-700">
                    {l.assignee && (
                      <>
                        <strong>Team:</strong> {l.assignee} —{" "}
                      </>
                    )}
                    {l.note || "Status updated."}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Row 2: Compose Email + Email Log */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 sm:gap-5">
        <div className="card lg:col-span-7 space-y-3.5">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h2 className="section-title">Compose &amp; Send Official Email</h2>
              <p className="text-xs sm:text-sm text-slate-500">
                Choose report or resolution template, and attach extra photos/videos/reports.
              </p>
            </div>
            {smtpBadge}
          </div>

          <div className="rounded-lg bg-blue-50/70 border border-blue-200 px-3 py-2 text-xs text-slate-700">
            {matchedOfficials.length ? (
              <>
                <strong>Auto-matched official(s) for this area:</strong>{" "}
                {matchedOfficials.map((o, idx) => (
                  <span key={o.id || idx}>
                    {idx > 0 ? ", " : ""}
                    {o.name} (<code className="bg-white px-1 rounded">{o.email}</code>)
                  </span>
                ))}
              </>
            ) : isAdmin ? (
              "No matching official in the Area Officials Directory yet. Add one below or enter recipient email(s) manually."
            ) : (
              "No matching official in the Area Officials Directory yet. Enter recipient email(s) manually or ask an Admin to add one."
            )}
          </div>

          {officials.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-xs text-slate-500 mr-1">Quick pick:</span>
              {officials.map((o) => (
                <button
                  key={o.id}
                  type="button"
                  onClick={() => {
                    setEmailTo(o.email);
                    if (o.cc_emails) setEmailCc(o.cc_emails);
                    onToast(`Filled recipient: ${o.email}`);
                  }}
                  className="rounded-full bg-slate-100 hover:bg-blue-100 border border-slate-300 hover:border-blue-400 text-xs text-slate-700 px-2.5 py-1 transition cursor-pointer"
                >
                  {o.area_keyword}: {o.email}
                </button>
              ))}
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              submitEmail(false);
            }}
            className="space-y-3"
          >
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="label" htmlFor="emailTemplate">Email Type / Template</label>
                <select
                  id="emailTemplate"
                  className="input"
                  value={templateType}
                  onChange={(e) => handleTemplateChange(e.target.value)}
                >
                  <option value="report">Initial Damage Report Dispatch</option>
                  <option value="resolved">Complaint Resolved / Repair Completed</option>
                  <option value="custom">Custom Official Email</option>
                </select>
              </div>
              <div>
                <label className="label" htmlFor="emailTo">To (Official Email(s))</label>
                <input
                  id="emailTo"
                  type="text"
                  className="input"
                  placeholder="engineer@pwd.gov.in, road.zone@city.gov"
                  value={emailTo}
                  onChange={(e) => setEmailTo(e.target.value)}
                />
              </div>
              <div>
                <label className="label" htmlFor="emailCc">CC (Optional)</label>
                <input
                  id="emailCc"
                  type="text"
                  className="input"
                  placeholder="commissioner@city.gov"
                  value={emailCc}
                  onChange={(e) => setEmailCc(e.target.value)}
                />
              </div>
              <div>
                <label className="label" htmlFor="emailSubject">Subject</label>
                <input
                  id="emailSubject"
                  type="text"
                  className="input"
                  placeholder="[CRITICAL PRIORITY] Road Damage Inspection Report..."
                  value={emailSubject}
                  onChange={(e) => setEmailSubject(e.target.value)}
                />
              </div>
            </div>

            <div>
              <label className="label" htmlFor="emailNote">
                {templateType === "resolved"
                  ? "Resolution Summary / Closure Remarks"
                  : templateType === "custom"
                  ? "Email Message Body"
                  : "Cover / Dispatch Note (Optional)"}
              </label>
              <textarea
                id="emailNote"
                rows={3}
                className="input"
                placeholder="Write repair details, complaint closure summary, or instructions for the official..."
                value={emailNote}
                onChange={(e) => setEmailNote(e.target.value)}
              />
            </div>

            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 space-y-2.5">
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-slate-700">
                <span className="font-semibold">Include Inspection Files:</span>
                <label className="inline-flex items-center gap-1.5 cursor-pointer">
                  <input type="checkbox" checked={attPdf} onChange={(e) => setAttPdf(e.target.checked)} />
                  PDF Report
                </label>
                <label className="inline-flex items-center gap-1.5 cursor-pointer">
                  <input type="checkbox" checked={attCsv} onChange={(e) => setAttCsv(e.target.checked)} />
                  CSV Data
                </label>
                <label className="inline-flex items-center gap-1.5 cursor-pointer">
                  <input type="checkbox" checked={attAnnotated} onChange={(e) => setAttAnnotated(e.target.checked)} />
                  Annotated Image
                </label>
                <label className="inline-flex items-center gap-1.5 cursor-pointer">
                  <input type="checkbox" checked={attOriginal} onChange={(e) => setAttOriginal(e.target.checked)} />
                  Original Image
                </label>
              </div>

              <div
                onClick={() => attachRef.current?.click()}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOver(true);
                }}
                onDragLeave={() => setDragOver(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragOver(false);
                  if (e.dataTransfer.files) addFiles(e.dataTransfer.files);
                }}
                className={`border border-dashed rounded-lg px-3 py-2.5 text-xs text-center cursor-pointer transition flex items-center justify-center gap-2 ${
                  dragOver
                    ? "border-blue-500 bg-blue-50 text-blue-700"
                    : "border-slate-300 bg-white text-slate-600 hover:border-blue-400"
                }`}
              >
                <input
                  ref={attachRef}
                  type="file"
                  multiple
                  accept="image/*,video/*,.pdf,.csv,.txt,.doc,.docx,.xlsx"
                  className="hidden"
                  onChange={(e) => {
                    if (e.target.files) addFiles(e.target.files);
                    e.target.value = "";
                  }}
                />
                <Paperclip className="w-3.5 h-3.5 shrink-0" />
                <span>
                  <strong>Attach extra media / proof files</strong> (max 20 MB total)
                </span>
              </div>

              {extraFiles.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {extraFiles.map((f, idx) => (
                    <span
                      key={`${f.name}-${idx}`}
                      className="inline-flex items-center gap-1.5 rounded-full bg-white border border-slate-300 text-xs px-2.5 py-1 text-slate-700"
                    >
                      {f.name} ({formatFileSize(f.size)})
                      <button
                        type="button"
                        onClick={() =>
                          setExtraFiles((prev) => prev.filter((_, i) => i !== idx))
                        }
                        className="text-slate-400 hover:text-red-600 cursor-pointer"
                        title="Remove"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    </span>
                  ))}
                </div>
              )}
            </div>

            <label className="inline-flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={markResolved}
                onChange={(e) => setMarkResolved(e.target.checked)}
              />
              <span>
                Also mark this complaint as <strong>Resolved</strong> in Database when sent
              </span>
            </label>

            <div className="flex flex-wrap gap-2">
              <button type="submit" className="btn btn-primary btn-sm" disabled={sendingEmail}>
                {sendingEmail
                  ? "Sending..."
                  : templateType === "resolved"
                  ? "Send Resolved Email & Attachments"
                  : "Send Email with Attachments"}
              </button>
              <button type="button" className="btn btn-outline btn-sm" onClick={handlePreviewEmail}>
                Preview HTML Email
              </button>
              <button
                type="button"
                className="btn btn-outline btn-sm"
                disabled={savingEml}
                onClick={() => submitEmail(true)}
              >
                {savingEml ? "Saving..." : "Save .EML Draft"}
              </button>
            </div>
          </form>
        </div>

        <div className="card lg:col-span-5 flex flex-col">
          <h2 className="section-title">Email Dispatch Log</h2>
          <p className="text-xs sm:text-sm text-slate-500 mb-3">
            Every sent email, resolution notice, draft, and SMTP error logged in SQLite.
          </p>
          <div className="space-y-2.5 max-h-[460px] overflow-y-auto pr-1">
            {!emailLogs.length ? (
              <p className="text-xs text-slate-500">
                No emails dispatched yet for this inspection.
              </p>
            ) : (
              emailLogs.map((l) => (
                <div
                  key={l.id}
                  className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs space-y-1"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className={`badge ${statusBadgeClass(l.status)}`}>
                      {l.status}
                    </span>
                    <small className="text-slate-500">{l.created_at}</small>
                  </div>
                  <div className="break-words">
                    <strong>To:</strong> {l.recipients}
                    {l.cc && (
                      <>
                        {" | "}
                        <strong>CC:</strong> {l.cc}
                      </>
                    )}
                  </div>
                  <div className="text-slate-600 break-words">{l.subject}</div>
                  {l.error && <div className="text-red-700">{l.error}</div>}
                  {l.eml_path && (
                    <a
                      className="btn btn-sm btn-outline mt-1"
                      href={`/api/email/eml/${l.id}`}
                    >
                      Download .EML
                    </a>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Row 3: Officials Directory & Admin SMTP Settings */}
      <div className={isAdmin ? "grid grid-cols-1 lg:grid-cols-2 gap-4 sm:gap-5" : "grid grid-cols-1 gap-4 sm:gap-5"}>
        <div className="card space-y-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h2 className="section-title">Area Officials Directory (Auto-Routing)</h2>
              <p className="text-xs sm:text-sm text-slate-500">
                Map road/area keywords (e.g. <code className="bg-slate-100 px-1 rounded">NH-44, Zone A</code>) to the respective official email.
              </p>
            </div>
            {!isAdmin && (
              <span className="badge bg-slate-100 text-slate-600 border border-slate-200">
                Read-only (Managed by Admin)
              </span>
            )}
          </div>

          {isAdmin && (
            <form onSubmit={handleAddOfficial} className="space-y-2.5 bg-slate-50 border border-slate-200 rounded-xl p-3">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <div>
                  <label className="label">Area / Road Keyword(s)</label>
                  <input
                    type="text"
                    className="input py-1.5"
                    placeholder="e.g., NH-44, Zone A"
                    value={offForm.area_keyword}
                    onChange={(e) => setOffForm({ ...offForm, area_keyword: e.target.value })}
                  />
                </div>
                <div>
                  <label className="label">Official Name</label>
                  <input
                    type="text"
                    className="input py-1.5"
                    placeholder="Executive Engineer PWD"
                    value={offForm.name}
                    onChange={(e) => setOffForm({ ...offForm, name: e.target.value })}
                  />
                </div>
                <div>
                  <label className="label">Department</label>
                  <input
                    type="text"
                    className="input py-1.5"
                    placeholder="Road Maintenance Dept."
                    value={offForm.department}
                    onChange={(e) => setOffForm({ ...offForm, department: e.target.value })}
                  />
                </div>
                <div>
                  <label className="label">Official Email</label>
                  <input
                    type="text"
                    className="input py-1.5"
                    placeholder="zonea.pwd@gov.in"
                    value={offForm.email}
                    onChange={(e) => setOffForm({ ...offForm, email: e.target.value })}
                  />
                </div>
              </div>
              <div className="flex flex-wrap items-end justify-between gap-2.5">
                <div className="flex-1 min-w-[180px]">
                  <label className="label">CC Emails (Optional)</label>
                  <input
                    type="text"
                    className="input py-1.5"
                    placeholder="supervisor@gov.in"
                    value={offForm.cc_emails}
                    onChange={(e) => setOffForm({ ...offForm, cc_emails: e.target.value })}
                  />
                </div>
                <label className="inline-flex items-center gap-1.5 text-xs text-slate-700 pb-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={offForm.is_default}
                    onChange={(e) => setOffForm({ ...offForm, is_default: e.target.checked })}
                  />
                  Default official
                </label>
                <button type="submit" className="btn btn-sm btn-primary">
                  Add Official
                </button>
              </div>
            </form>
          )}

          <div className="table-wrap">
            <table className="data-table min-w-[440px]">
              <thead>
                <tr>
                  <th>Area Keyword</th>
                  <th>Official</th>
                  <th>Email</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {!officials.length ? (
                  <tr>
                    <td colSpan={4} className="text-center text-slate-500 py-4 text-xs">
                      No area officials added yet.
                    </td>
                  </tr>
                ) : (
                  officials.map((o) => (
                    <tr key={o.id}>
                      <td>
                        <strong>{o.area_keyword}</strong>
                        {o.is_default && (
                          <span className="ml-1 badge bg-blue-100 text-blue-800">
                            Default
                          </span>
                        )}
                      </td>
                      <td>
                        <div className="font-medium">{o.name}</div>
                        <small className="text-slate-500">{o.department}</small>
                      </td>
                      <td className="text-xs">
                        {o.email}
                        {o.cc_emails && (
                          <div className="text-slate-500">CC: {o.cc_emails}</div>
                        )}
                      </td>
                      <td>
                        {isAdmin && (
                          <button
                            type="button"
                            className="btn btn-sm btn-danger"
                            onClick={() => handleDeleteOfficial(o.id)}
                          >
                            Remove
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

        {isAdmin && (
          <div className="card space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h2 className="section-title">SMTP Email Service Settings</h2>
                <p className="text-xs sm:text-sm text-slate-500">
                  Configure Gmail App Password, Outlook/Office365, Zoho, or custom SMTP.
                </p>
              </div>
              <select
                className="input py-1.5 text-xs w-auto"
                value={smtpPresetSel}
                onChange={(e) => {
                  const key = e.target.value;
                  setSmtpPresetSel(key);
                  const p = smtpPresets[key];
                  if (p) {
                    setSmtpCfg((prev) => ({
                      ...prev,
                      smtp_host: p.smtp_host,
                      smtp_port: p.smtp_port,
                      smtp_security: p.smtp_security,
                    }));
                  }
                }}
              >
                <option value="">Load Preset...</option>
                <option value="gmail">Gmail (587 TLS)</option>
                <option value="outlook">Outlook / M365 (587 TLS)</option>
                <option value="zoho">Zoho Mail (587 TLS)</option>
                <option value="yahoo">Yahoo Mail (465 SSL)</option>
              </select>
            </div>

            <form onSubmit={handleSaveSmtp} className="space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="label">SMTP Host</label>
                  <input
                    type="text"
                    className="input"
                    placeholder="smtp.gmail.com"
                    value={smtpCfg.smtp_host}
                    onChange={(e) => setSmtpCfg({ ...smtpCfg, smtp_host: e.target.value })}
                  />
                </div>
                <div>
                  <label className="label">Port &amp; Security</label>
                  <div className="flex gap-2">
                    <input
                      type="number"
                      className="input w-24"
                      value={smtpCfg.smtp_port}
                      onChange={(e) => setSmtpCfg({ ...smtpCfg, smtp_port: e.target.value })}
                    />
                    <select
                      className="input flex-1"
                      value={smtpCfg.smtp_security}
                      onChange={(e) => setSmtpCfg({ ...smtpCfg, smtp_security: e.target.value })}
                    >
                      <option value="starttls">STARTTLS</option>
                      <option value="ssl">SSL/TLS</option>
                      <option value="none">None</option>
                    </select>
                  </div>
                </div>
                <div>
                  <label className="label">Sender Display Name</label>
                  <input
                    type="text"
                    className="input"
                    value={smtpCfg.smtp_from_name}
                    onChange={(e) => setSmtpCfg({ ...smtpCfg, smtp_from_name: e.target.value })}
                  />
                </div>
                <div>
                  <label className="label">Sender Email</label>
                  <input
                    type="text"
                    className="input"
                    placeholder="your-address@gmail.com"
                    value={smtpCfg.smtp_from_email}
                    onChange={(e) => setSmtpCfg({ ...smtpCfg, smtp_from_email: e.target.value })}
                  />
                </div>
                <div>
                  <label className="label">SMTP Username</label>
                  <input
                    type="text"
                    className="input"
                    placeholder="your-address@gmail.com"
                    value={smtpCfg.smtp_user}
                    onChange={(e) => setSmtpCfg({ ...smtpCfg, smtp_user: e.target.value })}
                  />
                </div>
                <div>
                  <label className="label">
                    App Password{" "}
                    <span className="font-normal text-slate-400">
                      {smtpCfg.has_password ? "(saved)" : "(not set)"}
                    </span>
                  </label>
                  <PasswordInput
                    autoComplete="new-password"
                    placeholder="Leave blank to keep saved password"
                    value={smtpCfg.smtp_pass}
                    onChange={(e) => setSmtpCfg({ ...smtpCfg, smtp_pass: e.target.value })}
                  />
                </div>
              </div>

              <label className="inline-flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={smtpCfg.smtp_auto_send}
                  onChange={(e) =>
                    setSmtpCfg({ ...smtpCfg, smtp_auto_send: e.target.checked })
                  }
                />
                Auto-email matched official immediately after PDF/CSV report generation
              </label>

              <div className="flex flex-wrap items-center gap-2">
                <button type="submit" className="btn btn-primary btn-sm">
                  Save SMTP Settings
                </button>
                <input
                  type="text"
                  className="input py-1.5 text-xs flex-1 min-w-[160px]"
                  placeholder="Test email recipient..."
                  value={smtpTestRecipient}
                  onChange={(e) => setSmtpTestRecipient(e.target.value)}
                />
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  disabled={testingSmtp}
                  onClick={handleTestSmtp}
                >
                  {testingSmtp ? "Sending..." : "Send Test Email"}
                </button>
              </div>
              <p className="text-[11px] text-slate-500 leading-relaxed">
                For Gmail, enable 2-Step Verification and generate a 16-character{" "}
                <strong>App Password</strong>. Credentials are stored locally in{" "}
                <code className="bg-slate-100 px-1 rounded">data/road_damage.db</code> and never returned to the browser.
              </p>
            </form>
          </div>
        )}
      </div>

      <EmailPreviewModal html={previewHtml} onClose={() => setPreviewHtml("")} />
    </div>
  );
}
