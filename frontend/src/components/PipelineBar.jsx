import { statusBadgeClass } from "../utils/ui.js";

const STEPS = [
  { n: 1, lbl: "Drone Media" },
  { n: 2, lbl: "Web Upload" },
  { n: 3, lbl: "Preprocess" },
  { n: 4, lbl: "CNN Features" },
  { n: 5, lbl: "YOLO Localize" },
  { n: 6, lbl: "Classify & Size" },
  { n: 7, lbl: "PDF/CSV Report" },
  { n: 8, lbl: "SQLite DB" },
  { n: 9, lbl: "Results UI" },
  { n: 10, lbl: "Authorities" },
];

export default function PipelineBar({ record }) {
  const cur = Number(record?.current_step || 0);
  const st = record?.status || "idle";
  const pct = record
    ? Math.round(Math.max(0, Math.min(1, record.progress || 0)) * 100)
    : 0;
  const msg =
    record?.message ||
    "Upload a drone image or video (or run a workspace sample) to start the pipeline.";

  let badgeLabel = "Idle — Ready for Upload";
  if (st === "completed") badgeLabel = "Completed — All 10 Steps Ready";
  else if (st === "failed") badgeLabel = "Failed";
  else if (record) badgeLabel = `Processing — Step ${cur}/10`;

  return (
    <section className="card py-3.5 px-4 sm:px-5">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <h2 className="text-sm font-bold text-navy-dark">
          System Architecture Pipeline Status (Steps 1–10)
        </h2>
        <span className={`badge ${statusBadgeClass(st)}`}>{badgeLabel}</span>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-5 lg:grid-cols-10 gap-1.5">
        {STEPS.map(({ n, lbl }) => {
          const isDone = st === "completed" || (record && n < cur);
          const isActive = record && st !== "completed" && st !== "failed" && n === cur;
          return (
            <div
              key={n}
              className={`flex flex-col items-center text-center px-1.5 py-2 rounded-lg border text-[10.5px] sm:text-[11px] font-semibold transition ${
                isDone
                  ? "bg-emerald-50 border-emerald-300 text-emerald-800"
                  : isActive
                  ? "bg-blue-50 border-blue-500 text-blue-700 ring-2 ring-blue-500/20"
                  : "bg-slate-50 border-slate-200 text-slate-500"
              }`}
            >
              <span
                className={`w-5 h-5 sm:w-[22px] sm:h-[22px] rounded-full inline-flex items-center justify-center text-[11px] mb-1 ${
                  isDone
                    ? "bg-emerald-600 text-white"
                    : isActive
                    ? "bg-blue-600 text-white"
                    : "bg-slate-200 text-slate-600"
                }`}
              >
                {n}
              </span>
              <span className="leading-tight">{lbl}</span>
            </div>
          );
        })}
      </div>

      <div className="h-1.5 bg-slate-200 rounded-full overflow-hidden mt-3 mb-1.5">
        <div
          className="h-full bg-gradient-to-r from-navy to-blue-500 transition-all duration-300"
          style={{ width: `${pct}%` }}
        />
      </div>
      <p className="text-xs text-slate-600">{msg}</p>
    </section>
  );
}
