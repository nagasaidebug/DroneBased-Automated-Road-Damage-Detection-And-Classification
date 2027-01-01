import { useState } from "react";
import { Bell, CheckCheck, KeyRound, User } from "lucide-react";
import PasswordInput from "./PasswordInput.jsx";
import PasswordStrength from "./PasswordStrength.jsx";

export default function ProfileTab({
  user,
  notifications,
  onUserUpdated,
  onNotificationsRefresh,
  onToast,
}) {
  const [name, setName] = useState(user?.name || "");
  const [phone, setPhone] = useState(user?.phone || "");
  const [district, setDistrict] = useState(user?.district || "");
  const [mandal, setMandal] = useState(user?.mandal || "");
  const [village, setVillage] = useState(user?.village || "");
  const [savingProfile, setSavingProfile] = useState(false);

  const [curPwd, setCurPwd] = useState("");
  const [newPwd, setNewPwd] = useState("");
  const [confirmPwd, setConfirmPwd] = useState("");
  const [pwdErr, setPwdErr] = useState("");
  const [pwdOk, setPwdOk] = useState("");
  const [savingPwd, setSavingPwd] = useState(false);

  const isOfficial = user?.role === "official";

  async function handleSaveProfile(e) {
    e.preventDefault();
    setSavingProfile(true);
    try {
      const r = await fetch("/api/profile", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: name.trim(),
          phone: phone.trim(),
          ...(isOfficial ? {} : { district: district.trim(), mandal: mandal.trim(), village: village.trim() }),
        }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || "Failed to update profile");
      onUserUpdated?.(d.user);
      onToast("Profile updated.");
    } catch (err) {
      onToast(`Error: ${err.message}`);
    } finally {
      setSavingProfile(false);
    }
  }

  async function handleChangePassword(e) {
    e.preventDefault();
    setPwdErr("");
    setPwdOk("");
    if (newPwd !== confirmPwd) {
      setPwdErr("New password and confirmation do not match.");
      return;
    }
    setSavingPwd(true);
    try {
      const r = await fetch("/api/auth/change-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          current_password: curPwd,
          new_password: newPwd,
          confirm_password: confirmPwd,
        }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || "Failed to change password");
      setCurPwd("");
      setNewPwd("");
      setConfirmPwd("");
      setPwdOk(d.message);
      onToast("Password changed! Other active sessions were signed out.");
    } catch (err) {
      setPwdErr(err.message);
    } finally {
      setSavingPwd(false);
    }
  }

  async function markAllRead() {
    await fetch("/api/notifications/read", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    });
    onNotificationsRefresh?.();
  }

  async function markOneRead(id) {
    await fetch("/api/notifications/read", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ notification_id: id }),
    });
    onNotificationsRefresh?.();
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 sm:gap-5">
      <div className="lg:col-span-7 flex flex-col gap-4 sm:gap-5">
        <div className="card space-y-3.5">
          <div className="flex items-center gap-2">
            <User className="w-5 h-5 text-navy" />
            <h2 className="section-title mb-0">Profile Management</h2>
          </div>
          <p className="text-xs text-slate-500">
            Account: <strong>{user?.email}</strong> &bull; Role:{" "}
            <strong className="uppercase">{user?.role}</strong>
            {isOfficial && user?.department ? ` • ${user.department}` : ""}
          </p>
          <form onSubmit={handleSaveProfile} className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="label">Full Name</label>
                <input
                  type="text"
                  className="input"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                />
              </div>
              <div>
                <label className="label">Phone Number</label>
                <input
                  type="text"
                  className="input"
                  placeholder="Optional contact number"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                />
              </div>
              <div>
                <label className="label">District</label>
                <input
                  type="text"
                  className="input"
                  disabled={isOfficial}
                  value={district}
                  onChange={(e) => setDistrict(e.target.value)}
                  placeholder={isOfficial ? "Assigned by Admin" : "e.g., Suryapet"}
                />
              </div>
              <div>
                <label className="label">Mandal</label>
                <input
                  type="text"
                  className="input"
                  disabled={isOfficial}
                  value={mandal}
                  onChange={(e) => setMandal(e.target.value)}
                  placeholder={isOfficial ? "Assigned by Admin" : "Optional"}
                />
              </div>
              <div>
                <label className="label">Village / Locality</label>
                <input
                  type="text"
                  className="input"
                  disabled={isOfficial}
                  value={village}
                  onChange={(e) => setVillage(e.target.value)}
                  placeholder={isOfficial ? "Assigned by Admin" : "Optional"}
                />
              </div>
            </div>
            {isOfficial && (
              <p className="text-[11px] text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-1.5">
                Official jurisdiction (District / Mandal / Village) can only be updated by an Administrator.
              </p>
            )}
            <button type="submit" className="btn btn-primary btn-sm" disabled={savingProfile}>
              {savingProfile ? "Saving..." : "Save Profile"}
            </button>
          </form>
        </div>

        <div className="card space-y-3.5">
          <div className="flex items-center gap-2">
            <KeyRound className="w-5 h-5 text-navy" />
            <h2 className="section-title mb-0">Change Password</h2>
          </div>
          <p className="text-xs text-slate-500">
            Requires your current password. Changing your password signs out all other active sessions.
          </p>
          <form onSubmit={handleChangePassword} className="space-y-3">
            <div>
              <label className="label">Current Password</label>
              <PasswordInput
                autoComplete="current-password"
                value={curPwd}
                onChange={(e) => setCurPwd(e.target.value)}
                required
              />
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="label">New Password</label>
                <PasswordInput
                  autoComplete="new-password"
                  placeholder="Min 12 characters"
                  value={newPwd}
                  onChange={(e) => setNewPwd(e.target.value)}
                  required
                />
                <PasswordStrength password={newPwd} />
              </div>
              <div>
                <label className="label">Confirm New Password</label>
                <PasswordInput
                  autoComplete="new-password"
                  placeholder="Re-enter new password"
                  value={confirmPwd}
                  onChange={(e) => setConfirmPwd(e.target.value)}
                  required
                />
              </div>
            </div>
            {pwdErr && (
              <div className="rounded-lg bg-red-50 border border-red-200 text-red-700 text-xs px-3 py-2">
                {pwdErr}
              </div>
            )}
            {pwdOk && (
              <div className="rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs px-3 py-2">
                {pwdOk}
              </div>
            )}
            <button type="submit" className="btn btn-primary btn-sm" disabled={savingPwd}>
              {savingPwd ? "Updating..." : "Update Password"}
            </button>
          </form>
        </div>
      </div>

      <div className="card lg:col-span-5 flex flex-col">
        <div className="flex items-center justify-between gap-2 mb-3">
          <div className="flex items-center gap-2">
            <Bell className="w-5 h-5 text-navy" />
            <h2 className="section-title mb-0">Notifications</h2>
          </div>
          {notifications.some((n) => !n.is_read) && (
            <button type="button" onClick={markAllRead} className="btn btn-sm btn-outline">
              <CheckCheck className="w-3.5 h-3.5" /> Mark all read
            </button>
          )}
        </div>
        <div className="space-y-2 max-h-[540px] overflow-y-auto pr-1">
          {!notifications.length ? (
            <p className="text-xs text-slate-500">No notifications yet.</p>
          ) : (
            notifications.map((n) => (
              <div
                key={n.id}
                className={`rounded-lg border px-3 py-2.5 text-xs ${
                  n.is_read
                    ? "bg-slate-50 border-slate-200 text-slate-600"
                    : "bg-blue-50 border-blue-200 text-slate-800"
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-0.5">
                  <strong className="text-slate-900">{n.title}</strong>
                  <small className="text-slate-500 whitespace-nowrap">{n.created_at}</small>
                </div>
                <p className="leading-relaxed">{n.message}</p>
                {!n.is_read && (
                  <button
                    type="button"
                    onClick={() => markOneRead(n.id)}
                    className="mt-1.5 text-[11px] font-semibold text-navy hover:underline cursor-pointer"
                  >
                    Mark as read
                  </button>
                )}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
