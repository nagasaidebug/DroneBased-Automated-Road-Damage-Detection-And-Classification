(() => {
  const $ = (id) => document.getElementById(id);

  let activeInspectionId = null;
  let activeInspection = null;
  let pollTimer = null;
  let kfTimer = null;
  let kfIndex = 0;
  let selectedFile = null;
  let allInspections = [];
  let currentUser = null;

  const DEMO_ACCOUNTS = {
    user: { email: "user@roaddamage.local", pass: "User@123" },
    official: { email: "official@roaddamage.local", pass: "Official@123" },
    admin: { email: "admin@roaddamage.local", pass: "Admin@123" },
  };

  function applyRoleUI(user) {
    currentUser = user;
    if (!user) {
      $("appShell").style.display = "none";
      $("authGate").style.display = "flex";
      return;
    }
    $("authGate").style.display = "none";
    $("appShell").style.display = "block";
    $("curUserName").textContent = user.name;
    const rp = $("curUserRole");
    rp.textContent = user.role === "official" && user.area_keyword
      ? `OFFICIAL • ${user.area_keyword}`
      : user.role.toUpperCase();
    rp.className = `role-pill role-${user.role}`;

    // Adjust tab label per role
    $("tabBtnDatabase").textContent =
      user.role === "user" ? "My Complaints" :
      user.role === "official" ? "8. Area Inspections" :
      "8. Database History";

    // Reflect non-sensitive SMTP readiness badge for officials (admins fetch full config)
    if (user.role === "official") {
      const badge = $("smtpReadyBadge");
      if (user.smtp_configured) {
        badge.className = "badge badge-completed";
        badge.textContent = "Email Service Ready";
      } else {
        badge.className = "badge badge-neutral";
        badge.textContent = "SMTP Pending (Admin Setup)";
      }
    }

    // Toggle role-restricted elements
    document.querySelectorAll("[data-roles]").forEach((el) => {
      const allowed = el.dataset.roles.split(",").map((s) => s.trim());
      el.style.display = allowed.includes(user.role) ? "" : "none";
    });

    // If current active tab is disallowed, return to Upload
    const activeTab = document.querySelector(".tab.active");
    if (activeTab && activeTab.style.display === "none") {
      switchTab("upload");
    }

    loadStats();
    loadSamples();
    if (user.role === "admin") loadAdminConsole();
  }

  async function checkSession() {
    try {
      const r = await fetch("/api/auth/me");
      if (!r.ok) { applyRoleUI(null); return; }
      const data = await r.json();
      applyRoleUI(data.user);
    } catch (_) {
      applyRoleUI(null);
    }
  }

  // Auth gate mode switch
  $("modeLoginBtn").addEventListener("click", () => {
    $("modeLoginBtn").classList.add("active");
    $("modeRegBtn").classList.remove("active");
    $("loginForm").style.display = "block";
    $("registerForm").style.display = "none";
  });
  $("modeRegBtn").addEventListener("click", () => {
    $("modeRegBtn").classList.add("active");
    $("modeLoginBtn").classList.remove("active");
    $("loginForm").style.display = "none";
    $("registerForm").style.display = "block";
  });

  document.querySelectorAll("button[data-demo]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const d = DEMO_ACCOUNTS[btn.dataset.demo];
      if (!d) return;
      $("loginEmail").value = d.email;
      $("loginPass").value = d.pass;
    });
  });

  $("loginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errEl = $("loginError");
    errEl.style.display = "none";
    $("btnLoginSubmit").disabled = true;
    try {
      const r = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: $("loginEmail").value.trim(),
          password: $("loginPass").value,
        }),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Sign in failed");
      $("loginPass").value = "";
      applyRoleUI(data.user);
      toast(`Welcome, ${data.user.name} (${data.user.role.toUpperCase()})!`);
    } catch (err) {
      errEl.textContent = err.message;
      errEl.style.display = "block";
    } finally {
      $("btnLoginSubmit").disabled = false;
    }
  });

  $("registerForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errEl = $("regError");
    errEl.style.display = "none";
    $("btnRegSubmit").disabled = true;
    try {
      const r = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: $("regName").value.trim(),
          email: $("regEmail").value.trim(),
          password: $("regPass").value,
        }),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Registration failed");
      $("registerForm").reset();
      applyRoleUI(data.user);
      toast(`Account created! Signed in as ${data.user.name}.`);
    } catch (err) {
      errEl.textContent = err.message;
      errEl.style.display = "block";
    } finally {
      $("btnRegSubmit").disabled = false;
    }
  });

  $("btnLogout").addEventListener("click", async () => {
    clearInterval(pollTimer);
    stopKeyframePlay();
    await fetch("/api/auth/logout", { method: "POST" });
    activeInspectionId = null;
    activeInspection = null;
    allInspections = [];
    $("resultsContent").style.display = "none";
    $("resultsEmpty").style.display = "block";
    updatePipelineUI(null);
    applyRoleUI(null);
    toast("Signed out safely.");
  });

  function toast(msg) {
    const el = $("toast");
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(toast._t);
    toast._t = setTimeout(() => el.classList.remove("show"), 3200);
  }

  function esc(str) {
    return String(str ?? "").replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[c]));
  }

  function slug(str) {
    return String(str ?? "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  }

  function switchTab(name) {
    document.querySelectorAll(".tab").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === name);
    });
    document.querySelectorAll(".tab-panel").forEach((p) => {
      p.classList.toggle("active", p.id === `tab-${name}`);
    });
    if (name === "database") loadHistory();
    if (name === "authority") loadAuthorityPanel();
    if (name === "admin") loadAdminConsole();
  }

  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  // ── PIPELINE STEPPER ──
  function updatePipelineUI(rec) {
    const badge = $("pipelineStatusBadge");
    const bar = $("progressBar");
    const msg = $("progressMsg");
    const steps = document.querySelectorAll("#pipelineSteps .pstep");

    if (!rec) {
      badge.className = "badge badge-neutral";
      badge.textContent = "Idle — Ready for Upload";
      bar.style.width = "0%";
      msg.textContent = "Upload a drone image or video (or run a workspace sample) to start the pipeline.";
      steps.forEach((el) => el.classList.remove("done", "active"));
      return;
    }

    const cur = Number(rec.current_step || 0);
    const st = rec.status || "queued";
    bar.style.width = `${Math.round(Math.max(0, Math.min(1, rec.progress || 0)) * 100)}%`;
    msg.textContent = rec.message || "";

    steps.forEach((el) => {
      const n = Number(el.dataset.step);
      el.classList.remove("done", "active");
      if (st === "completed") {
        el.classList.add("done");
      } else if (n < cur) {
        el.classList.add("done");
      } else if (n === cur && st !== "failed") {
        el.classList.add("active");
      }
    });

    if (st === "completed") {
      badge.className = "badge badge-completed";
      badge.textContent = "Completed — All 10 Steps Ready";
    } else if (st === "failed") {
      badge.className = "badge badge-failed";
      badge.textContent = "Failed";
    } else {
      badge.className = "badge badge-processing";
      badge.textContent = `Processing — Step ${cur}/10`;
    }
  }

  // ── STATS & SAMPLES ──
  async function loadStats() {
    try {
      const r = await fetch("/api/stats");
      const s = await r.json();
      $("kpiTotal").textContent = s.total_inspections || 0;
      $("kpiPotholes").textContent = s.total_potholes || 0;
      $("kpiCracks").textContent =
        (s.total_longitudinal || 0) + (s.total_transverse || 0) + (s.total_alligator || 0);
      $("kpiDispatched").textContent = s.dispatched_count || 0;
    } catch (_) {}
  }

  async function loadSamples() {
    const box = $("samplesList");
    try {
      const r = await fetch("/api/samples");
      const data = await r.json();
      const samples = data.samples || [];
      if (!samples.length) {
        box.innerHTML = `<p class="muted">No sample media found in workspace root.</p>`;
        return;
      }
      box.innerHTML = samples.map((s) => `
        <div class="sample-item">
          <div>
            <strong>${esc(s.name)}</strong>
            <small>${esc(s.type.toUpperCase())} &bull; ${s.size_mb} MB</small>
          </div>
          <button type="button" class="btn btn-sm btn-primary" data-sample="${esc(s.name)}">
            Run Sample
          </button>
        </div>
      `).join("");
      box.querySelectorAll("button[data-sample]").forEach((btn) => {
        btn.addEventListener("click", () => runSample(btn.dataset.sample));
      });
    } catch (e) {
      box.innerHTML = `<p class="muted">Unable to load samples.</p>`;
    }
  }

  async function runSample(name) {
    const pxRaw = $("pxPerM").value.trim();
    const stepVal = Number($("frameStep").value || 15);
    toast(`Starting pipeline on ${name}...`);
    try {
      const r = await fetch("/api/use-sample", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name,
          road_name: $("roadName").value.trim() || `Sample: ${name}`,
          location: $("location").value.trim() || "Workspace Sample",
          notes: $("notes").value.trim(),
          px_per_m: pxRaw ? Number(pxRaw) : null,
          frame_step: stepVal,
        }),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Failed to start sample");
      startPolling(data.id);
    } catch (e) {
      toast(`Error: ${e.message}`);
    }
  }

  // ── DRAG & DROP UPLOAD ──
  const dropzone = $("dropzone");
  const fileInput = $("fileInput");

  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      setSelectedFile(e.dataTransfer.files[0]);
    }
  });
  fileInput.addEventListener("change", () => {
    if (fileInput.files && fileInput.files[0]) setSelectedFile(fileInput.files[0]);
  });

  function setSelectedFile(file) {
    selectedFile = file;
    const mb = (file.size / 1048576).toFixed(2);
    $("dzTitle").textContent = file.name;
    $("dzSub").textContent = `${file.type || "media"} • ${mb} MB — ready to upload`;
  }

  $("uploadForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!selectedFile) {
      toast("Please choose an image or video file first.");
      return;
    }
    const fd = new FormData();
    fd.append("file", selectedFile);
    fd.append("road_name", $("roadName").value.trim());
    fd.append("location", $("location").value.trim());
    fd.append("px_per_m", $("pxPerM").value.trim());
    fd.append("frame_step", $("frameStep").value);
    fd.append("notes", $("notes").value.trim());

    $("submitBtn").disabled = true;
    $("submitBtn").textContent = "Uploading...";
    try {
      const r = await fetch("/api/upload", { method: "POST", body: fd });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Upload failed");
      toast("Upload complete — AI pipeline started!");
      startPolling(data.id);
    } catch (err) {
      toast(`Upload error: ${err.message}`);
    } finally {
      $("submitBtn").disabled = false;
      $("submitBtn").textContent = "Start AI Detection Pipeline";
    }
  });

  // ── POLLING ──
  function startPolling(id) {
    activeInspectionId = id;
    stopKeyframePlay();
    clearInterval(pollTimer);
    pollOnce(id, true);
    pollTimer = setInterval(() => pollOnce(id, false), 1100);
  }

  async function pollOnce(id, switchOnDone) {
    try {
      const r = await fetch(`/api/inspections/${id}`);
      if (!r.ok) return;
      const rec = await r.json();
      activeInspection = rec;
      updatePipelineUI(rec);
      if (rec.status === "completed") {
        clearInterval(pollTimer);
        loadStats();
        renderResults(rec);
        switchTab("results");
        toast("Inspection complete! PDF & CSV reports generated.");
      } else if (rec.status === "failed") {
        clearInterval(pollTimer);
        toast(`Pipeline failed: ${rec.error || rec.message}`);
      }
    } catch (_) {}
  }

  // ── RESULTS RENDERING ──
  function renderResults(rec) {
    activeInspection = rec;
    activeInspectionId = rec.id;
    $("resultsEmpty").style.display = "none";
    $("resultsContent").style.display = "flex";
    $("resultsContent").style.flexDirection = "column";
    $("resultsContent").style.gap = "18px";

    const unitText = rec.px_per_m ? `Calibrated: ${rec.px_per_m} px/m` : "Units: px / px²";
    $("resTitle").textContent = `${rec.road_name || rec.filename}`;
    $("resMeta").textContent =
      `${rec.filename} • ${rec.width}x${rec.height} • ${rec.processed_frames}/${rec.total_frames} frames • ` +
      `${rec.is_drone ? "Drone Top-Down" : "Ground-Level"} • ${unitText} • ${rec.device || "CPU"}`;

    const sev = rec.severity || "Low";
    $("resSeverity").className = `badge badge-${slug(sev)}`;
    $("resSeverity").textContent = `Severity: ${sev}`;

    $("cntPothole").textContent = rec.pothole_count || 0;
    $("cntLong").textContent = rec.longitudinal_count || 0;
    $("cntTrans").textContent = rec.transverse_count || 0;
    $("cntAllig").textContent = rec.alligator_count || 0;

    $("btnPdf").href = `/api/media/${rec.id}/pdf`;
    $("btnCsv").href = `/api/media/${rec.id}/csv`;
    const btnVid = $("btnVideo");
    if (rec.media_type === "video") {
      btnVid.style.display = "inline-flex";
      btnVid.href = `/api/media/${rec.id}/video`;
    } else {
      btnVid.style.display = "none";
    }

    // Comparison slider
    $("imgOrig").src = `/api/media/${rec.id}/original?t=${Date.now()}`;
    $("imgAnn").src = `/api/media/${rec.id}/annotated?t=${Date.now()}`;
    setComparePct(50);

    // Keyframe timeline
    const kfs = rec.keyframes || [];
    const slider = $("kfSlider");
    const thumbs = $("kfThumbs");
    stopKeyframePlay();
    kfIndex = 0;

    if (kfs.length > 0) {
      slider.min = 0;
      slider.max = kfs.length - 1;
      slider.value = 0;
      $("timelineControls").style.display = kfs.length > 1 ? "flex" : "none";
      slider.style.display = kfs.length > 1 ? "block" : "none";
      $("kfTitle").textContent = rec.media_type === "video"
        ? `Annotated Video Timeline (${kfs.length} keyframes)`
        : "Annotated Result Preview";

      thumbs.innerHTML = kfs.map((kf, i) => `
        <img src="/api/media/${rec.id}/keyframe/${esc(kf.file)}" data-i="${i}" title="Frame ${kf.frame_idx} (${kf.total} dets)" />
      `).join("");
      thumbs.querySelectorAll("img").forEach((im) => {
        im.addEventListener("click", () => showKeyframe(Number(im.dataset.i)));
      });
      showKeyframe(0);
    } else {
      $("kfMainImg").src = `/api/media/${rec.id}/annotated`;
      thumbs.innerHTML = "";
    }

    renderDetectionsTable();
  }

  function showKeyframe(i) {
    const kfs = (activeInspection && activeInspection.keyframes) || [];
    if (!kfs.length) return;
    kfIndex = (i + kfs.length) % kfs.length;
    const kf = kfs[kfIndex];
    $("kfMainImg").src = `/api/media/${activeInspection.id}/keyframe/${kf.file}`;
    $("kfSlider").value = kfIndex;
    const c = kf.counts || {};
    $("kfInfo").textContent =
      `Frame ${kf.frame_idx} | PH:${c.pothole || 0} LC:${c["longitudinal crack"] || 0} TC:${c["transverse crack"] || 0} AC:${c["alligator crack"] || 0}`;
    document.querySelectorAll("#kfThumbs img").forEach((im, idx) => {
      im.classList.toggle("active", idx === kfIndex);
    });
  }

  function stopKeyframePlay() {
    if (kfTimer) {
      clearInterval(kfTimer);
      kfTimer = null;
    }
    $("btnPlayKf").textContent = "Play";
  }

  $("btnPlayKf").addEventListener("click", () => {
    if (kfTimer) {
      stopKeyframePlay();
    } else {
      $("btnPlayKf").textContent = "Pause";
      kfTimer = setInterval(() => showKeyframe(kfIndex + 1), 650);
    }
  });
  $("btnPrevKf").addEventListener("click", () => { stopKeyframePlay(); showKeyframe(kfIndex - 1); });
  $("btnNextKf").addEventListener("click", () => { stopKeyframePlay(); showKeyframe(kfIndex + 1); });
  $("kfSlider").addEventListener("input", (e) => { stopKeyframePlay(); showKeyframe(Number(e.target.value)); });

  // Comparison slider
  function setComparePct(pct) {
    $("compareRange").value = pct;
    $("compareOverlay").style.clipPath = `inset(0 ${100 - pct}% 0 0)`;
    $("compareDivider").style.left = `${pct}%`;
  }
  $("compareRange").addEventListener("input", (e) => setComparePct(Number(e.target.value)));

  // Detections table
  $("detFilter").addEventListener("change", renderDetectionsTable);

  function renderDetectionsTable() {
    const tbody = $("detTableBody");
    const filter = $("detFilter").value;
    const dets = (activeInspection && activeInspection.detections) || [];
    const shown = filter === "all" ? dets : dets.filter((d) => d.damage_type === filter);
    $("detCountLabel").textContent = `${shown.length} detection${shown.length === 1 ? "" : "s"}`;

    if (!shown.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="muted" style="text-align:center;padding:18px;">No matching detections logged.</td></tr>`;
      return;
    }
    tbody.innerHTML = shown.slice(0, 300).map((d, i) => `
      <tr>
        <td>${i + 1}</td>
        <td>${d.frame_idx}</td>
        <td><span class="cls-pill cls-${slug(d.damage_type)}">${esc(d.damage_type.replace(/\b\w/g, (c) => c.toUpperCase()))}</span></td>
        <td>(${d.bbox_x}, ${d.bbox_y})</td>
        <td><strong>${esc(d.size_display)}</strong></td>
        <td><strong>${esc(d.length_display)}</strong></td>
        <td>${esc(d.area_display)}</td>
      </tr>
    `).join("");
  }

  // ── DATABASE HISTORY ──
  async function loadHistory() {
    const tbody = $("dbTableBody");
    try {
      const r = await fetch("/api/inspections");
      const data = await r.json();
      allInspections = data.inspections || [];
      if (!allInspections.length) {
        tbody.innerHTML = `<tr><td colspan="7" class="muted" style="text-align:center;padding:24px;">Database is empty. Upload an image or video to create the first inspection record.</td></tr>`;
        return;
      }
      tbody.innerHTML = allInspections.map((rec) => `
        <tr>
          <td><small>${esc(rec.created_at)}</small></td>
          <td>
            <strong>${esc(rec.road_name || rec.filename)}</strong><br/>
            <small class="muted">${esc(rec.filename)}</small>
          </td>
          <td>${esc(rec.media_type.toUpperCase())}</td>
          <td>
            <strong>${rec.pothole_count || 0}</strong> /
            ${rec.longitudinal_count || 0} /
            ${rec.transverse_count || 0} /
            ${rec.alligator_count || 0}
          </td>
          <td><span class="badge badge-${slug(rec.severity || "low")}">${esc(rec.severity || "Low")}</span></td>
          <td><span class="badge badge-${slug(rec.authority_status || "pending-review")}">${esc(rec.authority_status || "Pending Review")}</span></td>
          <td>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button class="btn btn-sm btn-primary" data-view="${esc(rec.id)}">View</button>
              ${rec.status === "completed" ? `<a class="btn btn-sm btn-outline" href="/api/media/${esc(rec.id)}/pdf" target="_blank">PDF</a>` : ""}
              ${currentUser && currentUser.role === "admin" ? `<button class="btn btn-sm btn-danger" data-del="${esc(rec.id)}">Delete</button>` : ""}
            </div>
          </td>
        </tr>
      `).join("");

      tbody.querySelectorAll("button[data-view]").forEach((btn) => {
        btn.addEventListener("click", () => openInspection(btn.dataset.view));
      });
      tbody.querySelectorAll("button[data-del]").forEach((btn) => {
        btn.addEventListener("click", () => deleteRecord(btn.dataset.del));
      });
    } catch (_) {
      tbody.innerHTML = `<tr><td colspan="7" class="muted">Failed to load database records.</td></tr>`;
    }
  }

  $("btnRefreshDb").addEventListener("click", () => { loadHistory(); loadStats(); });
  $("btnGoEmail").addEventListener("click", () => switchTab("authority"));

  async function openInspection(id) {
    try {
      const r = await fetch(`/api/inspections/${id}`);
      const rec = await r.json();
      if (!r.ok) throw new Error(rec.error || "Not found");
      updatePipelineUI(rec);
      if (rec.status === "completed") {
        renderResults(rec);
        switchTab("results");
      } else {
        startPolling(id);
        switchTab("upload");
      }
    } catch (e) {
      toast(`Error: ${e.message}`);
    }
  }

  async function deleteRecord(id) {
    if (!confirm("Delete this inspection record, media files, and generated reports from SQLite?")) return;
    try {
      const r = await fetch(`/api/inspections/${id}`, { method: "DELETE" });
      if (!r.ok) throw new Error("Delete failed");
      if (activeInspectionId === id) {
        activeInspectionId = null;
        activeInspection = null;
        updatePipelineUI(null);
        $("resultsContent").style.display = "none";
        $("resultsEmpty").style.display = "block";
      }
      toast("Inspection deleted from database.");
      loadHistory();
      loadStats();
    } catch (e) {
      toast(`Error: ${e.message}`);
    }
  }

  // ── AUTHORITY DISPATCH, EMAIL, OFFICIALS & SMTP ──
  let smtpPresets = {};
  let composeExtraFiles = [];

  function syncEmailSubjectForTemplate() {
    const tpl = $("emailTemplate").value;
    $("emailMarkResolved").checked = (tpl === "resolved");
    const rec = allInspections.find((x) => x.id === $("authSelect").value) || activeInspection;
    if (!rec) {
      $("emailSubject").value = tpl === "resolved" ? "[RESOLVED] Road Maintenance Complaint Closed" : "Road Maintenance Update";
      return;
    }
    const sev = (rec.severity || "Low").toUpperCase();
    const road = rec.road_name || rec.filename || "Road Segment";
    const loc = rec.location ? ` (${rec.location})` : "";
    if (tpl === "resolved") {
      $("emailSubject").value = `[RESOLVED] Road Damage Complaint Closed — ${road}${loc}`;
      $("emailNoteLabel").textContent = "Resolution Summary / Closure Remarks";
      $("btnSendEmail").textContent = "Send Resolved Email & Attachments";
    } else if (tpl === "custom") {
      $("emailSubject").value = `Road Maintenance Update — ${road}${loc}`;
      $("emailNoteLabel").textContent = "Email Message Body";
      $("btnSendEmail").textContent = "Send Email with Attachments";
    } else {
      $("emailSubject").value = `[${sev} PRIORITY] Road Damage Inspection Report — ${road}${loc}`;
      $("emailNoteLabel").textContent = "Cover / Dispatch Note (Optional)";
      $("btnSendEmail").textContent = "Send Email with Attachments";
    }
  }

  $("emailTemplate").addEventListener("change", syncEmailSubjectForTemplate);

  // Extra attachment picker (drag & drop + click)
  const attachDrop = $("emailAttachDrop");
  const attachInput = $("emailAttachInput");
  attachDrop.addEventListener("click", () => attachInput.click());
  attachDrop.addEventListener("dragover", (e) => { e.preventDefault(); attachDrop.classList.add("dragover"); });
  attachDrop.addEventListener("dragleave", () => attachDrop.classList.remove("dragover"));
  attachDrop.addEventListener("drop", (e) => {
    e.preventDefault();
    attachDrop.classList.remove("dragover");
    if (e.dataTransfer.files) addComposeFiles(e.dataTransfer.files);
  });
  attachInput.addEventListener("change", () => {
    if (attachInput.files) addComposeFiles(attachInput.files);
    attachInput.value = "";
  });

  function addComposeFiles(fileList) {
    for (const f of fileList) {
      if (!composeExtraFiles.some((x) => x.name === f.name && x.size === f.size)) {
        composeExtraFiles.push(f);
      }
    }
    renderComposeFiles();
  }

  function renderComposeFiles() {
    const box = $("emailAttachList");
    if (!composeExtraFiles.length) { box.innerHTML = ""; return; }
    box.innerHTML = composeExtraFiles.map((f, idx) => {
      const kb = f.size >= 1048576 ? `${(f.size / 1048576).toFixed(2)} MB` : `${Math.max(1, Math.round(f.size / 1024))} KB`;
      return `<span class="att-pill">📎 ${esc(f.name)} (${kb}) <button type="button" data-rm-att="${idx}" title="Remove">×</button></span>`;
    }).join("");
    box.querySelectorAll("button[data-rm-att]").forEach((btn) => {
      btn.addEventListener("click", () => {
        composeExtraFiles.splice(Number(btn.dataset.rmAtt), 1);
        renderComposeFiles();
      });
    });
  }

  async function loadAuthorityPanel() {
    const sel = $("authSelect");
    if (currentUser && currentUser.role === "admin") loadSmtpConfig();
    if (currentUser && (currentUser.role === "admin" || currentUser.role === "official")) {
      loadOfficials();
      loadEmailLogs();
    }
    try {
      const r = await fetch("/api/inspections");
      const data = await r.json();
      allInspections = data.inspections || [];
      if (!allInspections.length) {
        sel.innerHTML = `<option value="">No inspections available</option>`;
        $("authSummary").textContent = "Upload and analyze road media first.";
        $("matchedOfficialsHint").textContent = "Select an inspection above to auto-match area officials.";
        $("authLogList").innerHTML = `<p class="muted">No audit logs yet.</p>`;
        return;
      }
      sel.innerHTML = allInspections.map((rec) =>
        `<option value="${esc(rec.id)}">${esc(rec.road_name || rec.filename)} — ${esc(rec.severity)} (${esc(rec.authority_status)})</option>`
      ).join("");
      if (activeInspectionId && allInspections.some((x) => x.id === activeInspectionId)) {
        sel.value = activeInspectionId;
      }
      await loadAuthorityDetail(sel.value);
    } catch (_) {}
  }

  $("authSelect").addEventListener("change", (e) => loadAuthorityDetail(e.target.value));

  async function loadAuthorityDetail(id) {
    if (!id) return;
    const r = await fetch(`/api/inspections/${id}`);
    if (!r.ok) return;
    const rec = await r.json();
    activeInspectionId = rec.id;
    $("authStatus").value = rec.authority_status || "Pending Review";
    $("authAssignee").value = rec.authority_assignee || "";
    $("authNote").value = "";
    $("authPdfLink").href = `/api/media/${rec.id}/pdf`;
    $("authSummary").innerHTML = `
      <strong>${esc(rec.road_name || rec.filename)}</strong> &bull;
      Location: ${esc(rec.location || "Not specified")}<br/>
      Severity: <span class="badge badge-${slug(rec.severity)}">${esc(rec.severity)}</span> &bull;
      PH: <strong>${rec.pothole_count}</strong>, LC: <strong>${rec.longitudinal_count}</strong>,
      TC: <strong>${rec.transverse_count}</strong>, AC: <strong>${rec.alligator_count}</strong>
    `;

    // Auto-populate Email Dispatch fields using matched area officials
    const matched = rec.matched_officials || [];
    if (matched.length) {
      $("emailTo").value = matched.map((o) => o.email).join(", ");
      $("emailCc").value = matched.map((o) => o.cc_emails).filter(Boolean).join(", ");
      $("matchedOfficialsHint").innerHTML =
        `<strong>Auto-matched official(s) for this area:</strong> ` +
        matched.map((o) => `${esc(o.name)} (<code>${esc(o.email)}</code>)`).join(", ");
    } else {
      $("matchedOfficialsHint").innerHTML =
        `No matching official in the Area Officials Directory yet. Add one below or enter recipient email(s) manually.`;
    }
    syncEmailSubjectForTemplate();

    const logs = rec.authority_logs || [];
    $("authLogList").innerHTML = logs.length ? logs.map((l) => `
      <div class="audit-item">
        <div class="audit-head">
          <span class="badge badge-${slug(l.status)}">${esc(l.status)}</span>
          <small>${esc(l.created_at)}</small>
        </div>
        <div>${l.assignee ? `<strong>Team:</strong> ${esc(l.assignee)} — ` : ""}${esc(l.note || "Status updated.")}</div>
      </div>
    `).join("") : `<p class="muted">No updates yet.</p>`;

    loadEmailLogs(id);
  }

  $("authForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = $("authSelect").value;
    if (!id) {
      toast("Select an inspection first.");
      return;
    }
    try {
      const r = await fetch(`/api/inspections/${id}/authority`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          status: $("authStatus").value,
          assignee: $("authAssignee").value.trim(),
          note: $("authNote").value.trim(),
        }),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Failed to update");
      toast("Authority dispatch status saved to SQLite.");
      loadStats();
      loadAuthorityPanel();
      if (activeInspection && activeInspection.id === id) {
        updatePipelineUI(data);
      }
    } catch (err) {
      toast(`Error: ${err.message}`);
    }
  });

  // ── EMAIL SEND / PREVIEW / EML DRAFT (supports custom media attachments!) ──
  async function submitDispatchEmail(saveEmlOnly) {
    const id = $("authSelect").value;
    const to = $("emailTo").value.trim();
    if (!to) { toast("Enter at least one recipient email address."); return; }

    const btn = saveEmlOnly ? $("btnSaveEml") : $("btnSendEmail");
    const origTxt = btn.textContent;
    btn.disabled = true;
    btn.textContent = saveEmlOnly ? "Saving..." : "Sending...";
    try {
      const fd = new FormData();
      fd.append("inspection_id", id || "");
      fd.append("to", to);
      fd.append("cc", $("emailCc").value.trim());
      fd.append("subject", $("emailSubject").value.trim());
      fd.append("note", $("emailNote").value.trim());
      fd.append("template_type", $("emailTemplate").value);
      fd.append("attach_pdf", $("attPdf").checked ? "1" : "0");
      fd.append("attach_csv", $("attCsv").checked ? "1" : "0");
      fd.append("attach_annotated", $("attAnnotated").checked ? "1" : "0");
      fd.append("attach_original", $("attOriginal").checked ? "1" : "0");
      fd.append("mark_resolved", $("emailMarkResolved").checked ? "1" : "0");
      fd.append("save_eml_only", saveEmlOnly ? "1" : "0");
      for (const f of composeExtraFiles) {
        fd.append("attachments", f, f.name);
      }

      const endpoint = id ? `/api/inspections/${id}/send-email` : "/api/email/compose";
      const r = await fetch(endpoint, { method: "POST", body: fd });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Email dispatch failed");
      if (saveEmlOnly) {
        toast("EML draft saved! Click Download .EML in the Email Log.");
      } else {
        const extraTxt = composeExtraFiles.length ? ` (+${composeExtraFiles.length} attachment${composeExtraFiles.length === 1 ? "" : "s"})` : "";
        toast(`Email sent successfully to ${data.recipients.join(", ")}${extraTxt}!`);
        composeExtraFiles = [];
        renderComposeFiles();
        loadStats();
        if (id) loadAuthorityDetail(id);
      }
      loadEmailLogs(id || undefined);
    } catch (err) {
      toast(`Email Error: ${err.message}`);
      loadEmailLogs(id || undefined);
    } finally {
      btn.disabled = false;
      btn.textContent = origTxt;
    }
  }

  $("emailDispatchForm").addEventListener("submit", (e) => {
    e.preventDefault();
    submitDispatchEmail(false);
  });
  $("btnSaveEml").addEventListener("click", () => submitDispatchEmail(true));

  $("btnPreviewEmail").addEventListener("click", async () => {
    const id = $("authSelect").value;
    if (!id) { toast("Select an inspection to preview the HTML report email."); return; }
    const q = new URLSearchParams({
      note: $("emailNote").value.trim(),
      template: $("emailTemplate").value,
      subject: $("emailSubject").value.trim(),
      attach_annotated: $("attAnnotated").checked ? "1" : "0",
      extra_names: composeExtraFiles.map((f) => f.name).join("|"),
    });
    try {
      const r = await fetch(`/api/inspections/${id}/email-preview?${q.toString()}`);
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Preview failed");
      const frame = $("emailPreviewFrame");
      frame.srcdoc = data.html;
      $("emailPreviewModal").style.display = "flex";
    } catch (err) {
      toast(`Preview error: ${err.message}`);
    }
  });

  $("btnCloseModal").addEventListener("click", () => {
    $("emailPreviewModal").style.display = "none";
  });
  $("emailPreviewModal").addEventListener("click", (e) => {
    if (e.target === $("emailPreviewModal")) $("emailPreviewModal").style.display = "none";
  });

  async function loadEmailLogs(inspId) {
    const box = $("emailLogList");
    try {
      const url = inspId ? `/api/email/logs?inspection_id=${encodeURIComponent(inspId)}` : "/api/email/logs";
      const r = await fetch(url);
      const data = await r.json();
      const logs = data.logs || [];
      if (!logs.length) {
        box.innerHTML = `<p class="muted">No emails dispatched yet for this inspection.</p>`;
        return;
      }
      box.innerHTML = logs.map((l) => `
        <div class="audit-item">
          <div class="audit-head">
            <span class="badge badge-${slug(l.status)}">${esc(l.status)}</span>
            <small>${esc(l.created_at)}</small>
          </div>
          <div><strong>To:</strong> ${esc(l.recipients)}${l.cc ? ` | <strong>CC:</strong> ${esc(l.cc)}` : ""}</div>
          <div style="font-size:0.78rem;color:#334155;">${esc(l.subject)}</div>
          ${l.error ? `<div style="font-size:0.76rem;color:#b91c1c;margin-top:3px;">${esc(l.error)}</div>` : ""}
          ${l.eml_path ? `<div style="margin-top:4px;"><a class="btn btn-sm btn-outline" href="/api/email/eml/${l.id}">Download .EML</a></div>` : ""}
        </div>
      `).join("");
    } catch (_) {}
  }

  // ── AREA OFFICIALS DIRECTORY ──
  async function loadOfficials() {
    const tbody = $("officialsTableBody");
    try {
      const r = await fetch("/api/officials");
      const data = await r.json();
      const list = data.officials || [];
      const chips = $("officialQuickChips");
      chips.innerHTML = list.length
        ? `<span class="muted" style="font-size:0.75rem;align-self:center;margin:0 4px 0 0;">Quick pick:</span>` +
          list.map((o) => `<button type="button" class="qchip" data-chip-to="${esc(o.email)}" data-chip-cc="${esc(o.cc_emails || "")}">${esc(o.area_keyword)}: ${esc(o.email)}</button>`).join("")
        : "";
      chips.querySelectorAll("button[data-chip-to]").forEach((cb) => {
        cb.addEventListener("click", () => {
          $("emailTo").value = cb.dataset.chipTo;
          if (cb.dataset.chipCc) $("emailCc").value = cb.dataset.chipCc;
          toast(`Filled recipient: ${cb.dataset.chipTo}`);
        });
      });
      if (!list.length) {
        tbody.innerHTML = `<tr><td colspan="4" class="muted" style="text-align:center;padding:14px;">No area officials added yet.</td></tr>`;
        return;
      }
      const isAdmin = currentUser && currentUser.role === "admin";
      tbody.innerHTML = list.map((o) => `
        <tr>
          <td><strong>${esc(o.area_keyword)}</strong>${o.is_default ? ` <span class="badge badge-processing">Default</span>` : ""}</td>
          <td>${esc(o.name)}<br/><small class="muted">${esc(o.department)}</small></td>
          <td><small>${esc(o.email)}${o.cc_emails ? `<br/>CC: ${esc(o.cc_emails)}` : ""}</small></td>
          <td>${isAdmin ? `<button class="btn btn-sm btn-danger" data-del-off="${o.id}">Remove</button>` : ""}</td>
        </tr>
      `).join("");
      tbody.querySelectorAll("button[data-del-off]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          await fetch(`/api/officials/${btn.dataset.delOff}`, { method: "DELETE" });
          toast("Official removed.");
          loadOfficials();
          if ($("authSelect").value) loadAuthorityDetail($("authSelect").value);
        });
      });
    } catch (_) {}
  }

  $("officialForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const r = await fetch("/api/officials", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          area_keyword: $("offArea").value.trim(),
          name: $("offName").value.trim(),
          department: $("offDept").value.trim(),
          email: $("offEmail").value.trim(),
          cc_emails: $("offCc").value.trim(),
          is_default: $("offDefault").checked,
        }),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Failed to add official");
      $("officialForm").reset();
      toast("Area official saved to SQLite directory.");
      loadOfficials();
      if ($("authSelect").value) loadAuthorityDetail($("authSelect").value);
    } catch (err) {
      toast(`Error: ${err.message}`);
    }
  });

  // ── SMTP SETTINGS ──
  async function loadSmtpConfig() {
    try {
      const r = await fetch("/api/email/config");
      const data = await r.json();
      smtpPresets = data.presets || {};
      const c = data.config || {};
      $("smtpHost").value = c.smtp_host || "";
      $("smtpPort").value = c.smtp_port || 587;
      $("smtpSecurity").value = c.smtp_security || "starttls";
      $("smtpFromName").value = c.smtp_from_name || "Drone-Based Automated Road Damage Detection and Classification";
      $("smtpFromEmail").value = c.smtp_from_email || "";
      $("smtpUser").value = c.smtp_user || "";
      $("smtpAutoSend").checked = !!c.smtp_auto_send;
      $("smtpPassState").textContent = c.has_password ? "(saved)" : "(not set)";
      const badge = $("smtpReadyBadge");
      if (c.configured) {
        badge.className = "badge badge-completed";
        const secLabel = c.smtp_security === "ssl" ? `SSL ${c.smtp_port}` : `TLS ${c.smtp_port}`;
        badge.textContent = `Connected: ${c.smtp_user} (${secLabel})${c.smtp_auto_send ? " • Auto-Send ON" : ""}`;
      } else {
        badge.className = "badge badge-neutral";
        badge.textContent = "SMTP Not Configured";
      }
      $("smtpPreset").value = "";
    } catch (_) {}
  }

  $("smtpPreset").addEventListener("change", (e) => {
    const p = smtpPresets[e.target.value];
    if (!p) return;
    $("smtpHost").value = p.smtp_host;
    $("smtpPort").value = p.smtp_port;
    $("smtpSecurity").value = p.smtp_security;
  });

  $("smtpForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const r = await fetch("/api/email/config", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          smtp_host: $("smtpHost").value.trim(),
          smtp_port: $("smtpPort").value.trim(),
          smtp_security: $("smtpSecurity").value,
          smtp_from_name: $("smtpFromName").value.trim(),
          smtp_from_email: $("smtpFromEmail").value.trim(),
          smtp_user: $("smtpUser").value.trim(),
          smtp_pass: $("smtpPass").value,
          smtp_auto_send: $("smtpAutoSend").checked,
        }),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Failed to save SMTP settings");
      $("smtpPass").value = "";
      toast("SMTP settings saved.");
      loadSmtpConfig();
    } catch (err) {
      toast(`Error: ${err.message}`);
    }
  });

  $("btnTestSmtp").addEventListener("click", async () => {
    const recipient = $("smtpTestRecipient").value.trim();
    if (!recipient) { toast("Enter a test email recipient first."); return; }
    $("btnTestSmtp").disabled = true;
    $("btnTestSmtp").textContent = "Sending...";
    try {
      const r = await fetch("/api/email/test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recipient }),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "SMTP test failed");
      toast(`Test email sent to ${recipient}!`);
      loadEmailLogs($("authSelect").value || undefined);
    } catch (err) {
      toast(`SMTP Test Failed: ${err.message}`);
      loadEmailLogs($("authSelect").value || undefined);
    } finally {
      $("btnTestSmtp").disabled = false;
      $("btnTestSmtp").textContent = "Send Test Email";
    }
  });

  // ── ADMIN MONITORING CONSOLE ──
  async function loadAdminConsole() {
    if (!currentUser || currentUser.role !== "admin") return;
    try {
      const [ovR, uR] = await Promise.all([
        fetch("/api/admin/overview"),
        fetch("/api/admin/users"),
      ]);
      if (ovR.ok) {
        const ov = await ovR.json();
        const o = ov.overview || {};
        $("admUsersTotal").textContent = o.total_users || 0;
        $("admOfficialsTotal").textContent = (o.users_by_role && o.users_by_role.official) || 0;
        $("admSessionsTotal").textContent = o.active_sessions || 0;
        $("admEmailsSent").textContent = o.emails_sent || 0;

        const actBox = $("adminActivityList");
        const acts = ov.activity || [];
        actBox.innerHTML = acts.length ? acts.map((a) => `
          <div class="audit-item">
            <div class="audit-head">
              <span><strong>${esc(a.action)}</strong> &bull; <span class="role-pill role-${esc(a.user_role)}">${esc(a.user_role)}</span> ${esc(a.user_name)}</span>
              <small>${esc(a.created_at)}</small>
            </div>
            <div style="font-size:0.79rem;color:#334155;">${a.target ? `<code>${esc(a.target)}</code> ` : ""}${esc(a.details || "")}</div>
          </div>
        `).join("") : `<p class="muted">No activity recorded yet.</p>`;
      }
      if (uR.ok) {
        const uData = await uR.json();
        const users = uData.users || [];
        const tbody = $("adminUsersBody");
        tbody.innerHTML = users.map((u) => `
          <tr>
            <td><strong>${esc(u.name)}</strong><br/><small class="muted">${esc(u.email)}</small></td>
            <td>
              <select class="adm-role-sel" data-uid="${u.id}" ${u.id === currentUser.id ? "disabled" : ""} style="width:auto;padding:4px 6px;font-size:0.76rem;">
                <option value="user" ${u.role === "user" ? "selected" : ""}>User</option>
                <option value="official" ${u.role === "official" ? "selected" : ""}>Official</option>
                <option value="admin" ${u.role === "admin" ? "selected" : ""}>Admin</option>
              </select>
            </td>
            <td><small>${esc(u.area_keyword || "All Areas")}<br/><span class="muted">${esc(u.department || "")}</span></small></td>
            <td><span class="badge ${u.is_active ? "badge-completed" : "badge-failed"}">${u.is_active ? "Active" : "Disabled"}</span></td>
            <td>
              <div style="display:flex;gap:4px;flex-wrap:wrap;">
                ${u.id !== currentUser.id ? `<button class="btn btn-sm btn-outline" data-toggle-u="${u.id}" data-active="${u.is_active ? "0" : "1"}">${u.is_active ? "Disable" : "Enable"}</button>` : ""}
                <button class="btn btn-sm btn-outline" data-reset-u="${u.id}">Reset Pwd</button>
                ${u.id !== currentUser.id ? `<button class="btn btn-sm btn-danger" data-del-u="${u.id}">Del</button>` : ""}
              </div>
            </td>
          </tr>
        `).join("");

        tbody.querySelectorAll(".adm-role-sel").forEach((sel) => {
          sel.addEventListener("change", async () => {
            const r = await fetch(`/api/admin/users/${sel.dataset.uid}`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ role: sel.value }),
            });
            const d = await r.json();
            if (!r.ok) toast(`Error: ${d.error}`);
            else { toast("User role updated."); loadAdminConsole(); }
          });
        });
        tbody.querySelectorAll("button[data-toggle-u]").forEach((b) => {
          b.addEventListener("click", async () => {
            const r = await fetch(`/api/admin/users/${b.dataset.toggleU}`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ is_active: b.dataset.active === "1" }),
            });
            if (r.ok) { toast("Account status updated."); loadAdminConsole(); }
          });
        });
        tbody.querySelectorAll("button[data-reset-u]").forEach((b) => {
          b.addEventListener("click", async () => {
            const np = prompt("Enter new password (min 6 characters):");
            if (!np) return;
            const r = await fetch(`/api/admin/users/${b.dataset.resetU}`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ password: np }),
            });
            const d = await r.json();
            if (!r.ok) toast(`Error: ${d.error}`);
            else toast("Password reset successfully.");
          });
        });
        tbody.querySelectorAll("button[data-del-u]").forEach((b) => {
          b.addEventListener("click", async () => {
            if (!confirm("Delete this user account?")) return;
            const r = await fetch(`/api/admin/users/${b.dataset.delU}`, { method: "DELETE" });
            if (r.ok) { toast("User deleted."); loadAdminConsole(); }
          });
        });
      }
    } catch (_) {}
  }

  $("btnRefreshAdmin").addEventListener("click", loadAdminConsole);

  $("adminCreateUserForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const r = await fetch("/api/admin/users", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: $("admName").value.trim(),
          email: $("admEmail").value.trim(),
          password: $("admPass").value,
          role: $("admRole").value,
          department: $("admDept").value.trim(),
          area_keyword: $("admArea").value.trim(),
        }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || "Failed to create account");
      $("adminCreateUserForm").reset();
      toast("Account created!");
      loadAdminConsole();
    } catch (err) {
      toast(`Error: ${err.message}`);
    }
  });

  // Initial load — check auth session first
  checkSession();
})();
