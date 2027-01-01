import { useEffect, useState } from "react";
import DroneIcon from "./DroneIcon.jsx";
import PasswordInput from "./PasswordInput.jsx";
import PasswordStrength from "./PasswordStrength.jsx";

const DEMO_ACCOUNTS = {
  user: { email: "user@roaddamage.local", pass: "User@123" },
  official: { email: "official@roaddamage.local", pass: "Official@123" },
  admin: { email: "admin@roaddamage.local", pass: "Admin@123" },
};

export default function AuthGate({ onAuthenticated, onToast }) {
  const [resetToken, setResetToken] = useState(() => {
    const params = new URLSearchParams(window.location.search);
    return (params.get("reset_token") || "").trim();
  });
  const [mode, setMode] = useState(() =>
    new URLSearchParams(window.location.search).get("reset_token") ? "reset" : "login"
  );

  // Login
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPass, setLoginPass] = useState("");
  const [loginError, setLoginError] = useState("");
  const [loginBusy, setLoginBusy] = useState(false);

  // Register
  const [regName, setRegName] = useState("");
  const [regEmail, setRegEmail] = useState("");
  const [regPhone, setRegPhone] = useState("");
  const [regDistrict, setRegDistrict] = useState("");
  const [regPass, setRegPass] = useState("");
  const [regError, setRegError] = useState("");
  const [regBusy, setRegBusy] = useState(false);

  // Forgot password
  const [forgotEmail, setForgotEmail] = useState("");
  const [forgotMsg, setForgotMsg] = useState("");
  const [forgotErr, setForgotErr] = useState("");
  const [forgotBusy, setForgotBusy] = useState(false);

  // Reset password
  const [tokenValid, setTokenValid] = useState(null);
  const [tokenErr, setTokenErr] = useState("");
  const [newPass, setNewPass] = useState("");
  const [confirmPass, setConfirmPass] = useState("");
  const [resetErr, setResetErr] = useState("");
  const [resetDone, setResetDone] = useState("");
  const [resetBusy, setResetBusy] = useState(false);

  useEffect(() => {
    if (mode !== "reset" || !resetToken) return;
    setTokenValid(null);
    setTokenErr("");
    (async () => {
      try {
        const r = await fetch(
          `/api/auth/reset-password/validate?token=${encodeURIComponent(resetToken)}`
        );
        const d = await r.json();
        if (!r.ok || !d.valid) {
          setTokenValid(false);
          setTokenErr(d.error || "This reset link is invalid or has expired.");
        } else {
          setTokenValid(true);
        }
      } catch (_) {
        setTokenValid(false);
        setTokenErr("Unable to validate reset link right now.");
      }
    })();
  }, [mode, resetToken]);

  function backToLogin() {
    if (window.location.search.includes("reset_token")) {
      window.history.replaceState({}, "", window.location.pathname);
    }
    setResetToken("");
    setMode("login");
    setForgotMsg("");
    setForgotErr("");
    setResetErr("");
    setResetDone("");
  }

  function fillDemo(role) {
    const d = DEMO_ACCOUNTS[role];
    if (!d) return;
    setLoginEmail(d.email);
    setLoginPass(d.pass);
    setLoginError("");
  }

  async function handleLogin(e) {
    e.preventDefault();
    setLoginError("");
    setLoginBusy(true);
    try {
      const r = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: loginEmail.trim(), password: loginPass }),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Sign in failed");
      setLoginPass("");
      onAuthenticated(data.user);
      onToast(`Welcome, ${data.user.name} (${data.user.role.toUpperCase()})!`);
    } catch (err) {
      setLoginError(err.message);
    } finally {
      setLoginBusy(false);
    }
  }

  async function handleRegister(e) {
    e.preventDefault();
    setRegError("");
    setRegBusy(true);
    try {
      const r = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: regName.trim(),
          email: regEmail.trim(),
          phone: regPhone.trim(),
          district: regDistrict.trim(),
          password: regPass,
        }),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Registration failed");
      setRegName("");
      setRegEmail("");
      setRegPhone("");
      setRegDistrict("");
      setRegPass("");
      onAuthenticated(data.user);
      onToast(`Account created! Signed in as ${data.user.name}.`);
    } catch (err) {
      setRegError(err.message);
    } finally {
      setRegBusy(false);
    }
  }

  async function handleForgot(e) {
    e.preventDefault();
    setForgotMsg("");
    setForgotErr("");
    setForgotBusy(true);
    try {
      const r = await fetch("/api/auth/forgot-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: forgotEmail.trim() }),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Could not process request");
      setForgotMsg(data.message);
    } catch (err) {
      setForgotErr(err.message);
    } finally {
      setForgotBusy(false);
    }
  }

  async function handleReset(e) {
    e.preventDefault();
    setResetErr("");
    setResetDone("");
    if (newPass !== confirmPass) {
      setResetErr("New password and confirmation do not match.");
      return;
    }
    setResetBusy(true);
    try {
      const r = await fetch("/api/auth/reset-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          token: resetToken,
          new_password: newPass,
          confirm_password: confirmPass,
        }),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Password reset failed");
      setResetDone(data.message || "Password reset successful!");
      setNewPass("");
      setConfirmPass("");
      setTimeout(() => backToLogin(), 2200);
    } catch (err) {
      setResetErr(err.message);
    } finally {
      setResetBusy(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-gradient-to-br from-navy-dark via-navy to-blue-800">
      <div className="w-full max-w-lg bg-white rounded-2xl shadow-2xl overflow-hidden border border-white/10">
        <div className="bg-gradient-to-r from-navy to-navy-light text-white p-5 sm:p-6 flex items-center gap-4">
          <div className="w-12 h-12 shrink-0 rounded-xl bg-white/15 flex items-center justify-center">
            <DroneIcon className="w-7 h-7" />
          </div>
          <div className="min-w-0">
            <h1 className="text-base sm:text-lg font-bold leading-snug">
              Drone-Based Automated Road Damage Detection and Classification
            </h1>
            <p className="text-xs sm:text-sm text-blue-100 mt-0.5">
              {mode === "forgot"
                ? "Recover access to your account"
                : mode === "reset"
                ? "Create a new secure password"
                : "Sign in as Citizen User, Maintenance Official, or Administrator"}
            </p>
          </div>
        </div>

        {(mode === "login" || mode === "register") && (
          <div className="grid grid-cols-2 border-b border-slate-200 bg-slate-50">
            <button
              type="button"
              onClick={() => setMode("login")}
              className={`py-3 text-sm font-semibold transition border-b-2 ${
                mode === "login"
                  ? "border-navy text-navy bg-white"
                  : "border-transparent text-slate-500 hover:text-slate-700"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => setMode("register")}
              className={`py-3 text-sm font-semibold transition border-b-2 ${
                mode === "register"
                  ? "border-navy text-navy bg-white"
                  : "border-transparent text-slate-500 hover:text-slate-700"
              }`}
            >
              Create Citizen Account
            </button>
          </div>
        )}

        {mode === "login" && (
          <form onSubmit={handleLogin} className="p-5 sm:p-6 space-y-4">
            <div>
              <label className="label" htmlFor="loginEmail">Email Address</label>
              <input
                id="loginEmail"
                type="text"
                className="input"
                placeholder="you@example.com"
                autoComplete="username"
                value={loginEmail}
                onChange={(e) => setLoginEmail(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="label" htmlFor="loginPass">Password</label>
              <PasswordInput
                id="loginPass"
                placeholder="Enter your password"
                autoComplete="current-password"
                value={loginPass}
                onChange={(e) => setLoginPass(e.target.value)}
                required
              />
              <div className="mt-1.5 text-right">
                <button
                  type="button"
                  onClick={() => {
                    setForgotEmail(loginEmail.trim());
                    setMode("forgot");
                  }}
                  className="text-xs font-semibold text-navy hover:underline cursor-pointer"
                >
                  Forgot Password?
                </button>
              </div>
            </div>
            {loginError && (
              <div className="rounded-lg bg-red-50 border border-red-200 text-red-700 text-xs sm:text-sm px-3 py-2">
                {loginError}
              </div>
            )}
            <button type="submit" className="btn btn-primary btn-lg" disabled={loginBusy}>
              {loginBusy ? "Signing in..." : "Sign In"}
            </button>

            <div className="rounded-xl bg-slate-50 border border-slate-200 p-3.5 space-y-2.5">
              <div className="text-[11px] font-semibold text-slate-600">
                Quick Demo Login (default accounts — change in Admin Console / Profile)
              </div>
              <div className="grid grid-cols-3 gap-2">
                <button type="button" className="btn btn-sm btn-outline" onClick={() => fillDemo("user")}>
                  Citizen User
                </button>
                <button type="button" className="btn btn-sm btn-outline" onClick={() => fillDemo("official")}>
                  Official
                </button>
                <button type="button" className="btn btn-sm btn-outline" onClick={() => fillDemo("admin")}>
                  Admin
                </button>
              </div>
              <div className="text-[11px] text-slate-500 leading-relaxed break-words">
                <code className="bg-slate-200/70 px-1 rounded">user@roaddamage.local / User@123</code>{" · "}
                <code className="bg-slate-200/70 px-1 rounded">official@roaddamage.local / Official@123</code>{" · "}
                <code className="bg-slate-200/70 px-1 rounded">admin@roaddamage.local / Admin@123</code>
              </div>
            </div>
          </form>
        )}

        {mode === "register" && (
          <form onSubmit={handleRegister} className="p-5 sm:p-6 space-y-3.5">
            <div>
              <label className="label" htmlFor="regName">Full Name</label>
              <input
                id="regName"
                type="text"
                className="input"
                placeholder="Your full name"
                value={regName}
                onChange={(e) => setRegName(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="label" htmlFor="regEmail">Email Address</label>
              <input
                id="regEmail"
                type="email"
                className="input"
                placeholder="you@gmail.com"
                value={regEmail}
                onChange={(e) => setRegEmail(e.target.value)}
                required
              />
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="label" htmlFor="regPhone">Phone (optional)</label>
                <input
                  id="regPhone"
                  type="text"
                  className="input"
                  placeholder="Mobile number"
                  value={regPhone}
                  onChange={(e) => setRegPhone(e.target.value)}
                />
              </div>
              <div>
                <label className="label" htmlFor="regDistrict">District (optional)</label>
                <input
                  id="regDistrict"
                  type="text"
                  className="input"
                  placeholder="e.g., Suryapet"
                  value={regDistrict}
                  onChange={(e) => setRegDistrict(e.target.value)}
                />
              </div>
            </div>
            <div>
              <label className="label" htmlFor="regPass">Password (min 12 characters)</label>
              <PasswordInput
                id="regPass"
                placeholder="Create a strong password"
                autoComplete="new-password"
                value={regPass}
                onChange={(e) => setRegPass(e.target.value)}
                required
              />
              <PasswordStrength password={regPass} />
            </div>
            {regError && (
              <div className="rounded-lg bg-red-50 border border-red-200 text-red-700 text-xs sm:text-sm px-3 py-2">
                {regError}
              </div>
            )}
            <button type="submit" className="btn btn-primary btn-lg" disabled={regBusy}>
              {regBusy ? "Creating account..." : "Create Citizen Account"}
            </button>
            <p className="text-xs text-slate-500 text-center">
              Self-registered accounts receive the <strong>Citizen User</strong> role.
            </p>
          </form>
        )}

        {mode === "forgot" && (
          <form onSubmit={handleForgot} className="p-5 sm:p-6 space-y-4">
            <p className="text-xs sm:text-sm text-slate-600">
              Enter your registered email address and we will send you a secure, single-use password reset link (valid for 30 minutes).
            </p>
            <div>
              <label className="label" htmlFor="forgotEmail">Registered Email Address</label>
              <input
                id="forgotEmail"
                type="email"
                className="input"
                placeholder="you@example.com"
                value={forgotEmail}
                onChange={(e) => setForgotEmail(e.target.value)}
                required
              />
            </div>
            {forgotErr && (
              <div className="rounded-lg bg-red-50 border border-red-200 text-red-700 text-xs sm:text-sm px-3 py-2">
                {forgotErr}
              </div>
            )}
            {forgotMsg && (
              <div className="rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs sm:text-sm px-3 py-2">
                {forgotMsg}
              </div>
            )}
            <button type="submit" className="btn btn-primary btn-lg" disabled={forgotBusy}>
              {forgotBusy ? "Sending..." : "Send Reset Link"}
            </button>
            <div className="text-center">
              <button
                type="button"
                onClick={backToLogin}
                className="text-xs font-semibold text-navy hover:underline cursor-pointer"
              >
                ← Back to Login
              </button>
            </div>
          </form>
        )}

        {mode === "reset" && (
          <div className="p-5 sm:p-6 space-y-4">
            {tokenValid === null && (
              <p className="text-sm text-slate-600 text-center py-4">
                Validating your reset link...
              </p>
            )}
            {tokenValid === false && (
              <div className="space-y-4">
                <div className="rounded-lg bg-red-50 border border-red-200 text-red-700 text-sm px-3.5 py-3">
                  {tokenErr}
                </div>
                <button type="button" className="btn btn-primary btn-lg" onClick={() => setMode("forgot")}>
                  Request a New Reset Link
                </button>
                <div className="text-center">
                  <button type="button" onClick={backToLogin} className="text-xs font-semibold text-navy hover:underline cursor-pointer">
                    ← Back to Login
                  </button>
                </div>
              </div>
            )}
            {tokenValid === true && (
              <form onSubmit={handleReset} className="space-y-4">
                <div>
                  <label className="label" htmlFor="resetNewPass">New Password</label>
                  <PasswordInput
                    id="resetNewPass"
                    autoComplete="new-password"
                    placeholder="At least 12 characters"
                    value={newPass}
                    onChange={(e) => setNewPass(e.target.value)}
                    required
                  />
                  <PasswordStrength password={newPass} />
                </div>
                <div>
                  <label className="label" htmlFor="resetConfirmPass">Confirm New Password</label>
                  <PasswordInput
                    id="resetConfirmPass"
                    autoComplete="new-password"
                    placeholder="Re-enter new password"
                    value={confirmPass}
                    onChange={(e) => setConfirmPass(e.target.value)}
                    required
                  />
                </div>
                {resetErr && (
                  <div className="rounded-lg bg-red-50 border border-red-200 text-red-700 text-xs sm:text-sm px-3 py-2">
                    {resetErr}
                  </div>
                )}
                {resetDone && (
                  <div className="rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs sm:text-sm px-3 py-2">
                    {resetDone} Redirecting to login...
                  </div>
                )}
                <button type="submit" className="btn btn-primary btn-lg" disabled={resetBusy || !!resetDone}>
                  {resetBusy ? "Resetting..." : "Reset Password"}
                </button>
                <div className="text-center">
                  <button type="button" onClick={backToLogin} className="text-xs font-semibold text-navy hover:underline cursor-pointer">
                    ← Back to Login
                  </button>
                </div>
              </form>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
