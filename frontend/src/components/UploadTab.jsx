import { useRef, useState } from "react";
import { Camera, MapPin, UploadCloud } from "lucide-react";
import { formatFileSize } from "../utils/ui.js";

export default function UploadTab({ user, samples, onStarted, onToast }) {
  const fileRef = useRef(null);
  const cameraRef = useRef(null);
  const [selectedFile, setSelectedFile] = useState(null);
  const [dragOver, setDragOver] = useState(false);
  const [roadName, setRoadName] = useState("");
  const [district, setDistrict] = useState(user?.district || "");
  const [mandal, setMandal] = useState(user?.mandal || "");
  const [village, setVillage] = useState(user?.village || "");
  const [location, setLocation] = useState("");
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [damageCategory, setDamageCategory] = useState("");
  const [pxPerM, setPxPerM] = useState("");
  const [frameStep, setFrameStep] = useState("5");
  const [notes, setNotes] = useState("");
  const [uploading, setUploading] = useState(false);
  const [gpsLoading, setGpsLoading] = useState(false);

  function pickFile(file) {
    if (file) setSelectedFile(file);
  }

  function handleUseGps() {
    if (!navigator.geolocation) {
      onToast("Geolocation is not supported by your browser.");
      return;
    }
    setGpsLoading(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const lat = pos.coords.latitude.toFixed(6);
        const lon = pos.coords.longitude.toFixed(6);
        setLatitude(lat);
        setLongitude(lon);
        setLocation(`${lat}, ${lon}`);
        setGpsLoading(false);
        onToast("GPS location captured.");
      },
      (err) => {
        setGpsLoading(false);
        onToast(`GPS error: ${err.message}`);
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  }

  async function handleSubmit(e) {
    e.preventDefault();
    if (!selectedFile) {
      onToast("Please choose an image or video file first.");
      return;
    }
    const fd = new FormData();
    fd.append("file", selectedFile);
    fd.append("road_name", roadName.trim());
    fd.append("district", district.trim());
    fd.append("mandal", mandal.trim());
    fd.append("village", village.trim());
    fd.append("location", location.trim());
    fd.append("latitude", latitude.trim());
    fd.append("longitude", longitude.trim());
    fd.append("damage_category", damageCategory);
    fd.append("px_per_m", pxPerM.trim());
    fd.append("frame_step", frameStep);
    fd.append("notes", notes.trim());

    setUploading(true);
    try {
      const r = await fetch("/api/upload", { method: "POST", body: fd });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Upload failed");
      onToast(
        data.complaint_id
          ? `Complaint ${data.complaint_id} submitted — AI pipeline started!`
          : "Upload complete — AI pipeline started!"
      );
      onStarted(data.id);
    } catch (err) {
      onToast(`Upload error: ${err.message}`);
    } finally {
      setUploading(false);
    }
  }

  async function handleRunSample(name) {
    const pxRaw = pxPerM.trim();
    const stepVal = Number(frameStep || 15);
    onToast(`Starting pipeline on ${name}...`);
    try {
      const r = await fetch("/api/use-sample", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name,
          road_name: roadName.trim() || `Sample: ${name}`,
          location: location.trim() || "Workspace Sample",
          notes: notes.trim(),
          px_per_m: pxRaw ? Number(pxRaw) : null,
          frame_step: stepVal,
        }),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Failed to start sample");
      onStarted(data.id);
    } catch (err) {
      onToast(`Error: ${err.message}`);
    }
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 sm:gap-5">
      <div className="card lg:col-span-7">
        <h2 className="section-title">
          {user?.role === "user" ? "Report Road Damage (Complaint Upload)" : "Upload Drone Image or Video"}
        </h2>
        <p className="text-xs sm:text-sm text-slate-500 mb-3">
          Supports JPG, PNG, BMP, WEBP, MP4, AVI, MOV, MKV, and WEBM (up to 500 MB).
        </p>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div
            onClick={() => fileRef.current?.click()}
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(false);
              if (e.dataTransfer.files?.[0]) pickFile(e.dataTransfer.files[0]);
            }}
            className={`border-2 border-dashed rounded-xl px-4 py-7 text-center cursor-pointer transition ${
              dragOver
                ? "border-blue-500 bg-blue-50"
                : selectedFile
                ? "border-emerald-400 bg-emerald-50/40"
                : "border-slate-300 bg-slate-50 hover:border-blue-400 hover:bg-blue-50/40"
            }`}
          >
            <input
              ref={fileRef}
              type="file"
              accept="image/*,video/*"
              className="hidden"
              onChange={(e) => pickFile(e.target.files?.[0])}
            />
            <input
              ref={cameraRef}
              type="file"
              accept="image/*"
              capture="environment"
              className="hidden"
              onChange={(e) => pickFile(e.target.files?.[0])}
            />
            <UploadCloud className="w-9 h-9 mx-auto mb-2 text-navy/80" />
            <p className="text-sm font-semibold text-slate-800 break-all">
              {selectedFile
                ? selectedFile.name
                : "Drag & drop road/drone image or video here"}
            </p>
            <p className="text-xs text-slate-500 mt-1">
              {selectedFile
                ? `${selectedFile.type || "media"} • ${formatFileSize(
                    selectedFile.size
                  )} — ready to upload`
                : "or tap/click to browse files from your device"}
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => cameraRef.current?.click()}
              className="btn btn-sm btn-outline"
            >
              <Camera className="w-3.5 h-3.5" /> Capture with Camera
            </button>
            <button
              type="button"
              onClick={handleUseGps}
              disabled={gpsLoading}
              className="btn btn-sm btn-outline"
            >
              <MapPin className="w-3.5 h-3.5" /> {gpsLoading ? "Getting GPS..." : "Use My GPS Location"}
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
            <div>
              <label className="label" htmlFor="roadName">Road / Segment Name</label>
              <input
                id="roadName"
                type="text"
                className="input"
                placeholder="e.g., NH-65 Suryapet Road"
                value={roadName}
                onChange={(e) => setRoadName(e.target.value)}
              />
            </div>
            <div>
              <label className="label" htmlFor="damageCat">Damage Category (optional)</label>
              <select
                id="damageCat"
                className="input"
                value={damageCategory}
                onChange={(e) => setDamageCategory(e.target.value)}
              >
                <option value="">Auto-detect via AI</option>
                <option value="Pothole">Pothole</option>
                <option value="Longitudinal Crack">Longitudinal Crack</option>
                <option value="Transverse Crack">Transverse Crack</option>
                <option value="Alligator Crack">Alligator Crack</option>
              </select>
            </div>
            <div>
              <label className="label" htmlFor="district">District</label>
              <input
                id="district"
                type="text"
                className="input"
                placeholder="e.g., Suryapet"
                value={district}
                onChange={(e) => setDistrict(e.target.value)}
              />
            </div>
            <div>
              <label className="label" htmlFor="mandal">Mandal</label>
              <input
                id="mandal"
                type="text"
                className="input"
                placeholder="e.g., Suryapet"
                value={mandal}
                onChange={(e) => setMandal(e.target.value)}
              />
            </div>
            <div>
              <label className="label" htmlFor="village">Village / Locality</label>
              <input
                id="village"
                type="text"
                className="input"
                placeholder="Optional village or ward"
                value={village}
                onChange={(e) => setVillage(e.target.value)}
              />
            </div>
            <div>
              <label className="label" htmlFor="location">Location / GPS String</label>
              <input
                id="location"
                type="text"
                className="input"
                placeholder="e.g., 17.3850, 78.4867"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
              />
            </div>
            <div>
              <label className="label" htmlFor="lat">Latitude (optional)</label>
              <input
                id="lat"
                type="text"
                className="input"
                placeholder="17.3850"
                value={latitude}
                onChange={(e) => setLatitude(e.target.value)}
              />
            </div>
            <div>
              <label className="label" htmlFor="lon">Longitude (optional)</label>
              <input
                id="lon"
                type="text"
                className="input"
                placeholder="78.4867"
                value={longitude}
                onChange={(e) => setLongitude(e.target.value)}
              />
            </div>
            <div>
              <label className="label" htmlFor="pxPerM">Calibration (px/m, optional)</label>
              <input
                id="pxPerM"
                type="number"
                min="0.1"
                step="0.1"
                className="input"
                placeholder="Leave blank for px units"
                value={pxPerM}
                onChange={(e) => setPxPerM(e.target.value)}
              />
            </div>
            <div>
              <label className="label" htmlFor="frameStep">Video Frame Step</label>
              <select
                id="frameStep"
                className="input"
                value={frameStep}
                onChange={(e) => setFrameStep(e.target.value)}
              >
                <option value="1">Every 1 frame (Highest detail)</option>
                <option value="5">Every 5 frames (Balanced — Recommended)</option>
                <option value="10">Every 10 frames (Fast)</option>
                <option value="15">Every 15 frames (Very Fast)</option>
              </select>
            </div>
          </div>

          <div>
            <label className="label" htmlFor="notes">Description / Inspection Notes</label>
            <textarea
              id="notes"
              rows={2}
              className="input"
              placeholder="Describe the road hazard, landmarks, weather, or drone altitude..."
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
          </div>

          <button type="submit" className="btn btn-primary btn-lg" disabled={uploading}>
            {uploading
              ? "Uploading..."
              : user?.role === "user"
              ? "Submit Complaint & Run AI Detection"
              : "Start AI Detection Pipeline"}
          </button>
        </form>
      </div>

      <div className="lg:col-span-5 flex flex-col gap-4 sm:gap-5">
        <div className="card">
          <h2 className="section-title">Quick Test — Workspace Samples</h2>
          <p className="text-xs sm:text-sm text-slate-500 mb-3">
            Run the complete pipeline directly on existing videos inside your project folder.
          </p>
          <div className="space-y-2">
            {!samples?.length ? (
              <p className="text-xs text-slate-500">No sample media found in workspace root.</p>
            ) : (
              samples.map((s) => (
                <div
                  key={s.name}
                  className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5"
                >
                  <div className="min-w-0">
                    <strong className="block text-sm text-slate-800 truncate">{s.name}</strong>
                    <small className="text-xs text-slate-500">
                      {s.type.toUpperCase()} &bull; {s.size_mb} MB
                    </small>
                  </div>
                  <button
                    type="button"
                    className="btn btn-sm btn-primary shrink-0"
                    onClick={() => handleRunSample(s.name)}
                  >
                    Run Sample
                  </button>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="card">
          <h2 className="section-title">Backend AI Modules Connected</h2>
          <ul className="space-y-2 text-xs sm:text-[13px] text-slate-700 mt-2">
            {[
              { color: "bg-blue-500", title: "Preprocessing:", text: "Resize (max 1280px), normalize, CLAHE contrast enhancement" },
              { color: "bg-blue-600", title: "CNN Feature Extraction:", text: "LRASPP-MobileNetV3-Large semantic scene features (384px)" },
              { color: "bg-amber-500", title: "Detection & Localization:", text: "YOLOv8n-seg (448px) + Road-Distress Localizer" },
              { color: "bg-red-500", title: "Damage Classification:", text: "Pothole, Longitudinal, Transverse & Alligator Cracks with sizing" },
              { color: "bg-emerald-500", title: "Storage & Export:", text: "SQLite (data/road_damage.db), PDF & CSV report generator" },
            ].map((item) => (
              <li key={item.title} className="flex items-start gap-2">
                <span className={`w-2 h-2 rounded-full mt-1.5 shrink-0 ${item.color}`} />
                <span>
                  <strong>{item.title}</strong> {item.text}
                </span>
              </li>
            ))}
          </ul>
          <p className="text-[11px] text-slate-500 mt-3 leading-relaxed">
            Without <code className="bg-slate-100 px-1 rounded">px/m</code> calibration, measurements are reported truthfully in exact pixels (<code className="bg-slate-100 px-1 rounded">px</code> / <code className="bg-slate-100 px-1 rounded">px²</code>).
          </p>
        </div>
      </div>
    </div>
  );
}
