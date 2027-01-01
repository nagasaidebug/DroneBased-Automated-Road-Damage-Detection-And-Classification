import { Check, X } from "lucide-react";

export function evaluatePassword(password) {
  const p = password || "";
  const checks = [
    { label: "12+ characters", ok: p.length >= 12 },
    { label: "Uppercase letter", ok: /[A-Z]/.test(p) },
    { label: "Lowercase letter", ok: /[a-z]/.test(p) },
    { label: "Number", ok: /\d/.test(p) },
    { label: "Special character", ok: /[^A-Za-z0-9\s]/.test(p) },
  ];
  const score = checks.filter((c) => c.ok).length;
  return { checks, score, valid: score === checks.length };
}

export default function PasswordStrength({ password }) {
  if (!password) return null;
  const { checks, score } = evaluatePassword(password);
  const pct = (score / checks.length) * 100;
  const barColor =
    score <= 2
      ? "bg-red-500"
      : score <= 3
      ? "bg-amber-500"
      : score === 4
      ? "bg-blue-500"
      : "bg-emerald-600";
  const textLabel =
    score <= 2 ? "Weak" : score === 3 ? "Fair" : score === 4 ? "Strong" : "Very Strong";

  return (
    <div className="mt-2 space-y-1.5">
      <div className="flex items-center justify-between text-[11px]">
        <span className="text-slate-500 font-medium">Password strength</span>
        <span className="font-bold text-slate-700">{textLabel}</span>
      </div>
      <div className="h-1.5 w-full rounded-full bg-slate-200 overflow-hidden">
        <div
          className={`h-full transition-all duration-200 ${barColor}`}
          style={{ width: `${pct}%` }}
        />
      </div>
      <div className="grid grid-cols-2 gap-x-2 gap-y-0.5 pt-0.5">
        {checks.map((c) => (
          <div
            key={c.label}
            className={`flex items-center gap-1 text-[11px] ${
              c.ok ? "text-emerald-700" : "text-slate-500"
            }`}
          >
            {c.ok ? <Check className="w-3 h-3 shrink-0" /> : <X className="w-3 h-3 shrink-0" />}
            <span>{c.label}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
