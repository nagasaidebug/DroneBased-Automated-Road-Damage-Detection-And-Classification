import { useCallback, useEffect, useMemo, useState } from "react";
import { Database, Mail, RefreshCw, ShieldAlert } from "lucide-react";
import { roleBadgeLightClass } from "../utils/ui.js";
import PasswordInput from "./PasswordInput.jsx";
import PasswordStrength from "./PasswordStrength.jsx";

export default function AdminTab({ currentUser, onToast }) {
  const [overview, setOverview] = useState({});
  const [analytics, setAnalytics] = useState(null);
  const [auditLogs, setAuditLogs] = useState([]);
  const [users, setUsers] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [dbHealth, setDbHealth] = useState(null);

  const [userSearch, setUserSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("all");
  const [auditFilter, setAuditFilter] = useState("");

  const [editingUser, setEditingUser] = useState(null);
  const [form, setForm] = useState({
    name: "",
    email: "",
    password: "",
    role: "official",
    department: "",
    area_keyword: "",
    district: "",
    mandal: "",
    village: "",
  });

  const refresh = useCallback(async () => {
    try {
      const [ovR, uR, sR, hR, aR, auR] = await Promise.all([
        fetch("/api/admin/overview"),
        fetch("/api/admin/users"),
        fetch("/api/admin/sessions"),
        fetch("/api/admin/db/health"),
        fetch("/api/analytics"),
        fetch("/api/audit-logs"),
      ]);
      if (ovR.ok) {
        const ov = await ovR.json();
        setOverview(ov.overview || {});
      }
      if (uR.ok) {
        const ud = await uR.json();
        setUsers(ud.users || []);
      }
      if (sR.ok) {
        const sd = await sR.json();
        setSessions(sd.sessions || []);
      }
      if (hR.ok) setDbHealth(await hR.json());
      if (aR.ok) setAnalytics(await aR.json());
      if (auR.ok) {
        const aud = await auR.json();
        setAuditLogs(aud.logs || []);
      }
    } catch (_) {}
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const filteredUsers = useMemo(() => {
    const q = userSearch.trim().toLowerCase();
    return users.filter((u) => {
      if (roleFilter !== "all" && u.role !== roleFilter) return false;
      if (!q) return true;
      return `${u.name} ${u.email} ${u.department} ${u.district} ${u.mandal} ${u.area_keyword}`
        .toLowerCase()
        .includes(q);
    });
  }, [users, userSearch, roleFilter]);

  const filteredAudit = useMemo(() => {
    const q = auditFilter.trim().toLowerCase();
    if (!q) return auditLogs;
    return auditLogs.filter((a) =>
      `${a.action} ${a.user_name} ${a.user_role} ${a.target} ${a.details} ${a.ip_address || ""}`
        .toLowerCase()
        .includes(q)
    );
  }, [auditLogs, auditFilter]);

  async function handleCreateUser(e) {
    e.preventDefault();
    try {
      const r = await fetch("/api/admin/users", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || "Failed to create account");
      setForm({
        name: "",
        email: "",
        password: "",
        role: "official",
        department: "",
        area_keyword: "",
        district: "",
        mandal: "",
        village: "",
      });
      onToast("Account created!");
      refresh();
    } catch (err) {
      onToast(`Error: ${err.message}`);
    }
  }

  async function handleSaveEdit(e) {
    e.preventDefault();
    if (!editingUser) return;
    try {
      const r = await fetch(`/api/admin/users/${editingUser.id}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: editingUser.name,
          department: editingUser.department,
          area_keyword: editingUser.area_keyword,
          district: editingUser.district,
          mandal: editingUser.mandal,
          village: editingUser.village,
        }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || "Update failed");
      setEditingUser(null);
      onToast("User jurisdiction & details updated.");
      refresh();
    } catch (err) {
      onToast(`Error: ${err.message}`);
    }
  }

  async function handleRoleChange(uid, role) {
    const r = await fetch(`/api/admin/users/${uid}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ role }),
    });
    const d = await r.json();
    if (!r.ok) onToast(`Error: ${d.error}`);
    else {
      onToast("User role updated.");
      refresh();
    }
  }

  async function handleToggleActive(uid, active) {
    const r = await fetch(`/api/admin/users/${uid}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ is_active: active }),
    });
    if (r.ok) {
      onToast("Account status updated.");
      refresh();
    }
  }

  async function handleInitiateReset(u) {
    if (!window.confirm(`Send a secure single-use password reset email to ${u.email}?`)) return;
    try {
      const r = await fetch(`/api/admin/users/${u.id}/initiate-reset`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || "Reset failed");
      onToast(d.message);
      refresh();
    } catch (err) {
      onToast(`Reset Error: ${err.message}`);
    }
  }

  async function handleDeleteUser(uid) {
    if (!window.confirm("Delete this user account?")) return;
    const r = await fetch(`/api/admin/users/${uid}`, { method: "DELETE" });
    if (r.ok) {
      onToast("User deleted.");
      refresh();
    }
  }

  async function handleRevokeSession(ref) {
    const r = await fetch(`/api/admin/sessions/${ref}`, { method: "DELETE" });
    if (r.ok) {
      onToast("Session revoked.");
      refresh();
    }
  }

  async function handleBackupDb() {
    try {
      const r = await fetch("/api/admin/db/backup", { method: "POST" });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || "Backup failed");
      onToast(`Database backup saved: ${d.filename}`);
      setDbHealth(d.health);
      refresh();
    } catch (err) {
      onToast(`Backup Error: ${err.message}`);
    }
  }

  return (
    <div className="flex flex-col gap-4 sm:gap-5">
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        {[
          { label: "Total Users", val: overview.total_users || 0, border: "border-t-navy" },
          { label: "Officials", val: overview.users_by_role?.official || 0, border: "border-t-amber-500" },
          { label: "Active Sessions", val: overview.active_sessions || 0, border: "border-t-emerald-600" },
          { label: "Emails Sent", val: overview.emails_sent || 0, border: "border-t-sky-500" },
          { label: "AI Completed", val: analytics?.by_ai_status?.completed || 0, border: "border-t-emerald-500" },
          { label: "AI Failed", val: analytics?.by_ai_status?.failed || 0, border: "border-t-red-600" },
        ].map((k) => (
          <div key={k.label} className={`card border-t-4 ${k.border} py-3 px-4`}>
            <span className="text-[11px] font-semibold text-slate-600">{k.label}</span>
            <span className="block text-2xl font-extrabold text-slate-900 mt-1">{k.val}</span>
          </div>
        ))}
      </div>

      {/* User & Official Management */}
      <div className="card space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="section-title">User &amp; Official Management</h2>
            <p className="text-xs text-slate-500">
              Assign departments and jurisdictions (District / Mandal / Village), manage roles, and initiate secure email password recovery.
            </p>
          </div>
          <button type="button" className="btn btn-sm btn-outline" onClick={refresh}>
            <RefreshCw className="w-3.5 h-3.5" /> Refresh All
          </button>
        </div>

        <form onSubmit={handleCreateUser} className="rounded-xl bg-slate-50 border border-slate-200 p-3.5 space-y-3">
          <div className="text-xs font-bold text-slate-700">Create New Account</div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
            <input type="text" className="input py-1.5 text-xs" placeholder="Full Name *" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            <input type="email" className="input py-1.5 text-xs" placeholder="Email *" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
            <div>
              <PasswordInput className="py-1.5 text-xs" placeholder="Password (min 12 chars) *" required value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
              <PasswordStrength password={form.password} />
            </div>
            <select className="input py-1.5 text-xs" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
              <option value="official">Official (Maintenance Officer)</option>
              <option value="user">User (Citizen)</option>
              <option value="admin">Admin (Full Access)</option>
            </select>
            <input type="text" className="input py-1.5 text-xs" placeholder="Department (e.g., PWD Zone A)" value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })} />
            <input type="text" className="input py-1.5 text-xs" placeholder="Area Keyword(s) (blank = all)" value={form.area_keyword} onChange={(e) => setForm({ ...form, area_keyword: e.target.value })} />
            <input type="text" className="input py-1.5 text-xs" placeholder="District" value={form.district} onChange={(e) => setForm({ ...form, district: e.target.value })} />
            <input type="text" className="input py-1.5 text-xs" placeholder="Mandal" value={form.mandal} onChange={(e) => setForm({ ...form, mandal: e.target.value })} />
            <input type="text" className="input py-1.5 text-xs" placeholder="Village" value={form.village} onChange={(e) => setForm({ ...form, village: e.target.value })} />
          </div>
          <button type="submit" className="btn btn-primary btn-sm">Create Account</button>
        </form>

        {editingUser && (
          <form onSubmit={handleSaveEdit} className="rounded-xl bg-blue-50 border border-blue-200 p-3.5 space-y-2.5">
            <div className="text-xs font-bold text-navy">Edit Jurisdiction &amp; Details: {editingUser.email}</div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <input type="text" className="input py-1.5 text-xs" placeholder="Name" value={editingUser.name || ""} onChange={(e) => setEditingUser({ ...editingUser, name: e.target.value })} />
              <input type="text" className="input py-1.5 text-xs" placeholder="Department" value={editingUser.department || ""} onChange={(e) => setEditingUser({ ...editingUser, department: e.target.value })} />
              <input type="text" className="input py-1.5 text-xs" placeholder="Area keyword" value={editingUser.area_keyword || ""} onChange={(e) => setEditingUser({ ...editingUser, area_keyword: e.target.value })} />
              <input type="text" className="input py-1.5 text-xs" placeholder="District" value={editingUser.district || ""} onChange={(e) => setEditingUser({ ...editingUser, district: e.target.value })} />
              <input type="text" className="input py-1.5 text-xs" placeholder="Mandal" value={editingUser.mandal || ""} onChange={(e) => setEditingUser({ ...editingUser, mandal: e.target.value })} />
              <input type="text" className="input py-1.5 text-xs" placeholder="Village" value={editingUser.village || ""} onChange={(e) => setEditingUser({ ...editingUser, village: e.target.value })} />
            </div>
            <div className="flex gap-2">
              <button type="submit" className="btn btn-sm btn-primary">Save Changes</button>
              <button type="button" className="btn btn-sm btn-outline" onClick={() => setEditingUser(null)}>Cancel</button>
            </div>
          </form>
        )}

        <div className="flex flex-wrap gap-2">
          <input type="text" className="input py-1.5 text-xs flex-1 min-w-[200px]" placeholder="Search users by name, email, district..." value={userSearch} onChange={(e) => setUserSearch(e.target.value)} />
          <select className="input py-1.5 text-xs w-auto" value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)}>
            <option value="all">All Roles</option>
            <option value="user">Citizens</option>
            <option value="official">Officials</option>
            <option value="admin">Admins</option>
          </select>
        </div>

        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>User</th>
                <th>Role</th>
                <th>Jurisdiction / Dept</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filteredUsers.map((u) => (
                <tr key={u.id}>
                  <td>
                    <strong className="block text-slate-900">{u.name}</strong>
                    <small className="text-slate-500">{u.email}</small>
                  </td>
                  <td>
                    <select
                      className="input py-1 px-2 text-xs w-auto"
                      disabled={u.id === currentUser?.id}
                      value={u.role}
                      onChange={(e) => handleRoleChange(u.id, e.target.value)}
                    >
                      <option value="user">User</option>
                      <option value="official">Official</option>
                      <option value="admin">Admin</option>
                    </select>
                  </td>
                  <td className="text-xs">
                    {[u.district, u.mandal, u.village].filter(Boolean).join(", ") || u.area_keyword || "All Areas"}
                    <div className="text-slate-500">{u.department || ""}</div>
                  </td>
                  <td>
                    <span className={`badge ${u.is_active ? "bg-emerald-100 text-emerald-800 border border-emerald-200" : "bg-red-100 text-red-800 border border-red-200"}`}>
                      {u.is_active ? "Active" : "Disabled"}
                    </span>
                  </td>
                  <td>
                    <div className="flex flex-wrap gap-1.5">
                      <button type="button" className="btn btn-sm btn-outline" onClick={() => setEditingUser({ ...u })}>
                        Edit
                      </button>
                      <button type="button" className="btn btn-sm btn-outline" onClick={() => handleInitiateReset(u)} title="Email secure single-use reset link">
                        <Mail className="w-3 h-3" /> Send Reset
                      </button>
                      {u.id !== currentUser?.id && (
                        <>
                          <button type="button" className="btn btn-sm btn-outline" onClick={() => handleToggleActive(u.id, !u.is_active)}>
                            {u.is_active ? "Disable" : "Enable"}
                          </button>
                          <button type="button" className="btn btn-sm btn-danger" onClick={() => handleDeleteUser(u.id)}>
                            Del
                          </button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Row: Sessions + DB Health/Backup */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 sm:gap-5">
        <div className="card space-y-3">
          <div className="flex items-center gap-2">
            <ShieldAlert className="w-5 h-5 text-navy" />
            <h2 className="section-title mb-0">Active Sessions &amp; Security</h2>
          </div>
          <div className="table-wrap">
            <table className="data-table min-w-[420px]">
              <thead>
                <tr>
                  <th>User</th>
                  <th>Role</th>
                  <th>Expires</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {!sessions.length ? (
                  <tr>
                    <td colSpan={4} className="text-center text-xs text-slate-500 py-4">No active sessions.</td>
                  </tr>
                ) : (
                  sessions.map((s) => (
                    <tr key={s.session_ref}>
                      <td className="text-xs">
                        <strong>{s.name}</strong>
                        <div className="text-slate-500">{s.email}</div>
                      </td>
                      <td><span className={`badge ${roleBadgeLightClass(s.role)}`}>{s.role}</span></td>
                      <td className="text-xs text-slate-600 whitespace-nowrap">{s.expires_at}</td>
                      <td>
                        <button type="button" className="btn btn-sm btn-danger" onClick={() => handleRevokeSession(s.session_ref)}>
                          Revoke
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Database className="w-5 h-5 text-navy" />
              <h2 className="section-title mb-0">Database Health &amp; Backup</h2>
            </div>
            <button type="button" className="btn btn-sm btn-primary" onClick={handleBackupDb}>
              Create Hot Backup
            </button>
          </div>
          {dbHealth ? (
            <div className="space-y-2.5 text-xs">
              <div className="grid grid-cols-3 gap-2">
                <div className="rounded-lg bg-emerald-50 border border-emerald-200 p-2.5">
                  <div className="text-emerald-700">Integrity</div>
                  <strong className="text-emerald-900 uppercase">{dbHealth.integrity}</strong>
                </div>
                <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5">
                  <div className="text-slate-500">Journal Mode</div>
                  <strong className="text-slate-900 uppercase">{dbHealth.journal_mode}</strong>
                </div>
                <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5">
                  <div className="text-slate-500">DB Size</div>
                  <strong className="text-slate-900">{dbHealth.size_kb} KB</strong>
                </div>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5">
                {Object.entries(dbHealth.table_counts || {}).map(([tbl, cnt]) => (
                  <div key={tbl} className="rounded border border-slate-200 bg-slate-50 px-2 py-1 flex justify-between">
                    <span className="truncate text-slate-600">{tbl}</span>
                    <strong className="ml-1 text-slate-900">{cnt}</strong>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <p className="text-xs text-slate-500">Loading database health...</p>
          )}
        </div>
      </div>

      {/* Full Audit Log */}
      <div className="card space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="section-title mb-0">System Activity &amp; Security Audit Log</h2>
            <p className="text-xs text-slate-500">Logins, password changes/resets, uploads, verifications, work orders, emails, and admin actions.</p>
          </div>
          <input type="text" className="input py-1.5 text-xs w-56" placeholder="Filter audit log..." value={auditFilter} onChange={(e) => setAuditFilter(e.target.value)} />
        </div>
        <div className="space-y-2 max-h-[420px] overflow-y-auto pr-1">
          {!filteredAudit.length ? (
            <p className="text-xs text-slate-500">No matching audit entries.</p>
          ) : (
            filteredAudit.map((a) => (
              <div key={`${a.id}-${a.created_at}`} className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-1.5 mb-0.5">
                  <span className="flex flex-wrap items-center gap-1.5">
                    <strong>{a.action}</strong>
                    <span className={`badge py-0 ${roleBadgeLightClass(a.user_role)}`}>{a.user_role}</span>
                    <span className="text-slate-700">{a.user_name}</span>
                    {a.ip_address && <span className="text-[10px] text-slate-400 font-mono">({a.ip_address})</span>}
                  </span>
                  <small className="text-slate-500">{a.created_at}</small>
                </div>
                <div className="text-slate-600 break-words">
                  {a.target && <code className="bg-slate-200/70 px-1 rounded mr-1">{a.target}</code>}
                  {a.details || ""}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
