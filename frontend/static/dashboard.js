/* SmartFactory Japan — Unified Safety Dashboard */
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const state = {
    view: "overview",
    overview: null,
    ppe: null,
    zones: null,
    tracking: null,
    media: null,
    reports: null,
    currentVideo: null,
    isPlaying: false,
    zoneLayers: { zone: true, stage1: true, stage2: true, forklifts: true },
    twinStarted: false,
  };

  const VIEW_TITLES = {
    overview: "Safety Overview",
    twin: "3D Floor Twin",
    ppe: "PPE Compliance Analytics",
    zones: "Restricted Zones & Tracking",
    videos: "Video Library & Analyzer",
    reports: "Reports & AI Models",
  };

  const COLORS = {
    cyan: "#4cc2e8",
    amber: "#f2b705",
    red: "#e5484d",
    green: "#3dc47e",
    purple: "#b07cff",
    line: "#2a3340",
    muted: "#8c98a8",
    text: "#e8ecf2",
  };

  async function api(url, opts) {
    const res = await fetch(url, opts);
    if (res.status === 401) {
      window.location.href = "/login";
      throw new Error("Unauthorized");
    }
    if (!res.ok) throw new Error(`HTTP ${res.status} for ${url}`);
    return res.json();
  }

  // Logout handler
  const logoutBtn = $("logoutBtn");
  if (logoutBtn) {
    logoutBtn.addEventListener("click", async () => {
      logoutBtn.disabled = true;
      try {
        const res = await fetch("/api/auth/logout", { method: "POST" });
        const data = await res.json();
        window.location.href = data.redirect || "/login";
      } catch {
        window.location.href = "/login";
      }
    });
  }

  // -------------------------------------------------------------------------
  // Clock & Navigation
  // -------------------------------------------------------------------------
  const tickClock = () => {
    $("clock").textContent = new Date().toLocaleTimeString("en-GB");
  };
  tickClock();
  setInterval(tickClock, 1000);

  function switchView(view) {
    state.view = view;
    $("pageTitle").textContent = VIEW_TITLES[view] || "Dashboard";
    document.querySelectorAll(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
    document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${view}`));
    $("sidebar").classList.remove("open");

    if (view !== "videos" && state.isPlaying) stopVideoStream();

    if (view === "overview" && state.overview) requestAnimationFrame(drawOverviewChart);
    if (view === "ppe") {
      if (!state.ppe) loadPPE();
      else requestAnimationFrame(() => { drawPPECharts(); });
    }
    if (view === "zones") {
      if (!state.zones || !state.tracking) loadZonesAndTracking();
      else requestAnimationFrame(drawZoneMap);
    }
    if (view === "videos" && !state.media) loadMedia();
    if (view === "reports" && !state.reports) loadReports();
    if (view === "twin") {
      if (!state.twinStarted) initTwin();
      else window.dispatchEvent(new Event("resize"));
    }
  }

  document.querySelectorAll(".nav-btn").forEach((b) => b.addEventListener("click", () => switchView(b.dataset.view)));
  document.querySelectorAll("[data-goto]").forEach((b) => b.addEventListener("click", () => switchView(b.dataset.goto)));
  $("menuToggle").addEventListener("click", () => $("sidebar").classList.toggle("open"));
  $("refreshBtn").addEventListener("click", () => {
    loadOverview();
    if (state.view === "ppe") loadPPE($("ppeFileSelect").value);
    if (state.view === "zones") loadZonesAndTracking();
    if (state.view === "videos") loadMedia();
    if (state.view === "reports") loadReports();
  });

  // -------------------------------------------------------------------------
  // Canvas Chart Helpers (HiDPI, zero external deps)
  // -------------------------------------------------------------------------
  function setupCanvas(canvas) {
    const rect = canvas.parentElement.getBoundingClientRect();
    const w = Math.max(200, Math.floor(rect.width));
    const h = Math.max(120, Math.floor(rect.height));
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx, w, h };
  }

  function drawLineChart(canvas, series, lines, xKey = "time_s", xSuffix = "s") {
    const { ctx, w, h } = setupCanvas(canvas);
    ctx.clearRect(0, 0, w, h);
    if (!series || !series.length) {
      ctx.fillStyle = COLORS.muted;
      ctx.font = "13px Barlow, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("No time-series data available", w / 2, h / 2);
      return null;
    }

    const pad = { l: 42, r: 16, t: 16, b: 28 };
    const pw = w - pad.l - pad.r;
    const ph = h - pad.t - pad.b;

    let maxY = 1;
    series.forEach((pt) => {
      lines.forEach((ln) => {
        const v = Number(pt[ln.key] || 0);
        if (v > maxY) maxY = v;
      });
    });
    maxY = Math.ceil(maxY * 1.15);

    // Grid
    ctx.strokeStyle = "#202732";
    ctx.lineWidth = 1;
    ctx.font = "11px JetBrains Mono, monospace";
    ctx.fillStyle = COLORS.muted;
    ctx.textAlign = "right";
    const yTicks = 4;
    for (let i = 0; i <= yTicks; i++) {
      const y = pad.t + ph - (i / yTicks) * ph;
      ctx.beginPath();
      ctx.moveTo(pad.l, y);
      ctx.lineTo(pad.l + pw, y);
      ctx.stroke();
      const val = (maxY * i) / yTicks;
      ctx.fillText(val >= 10 ? val.toFixed(0) : val.toFixed(1), pad.l - 7, y + 4);
    }

    // X labels
    ctx.textAlign = "center";
    const xTicks = Math.min(6, series.length);
    for (let i = 0; i < xTicks; i++) {
      const idx = Math.round((i / Math.max(1, xTicks - 1)) * (series.length - 1));
      const x = pad.l + (idx / Math.max(1, series.length - 1)) * pw;
      ctx.fillText(`${series[idx][xKey]}${xSuffix}`, x, h - 8);
    }

    // Lines
    lines.forEach((ln) => {
      ctx.beginPath();
      series.forEach((pt, idx) => {
        const x = pad.l + (idx / Math.max(1, series.length - 1)) * pw;
        const y = pad.t + ph - (Number(pt[ln.key] || 0) / maxY) * ph;
        if (idx === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.strokeStyle = ln.color;
      ctx.lineWidth = ln.width || 2;
      ctx.lineJoin = "round";
      ctx.stroke();

      if (ln.fill) {
        ctx.lineTo(pad.l + pw, pad.t + ph);
        ctx.lineTo(pad.l, pad.t + ph);
        ctx.closePath();
        ctx.fillStyle = ln.fill;
        ctx.fill();
      }
    });

    return { pad, pw, ph, maxY };
  }

  function drawGroupedBarChart(canvas, categories, goodVals, badVals) {
    const { ctx, w, h } = setupCanvas(canvas);
    ctx.clearRect(0, 0, w, h);
    const pad = { l: 50, r: 20, t: 24, b: 34 };
    const pw = w - pad.l - pad.r;
    const ph = h - pad.t - pad.b;
    const maxY = Math.max(1, ...goodVals, ...badVals) * 1.15;

    ctx.strokeStyle = "#202732";
    ctx.font = "11px JetBrains Mono, monospace";
    ctx.fillStyle = COLORS.muted;
    ctx.textAlign = "right";
    for (let i = 0; i <= 4; i++) {
      const y = pad.t + ph - (i / 4) * ph;
      ctx.beginPath();
      ctx.moveTo(pad.l, y);
      ctx.lineTo(pad.l + pw, y);
      ctx.stroke();
      ctx.fillText(Math.round((maxY * i) / 4).toLocaleString(), pad.l - 7, y + 4);
    }

    const groupW = pw / categories.length;
    const barW = Math.min(44, groupW * 0.28);

    categories.forEach((cat, i) => {
      const cx = pad.l + groupW * (i + 0.5);
      const gh = (goodVals[i] / maxY) * ph;
      const bh = (badVals[i] / maxY) * ph;

      ctx.fillStyle = COLORS.green;
      ctx.fillRect(cx - barW - 4, pad.t + ph - gh, barW, gh);

      ctx.fillStyle = COLORS.red;
      ctx.fillRect(cx + 4, pad.t + ph - bh, barW, bh);

      ctx.fillStyle = COLORS.text;
      ctx.font = "600 12px Barlow, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(cat, cx, h - 10);

      ctx.fillStyle = COLORS.muted;
      ctx.font = "10px JetBrains Mono, monospace";
      ctx.fillText(goodVals[i].toLocaleString(), cx - barW / 2 - 4, pad.t + ph - gh - 5);
      ctx.fillText(badVals[i].toLocaleString(), cx + barW / 2 + 4, pad.t + ph - bh - 5);
    });
  }

  // -------------------------------------------------------------------------
  // 1. OVERVIEW
  // -------------------------------------------------------------------------
  async function loadOverview() {
    try {
      const data = await api("/api/overview");
      state.overview = data;
      const k = data.kpis;

      $("ovPersons").textContent = k.total_person_detections.toLocaleString();
      $("ovPersonsSub").textContent = `${data.ppe_preview ? data.ppe_preview.frames.toLocaleString() : 0} frames analyzed`;

      $("ovCompliance").textContent = k.overall_ppe_compliance !== null ? `${k.overall_ppe_compliance}%` : "N/A";
      $("ovComplianceSub").textContent = `Helmet ${k.helmet_compliance ?? "—"}% · Vest ${k.vest_compliance ?? "—"}%`;

      $("ovViolations").textContent = k.zone_violations;
      $("ovViolationsSub").textContent = `${data.zone_count} restricted zone configured`;

      $("ovAssets").textContent = `${k.analyzed_videos} / ${k.csv_reports}`;
      $("ovAssetsSub").textContent = `${k.uploaded_videos} uploaded videos · ${k.models_count} AI models`;

      $("ovWorkersS1").textContent = k.tracked_workers_s1;
      $("ovForklifts").textContent = k.forklift_detections;
      $("ovLive").textContent = k.live_sessions;
      $("ovModels").textContent = k.models_count;

      const badge = $("systemBadge");
      badge.classList.remove("warn", "crit");
      if (k.zone_violations > 0) {
        badge.textContent = `${k.zone_violations} ZONE ALERT${k.zone_violations > 1 ? "S" : ""}`;
        badge.classList.add("crit");
      } else if (k.overall_ppe_compliance !== null && k.overall_ppe_compliance < 50) {
        badge.textContent = "LOW PPE COMPLIANCE";
        badge.classList.add("warn");
      } else {
        badge.textContent = "SYSTEM NOMINAL";
      }

      // Gauges
      const g = [
        { label: "Helmets", pct: k.helmet_compliance ?? 0, color: COLORS.green, detail: `${k.missing_helmet_events.toLocaleString()} missing` },
        { label: "Safety Vests", pct: k.vest_compliance ?? 0, color: COLORS.amber, detail: `${k.missing_vest_events.toLocaleString()} missing` },
        { label: "Masks", pct: k.mask_compliance ?? 0, color: COLORS.cyan, detail: `${k.missing_mask_events.toLocaleString()} missing` },
        { label: "Overall PPE", pct: k.overall_ppe_compliance ?? 0, color: (k.overall_ppe_compliance ?? 0) < 40 ? COLORS.red : COLORS.green, detail: "Aggregate frame rate" },
      ];
      $("ovGauges").innerHTML = g
        .map(
          (item) => `
          <div class="gauge-item">
            <div class="gauge-top"><span>${esc(item.label)} <small class="muted">(${esc(item.detail)})</small></span><b>${item.pct}%</b></div>
            <div class="bar-track"><div class="bar-fill" style="width:${item.pct}%;background:${item.color}"></div></div>
          </div>`
        )
        .join("");

      // Alerts
      $("ovAlerts").innerHTML = data.alerts.length
        ? data.alerts
            .map(
              (a) => `
            <div class="alert-row">
              <span class="alert-bar" style="--c:${a.severity === "crit" ? "var(--red)" : "var(--amber)"}"></span>
              <div class="alert-body">
                <strong>${esc(a.title)}</strong>
                <small>${esc(a.source)} · ${esc(a.detail)}</small>
              </div>
              <span class="alert-meta">${esc(a.time)}</span>
            </div>`
            )
            .join("")
        : `<div class="muted" style="padding:14px">No safety alerts recorded.</div>`;

      // Video thumbnails
      $("ovThumbs").innerHTML = data.videos
        .map(
          (v) => `
          <div class="thumb-card" data-play="${esc(v.name)}">
            <img src="${esc(v.thumb_url)}" alt="${esc(v.name)}" loading="lazy">
            <div><b>${esc(v.name)}</b><small>${v.width}×${v.height} · ${v.duration_s}s · ${v.size_mb} MB</small></div>
          </div>`
        )
        .join("");
      $("ovThumbs").querySelectorAll("[data-play]").forEach((el) =>
        el.addEventListener("click", async () => {
          switchView("videos");
          if (!state.media) await loadMedia();
          selectVideo(el.dataset.play);
        })
      );

      $("feedLabel").textContent = `Updated ${data.generated_at.split(" ")[1]}`;
      drawOverviewChart();
    } catch (err) {
      console.error("Overview load failed", err);
    }
  }

  function drawOverviewChart() {
    const ppe = state.overview?.ppe_preview;
    drawLineChart($("ovChart"), ppe ? ppe.series : [], [
      { key: "persons", color: COLORS.cyan, fill: "rgba(76,194,232,0.08)" },
      { key: "missing_helmets", color: COLORS.red },
      { key: "missing_vests", color: COLORS.amber },
      { key: "missing_masks", color: COLORS.purple },
    ]);
  }

  // -------------------------------------------------------------------------
  // 2. PPE ANALYTICS
  // -------------------------------------------------------------------------
  async function loadPPE(file) {
    const url = file ? `/api/ppe?file=${encodeURIComponent(file)}` : "/api/ppe";
    const resp = await api(url);
    state.ppe = resp;

    const sel = $("ppeFileSelect");
    sel.innerHTML = resp.files.map((f) => `<option value="${esc(f.name)}">${esc(f.name)} (${f.size_kb} KB)</option>`).join("");
    if (resp.data) sel.value = resp.data.file;

    if (!resp.data || !resp.data.frames) return;
    const d = resp.data;
    const s = d.summary;

    $("ppeMeta").textContent = `${d.frames.toLocaleString()} frames · ${d.duration_s}s · bucket ${d.bucket_size} frames`;
    $("ppeDownload").href = d.download_url;

    $("ppeHelmetRate").textContent = `${s.helmet_compliance}%`;
    $("ppeHelmetCounts").textContent = `${s.helmets.toLocaleString()} worn / ${s.missing_helmets.toLocaleString()} missing`;
    $("ppeVestRate").textContent = `${s.vest_compliance}%`;
    $("ppeVestCounts").textContent = `${s.vests.toLocaleString()} worn / ${s.missing_vests.toLocaleString()} missing`;
    $("ppeMaskRate").textContent = `${s.mask_compliance}%`;
    $("ppeMaskCounts").textContent = `${s.masks.toLocaleString()} worn / ${s.missing_masks.toLocaleString()} missing`;
    $("ppePeak").textContent = s.peak_missing_helmet.count;
    $("ppePeakSub").textContent = `Frame ${s.peak_missing_helmet.frame} (${s.peak_missing_helmet.time}s)`;

    $("ppeRiskBody").innerHTML = d.top_risk_events.length
      ? d.top_risk_events
          .map(
            (ev) => `<tr>
              <td class="mono">${ev.frame}</td>
              <td class="mono">${ev.time_s}s</td>
              <td>${ev.persons}</td>
              <td style="color:var(--red);font-weight:600">${ev.missing_helmets}</td>
              <td style="color:var(--amber);font-weight:600">${ev.missing_vests}</td>
              <td>${ev.missing_masks}</td>
            </tr>`
          )
          .join("")
      : `<tr><td colspan="6" class="muted">No high-risk frames detected.</td></tr>`;

    drawPPECharts();
  }

  let ppeChartMeta = null;
  function drawPPECharts() {
    const d = state.ppe?.data;
    if (!d) return;
    ppeChartMeta = drawLineChart($("ppeChart"), d.series, [
      { key: "persons", color: COLORS.cyan, fill: "rgba(76,194,232,0.08)" },
      { key: "helmets", color: COLORS.green },
      { key: "missing_helmets", color: COLORS.red },
      { key: "missing_vests", color: COLORS.amber },
    ]);
    const s = d.summary;
    drawGroupedBarChart(
      $("ppeBarChart"),
      ["Helmets", "Safety Vests", "Masks"],
      [s.helmets, s.vests, s.masks],
      [s.missing_helmets, s.missing_vests, s.missing_masks]
    );
  }

  $("ppeFileSelect").addEventListener("change", (e) => loadPPE(e.target.value));
  $("ppeChart").addEventListener("mousemove", (e) => {
    const d = state.ppe?.data;
    if (!d || !ppeChartMeta || !d.series.length) return;
    const rect = e.target.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const ratio = (mx - ppeChartMeta.pad.l) / ppeChartMeta.pw;
    const tip = $("ppeTooltip");
    if (ratio < 0 || ratio > 1) {
      tip.style.display = "none";
      return;
    }
    const idx = Math.min(d.series.length - 1, Math.max(0, Math.round(ratio * (d.series.length - 1))));
    const pt = d.series[idx];
    tip.style.display = "block";
    tip.style.left = `${Math.min(rect.width - 170, mx + 12)}px`;
    tip.style.top = `14px`;
    tip.innerHTML = `<strong>Frame ${pt.frame} (${pt.time_s}s)</strong><br>
      <span style="color:${COLORS.cyan}">Persons:</span> ${pt.persons}<br>
      <span style="color:${COLORS.green}">Helmets:</span> ${pt.helmets}<br>
      <span style="color:${COLORS.red}">No Helmet:</span> ${pt.missing_helmets}<br>
      <span style="color:${COLORS.amber}">No Vest:</span> ${pt.missing_vests}`;
  });
  $("ppeChart").addEventListener("mouseleave", () => { $("ppeTooltip").style.display = "none"; });

  // -------------------------------------------------------------------------
  // 3. ZONES & TRACKING
  // -------------------------------------------------------------------------
  async function loadZonesAndTracking() {
    const [z, t] = await Promise.all([api("/api/zones"), api("/api/tracking")]);
    state.zones = z;
    state.tracking = t;

    $("znCount").textContent = z.zones.length;
    $("znViolations").textContent = z.violation_count;
    $("znS1").textContent = t.stage1.unique_workers;
    $("znS1Sub").textContent = `${t.stage1.rows} rows · avg conf ${t.stage1.avg_confidence}`;
    $("znS2").textContent = t.stage2.rows + t.forklift_report.rows;
    $("znS2Sub").textContent = `${t.stage2.unique_tracks} S2 tracks · ${t.forklift_report.rows} forklift detections`;

    $("zoneViolList").innerHTML = z.violations.length
      ? z.violations
          .map(
            (v) => `
          <div class="alert-row">
            <span class="alert-bar" style="--c:var(--red)"></span>
            <div class="alert-body">
              <strong>${esc(v.Event)}</strong>
              <small>Worker #${esc(v.Worker_ID)} · Frame ${esc(v.Frame_Number)} (${esc(v.Timestamp_Seconds)}s)</small>
            </div>
            <span class="alert-meta">${esc(v.Timestamp)}</span>
          </div>`
          )
          .join("")
      : `<div class="muted" style="padding:14px">No zone violations recorded.</div>`;

    $("forkliftBody").innerHTML = t.forklift_report.detections.length
      ? t.forklift_report.detections
          .map(
            (d) => `<tr>
              <td class="mono">${d.frame}</td>
              <td>#${esc(d.id)}</td>
              <td class="mono">${d.conf}</td>
              <td class="mono">${d.x1},${d.y1} → ${d.x2},${d.y2}</td>
            </tr>`
          )
          .join("")
      : `<tr><td colspan="4" class="muted">No forklift detections logged.</td></tr>`;

    drawZoneMap();
  }

  function drawZoneMap() {
    const canvas = $("zoneCanvas");
    const { ctx, w, h } = setupCanvas(canvas);
    ctx.clearRect(0, 0, w, h);

    const REF_W = 1920;
    const REF_H = 1080;
    const sx = (x) => (x / REF_W) * w;
    const sy = (y) => (y / REF_H) * h;

    // Subtle floor grid
    ctx.strokeStyle = "#1d2430";
    ctx.lineWidth = 1;
    for (let x = 0; x <= REF_W; x += 160) {
      ctx.beginPath(); ctx.moveTo(sx(x), 0); ctx.lineTo(sx(x), h); ctx.stroke();
    }
    for (let y = 0; y <= REF_H; y += 135) {
      ctx.beginPath(); ctx.moveTo(0, sy(y)); ctx.lineTo(w, sy(y)); ctx.stroke();
    }

    // Restricted zone polygons
    if (state.zoneLayers.zone && state.zones?.zones) {
      state.zones.zones.forEach((zone) => {
        const pts = zone.points || [];
        if (pts.length < 3) return;
        const zw = zone.video_width || REF_W;
        const zh = zone.video_height || REF_H;
        ctx.beginPath();
        pts.forEach(([px, py], i) => {
          const x = (px / zw) * w;
          const y = (py / zh) * h;
          if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        });
        ctx.closePath();
        ctx.fillStyle = "rgba(229, 72, 77, 0.22)";
        ctx.fill();
        ctx.strokeStyle = COLORS.red;
        ctx.lineWidth = 2;
        ctx.stroke();

        // Label
        const cx = pts.reduce((a, p) => a + p[0], 0) / pts.length;
        const cy = pts.reduce((a, p) => a + p[1], 0) / pts.length;
        ctx.fillStyle = "#fff";
        ctx.font = "700 13px Barlow Condensed, sans-serif";
        ctx.textAlign = "center";
        ctx.fillText((zone.zone_name || "RESTRICTED ZONE").toUpperCase(), (cx / zw) * w, (cy / zh) * h);
      });
    }

    // Stage 1 Worker Tracks
    if (state.zoneLayers.stage1 && state.tracking?.stage1?.tracks) {
      state.tracking.stage1.tracks.forEach((tr) => {
        if (!tr.points.length) return;
        ctx.beginPath();
        tr.points.forEach((p, i) => {
          if (i === 0) ctx.moveTo(sx(p.x), sy(p.y));
          else ctx.lineTo(sx(p.x), sy(p.y));
        });
        ctx.strokeStyle = COLORS.cyan;
        ctx.lineWidth = 2;
        ctx.stroke();
        const last = tr.points[tr.points.length - 1];
        ctx.fillStyle = COLORS.cyan;
        ctx.beginPath(); ctx.arc(sx(last.x), sy(last.y), 4.5, 0, Math.PI * 2); ctx.fill();
        ctx.font = "600 11px JetBrains Mono, monospace";
        ctx.textAlign = "left";
        ctx.fillText(`W${tr.id}`, sx(last.x) + 7, sy(last.y) + 4);
      });
    }

    // Stage 2 Tracks
    if (state.zoneLayers.stage2 && state.tracking?.stage2?.tracks) {
      state.tracking.stage2.tracks.forEach((tr) => {
        if (!tr.points.length) return;
        ctx.beginPath();
        tr.points.forEach((p, i) => {
          if (i === 0) ctx.moveTo(sx(p.x), sy(p.y));
          else ctx.lineTo(sx(p.x), sy(p.y));
        });
        ctx.strokeStyle = "rgba(61, 196, 126, 0.85)";
        ctx.lineWidth = 1.6;
        ctx.setLineDash([5, 4]);
        ctx.stroke();
        ctx.setLineDash([]);
      });
    }

    // Forklift detections (Stage 3 video is 4K 3840x2160)
    if (state.zoneLayers.forklifts && state.tracking?.forklift_report?.detections) {
      const dets = state.tracking.forklift_report.detections;
      const maxX = Math.max(REF_W, ...dets.map((d) => d.x2));
      const scaleF = maxX > 2000 ? 0.5 : 1.0;
      dets.forEach((d, i) => {
        const alpha = 0.25 + 0.75 * (i / Math.max(1, dets.length - 1));
        ctx.strokeStyle = `rgba(242, 183, 5, ${alpha})`;
        ctx.lineWidth = 1.6;
        ctx.strokeRect(sx(d.x1 * scaleF), sy(d.y1 * scaleF), sx((d.x2 - d.x1) * scaleF), sy((d.y2 - d.y1) * scaleF));
      });
    }
  }

  document.querySelectorAll("[data-zlayer]").forEach((btn) =>
    btn.addEventListener("click", () => {
      const key = btn.dataset.zlayer;
      state.zoneLayers[key] = !state.zoneLayers[key];
      btn.classList.toggle("active", state.zoneLayers[key]);
      drawZoneMap();
    })
  );

  // -------------------------------------------------------------------------
  // 4. VIDEO LIBRARY & ANALYZER
  // -------------------------------------------------------------------------
  async function loadMedia() {
    const data = await api("/api/media");
    state.media = data;

    $("videoList").innerHTML = data.videos
      .map(
        (v) => `
        <div class="video-card" data-vid="${esc(v.name)}">
          <img src="${esc(v.thumb_url)}" alt="${esc(v.name)}" loading="lazy">
          <div class="vc-body">
            <b title="${esc(v.name)}">${esc(v.name)}</b>
            <small>${v.width}×${v.height} · ${v.fps} fps · ${v.duration_s}s</small>
            <small>${v.size_mb} MB · codec ${esc(v.codec)}</small>
          </div>
        </div>`
      )
      .join("");

    $("videoList").querySelectorAll(".video-card").forEach((c) =>
      c.addEventListener("click", () => selectVideo(c.dataset.vid))
    );

    $("imageGallery").innerHTML = data.images.length
      ? data.images
          .map(
            (img) => `
          <div class="img-card" data-src="${esc(img.url)}" data-cap="${esc(img.path)} (${img.size_kb} KB)">
            <img src="${esc(img.url)}" alt="${esc(img.name)}" loading="lazy">
            <span>${esc(img.name)}</span>
          </div>`
          )
          .join("")
      : `<div class="muted">No test frames found.</div>`;

    $("imageGallery").querySelectorAll(".img-card").forEach((card) =>
      card.addEventListener("click", () => {
        $("modalImg").src = card.dataset.src;
        $("modalCap").textContent = card.dataset.cap;
        $("imgModal").classList.add("open");
      })
    );

    if (data.videos.length && !state.currentVideo) {
      selectVideo(data.videos[0].name);
    }
    pollJobs();
  }

  function stopVideoStream() {
    state.isPlaying = false;
    $("vidPlayBtn").textContent = "▶ Play Stream";
    if (state.currentVideo) showVideoFrame(state.currentVideo, Number($("vidScrub").value));
  }

  function showVideoFrame(v, frameIdx) {
    $("vidImg").style.display = "block";
    $("vidPlaceholder").style.display = "none";
    $("vidImg").src = `/api/video/${encodeURIComponent(v.name)}/frame?index=${frameIdx}&w=960`;
    $("vidFrameInfo").textContent = `Frame ${frameIdx} / ${Math.max(0, v.frames - 1)}`;
  }

  function selectVideo(name) {
    const v = state.media?.videos.find((x) => x.name === name);
    if (!v) return;
    state.currentVideo = v;
    state.isPlaying = false;
    $("vidPlayBtn").textContent = "▶ Play Stream";
    $("vidTitle").textContent = v.name;
    $("vidMeta").textContent = `${v.width}×${v.height} @ ${v.fps} fps · ${v.frames} frames (${v.duration_s}s) · ${v.size_mb} MB · ${v.codec}`;
    $("vidDownload").href = v.download_url;
    $("vidScrub").max = Math.max(0, v.frames - 1);
    $("vidScrub").value = Math.min(Math.floor(v.frames / 4), Math.max(0, v.frames - 1));
    document.querySelectorAll(".video-card").forEach((c) => c.classList.toggle("active", c.dataset.vid === name));
    showVideoFrame(v, Number($("vidScrub").value));
  }

  $("vidScrub").addEventListener("input", (e) => {
    if (!state.currentVideo) return;
    if (state.isPlaying) {
      state.isPlaying = false;
      $("vidPlayBtn").textContent = "▶ Play Stream";
    }
    showVideoFrame(state.currentVideo, Number(e.target.value));
  });

  $("vidPlayBtn").addEventListener("click", () => {
    if (!state.currentVideo) return;
    if (state.isPlaying) {
      stopVideoStream();
    } else {
      state.isPlaying = true;
      $("vidPlayBtn").textContent = "⏸ Pause Stream";
      $("vidImg").style.display = "block";
      $("vidPlaceholder").style.display = "none";
      $("vidImg").src = `${state.currentVideo.stream_url}?start=${Number($("vidScrub").value)}&w=960`;
    }
  });

  $("videoInput").addEventListener("change", (e) => {
    const f = e.target.files[0];
    $("chosenFileName").textContent = f ? `${f.name} (${(f.size / 1e6).toFixed(1)} MB)` : "MP4, AVI, MOV or MKV (max 250 MB)";
  });

  $("analyzeForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const file = $("videoInput").files[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("video", file);
    $("analyzeBtn").disabled = true;
    $("analyzeBtn").textContent = "Uploading...";
    try {
      await api("/api/analyze", { method: "POST", body: fd });
      $("videoInput").value = "";
      $("chosenFileName").textContent = "Job queued — monitoring progress below.";
      pollJobs();
    } catch (err) {
      alert("Upload failed: " + err.message);
    } finally {
      $("analyzeBtn").disabled = false;
      $("analyzeBtn").textContent = "Start AI Safety Analysis";
    }
  });

  let jobTimer = null;
  async function pollJobs() {
    clearTimeout(jobTimer);
    try {
      const { jobs } = await api("/api/jobs");
      if (!jobs.length) return;
      $("jobsWrap").innerHTML = jobs
        .map((j) => {
          const pillCls = j.status === "completed" ? "live" : j.status === "failed" ? "crit" : "ppe";
          return `
          <div class="job-card">
            <div class="job-top"><strong>${esc(j.original_name)}</strong><span class="pill ${pillCls}">${esc(j.status.toUpperCase())} ${j.progress}%</span></div>
            <div class="bar-track"><div class="bar-fill" style="width:${j.progress}%;background:${j.status === "failed" ? "var(--red)" : j.status === "completed" ? "var(--green)" : "var(--amber)"}"></div></div>
            ${j.logs.length ? `<div class="job-logs">${esc(j.logs.slice(-6).join("\n"))}</div>` : ""}
          </div>`;
        })
        .join("");

      if (jobs.some((j) => j.status === "queued" || j.status === "running")) {
        jobTimer = setTimeout(pollJobs, 2500);
      }
    } catch (err) {
      console.error(err);
    }
  }

  // Modal close
  $("modalClose").addEventListener("click", () => $("imgModal").classList.remove("open"));
  $("imgModal").addEventListener("click", (e) => { if (e.target.id === "imgModal") $("imgModal").classList.remove("open"); });

  // -------------------------------------------------------------------------
  // 5. REPORTS & MODELS
  // -------------------------------------------------------------------------
  async function loadReports() {
    const data = await api("/api/reports");
    state.reports = data;

    const pillClass = (cat) => (cat.includes("PPE") ? "ppe" : cat.includes("Live") ? "live" : "trk");
    $("reportsBody").innerHTML = data.reports
      .map(
        (r) => `<tr>
          <td class="mono">${esc(r.name)}</td>
          <td><span class="pill ${pillClass(r.category)}">${esc(r.category)}</span></td>
          <td>${r.rows.toLocaleString()}</td>
          <td class="mono">${r.size_kb} KB</td>
          <td class="mono">${esc(r.modified)}</td>
          <td>
            <button class="btn btn-sm" data-prev="${esc(r.preview_url)}">Preview</button>
            <a class="btn btn-sm" href="${esc(r.download_url)}" download>↓ CSV</a>
          </td>
        </tr>`
      )
      .join("");

    $("reportsBody").querySelectorAll("[data-prev]").forEach((btn) =>
      btn.addEventListener("click", () => previewReport(btn.dataset.prev))
    );

    $("modelsBody").innerHTML = data.models
      .map(
        (m) => `<tr>
          <td class="mono">${esc(m.name)} ${m.duplicate ? '<span class="pill">copy</span>' : ""}</td>
          <td class="mono muted">${esc(m.path)}</td>
          <td class="mono">${m.size_mb} MB</td>
        </tr>`
      )
      .join("");
  }

  async function previewReport(url) {
    const data = await api(url);
    $("reportPreviewPanel").style.display = "flex";
    $("previewTitle").textContent = data.name;
    $("previewSub").textContent = `Showing ${data.rows.length} row(s)${data.truncated ? " (truncated)" : ""}`;
    $("previewDownload").href = data.download_url;
    $("previewHead").innerHTML = `<tr>${data.headers.map((h) => `<th>${esc(h)}</th>`).join("")}</tr>`;
    $("previewBody").innerHTML = data.rows.length
      ? data.rows.map((r) => `<tr>${data.headers.map((h) => `<td class="mono">${esc(r[h])}</td>`).join("")}</tr>`).join("")
      : `<tr><td colspan="${Math.max(1, data.headers.length)}" class="muted">Header-only CSV (no rows recorded yet).</td></tr>`;
    $("reportPreviewPanel").scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  $("closePreviewBtn").addEventListener("click", () => { $("reportPreviewPanel").style.display = "none"; });

  // -------------------------------------------------------------------------
  // 6. PROFESSIONAL 3D FLOOR TWIN (Three.js + Raycasting + Live Feed)
  // -------------------------------------------------------------------------
  function initTwin() {
    state.twinStarted = true;
    const cv = $("twinCanvas");
    const viewport = $("twinViewport");

    if (typeof window.THREE === "undefined") {
      $("twinSource").textContent = "2D RADAR FALLBACK (OFFLINE)";
      const ctx = cv.getContext("2d");
      let t = 0;
      const draw2d = () => {
        const w = (cv.width = viewport.clientWidth || 640);
        const h = (cv.height = viewport.clientHeight || 420);
        ctx.fillStyle = "#11161d";
        ctx.fillRect(0, 0, w, h);
        const px = (x) => ((x + 20) / 40) * w;
        const py = (z) => ((z + 14) / 28) * h;
        ctx.fillStyle = "rgba(61,196,126,0.18)"; ctx.fillRect(px(-17), py(2), w * 0.3, h * 0.28);
        ctx.fillStyle = "rgba(229,72,77,0.2)"; ctx.fillRect(px(6), py(0), w * 0.3, h * 0.36);
        ctx.fillStyle = "rgba(242,183,5,0.12)"; ctx.fillRect(px(-18), py(-5.5), w * 0.9, h * 0.14);
        t += 0.015;
        const fx = Math.sin(t * 0.6) * 14;
        ctx.fillStyle = COLORS.amber; ctx.fillRect(px(fx) - 10, py(-3.5) - 7, 20, 14);
        ctx.strokeStyle = COLORS.amber; ctx.beginPath(); ctx.arc(px(fx), py(-3.5), 40, 0, Math.PI * 2); ctx.stroke();
        if (state.view === "twin") requestAnimationFrame(draw2d);
      };
      draw2d();
      return;
    }

    const THREE = window.THREE;
    const W = 42, D = 30;
    const ren = new THREE.WebGLRenderer({ canvas: cv, antialias: true, powerPreference: "high-performance" });
    ren.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    ren.shadowMap.enabled = true;
    ren.shadowMap.type = THREE.PCFSoftShadowMap;
    ren.toneMapping = THREE.ACESFilmicToneMapping;
    ren.toneMappingExposure = 1.08;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0d1218);
    scene.fog = new THREE.Fog(0x0d1218, 56, 128);
    const cam = new THREE.PerspectiveCamera(44, 1, 0.1, 300);

    // Rich industrial lighting
    scene.add(new THREE.HemisphereLight(0xbcd6f2, 0x192029, 0.85));
    const sun = new THREE.DirectionalLight(0xfff4e0, 1.15);
    sun.position.set(-18, 36, 18);
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    Object.assign(sun.shadow.camera, { left: -30, right: 30, top: 26, bottom: -26, near: 4, far: 95 });
    sun.shadow.bias = -0.0005;
    scene.add(sun);

    const rim = new THREE.DirectionalLight(0x5da9e9, 0.45);
    rim.position.set(24, 18, -20);
    scene.add(rim);

    // Procedural concrete floor texture with expansion joints & walkways
    function makeFloorTexture() {
      const c = document.createElement("canvas");
      c.width = 1024; c.height = 1024;
      const g = c.getContext("2d");
      g.fillStyle = "#1c232c";
      g.fillRect(0, 0, 1024, 1024);
      for (let i = 0; i < 16000; i++) {
        const x = Math.random() * 1024, y = Math.random() * 1024;
        const v = 24 + Math.floor(Math.random() * 18);
        g.fillStyle = `rgba(${v},${v + 6},${v + 12},0.35)`;
        g.fillRect(x, y, 2, 2);
      }
      g.strokeStyle = "rgba(10,14,19,0.55)";
      g.lineWidth = 3;
      for (let p = 0; p <= 1024; p += 128) {
        g.beginPath(); g.moveTo(p, 0); g.lineTo(p, 1024); g.stroke();
        g.beginPath(); g.moveTo(0, p); g.lineTo(1024, p); g.stroke();
      }
      const fy = ((-3.5 + D / 2) / D) * 1024;
      g.strokeStyle = "rgba(242,183,5,0.6)";
      g.lineWidth = 5;
      g.setLineDash([28, 18]);
      g.beginPath(); g.moveTo(48, fy - 68); g.lineTo(976, fy - 68); g.stroke();
      g.beginPath(); g.moveTo(48, fy + 68); g.lineTo(976, fy + 68); g.stroke();
      g.setLineDash([]);
      const tex = new THREE.CanvasTexture(c);
      tex.anisotropy = 4;
      return tex;
    }

    function makeHazardTexture(hexA = "#f2b705", hexB = "#15191f") {
      const c = document.createElement("canvas");
      c.width = 128; c.height = 128;
      const g = c.getContext("2d");
      g.fillStyle = hexB;
      g.fillRect(0, 0, 128, 128);
      g.fillStyle = hexA;
      for (let i = -128; i < 256; i += 32) {
        g.beginPath();
        g.moveTo(i, 0); g.lineTo(i + 16, 0);
        g.lineTo(i - 48, 128); g.lineTo(i - 64, 128);
        g.closePath(); g.fill();
      }
      const tex = new THREE.CanvasTexture(c);
      tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
      tex.repeat.set(8, 1);
      return tex;
    }

    const M = (c, o = {}) => new THREE.MeshStandardMaterial(Object.assign({ color: c, roughness: 0.65, metalness: 0.25 }, o));
    const box = (w, h, d, m, x, y, z, p = scene) => {
      const b = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m);
      b.position.set(x, y, z);
      b.castShadow = b.receiveShadow = true;
      p.add(b);
      return b;
    };

    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(W, D),
      new THREE.MeshStandardMaterial({ map: makeFloorTexture(), roughness: 0.88, metalness: 0.08 })
    );
    floor.rotation.x = -Math.PI / 2;
    floor.receiveShadow = true;
    scene.add(floor);
    box(W + 0.6, 0.5, D + 0.6, M(0x11151b, { roughness: 0.9 }), 0, -0.26, 0);

    const grid = new THREE.GridHelper(W, W / 2, 0x3b4d63, 0x242e3b);
    grid.scale.z = D / W;
    grid.position.y = 0.018;
    grid.material.opacity = 0.45;
    grid.material.transparent = true;
    scene.add(grid);

    const wm = M(0x232b35, { roughness: 0.8 });
    const colM = M(0x3a4656, { metalness: 0.55, roughness: 0.4 });
    box(W, 2.8, 0.45, wm, 0, 1.4, -D / 2);
    box(W, 0.2, 0.52, M(0xf2b705), 0, 0.1, -D / 2 + 0.04);
    box(0.45, 2.8, D, wm, -W / 2, 1.4, 0);
    box(0.45, 2.8, D, wm, W / 2, 1.4, 0);

    for (let x = -W / 2 + 1; x <= W / 2 - 1; x += 10) {
      for (const z of [-D / 2, D / 2]) {
        box(0.75, 8.2, 0.75, colM, x, 4.1, z);
        box(1.1, 0.3, 1.1, M(0xf2b705), x, 0.15, z);
      }
      box(0.28, 0.35, D, M(0x2b3644, { metalness: 0.6 }), x, 8.1, 0);
      const strip = new THREE.Mesh(
        new THREE.BoxGeometry(0.18, 0.08, 12),
        new THREE.MeshBasicMaterial({ color: 0xdbeeff })
      );
      strip.position.set(x, 7.86, 0);
      scene.add(strip);
    }

    const racks = new THREE.Group();
    scene.add(racks);
    const crateColors = [0x8b6239, 0x2c5c85, 0x51683b, 0x6b5344, 0x3b4d61];
    for (let i = 0; i < 5; i++) {
      const x = -14 + i * 7;
      [-2.6, 2.6].forEach((ox) => box(0.2, 5.2, 1.65, M(0xf2b705, { metalness: 0.35 }), x + ox, 2.6, -10.4, racks));
      for (let lv = 0; lv < 3; lv++) {
        const y = 0.5 + lv * 1.65;
        box(5.4, 0.14, 1.7, M(0xe07a16), x, y, -10.4, racks);
        box(2.2, 0.12, 1.35, M(0x6e5336), x - 1.25, y + 0.13, -10.4, racks);
        box(2.0, 0.95, 1.2, M(crateColors[(i + lv) % crateColors.length]), x - 1.25, y + 0.66, -10.4, racks);
        if ((i + lv) % 3 !== 0) {
          box(2.2, 0.12, 1.35, M(0x6e5336), x + 1.25, y + 0.13, -10.4, racks);
          box(1.9, 0.8 + ((i + lv) % 2) * 0.25, 1.15, M(crateColors[(i + lv + 2) % crateColors.length]), x + 1.25, y + 0.62, -10.4, racks);
        }
      }
      [-2.9, 2.9].forEach((ox) => {
        const b = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.14, 0.95, 12), M(0xf2b705));
        b.position.set(x + ox, 0.475, -9.2);
        b.castShadow = true;
        racks.add(b);
      });
    }

    const conveyor = new THREE.Group();
    scene.add(conveyor);
    const convX = -11, convZ = 10.6;
    box(13.5, 0.28, 1.65, M(0x161b22), convX, 0.9, convZ, conveyor);
    box(13.5, 0.12, 0.12, M(0x4b596b, { metalness: 0.7 }), convX, 1.08, convZ - 0.86, conveyor);
    box(13.5, 0.12, 0.12, M(0x4b596b, { metalness: 0.7 }), convX, 1.08, convZ + 0.86, conveyor);
    for (let lx = -6; lx <= 6; lx += 3) {
      box(0.18, 0.9, 1.35, M(0x3a4656), convX + lx, 0.45, convZ, conveyor);
    }
    const movingBoxes = [];
    for (let i = 0; i < 4; i++) {
      const mbox = box(0.9, 0.65, 0.9, M(i % 2 === 0 ? 0x9b6d3f : 0x2f6999), convX - 5 + i * 3.4, 1.36, convZ, conveyor);
      movingBoxes.push({ mesh: mbox, offset: i * 3.3 });
    }
    const beacons = [];
    [[-16.2, 1.8], [-16.2, -0.8], [16.8, -8.5]].forEach(([mx, mz], idx) => {
      box(3.2, 2.2, 2.0, M(0x28435e, { metalness: 0.5 }), mx, 1.1, mz, conveyor);
      box(2.4, 0.9, 0.12, M(0x11161d), mx, 1.4, mz + 1.02, conveyor);
      const bColor = idx === 2 ? 0xf2b705 : 0x3dc47e;
      const bMesh = new THREE.Mesh(
        new THREE.SphereGeometry(0.16, 12, 12),
        new THREE.MeshBasicMaterial({ color: bColor })
      );
      bMesh.position.set(mx, 2.55, mz);
      conveyor.add(bMesh);
      const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.35, 8), M(0x3a4656));
      pole.position.set(mx, 2.32, mz);
      conveyor.add(pole);
      beacons.push(bMesh);
    });

    const zdef = [
      { n: "SAFE ZONE", c: 0x3dc47e, x: -11, z: 5.8, w: 12, d: 7.4 },
      { n: "RESTRICTED AREA", c: 0xe5484d, x: 12, z: 5.4, w: 12.5, d: 10.2 },
      { n: "FORKLIFT LANE", c: 0xf2b705, x: 0, z: -3.5, w: 38, d: 4.2 },
    ];
    const zones = new THREE.Group();
    scene.add(zones);

    const makeLabel = (txt, col, scaleW = 7.2) => {
      const c = document.createElement("canvas");
      c.width = 512; c.height = 96;
      const g = c.getContext("2d");
      g.fillStyle = "rgba(11,15,21,0.78)";
      g.strokeStyle = "#" + col.toString(16).padStart(6, "0");
      g.lineWidth = 4;
      g.fillRect(16, 12, 480, 72);
      g.strokeRect(16, 12, 480, 72);
      g.font = '700 40px "Barlow Condensed", sans-serif';
      g.fillStyle = "#" + col.toString(16).padStart(6, "0");
      g.textAlign = "center";
      g.fillText(txt, 256, 62);
      const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), transparent: true, depthTest: false }));
      s.scale.set(scaleW, 1.35, 1);
      return s;
    };

    const hazardRed = makeHazardTexture("#e5484d", "#18141a");
    zdef.forEach((z) => {
      const p = new THREE.Mesh(
        new THREE.PlaneGeometry(z.w, z.d),
        new THREE.MeshBasicMaterial({ color: z.c, transparent: true, opacity: z.n === "FORKLIFT LANE" ? 0.08 : 0.16, side: 2 })
      );
      p.rotation.x = -Math.PI / 2;
      p.position.set(z.x, 0.04, z.z);
      zones.add(p);

      const e = new THREE.LineSegments(
        new THREE.EdgesGeometry(new THREE.PlaneGeometry(z.w, z.d)),
        new THREE.LineBasicMaterial({ color: z.c })
      );
      e.rotation.x = -Math.PI / 2;
      e.position.set(z.x, 0.06, z.z);
      zones.add(e);

      if (z.n === "RESTRICTED AREA") {
        const stripMat = new THREE.MeshBasicMaterial({ map: hazardRed });
        const top = new THREE.Mesh(new THREE.PlaneGeometry(z.w + 0.4, 0.35), stripMat);
        top.rotation.x = -Math.PI / 2; top.position.set(z.x, 0.055, z.z - z.d / 2); zones.add(top);
        const bot = top.clone(); bot.position.z = z.z + z.d / 2; zones.add(bot);
      }

      const l = makeLabel(z.n, z.c, z.n === "FORKLIFT LANE" ? 6.8 : 6.4);
      l.position.set(z.x, 1.75, z.z + (z.n === "FORKLIFT LANE" ? -2.4 : 0));
      zones.add(l);
    });

    const cameras = new THREE.Group();
    scene.add(cameras);
    [[-16, 7.2, -13.5, 0.65], [16, 7.2, -13.5, -0.65], [16, 7.2, 12.5, -2.5]].forEach(([cx, cy, cz, yaw]) => {
      const mount = new THREE.Group();
      mount.position.set(cx, cy, cz);
      mount.rotation.y = yaw;
      box(0.32, 0.24, 0.65, M(0xdfe6ee), 0, 0, 0, mount);
      const lens = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.11, 0.12, 12), M(0x11161d));
      lens.rotation.x = Math.PI / 2; lens.position.z = 0.35; mount.add(lens);
      const fov = new THREE.Mesh(
        new THREE.ConeGeometry(4.2, 9.5, 24, 1, true),
        new THREE.MeshBasicMaterial({ color: 0x4cc2e8, transparent: true, opacity: 0.055, side: THREE.DoubleSide, depthWrite: false })
      );
      fov.position.set(0, -3.5, 3.8);
      fov.rotation.x = -0.65;
      mount.add(fov);
      cameras.add(mount);
    });

    const inRect = (p, z) => Math.abs(p.x - z.x) < z.w / 2 && Math.abs(p.z - z.z) < z.d / 2;
    const radii = new THREE.Group();
    scene.add(radii);

    function patrol(pts, speed) {
      return {
        pts, i: 0, speed,
        step(o, dt) {
          const t = pts[this.i];
          const dx = t[0] - o.position.x, dz = t[1] - o.position.z;
          const d = Math.hypot(dx, dz);
          if (d < 0.25) { this.i = (this.i + 1) % pts.length; return; }
          const s = Math.min(d, this.speed * dt);
          o.position.x += (dx / d) * s;
          o.position.z += (dz / d) * s;
          o.rotation.y = Math.atan2(dx, dz);
        },
      };
    }

    function makeTag(txt, bgColor = "#141b24") {
      const c = document.createElement("canvas");
      c.width = 256; c.height = 56;
      const g = c.getContext("2d");
      g.fillStyle = bgColor;
      g.strokeStyle = "#4cc2e8";
      g.lineWidth = 3;
      g.fillRect(6, 6, 244, 44);
      g.strokeRect(6, 6, 244, 44);
      g.font = '700 24px "JetBrains Mono", monospace';
      g.fillStyle = "#ffffff";
      g.textAlign = "center";
      g.fillText(txt, 128, 36);
      const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), transparent: true, depthTest: false }));
      s.scale.set(2.3, 0.5, 1);
      return s;
    }

    const pickables = [];
    const workers = [
      { id: "W-01", n: "W-01 Tanaka", ppe: "Helmet ✓ · Vest ✓", pts: [[-14, 5.2], [-8, 7.6], [-8, 3.8], [-14, 7.4]], speed: 2.1, vest: 0xff7a1a },
      { id: "W-02", n: "W-02 Sato", ppe: "Helmet ✓ · Vest ✓", pts: [[-5.5, 0.2], [-5.5, -7.2], [2.5, -7.2], [2.5, 0.2]], speed: 1.75, vest: 0x3dc47e },
      { id: "W-03", n: "W-03 Suzuki", ppe: "Helmet ✓ · Vest ⚠", pts: [[4.5, 7.5], [8.5, 5.8], [13.5, 4.2], [16.2, 8.2], [9.2, 2.2], [4.5, 5.5]], speed: 1.6, vest: 0xf2b705 },
    ].map((cfg) => {
      const g = new THREE.Group();
      box(0.22, 0.72, 0.24, M(0x23354d), -0.15, 0.36, 0, g);
      box(0.22, 0.72, 0.24, M(0x23354d), 0.15, 0.36, 0, g);
      box(0.62, 0.78, 0.36, M(cfg.vest), 0, 1.08, 0, g);
      box(0.64, 0.1, 0.38, M(0xe8f4ff, { emissive: 0x22303c }), 0, 1.0, 0, g);
      const head = new THREE.Mesh(new THREE.SphereGeometry(0.21, 16, 12), M(0xe0b58d));
      head.position.y = 1.68; g.add(head);
      const hat = new THREE.Mesh(
        new THREE.SphereGeometry(0.24, 16, 10, 0, Math.PI * 2, 0, Math.PI / 2),
        M(0xf7f9fc, { roughness: 0.3 })
      );
      hat.position.y = 1.73; g.add(hat);
      const statusRing = new THREE.Mesh(
        new THREE.RingGeometry(0.58, 0.74, 32),
        new THREE.MeshBasicMaterial({ color: 0x4cc2e8, transparent: true, opacity: 0.85, side: 2 })
      );
      statusRing.rotation.x = -Math.PI / 2;
      statusRing.position.y = 0.07;
      g.add(statusRing);
      const tag = makeTag(cfg.id);
      tag.position.set(0, 2.45, 0);
      g.add(tag);

      g.position.set(cfg.pts[0][0], 0, cfg.pts[0][1]);
      g.traverse((ch) => { ch.userData = { entityType: "worker", id: cfg.id }; });
      scene.add(g);
      pickables.push(g);
      return { id: cfg.id, n: cfg.n, ppe: cfg.ppe, g, statusRing, m: patrol(cfg.pts, cfg.speed), zone: "Safe zone", dist: 99, phase: Math.random() * 6 };
    });

    const fk = new THREE.Group();
    box(1.9, 1.0, 2.7, M(0xf2b705, { roughness: 0.35, metalness: 0.25 }), 0, 0.82, -0.1, fk);
    box(1.92, 0.28, 0.65, M(0x1f242c), 0, 0.65, -1.25, fk);
    [[-0.88, 0.85], [0.88, 0.85], [-0.88, -1.0], [0.88, -1.0]].forEach(([wx, wz]) => {
      const wh = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.42, 0.28, 18), M(0x12161b, { roughness: 0.9 }));
      wh.rotation.z = Math.PI / 2; wh.position.set(wx, 0.42, wz); wh.castShadow = true; fk.add(wh);
    });
    [[-0.82, 0.72], [0.82, 0.72], [-0.82, -0.92], [0.82, -0.92]].forEach(([px, pz]) => {
      box(0.09, 1.35, 0.09, M(0x1f242c), px, 1.98, pz, fk);
    });
    box(1.74, 0.09, 1.74, M(0x1f242c), 0, 2.65, -0.1, fk);
    [-0.55, 0.55].forEach((mx) => {
      box(0.11, 2.65, 0.14, M(0x2a323c, { metalness: 0.65 }), mx, 1.65, 1.35, fk);
      box(0.16, 0.08, 1.7, M(0x6b7785, { metalness: 0.7 }), mx * 0.72, 0.24, 2.15, fk);
    });
    [-0.55, 0.55].forEach((hx) => {
      const hl = new THREE.Mesh(new THREE.SphereGeometry(0.09, 8, 8), new THREE.MeshBasicMaterial({ color: 0xfff6c7 }));
      hl.position.set(hx, 1.15, 1.27); fk.add(hl);
    });
    const fkBeacon = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.16, 0.24, 12), new THREE.MeshBasicMaterial({ color: 0xffa500 }));
    fkBeacon.position.set(0, 2.82, -0.1); fk.add(fkBeacon);
    const fkTag = makeTag("FL-01", "#241d0a");
    fkTag.position.set(0, 3.55, -0.1); fk.add(fkTag);
    fk.position.set(-16, 0, -3.5);
    fk.traverse((ch) => { ch.userData = { entityType: "forklift", id: "FL-01" }; });
    scene.add(fk);
    pickables.push(fk);

    const forkM = patrol([[-16.5, -3.5], [16.5, -3.5], [16.5, -3.5], [-16.5, -3.5]], 3.0);

    let warnRadius = 4.8;
    const critRadius = 2.6;
    const warnRing = new THREE.Mesh(
      new THREE.RingGeometry(warnRadius - 0.16, warnRadius, 64),
      new THREE.MeshBasicMaterial({ color: 0xf2b705, transparent: true, opacity: 0.75, side: 2 })
    );
    warnRing.rotation.x = -Math.PI / 2; warnRing.position.y = 0.085; radii.add(warnRing);

    const warnFill = new THREE.Mesh(
      new THREE.CircleGeometry(warnRadius, 64),
      new THREE.MeshBasicMaterial({ color: 0xf2b705, transparent: true, opacity: 0.05, side: 2 })
    );
    warnFill.rotation.x = -Math.PI / 2; warnFill.position.y = 0.06; radii.add(warnFill);

    const critRing = new THREE.Mesh(
      new THREE.RingGeometry(critRadius - 0.14, critRadius, 48),
      new THREE.MeshBasicMaterial({ color: 0xe5484d, transparent: true, opacity: 0.78, side: 2 })
    );
    critRing.rotation.x = -Math.PI / 2; critRing.position.y = 0.09; radii.add(critRing);

    const rebuildWarnRing = (r) => {
      warnRadius = r;
      warnRing.geometry.dispose();
      warnFill.geometry.dispose();
      warnRing.geometry = new THREE.RingGeometry(r - 0.16, r, 64);
      warnFill.geometry = new THREE.CircleGeometry(r, 64);
    };

    let sph = { t: 0.65, p: 0.92, r: 44 }, goalSph = { ...sph }, mode = "orbit";
    const tgt = new THREE.Vector3(0, 0.5, 0);
    const setCam = (dt) => {
      if (mode === "fork") {
        cam.position.set(fk.position.x - Math.sin(fk.rotation.y) * 1.4, 3.3, fk.position.z - Math.cos(fk.rotation.y) * 1.4);
        cam.lookAt(fk.position.x + Math.sin(fk.rotation.y) * 10, 0.8, fk.position.z + Math.cos(fk.rotation.y) * 10);
        return;
      }
      if (mode === "sweep") goalSph.t += dt * 0.14;
      const ease = Math.min(1, dt * 6);
      sph.t += (goalSph.t - sph.t) * ease;
      sph.p += (goalSph.p - sph.p) * ease;
      sph.r += (goalSph.r - sph.r) * ease;
      cam.position.set(
        tgt.x + sph.r * Math.sin(sph.p) * Math.sin(sph.t),
        tgt.y + sph.r * Math.cos(sph.p),
        tgt.z + sph.r * Math.sin(sph.p) * Math.cos(sph.t)
      );
      cam.lookAt(tgt);
    };

    let drag = null, downPos = null;
    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    let selectedEntity = null;

    cv.onpointerdown = (e) => { drag = [e.clientX, e.clientY]; downPos = [e.clientX, e.clientY]; cv.setPointerCapture(e.pointerId); cv.style.cursor = "grabbing"; };
    cv.onpointerup = (e) => {
      if (downPos && Math.hypot(e.clientX - downPos[0], e.clientY - downPos[1]) < 5) {
        const rect = cv.getBoundingClientRect();
        pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
        pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
        raycaster.setFromCamera(pointer, cam);
        const hits = raycaster.intersectObjects(pickables, true);
        selectedEntity = hits.length ? hits[0].object.userData.id : null;
        renderSelected();
      }
      drag = null; downPos = null; cv.style.cursor = "grab";
    };
    cv.onpointermove = (e) => {
      if (!drag || mode === "fork") return;
      if (mode === "sweep") mode = "orbit";
      goalSph.t -= (e.clientX - drag[0]) * 0.0065;
      goalSph.p = Math.max(0.14, Math.min(1.44, goalSph.p - (e.clientY - drag[1]) * 0.0065));
      drag = [e.clientX, e.clientY];
    };
    cv.onwheel = (e) => { e.preventDefault(); goalSph.r = Math.max(12, Math.min(72, goalSph.r + e.deltaY * 0.03)); };

    document.querySelectorAll("[data-cam]").forEach((b) =>
      b.addEventListener("click", () => {
        document.querySelectorAll("[data-cam]").forEach((x) => x.classList.toggle("active", x === b));
        mode = b.dataset.cam;
        if (mode === "top") { goalSph.p = 0.14; goalSph.r = 50; }
        if (mode === "orbit") { goalSph.p = 0.92; goalSph.t = 0.65; goalSph.r = 44; }
        if (mode === "sweep") { goalSph.p = 0.95; goalSph.r = 42; }
      })
    );
    $("twinResetCam")?.addEventListener("click", () => {
      mode = "orbit";
      goalSph = { t: 0.65, p: 0.92, r: 44 };
      document.querySelectorAll("[data-cam]").forEach((x) => x.classList.toggle("active", x.dataset.cam === "orbit"));
    });

    const lay = { zones, radius: radii, cameras, racks, conveyor, grid };
    document.querySelectorAll("[data-layer]").forEach((b) =>
      b.addEventListener("click", () => {
        b.classList.toggle("active");
        if (lay[b.dataset.layer]) lay[b.dataset.layer].visible = b.classList.contains("active");
      })
    );

    let paused = false, simSpeed = 1;
    $("twinPauseBtn")?.addEventListener("click", (e) => {
      paused = !paused;
      e.target.textContent = paused ? "▶ Resume" : "⏸ Pause";
      e.target.classList.toggle("active", !paused);
    });
    document.querySelectorAll("[data-speed]").forEach((b) =>
      b.addEventListener("click", () => {
        simSpeed = Number(b.dataset.speed);
        document.querySelectorAll("[data-speed]").forEach((x) => x.classList.toggle("active", x === b));
      })
    );
    $("radiusSlider")?.addEventListener("input", (e) => {
      const val = Number(e.target.value);
      $("radiusVal").textContent = `${val.toFixed(1)} m`;
      rebuildWarnRing(val);
    });

    const resize = () => {
      const w = viewport.clientWidth, h = viewport.clientHeight;
      if (!w || !h) return;
      ren.setSize(w, h, false);
      cam.aspect = w / h;
      cam.updateProjectionMatrix();
    };
    window.addEventListener("resize", resize);
    resize();

    let liveMode = false, livePayload = null;
    setInterval(async () => {
      try {
        const d = await api("/api/detections");
        if (d.source !== "simulation" && (d.workers?.length || d.forklifts?.length)) {
          liveMode = true; livePayload = d;
          $("twinSource").textContent = "LIVE AI FEED";
          $("twinSource").style.color = COLORS.green;
        } else {
          liveMode = false;
          $("twinSource").textContent = "SIMULATION FEED";
          $("twinSource").style.color = COLORS.cyan;
        }
      } catch {
        liveMode = false;
      }
    }, 500);

    const events = [];
    let ttab = "alerts", active = {}, samples = 0, safeSamples = 0, lastUI = 0;
    const nowTS = () => new Date().toLocaleTimeString("en-GB");
    const raise = (key, on, lvl, title, sub) => {
      if (on && !active[key]) {
        active[key] = { lvl, title, sub, t: nowTS() };
        events.unshift({ lvl, title, sub, t: nowTS() });
        if (events.length > 40) events.pop();
      } else if (!on && active[key]) {
        events.unshift({ lvl: "ok", title: "Cleared: " + active[key].title, sub: active[key].sub, t: nowTS() });
        delete active[key];
      }
    };

    const renderSelected = () => {
      const boxEl = $("twinSelected");
      if (!boxEl) return;
      if (!selectedEntity) { boxEl.style.display = "none"; return; }
      if (selectedEntity === "FL-01") {
        boxEl.style.display = "block";
        boxEl.innerHTML = `<div class="sc-top"><strong>FL-01 Forklift</strong><span class="pill ppe">VEHICLE</span></div>
          <div class="sc-grid">
            <div><span>Position X / Z</span><b>${fk.position.x.toFixed(1)}, ${fk.position.z.toFixed(1)} m</b></div>
            <div><span>Warning Radius</span><b>${warnRadius.toFixed(1)} m</b></div>
            <div><span>Speed</span><b>${(3.0 * simSpeed).toFixed(1)} m/s</b></div>
            <div><span>Feed</span><b>${liveMode ? "Live YOLO" : "Sim"}</b></div>
          </div>`;
        return;
      }
      const w = workers.find((x) => x.id === selectedEntity);
      if (!w) { boxEl.style.display = "none"; return; }
      boxEl.style.display = "block";
      const cls = w.zone === "Restricted area" || w.dist < critRadius ? "crit" : w.dist < warnRadius ? "ppe" : "live";
      boxEl.innerHTML = `<div class="sc-top"><strong>${esc(w.n)}</strong><span class="pill ${cls}">${esc(w.zone)}</span></div>
        <div class="sc-grid">
          <div><span>Position X / Z</span><b>${w.g.position.x.toFixed(1)}, ${w.g.position.z.toFixed(1)} m</b></div>
          <div><span>Forklift Dist</span><b>${w.dist.toFixed(1)} m</b></div>
          <div><span>PPE Status</span><b>${esc(w.ppe)}</b></div>
          <div><span>Track ID</span><b>${esc(w.id)}</b></div>
        </div>`;
    };

    const renderSide = () => {
      const keys = Object.keys(active);
      const crit = keys.some((k) => active[k].lvl === "crit");
      $("twWorkers").textContent = workers.length;
      $("twForklifts").textContent = 1;
      $("twAlerts").textContent = keys.length;
      $("twCompliance").textContent = samples ? `${Math.round((safeSamples / samples) * 100)}%` : "100%";
      const b = $("twinBanner");
      b.textContent = keys.length ? (crit ? "CRITICAL ALERT" : "WARNING") : "ALL CLEAR";
      b.classList.toggle("bad", keys.length > 0);

      renderSelected();

      const col = { crit: "var(--red)", warn: "var(--amber)", ok: "var(--green)" };
      if (ttab === "alerts") {
        $("twinList").innerHTML = events.length
          ? events.map((e) => `<div class="alert-row"><span class="alert-bar" style="--c:${col[e.lvl]}"></span>
              <div class="alert-body"><strong>${esc(e.title)}</strong><small>${esc(e.sub)}</small></div>
              <span class="alert-meta">${esc(e.t)}</span></div>`).join("")
          : `<div class="muted" style="padding:14px">No events yet. Zone entries and proximity warnings appear here.</div>`;
      } else if (ttab === "workers") {
        $("twinList").innerHTML = workers.map((w) => `<div class="alert-row clickable ${selectedEntity === w.id ? "selected" : ""}" data-pick="${esc(w.id)}">
          <span class="alert-bar" style="--c:${w.zone === "Restricted area" ? "var(--red)" : w.dist < warnRadius ? "var(--amber)" : "var(--cyan)"}"></span>
          <div class="alert-body"><strong>${esc(w.n)}</strong><small>${esc(w.zone)} · Forklift ${w.dist.toFixed(1)} m · ${esc(w.ppe)}</small></div></div>`).join("");
      } else {
        $("twinList").innerHTML = `<div class="alert-row clickable ${selectedEntity === "FL-01" ? "selected" : ""}" data-pick="FL-01">
          <span class="alert-bar" style="--c:var(--amber)"></span>
          <div class="alert-body"><strong>FL-01 Forklift</strong>
          <small>Pos ${fk.position.x.toFixed(1)}, ${fk.position.z.toFixed(1)} m · Warning ${warnRadius.toFixed(1)} m</small></div></div>`;
      }
      $("twinList").querySelectorAll("[data-pick]").forEach((el) =>
        el.addEventListener("click", () => { selectedEntity = el.dataset.pick; renderSide(); })
      );
    };

    document.querySelectorAll("[data-ttab]").forEach((b) =>
      b.addEventListener("click", () => {
        ttab = b.dataset.ttab;
        document.querySelectorAll("[data-ttab]").forEach((x) => x.classList.toggle("active", x === b));
        renderSide();
      })
    );

    let last = performance.now(), fpsFrames = 0, fpsLast = performance.now(), animClock = 0;
    function loop(now) {
      const rawDt = Math.min((now - last) / 1000, 0.1);
      last = now;
      const dt = paused ? 0 : rawDt * simSpeed;
      animClock += dt;

      movingBoxes.forEach((b) => {
        const travel = (animClock * 1.4 + b.offset) % 13.0;
        b.mesh.position.x = convX - 6.2 + travel;
      });

      if (liveMode && livePayload) {
        (livePayload.workers || []).slice(0, workers.length).forEach((w, i) => { workers[i].g.position.set(w.x, 0, w.z); });
        if (livePayload.forklifts?.length) fk.position.set(livePayload.forklifts[0].x, 0, livePayload.forklifts[0].z);
      } else if (!paused) {
        workers.forEach((w) => {
          w.m.step(w.g, dt);
          w.g.position.y = Math.abs(Math.sin(animClock * 5.2 + w.phase)) * 0.04;
        });
        forkM.step(fk, dt);
      }

      warnRing.position.x = warnFill.position.x = critRing.position.x = fk.position.x;
      warnRing.position.z = warnFill.position.z = critRing.position.z = fk.position.z;

      let compliant = 0, anyCrit = false, anyWarn = false;
      workers.forEach((w) => {
        const p = w.g.position;
        const inR = inRect(p, zdef[1]);
        const dF = Math.hypot(p.x - fk.position.x, p.z - fk.position.z);
        w.zone = inR ? "Restricted area" : inRect(p, zdef[0]) ? "Safe zone" : inRect(p, zdef[2]) ? "Forklift lane" : "Open floor";
        w.dist = dF;
        if (inR || dF < critRadius) anyCrit = true;
        else if (dF < warnRadius) anyWarn = true;
        w.statusRing.material.color.setHex((inR || dF < critRadius) ? 0xe5484d : dF < warnRadius ? 0xf2b705 : 0x3dc47e);
        raise(w.n + "r", inR, "crit", "Restricted area entry", `${w.n} entered restricted area`);
        raise(w.n + "f", dF < warnRadius, dF < critRadius ? "crit" : "warn", "Forklift proximity", `${w.n} is ${dF.toFixed(1)} m from FL-01`);
        if (!inR && dF >= warnRadius) compliant++;
      });
      if (!paused) { samples++; safeSamples += compliant / workers.length; }

      const pulse = Math.sin(now * 0.01) > 0;
      fkBeacon.material.color.setHex(anyCrit ? (pulse ? 0xff2a32 : 0x550000) : anyWarn ? (pulse ? 0xffcf2e : 0x5a4100) : 0x3dc47e);
      beacons[2].material.color.setHex(pulse ? 0xf2b705 : 0x705300);

      setCam(rawDt);
      if (state.view === "twin") ren.render(scene, cam);

      fpsFrames++;
      if (now - fpsLast >= 600) {
        const fps = Math.round((fpsFrames * 1000) / (now - fpsLast));
        if ($("twinFps")) $("twinFps").textContent = `${fps} FPS`;
        fpsFrames = 0; fpsLast = now;
      }
      if (now - lastUI > 380) { lastUI = now; renderSide(); }
      requestAnimationFrame(loop);
    }
    requestAnimationFrame(loop);
  }

  // Responsive redraw on window resize
  let resizeTimer = null;
  window.addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      if (state.view === "overview" && state.overview) drawOverviewChart();
      if (state.view === "ppe" && state.ppe) drawPPECharts();
      if (state.view === "zones" && state.zones) drawZoneMap();
    }, 120);
  });

  // Initial load
  loadOverview();
})();
