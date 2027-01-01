import { useCallback, useEffect, useMemo, useState } from "react";
import { BarChart3, ExternalLink, MapPin, RefreshCw } from "lucide-react";
import { severityBadgeClass, statusBadgeClass } from "../utils/ui.js";

function pinColor(severity) {
  switch ((severity || "").toLowerCase()) {
    case "critical":
      return "#b91c1c";
    case "high":
      return "#ea580c";
    case "moderate":
      return "#d97706";
    default:
      return "#16a34a";
  }
}

export default function MapAnalyticsTab({ onOpenInspection }) {
  const [points, setPoints] = useState([]);
  const [analytics, setAnalytics] = useState(null);
  const [sevFilter, setSevFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [areaFilter, setAreaFilter] = useState("");
  const [selectedPoint, setSelectedPoint] = useState(null);

  const loadAll = useCallback(async () => {
    const q = new URLSearchParams();
    if (sevFilter) q.set("severity", sevFilter);
    if (typeFilter) q.set("damage_type", typeFilter);
    if (areaFilter.trim()) q.set("area", areaFilter.trim());
    try {
      const [mR, aR] = await Promise.all([
        fetch(`/api/map/damages?${q.toString()}`),
        fetch("/api/analytics"),
      ]);
      if (mR.ok) {
        const md = await mR.json();
        setPoints(md.points || []);
      }
      if (aR.ok) {
        setAnalytics(await aR.json());
      }
    } catch (_) {}
  }, [sevFilter, typeFilter, areaFilter]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const geoPoints = useMemo(
    () => points.filter((p) => p.latitude != null && p.longitude != null),
    [points]
  );

  // Project lat/lon onto SVG viewport
  const projected = useMemo(() => {
    if (!geoPoints.length) return [];
    const lats = geoPoints.map((p) => p.latitude);
    const lons = geoPoints.map((p) => p.longitude);
    const minLat = Math.min(...lats);
    const maxLat = Math.max(...lats);
    const minLon = Math.min(...lons);
    const maxLon = Math.max(...lons);
    const latSpan = maxLat - minLat || 0.02;
    const lonSpan = maxLon - minLon || 0.02;

    return geoPoints.map((p) => ({
      ...p,
      cx: 12 + ((p.longitude - minLon) / lonSpan) * 76,
      cy: 86 - ((p.latitude - minLat) / latSpan) * 72,
    }));
  }, [geoPoints]);

  const sevEntries = Object.entries(analytics?.by_severity || {});
  const areaEntries = Object.entries(analytics?.by_area || {}).slice(0, 8);
  const maxAreaCount = Math.max(1, ...areaEntries.map(([, v]) => v));

  return (
    <div className="flex flex-col gap-4 sm:gap-5">
      <div className="card space-y-3.5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <MapPin className="w-5 h-5 text-navy" />
              <h2 className="section-title mb-0">Road Damage GPS Map &amp; Spatial Filter</h2>
            </div>
            <p className="text-xs text-slate-500">
              {geoPoints.length} geo-tagged inspection(s) of {points.length} matching records. Click any pin for details or open in OpenStreetMap.
            </p>
          </div>
          <button type="button" className="btn btn-sm btn-outline" onClick={loadAll}>
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          <select className="input py-1.5 text-xs" value={sevFilter} onChange={(e) => setSevFilter(e.target.value)}>
            <option value="">All Severities</option>
            <option value="Critical">Critical</option>
            <option value="High">High</option>
            <option value="Moderate">Moderate</option>
            <option value="Low">Low</option>
          </select>
          <select className="input py-1.5 text-xs" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
            <option value="">All Damage Types</option>
            <option value="pothole">Pothole</option>
            <option value="longitudinal">Longitudinal Crack</option>
            <option value="transverse">Transverse Crack</option>
            <option value="alligator">Alligator Crack</option>
          </select>
          <input
            type="text"
            className="input py-1.5 text-xs"
            placeholder="Filter by area / district / road..."
            value={areaFilter}
            onChange={(e) => setAreaFilter(e.target.value)}
          />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-8 rounded-xl border border-slate-200 bg-slate-50 overflow-hidden relative min-h-[290px]">
            {projected.length ? (
              <svg viewBox="0 0 100 100" className="w-full h-[300px] sm:h-[340px]">
                {/* Subtle coordinate grid */}
                {[20, 40, 60, 80].map((v) => (
                  <g key={v}>
                    <line x1={v} y1={4} x2={v} y2={96} stroke="#e2e8f0" strokeWidth="0.3" />
                    <line x1={4} y1={v} x2={96} y2={v} stroke="#e2e8f0" strokeWidth="0.3" />
                  </g>
                ))}
                {projected.map((p) => {
                  const active = selectedPoint?.id === p.id;
                  return (
                    <g
                      key={p.id}
                      className="cursor-pointer"
                      onClick={() => setSelectedPoint(p)}
                    >
                      {active && (
                        <circle cx={p.cx} cy={p.cy} r={4.5} fill={pinColor(p.severity)} opacity="0.25" />
                      )}
                      <circle
                        cx={p.cx}
                        cy={p.cy}
                        r={active ? 2.8 : 2.1}
                        fill={pinColor(p.severity)}
                        stroke="#ffffff"
                        strokeWidth="0.6"
                      />
                      <text
                        x={p.cx}
                        y={p.cy - 3.2}
                        fontSize="2.4"
                        textAnchor="middle"
                        fill="#0f172a"
                        fontWeight="600"
                      >
                        {(p.road_name || "").slice(0, 14)}
                      </text>
                    </g>
                  );
                })}
              </svg>
            ) : (
              <div className="h-[300px] flex items-center justify-center text-xs text-slate-500 p-4 text-center">
                No GPS-tagged inspections match the current filters. Add GPS coordinates when uploading road media.
              </div>
            )}
            <div className="flex flex-wrap gap-3 px-3 py-2 bg-white border-t border-slate-200 text-[11px] text-slate-600">
              {[
                { label: "Critical", color: "bg-red-700" },
                { label: "High", color: "bg-orange-600" },
                { label: "Moderate", color: "bg-amber-600" },
                { label: "Low", color: "bg-emerald-600" },
              ].map((l) => (
                <span key={l.label} className="inline-flex items-center gap-1.5">
                  <span className={`w-2.5 h-2.5 rounded-full ${l.color}`} />
                  {l.label}
                </span>
              ))}
            </div>
          </div>

          <div className="lg:col-span-4 rounded-xl border border-slate-200 bg-white p-3.5 space-y-2.5">
            <h3 className="text-sm font-bold text-navy-dark">Selected Location</h3>
            {selectedPoint ? (
              <div className="text-xs space-y-2">
                <div>
                  <strong className="text-sm text-slate-900">{selectedPoint.road_name}</strong>
                  <div className="text-slate-500">
                    {selectedPoint.location || `${selectedPoint.latitude}, ${selectedPoint.longitude}`}
                  </div>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <span className={`badge ${severityBadgeClass(selectedPoint.severity)}`}>
                    {selectedPoint.severity}
                  </span>
                  <span className={`badge ${statusBadgeClass(selectedPoint.authority_status)}`}>
                    {selectedPoint.authority_status}
                  </span>
                </div>
                <div className="text-slate-700">
                  PH: <strong>{selectedPoint.pothole_count}</strong> &bull; LC:{" "}
                  <strong>{selectedPoint.longitudinal_count}</strong> &bull; TC:{" "}
                  <strong>{selectedPoint.transverse_count}</strong> &bull; AC:{" "}
                  <strong>{selectedPoint.alligator_count}</strong>
                </div>
                <div className="flex flex-wrap gap-2 pt-1">
                  <button
                    type="button"
                    className="btn btn-sm btn-primary"
                    onClick={() => onOpenInspection(selectedPoint.id)}
                  >
                    Open Report
                  </button>
                  {selectedPoint.latitude != null && selectedPoint.longitude != null && (
                    <a
                      href={`https://www.openstreetmap.org/?mlat=${selectedPoint.latitude}&mlon=${selectedPoint.longitude}#map=16/${selectedPoint.latitude}/${selectedPoint.longitude}`}
                      target="_blank"
                      rel="noreferrer"
                      className="btn btn-sm btn-outline"
                    >
                      OpenStreetMap <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>
              </div>
            ) : (
              <p className="text-xs text-slate-500">
                Click a marker on the map or a row in the table below to inspect GPS damage details.
              </p>
            )}
          </div>
        </div>
      </div>

      {/* Real DB-Backed Analytics */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 sm:gap-5">
        <div className="card space-y-3">
          <div className="flex items-center gap-2">
            <BarChart3 className="w-5 h-5 text-navy" />
            <h2 className="section-title mb-0">Severity &amp; Area Breakdown</h2>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            {sevEntries.length ? (
              sevEntries.map(([k, v]) => (
                <div key={k} className="rounded-lg bg-slate-50 border border-slate-200 p-2.5 text-center">
                  <div className="text-xl font-extrabold text-slate-900">{v}</div>
                  <div className="text-[11px] font-semibold text-slate-600">{k}</div>
                </div>
              ))
            ) : (
              <p className="text-xs text-slate-500 col-span-4">No inspection data yet.</p>
            )}
          </div>
          <div className="space-y-2 pt-2">
            <div className="text-xs font-bold text-slate-600">Top Areas / Roads</div>
            {areaEntries.map(([area, count]) => (
              <div key={area} className="space-y-0.5">
                <div className="flex justify-between text-xs">
                  <span className="truncate pr-2 text-slate-700">{area}</span>
                  <span className="font-bold text-slate-900">{count}</span>
                </div>
                <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                  <div
                    className="h-full bg-navy rounded-full"
                    style={{ width: `${(count / maxAreaCount) * 100}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="card space-y-3">
          <h2 className="section-title mb-0">AI Pipeline &amp; Maintenance Statistics</h2>
          <div className="grid grid-cols-2 gap-2.5 text-xs">
            <div className="rounded-lg bg-slate-50 border border-slate-200 p-3">
              <div className="text-slate-500">Avg Inference Time</div>
              <div className="text-lg font-extrabold text-slate-900 mt-0.5">
                {analytics?.avg_inference_ms || 0} ms
              </div>
            </div>
            <div className="rounded-lg bg-slate-50 border border-slate-200 p-3">
              <div className="text-slate-500">Peak Inference Time</div>
              <div className="text-lg font-extrabold text-slate-900 mt-0.5">
                {analytics?.max_inference_ms || 0} ms
              </div>
            </div>
            <div className="rounded-lg bg-slate-50 border border-slate-200 p-3">
              <div className="text-slate-500">Total Work Orders</div>
              <div className="text-lg font-extrabold text-slate-900 mt-0.5">
                {analytics?.total_work_orders || 0}
              </div>
            </div>
            <div className="rounded-lg bg-slate-50 border border-slate-200 p-3">
              <div className="text-slate-500">Overdue Repairs</div>
              <div className="text-lg font-extrabold text-red-700 mt-0.5">
                {analytics?.overdue_work_orders || 0}
              </div>
            </div>
          </div>
          {analytics?.ai_models && (
            <div className="rounded-lg bg-blue-50 border border-blue-200 p-3 text-xs text-slate-700 space-y-1">
              <div><strong>Segmentation:</strong> {analytics.ai_models.semantic_segmentation}</div>
              <div><strong>Detection:</strong> {analytics.ai_models.object_detection}</div>
            </div>
          )}
          <div className="grid grid-cols-4 gap-2 text-center text-xs">
            {[
              { label: "Potholes", val: analytics?.damage_totals?.pothole || 0, cls: "border-t-[#d21e1e]" },
              { label: "Long.", val: analytics?.damage_totals?.longitudinal || 0, cls: "border-t-[#f08214]" },
              { label: "Trans.", val: analytics?.damage_totals?.transverse || 0, cls: "border-t-[#19afeb]" },
              { label: "Allig.", val: analytics?.damage_totals?.alligator || 0, cls: "border-t-[#65a30d]" },
            ].map((d) => (
              <div key={d.label} className={`rounded-lg border border-slate-200 border-t-4 ${d.cls} py-2`}>
                <div className="font-extrabold text-base text-slate-900">{d.val}</div>
                <div className="text-[10px] text-slate-600">{d.label}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
