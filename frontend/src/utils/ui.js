export function slug(str) {
  return String(str ?? "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}

export function severityBadgeClass(sev) {
  switch (slug(sev)) {
    case "critical":
      return "bg-red-100 text-red-800 border border-red-200";
    case "high":
      return "bg-orange-100 text-orange-800 border border-orange-200";
    case "moderate":
      return "bg-amber-100 text-amber-800 border border-amber-200";
    case "low":
    default:
      return "bg-emerald-100 text-emerald-800 border border-emerald-200";
  }
}

export function statusBadgeClass(status) {
  switch (slug(status)) {
    case "completed":
    case "resolved":
    case "sent":
      return "bg-emerald-100 text-emerald-800 border border-emerald-200";
    case "dispatched":
    case "scheduled":
    case "in-repair":
    case "processing":
    case "preview-saved":
      return "bg-blue-100 text-blue-800 border border-blue-200";
    case "failed":
      return "bg-red-100 text-red-800 border border-red-200";
    case "pending-review":
    default:
      return "bg-slate-100 text-slate-700 border border-slate-200";
  }
}

export function roleBadgeClass(role) {
  switch (role) {
    case "admin":
      return "bg-amber-400/25 text-amber-100 border border-amber-300/40";
    case "official":
      return "bg-emerald-400/25 text-emerald-100 border border-emerald-300/40";
    case "user":
      return "bg-sky-300/25 text-sky-50 border border-sky-200/40";
    default:
      return "bg-slate-200 text-slate-700";
  }
}

export function roleBadgeLightClass(role) {
  switch (role) {
    case "admin":
      return "bg-amber-100 text-amber-800";
    case "official":
      return "bg-emerald-100 text-emerald-800";
    case "user":
      return "bg-sky-100 text-sky-800";
    default:
      return "bg-slate-100 text-slate-700";
  }
}

export function damagePillClass(damageType) {
  switch (slug(damageType)) {
    case "pothole":
      return "bg-[#d21e1e] text-white";
    case "longitudinal-crack":
      return "bg-[#f08214] text-white";
    case "transverse-crack":
      return "bg-[#19afeb] text-white";
    case "alligator-crack":
      return "bg-[#65a30d] text-white";
    default:
      return "bg-slate-600 text-white";
  }
}

export function titleCase(str) {
  return String(str ?? "").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function formatFileSize(bytes) {
  if (bytes >= 1048576) return `${(bytes / 1048576).toFixed(2)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}
