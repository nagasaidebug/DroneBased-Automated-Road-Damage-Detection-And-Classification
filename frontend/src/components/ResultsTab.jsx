import { useEffect, useMemo, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Download, FileSpreadsheet, FileText, Mail, Pause, Play } from "lucide-react";
import { damagePillClass, severityBadgeClass, titleCase } from "../utils/ui.js";

export default function ResultsTab({ inspection, user, onGoEmail }) {
  const [comparePct, setComparePct] = useState(50);
  const [kfIndex, setKfIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [detFilter, setDetFilter] = useState("all");
  const [imgBust, setImgBust] = useState(() => Date.now());
  const timerRef = useRef(null);

  const keyframes = inspection?.keyframes || [];

  useEffect(() => {
    setKfIndex(0);
    setPlaying(false);
    setComparePct(50);
    setDetFilter("all");
    setImgBust(Date.now());
  }, [inspection?.id]);

  useEffect(() => {
    if (playing && keyframes.length > 1) {
      timerRef.current = setInterval(() => {
        setKfIndex((prev) => (prev + 1) % keyframes.length);
      }, 650);
    }
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [playing, keyframes.length]);

  const filteredDets = useMemo(() => {
    const dets = inspection?.detections || [];
    return detFilter === "all"
      ? dets
      : dets.filter((d) => d.damage_type === detFilter);
  }, [inspection, detFilter]);

  if (!inspection) {
    return (
      <div className="card text-center py-12 px-6">
        <h2 className="text-lg font-bold text-navy-dark">No Inspection Selected</h2>
        <p className="text-sm text-slate-500 mt-1">
          Upload a drone image/video, run a sample, or pick a past record from the{" "}
          <strong>Database History</strong> tab.
        </p>
      </div>
    );
  }

  const unitText = inspection.px_per_m
    ? `Calibrated: ${inspection.px_per_m} px/m`
    : "Units: px / px²";
  const sev = inspection.severity || "Low";
  const curKf = keyframes[kfIndex];
  const kfCounts = curKf?.counts || {};
  const canEmail = user?.role === "official" || user?.role === "admin";

  return (
    <div className="flex flex-col gap-4 sm:gap-5">
      <div className="card flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="min-w-0">
          <h2 className="text-lg font-bold text-navy-dark break-words">
            {inspection.road_name || inspection.filename}
          </h2>
          <p className="text-xs sm:text-sm text-slate-500 mt-0.5 break-words">
            {inspection.filename} &bull; {inspection.width}x{inspection.height} &bull;{" "}
            {inspection.processed_frames}/{inspection.total_frames} frames &bull;{" "}
            {inspection.is_drone ? "Drone Top-Down" : "Ground-Level"} &bull;{" "}
            {unitText} &bull; {inspection.device || "CPU"}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className={`badge ${severityBadgeClass(sev)}`}>Severity: {sev}</span>
          <a
            className="btn btn-sm btn-outline"
            href={`/api/media/${inspection.id}/pdf`}
            target="_blank"
            rel="noreferrer"
          >
            <FileText className="w-3.5 h-3.5" /> Export PDF
          </a>
          <a className="btn btn-sm btn-outline" href={`/api/media/${inspection.id}/csv`}>
            <FileSpreadsheet className="w-3.5 h-3.5" /> Export CSV
          </a>
          {inspection.media_type === "video" && (
            <a className="btn btn-sm btn-outline" href={`/api/media/${inspection.id}/video`}>
              <Download className="w-3.5 h-3.5" /> Download MP4
            </a>
          )}
          {canEmail && (
            <button type="button" className="btn btn-sm btn-primary" onClick={onGoEmail}>
              <Mail className="w-3.5 h-3.5" /> Email Official
            </button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        {[
          { label: "Pothole", value: inspection.pothole_count || 0, border: "border-t-[#d21e1e]" },
          { label: "Longitudinal Crack", value: inspection.longitudinal_count || 0, border: "border-t-[#f08214]" },
          { label: "Transverse Crack", value: inspection.transverse_count || 0, border: "border-t-[#19afeb]" },
          { label: "Alligator Crack", value: inspection.alligator_count || 0, border: "border-t-[#65a30d]" },
        ].map((item) => (
          <div
            key={item.label}
            className={`card border-t-4 ${item.border} py-3.5 px-4 flex flex-col justify-between`}
          >
            <span className="text-xs font-semibold text-slate-600">{item.label}</span>
            <span className="text-2xl sm:text-3xl font-extrabold text-slate-900 mt-1">
              {item.value}
            </span>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 sm:gap-5">
        <div className="card">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <h3 className="section-title mb-0">Original vs. Annotated Comparison</h3>
            <small className="text-xs text-slate-500">Drag slider to compare</small>
          </div>
          <div className="relative w-full aspect-video rounded-xl overflow-hidden bg-slate-900 border border-slate-200 select-none">
            <img
              src={`/api/media/${inspection.id}/original?t=${imgBust}`}
              alt="Original frame"
              className="absolute inset-0 w-full h-full object-contain pointer-events-none"
            />
            <div
              className="absolute inset-0"
              style={{ clipPath: `inset(0 ${100 - comparePct}% 0 0)` }}
            >
              <img
                src={`/api/media/${inspection.id}/annotated?t=${imgBust}`}
                alt="Annotated frame"
                className="w-full h-full object-contain pointer-events-none"
              />
            </div>
            <div
              className="absolute top-0 bottom-0 w-0.5 bg-white shadow-[0_0_6px_rgba(0,0,0,0.6)] pointer-events-none"
              style={{ left: `${comparePct}%` }}
            >
              <div className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 w-7 h-7 rounded-full bg-white text-navy shadow-md flex items-center justify-center text-xs font-bold">
                ⇄
              </div>
            </div>
            <input
              type="range"
              min="0"
              max="100"
              value={comparePct}
              onChange={(e) => setComparePct(Number(e.target.value))}
              aria-label="Compare original and annotated"
              className="compare-range absolute inset-0 w-full h-full m-0 z-10"
            />
            <span className="absolute top-2.5 left-2.5 z-20 pointer-events-none bg-navy/85 text-white text-[10px] font-bold px-2 py-0.5 rounded-full">
              Annotated
            </span>
            <span className="absolute top-2.5 right-2.5 z-20 pointer-events-none bg-slate-900/75 text-white text-[10px] font-bold px-2 py-0.5 rounded-full">
              Original
            </span>
          </div>
        </div>

        <div className="card flex flex-col">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <h3 className="section-title mb-0">
              {keyframes.length > 0 && inspection.media_type === "video"
                ? `Annotated Video Timeline (${keyframes.length} keyframes)`
                : "Annotated Result Preview"}
            </h3>
            {keyframes.length > 1 && (
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  className="btn btn-sm btn-outline px-2"
                  onClick={() => {
                    setPlaying(false);
                    setKfIndex((p) => (p - 1 + keyframes.length) % keyframes.length);
                  }}
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  className="btn btn-sm btn-primary"
                  onClick={() => setPlaying((p) => !p)}
                >
                  {playing ? (
                    <>
                      <Pause className="w-3.5 h-3.5" /> Pause
                    </>
                  ) : (
                    <>
                      <Play className="w-3.5 h-3.5" /> Play
                    </>
                  )}
                </button>
                <button
                  type="button"
                  className="btn btn-sm btn-outline px-2"
                  onClick={() => {
                    setPlaying(false);
                    setKfIndex((p) => (p + 1) % keyframes.length);
                  }}
                >
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            )}
          </div>

          <div className="relative w-full aspect-video rounded-xl overflow-hidden bg-slate-900 border border-slate-200">
            <img
              src={
                curKf
                  ? `/api/media/${inspection.id}/keyframe/${curKf.file}`
                  : `/api/media/${inspection.id}/annotated?t=${imgBust}`
              }
              alt="Keyframe preview"
              className="w-full h-full object-contain"
            />
          </div>

          {curKf && (
            <div className="mt-2.5 flex flex-col sm:flex-row sm:items-center gap-2">
              <span className="text-xs font-medium text-slate-600 whitespace-nowrap">
                Frame {curKf.frame_idx} | PH:{kfCounts.pothole || 0} LC:
                {kfCounts["longitudinal crack"] || 0} TC:
                {kfCounts["transverse crack"] || 0} AC:
                {kfCounts["alligator crack"] || 0}
              </span>
              {keyframes.length > 1 && (
                <input
                  type="range"
                  min={0}
                  max={keyframes.length - 1}
                  value={kfIndex}
                  onChange={(e) => {
                    setPlaying(false);
                    setKfIndex(Number(e.target.value));
                  }}
                  className="w-full accent-navy"
                />
              )}
            </div>
          )}

          {keyframes.length > 1 && (
            <div className="mt-2.5 flex gap-1.5 overflow-x-auto pb-1">
              {keyframes.map((kf, i) => (
                <img
                  key={kf.file}
                  src={`/api/media/${inspection.id}/keyframe/${kf.file}`}
                  alt={`Frame ${kf.frame_idx}`}
                  title={`Frame ${kf.frame_idx} (${kf.total} dets)`}
                  onClick={() => {
                    setPlaying(false);
                    setKfIndex(i);
                  }}
                  className={`h-12 w-20 object-cover rounded-md shrink-0 cursor-pointer border-2 transition ${
                    i === kfIndex
                      ? "border-navy ring-2 ring-blue-500/25"
                      : "border-transparent opacity-75 hover:opacity-100"
                  }`}
                />
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="card">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <h3 className="section-title mb-0">Detailed Damage Measurements</h3>
          <div className="flex flex-wrap items-center gap-2.5">
            <select
              className="input py-1.5 text-xs w-auto"
              value={detFilter}
              onChange={(e) => setDetFilter(e.target.value)}
            >
              <option value="all">All Damage Types</option>
              <option value="pothole">Pothole</option>
              <option value="longitudinal crack">Longitudinal Crack</option>
              <option value="transverse crack">Transverse Crack</option>
              <option value="alligator crack">Alligator Crack</option>
            </select>
            <span className="text-xs text-slate-500">
              {filteredDets.length} detection{filteredDets.length === 1 ? "" : "s"}
            </span>
          </div>
        </div>

        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>#</th>
                <th>Frame</th>
                <th>Damage Class</th>
                <th>Location (X, Y)</th>
                <th>Bounding Box Size</th>
                <th>Estimated Length</th>
                <th>Area</th>
              </tr>
            </thead>
            <tbody>
              {!filteredDets.length ? (
                <tr>
                  <td colSpan={7} className="text-center text-slate-500 py-6">
                    No matching detections logged.
                  </td>
                </tr>
              ) : (
                filteredDets.slice(0, 300).map((d, i) => (
                  <tr key={d.id || i}>
                    <td>{i + 1}</td>
                    <td>{d.frame_idx}</td>
                    <td>
                      <span
                        className={`badge ${damagePillClass(d.damage_type)}`}
                      >
                        {titleCase(d.damage_type)}
                      </span>
                    </td>
                    <td className="font-mono text-xs text-slate-600">
                      ({d.bbox_x}, {d.bbox_y})
                    </td>
                    <td className="font-semibold">{d.size_display}</td>
                    <td className="font-semibold">{d.length_display}</td>
                    <td>{d.area_display}</td>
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
