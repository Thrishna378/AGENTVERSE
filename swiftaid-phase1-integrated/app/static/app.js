/* =========================================================================
   SwiftAid — conversational frontend
   Talks to the existing backend:
     POST /api/v1/emergency   { message, patient_location? }
   Renders the ambulance's live position/route when the dispatch step
   returns ambulance_latitude/ambulance_longitude (see app/agents/dispatch
   /models.py) and shows the routed travel time when the hospital step
   returns travel_time_minutes (see app/agents/hospital/models.py) — both
   degrade gracefully when absent, so this still works against an older
   backend response. No backend contracts were otherwise changed.
   ========================================================================= */
(() => {
  "use strict";

  const EMERGENCY_ENDPOINT = "/api/v1/emergency";
  const HEALTH_ENDPOINT = "/health";
  const STAGE_DELAY_MS = 3000; // ~3s "thinking" time per agent, so the hand-off between agents reads clearly
  const CALLING_FLASH_MS = 550; // brief "Calling X..." beat before the working/typing state

  const AGENT_META = {
    sense: {
      name: "SwiftSense",
      icon: "🧠",
      cls: "sense",
      intro: "I analyze symptoms and determine the likely emergency.",
      calling: "🧠 Calling SwiftSense...",
      working: "🧠 SwiftSense is analyzing the emergency...",
    },
    match: {
      name: "SwiftMatch",
      icon: "🏥",
      cls: "match",
      intro: "I compare nearby hospitals and select the safest destination.",
      calling: "🏥 Contacting SwiftMatch...",
      working: "🏥 Finding the most suitable hospital...",
    },
    dispatch: {
      name: "SwiftDispatch",
      icon: "🚑",
      cls: "dispatch",
      intro: "I assign the nearest suitable ambulance and calculate the ETA.",
      calling: "🚑 Connecting to SwiftDispatch...",
      working: "🚑 Assigning the nearest available ambulance...",
    },
    notify: {
      name: "SwiftNotify",
      icon: "📲",
      cls: "notify",
      intro: "I alert family members and the receiving hospital, and generate a live tracking link.",
      calling: "📲 Activating SwiftNotify...",
      working: "📲 Notifying emergency contacts and hospital...",
    },
    guide: {
      name: "SwiftGuide",
      icon: "🩺",
      cls: "guide",
      intro: "I provide step-by-step first aid guidance until responders arrive.",
      calling: "🩺 Launching SwiftGuide...",
      working: "🩺 Preparing personalized first-aid guidance...",
    },
    system: { name: "SwiftAid", icon: "🧠", cls: "system", intro: "" },
  };

  const introShown = { sense: false, match: false, dispatch: false, notify: false, guide: false };

  // ---- DOM refs ---------------------------------------------------------
  const $ = (id) => document.getElementById(id);
  const conversation = $("conversation");
  const composerForm = $("composerForm");
  const messageInput = $("messageInput");
  const sendBtn = $("sendBtn");
  const micBtn = $("micBtn");

  const locationChip = $("locationChip");
  const locationChipText = $("locationChipText");
  const editLocationBtn = $("editLocationBtn");
  const manualLocation = $("manualLocation");
  const latInput = $("latInput");
  const lngInput = $("lngInput");
  const useLocationBtn = $("useLocationBtn");

  const statusDot = $("statusDot");
  const statusLabel = $("statusLabel");
  const panelToggleBtn = $("panelToggleBtn");
  const sidePanel = $("sidePanel");

  const sumType = $("sumType");
  const sumUrgency = $("sumUrgency");
  const sumHospital = $("sumHospital");
  const sumAmbulance = $("sumAmbulance");
  const sumEta = $("sumEta");
  const sumDispatch = $("sumDispatch");
  const sumNotifyFamily = $("sumNotifyFamily");
  const sumNotifyHospital = $("sumNotifyHospital");
  const sumNotifyTrackingId = $("sumNotifyTrackingId");
  const sumNotifyTrackingLink = $("sumNotifyTrackingLink");
  const sumNotifyStatus = $("sumNotifyStatus");
  const sumNotifyUpdated = $("sumNotifyUpdated");
  const timelineList = $("timeline");

  let patientLocation = null; // { latitude, longitude } | null
  let map, patientMarker, hospitalMarker, ambulanceMarker, routeLine, ambulanceRouteLine;

  // =========================================================================
  // Utilities
  // =========================================================================
  const wait = (ms) => new Promise((res) => setTimeout(res, ms));
  const escapeHtml = (str) =>
    String(str ?? "").replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));
  const titleCase = (str) =>
    String(str ?? "").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
  const badgeClass = (value) => `badge-${String(value ?? "").toLowerCase()}`;
  const clockTime = () =>
    new Date().toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" });

  function scrollToBottom() {
    conversation.scrollTo({ top: conversation.scrollHeight, behavior: "smooth" });
  }

  // =========================================================================
  // Timeline (right-panel "Timeline of events")
  // =========================================================================
  function addTimelineEntry(agentKey, label) {
    const placeholder = timelineList.querySelector(".timeline-item.placeholder");
    if (placeholder) placeholder.remove();
    const li = document.createElement("li");
    li.className = `timeline-item ${agentKey}`;
    li.innerHTML = `
      <span class="timeline-label">${escapeHtml(label)}</span>
      <span class="timeline-time">${clockTime()}</span>
    `;
    timelineList.appendChild(li);
  }

  // =========================================================================
  // Message rendering
  // =========================================================================
  function appendRow(role, agentKey, innerHtml, { withIntro = false } = {}) {
    const meta = AGENT_META[agentKey] || AGENT_META.system;
    const row = document.createElement("div");
    row.className = `msg-row ${role}`;

    const avatar = role === "agent"
      ? `<div class="avatar ${meta.cls}" aria-hidden="true">${meta.icon}</div>`
      : "";

    const introHtml = withIntro && meta.intro
      ? `<div class="agent-intro">${escapeHtml(meta.intro)}</div>`
      : "";

    const senderHtml = role === "agent"
      ? `<span class="msg-sender">${escapeHtml(meta.name)}</span>`
      : "";

    row.innerHTML = `
      ${avatar}
      <div class="msg-col">
        ${senderHtml}
        ${introHtml}
        ${innerHtml}
      </div>
    `;
    conversation.appendChild(row);
    scrollToBottom();
    return row;
  }

  function appendUserMessage(text) {
    appendRow("user", null, `<div class="bubble">${escapeHtml(text)}</div>`);
  }

  function appendSystemGreeting() {
    appendRow("agent", "system", `
      <div class="bubble greeting">
        <p><strong>Hello, I'm SwiftAid.</strong></p>
        <p>Describe the emergency in your own words and I'll assess the situation, recommend the best hospital, and dispatch an ambulance.</p>
        <p>For example:</p>
        <ul>
          <li>My father has severe chest pain.</li>
          <li>My child has a high fever.</li>
          <li>Someone has been in a road accident.</li>
        </ul>
      </div>
    `);
  }

  function appendTyping(agentKey, label) {
    const first = !introShown[agentKey];
    if (agentKey !== "system") introShown[agentKey] = true;
    return appendRow("agent", agentKey, `
      <div class="bubble typing">
        <span>${escapeHtml(label)}</span>
        <span class="typing-dots"><span></span><span></span><span></span></span>
      </div>
    `, { withIntro: first });
  }

  function appendCalling(agentKey, label) {
    return appendRow("agent", agentKey, `
      <div class="bubble calling">${escapeHtml(label)}</div>
    `);
  }

  // One agent's on-screen hand-off: a brief "Calling X..." beat, then a
  // "X is working..." typing indicator, for ~STAGE_DELAY_MS total.
  // Returned as a cancellable controller (rather than a bare async
  // function) so a failed backend call can immediately clean up
  // whichever row is still on screen instead of leaving it dangling.
  function makeStageController(agentKey) {
    const meta = AGENT_META[agentKey];
    let cancelled = false;
    let activeRow = null;

    async function run() {
      if (cancelled) return;
      activeRow = appendCalling(agentKey, meta.calling);
      await wait(CALLING_FLASH_MS);
      if (cancelled) return;
      removeRow(activeRow);
      activeRow = appendTyping(agentKey, meta.working);
      await wait(Math.max(STAGE_DELAY_MS - CALLING_FLASH_MS, 0));
      if (cancelled) return;
      removeRow(activeRow);
      activeRow = null;
    }

    function cancel() {
      cancelled = true;
      removeRow(activeRow);
      activeRow = null;
    }

    return { run, cancel };
  }

  async function runAgentStage(agentKey) {
    await makeStageController(agentKey).run();
  }

  function removeRow(row) {
    if (row && row.parentNode) row.remove();
  }

  function appendError(message) {
    appendRow("agent", "system", `
      <div class="bubble error-bubble">
        <p><strong>SwiftAid couldn't complete that request.</strong></p>
        <p>${escapeHtml(message)}</p>
        <p>If this looks like a life-threatening emergency, please contact local emergency services directly.</p>
      </div>
    `);
  }

  // =========================================================================
  // Natural-language reply lines (shown above each structured card)
  // =========================================================================
  function senseReplyLine(triage) {
    const type = titleCase(triage.emergency_type);
    const urgency = String(triage.urgency ?? "").toLowerCase();
    return `Possible <strong>${escapeHtml(type)}</strong> emergency detected — urgency: <strong>${escapeHtml(urgency)}</strong>.`;
  }

  function matchReplyLine(hospital) {
    const eta = hospital.travel_time_minutes != null ? hospital.travel_time_minutes : hospital.estimated_wait_minutes;
    return `Nearest suitable hospital: <strong>${escapeHtml(hospital.name)}</strong> (ETA ${escapeHtml(String(eta))} min, ${hospital.distance_km?.toFixed?.(1) ?? hospital.distance_km} km away).`;
  }

  function dispatchReplyLine(dispatch) {
    const vehicle = titleCase(dispatch.vehicle_type || "");
    return `${escapeHtml(vehicle)} ambulance dispatched. Driver: <strong>${escapeHtml(dispatch.driver_name)}</strong>. ETA: <strong>${escapeHtml(String(dispatch.eta_minutes))} min</strong>.`;
  }

  function notifyReplyLine(notify) {
    return `${escapeHtml(notify.status || "Notification status unavailable.")}`;
  }

  function guideReplyLine() {
    return `Stay on this guidance until the ambulance arrives — I'll keep it visible for quick reference.`;
  }

  // =========================================================================
  // Result cards
  // =========================================================================
  function appendSenseCard(triage) {
    const confidencePct = Math.round((triage.confidence ?? 0) * 100);
    const symptomsTags = (triage.symptoms || [])
      .map((s) => `<span class="tag">${escapeHtml(s)}</span>`).join("");
    const firstAidItems = (triage.first_aid || [])
      .map((s) => `<li>${escapeHtml(s)}</li>`).join("");

    appendRow("agent", "sense", `
      <div class="chat-reply">${senseReplyLine(triage)}</div>
      <div class="card">
        <div class="card-head">
          <span class="check-badge">✓</span>
          <span class="card-head-title">Emergency Assessment</span>
        </div>
        <div class="card-body">
          <div class="field-grid">
            <div class="field">
              <span class="field-label">Emergency Type</span>
              <span class="field-value">${escapeHtml(titleCase(triage.emergency_type))}</span>
            </div>
            <div class="field">
              <span class="field-label">Urgency</span>
              <span class="badge ${badgeClass(triage.urgency)}">${escapeHtml(titleCase(triage.urgency))}</span>
            </div>
            <div class="field span-2">
              <span class="field-label">Confidence — ${confidencePct}%</span>
              <div class="confidence-bar-track"><div class="confidence-bar-fill" style="width:${confidencePct}%"></div></div>
            </div>
          </div>

          ${symptomsTags ? `<div class="field">
            <span class="field-label">Symptoms</span>
            <div class="tag-list">${symptomsTags}</div>
          </div>` : ""}

          <div class="reasoning-block"><strong>Medical reasoning:</strong> ${escapeHtml(triage.reasoning || "—")}</div>

          <div class="field">
            <span class="field-label">Recommended Action</span>
            <span class="field-value">${escapeHtml(triage.recommended_action || "—")}</span>
          </div>

          ${firstAidItems ? `<div class="field">
            <span class="field-label">First Aid</span>
            <ol class="first-aid-list">${firstAidItems}</ol>
          </div>` : ""}
        </div>
      </div>
    `);
    addTimelineEntry("sense", `Emergency assessed — ${titleCase(triage.emergency_type)} (${titleCase(triage.urgency)})`);
  }

  function appendHospitalCard(hospital) {
    const specialtyTags = (hospital.specialties || [])
      .map((s) => `<span class="tag">${escapeHtml(titleCase(s))}</span>`).join("");
    const isVerifiedDb = hospital.data_source === "verified_database";
    if (isVerifiedDb) {
      console.warn("[LOC-TRACE][frontend] hospital.data_source = verified_database — OSM/Overpass was not used for this result (real hospital, from the curated fallback database):", hospital);
    }
    const hospitalSourceLabel = hospital.data_source === "osm"
      ? "✓ Live OpenStreetMap"
      : "✓ Verified Local Hospital Database";

    appendRow("agent", "match", `
      <div class="chat-reply">${matchReplyLine(hospital)}</div>
      <div class="card">
        <div class="card-head tone-hospital">
          <span class="check-badge">✓</span>
          <span class="card-head-title">Hospital Recommendation</span>
        </div>
        <div class="card-body">
          ${isVerifiedDb ? `<div class="field span-2 demo-data-warning" style="background:#fff3cd;border:1px solid #ffe69c;border-radius:8px;padding:8px 12px;margin-bottom:4px;">
            ℹ️ <strong>Verified database used:</strong> live OpenStreetMap data was unavailable, so this recommendation comes from a curated list of real, named hospitals instead — it is a real hospital, but bed counts and wait time are estimated, not live.
          </div>` : ""}
          <div class="field span-2">
            <span class="field-label">Hospital</span>
            <span class="field-value">${escapeHtml(hospital.name)}</span>
          </div>
          <div class="field span-2">
            <span class="field-label">Hospital Source</span>
            <span class="field-value">${escapeHtml(hospitalSourceLabel)}</span>
          </div>
          <div class="field-grid">
            <div class="field">
              <span class="field-label">Distance</span>
              <span class="field-value">${hospital.distance_km?.toFixed?.(1) ?? hospital.distance_km} km</span>
            </div>
            ${hospital.travel_time_minutes != null ? `<div class="field">
              <span class="field-label">Est. Travel Time</span>
              <span class="field-value">${escapeHtml(String(hospital.travel_time_minutes))} min</span>
            </div>` : ""}
            <div class="field">
              <span class="field-label">Est. Wait</span>
              <span class="field-value">${escapeHtml(String(hospital.estimated_wait_minutes))} min</span>
            </div>
            <div class="field">
              <span class="field-label">ICU Beds Available</span>
              <span class="field-value">${escapeHtml(String(hospital.icu_beds_available))}</span>
            </div>
            <div class="field">
              <span class="field-label">ER Beds Available</span>
              <span class="field-value">${escapeHtml(String(hospital.emergency_beds_available))}</span>
            </div>
          </div>
          ${specialtyTags ? `<div class="field">
            <span class="field-label">Specialties</span>
            <div class="tag-list">${specialtyTags}</div>
          </div>` : ""}
          <div class="reasoning-block"><strong>Why this hospital:</strong> ${escapeHtml(hospital.reasoning || "—")}</div>
        </div>
      </div>
    `);
    addTimelineEntry("match", `Hospital matched — ${hospital.name}`);
  }

  function appendDispatchCard(dispatch) {
    const equipmentTags = (dispatch.equipment || [])
      .map((s) => `<span class="tag">${escapeHtml(titleCase(s))}</span>`).join("");

    appendRow("agent", "dispatch", `
      <div class="chat-reply">${dispatchReplyLine(dispatch)}</div>
      <div class="card">
        <div class="card-head tone-dispatch">
          <span class="check-badge">✓</span>
          <span class="card-head-title">Ambulance Assignment</span>
        </div>
        <div class="card-body">
          <div class="field-grid">
            <div class="field">
              <span class="field-label">Vehicle ID</span>
              <span class="field-value mono">${escapeHtml(dispatch.ambulance_id)}</span>
            </div>
            <div class="field">
              <span class="field-label">Driver</span>
              <span class="field-value">${escapeHtml(dispatch.driver_name)}</span>
            </div>
            <div class="field">
              <span class="field-label">ETA</span>
              <span class="field-value">${escapeHtml(String(dispatch.eta_minutes))} min</span>
            </div>
            <div class="field">
              <span class="field-label">Priority</span>
              <span class="badge ${badgeClass(dispatch.priority)}">${escapeHtml(dispatch.priority)}</span>
            </div>
            <div class="field">
              <span class="field-label">Dispatch Status</span>
              <span class="badge ${badgeClass(dispatch.status)}">${escapeHtml(titleCase(dispatch.status))}</span>
            </div>
            <div class="field">
              <span class="field-label">Distance</span>
              <span class="field-value">${dispatch.distance_km?.toFixed?.(1) ?? dispatch.distance_km} km</span>
            </div>
          </div>
          ${equipmentTags ? `<div class="field">
            <span class="field-label">Equipment</span>
            <div class="tag-list">${equipmentTags}</div>
          </div>` : ""}
          <div class="reasoning-block"><strong>Dispatch ID:</strong> ${escapeHtml(dispatch.dispatch_id)}<br/>${escapeHtml(dispatch.reasoning || "")}</div>
        </div>
      </div>
    `);
    addTimelineEntry("dispatch", `Ambulance dispatched — ${dispatch.ambulance_id}`);
  }

  function notifyStatusBadge(statusLabel) {
    const cls = /sent|success/i.test(statusLabel) ? "sent"
      : /fail/i.test(statusLabel) ? "failed"
      : /partial/i.test(statusLabel) ? "retrying"
      : "neutral";
    return `<span class="badge badge-${cls}">${escapeHtml(statusLabel)}</span>`;
  }

  function appendNotifyCard(notify) {
    const trackingLinkHtml = notify.tracking_url
      ? `<a href="${escapeHtml(notify.tracking_url)}" target="_blank" rel="noopener">${escapeHtml(notify.tracking_url)}</a>`
      : "—";

    appendRow("agent", "notify", `
      <div class="chat-reply">${notifyReplyLine(notify)}</div>
      <div class="card">
        <div class="card-head tone-notify">
          <span class="check-badge">✓</span>
          <span class="card-head-title">📲 SwiftNotify</span>
        </div>
        <div class="card-body">
          <div class="field-grid">
            <div class="field">
              <span class="field-label">Family</span>
              ${notifyStatusBadge(notify.family_status)}
            </div>
            <div class="field">
              <span class="field-label">Hospital</span>
              ${notifyStatusBadge(notify.hospital_status)}
            </div>
            <div class="field">
              <span class="field-label">Tracking ID</span>
              <span class="field-value mono">${escapeHtml(notify.tracking_id || "—")}</span>
            </div>
            <div class="field">
              <span class="field-label">Last Updated</span>
              <span class="field-value">${escapeHtml(clockTime())}</span>
            </div>
          </div>
          <div class="field span-2">
            <span class="field-label">Tracking Link</span>
            <span class="field-value mono">${trackingLinkHtml}</span>
          </div>
          <div class="reasoning-block"><strong>Status:</strong> ${escapeHtml(notify.status || "—")}</div>
        </div>
      </div>
    `);
    addTimelineEntry("notify", notify.status || "Notifications processed");
  }

  function appendGuideCard(triage) {
    const steps = (triage.first_aid || []);
    const stepItems = steps.length
      ? steps.map((s) => `<li>${escapeHtml(s)}</li>`).join("")
      : `<li>Stay with the patient, keep them calm, and follow standard emergency precautions until help arrives.</li>`;

    appendRow("agent", "guide", `
      <div class="chat-reply">${guideReplyLine()}</div>
      <div class="card">
        <div class="card-head tone-guide">
          <span class="check-badge">✓</span>
          <span class="card-head-title">🩺 SwiftGuide</span>
        </div>
        <div class="card-body">
          <div class="field">
            <span class="field-label">Live First Aid Guidance</span>
            <ol class="first-aid-list">${stepItems}</ol>
          </div>
          ${triage.recommended_action ? `<div class="reasoning-block"><strong>Also:</strong> ${escapeHtml(triage.recommended_action)}</div>` : ""}
          <div class="reasoning-block"><em>Keep following these steps and stay on the line — SwiftGuide will remain active until the ambulance team takes over.</em></div>
        </div>
      </div>
    `);
    addTimelineEntry("guide", "SwiftGuide providing live first-aid guidance");
  }

  // =========================================================================
  // Side panel summary
  // =========================================================================
  function updateSummary(response) {
    const { triage, hospital, dispatch, notify } = response;
    sumType.textContent = titleCase(triage.emergency_type);
    sumUrgency.innerHTML = `<span class="badge ${badgeClass(triage.urgency)}">${escapeHtml(titleCase(triage.urgency))}</span>`;
    sumHospital.textContent = hospital.name;
    sumAmbulance.textContent = `${dispatch.ambulance_id} · ${dispatch.driver_name}`;
    sumEta.textContent = `${dispatch.eta_minutes} min`;
    sumDispatch.innerHTML = `<span class="badge ${badgeClass(dispatch.status)}">${escapeHtml(titleCase(dispatch.status))}</span>`;

    if (notify) {
      sumNotifyFamily.innerHTML = notifyStatusBadge(notify.family_status || "—");
      sumNotifyHospital.innerHTML = notifyStatusBadge(notify.hospital_status || "—");
      sumNotifyTrackingId.textContent = notify.tracking_id || "—";
      sumNotifyTrackingLink.innerHTML = notify.tracking_url
        ? `<a href="${escapeHtml(notify.tracking_url)}" target="_blank" rel="noopener">${escapeHtml(notify.tracking_url)}</a>`
        : "—";
      sumNotifyStatus.textContent = notify.status || "—";
      sumNotifyUpdated.textContent = notify.last_updated ? clockTime() : "—";
    }
  }

  // =========================================================================
  // Map
  // =========================================================================
  function markerIcon(url) {
    return L.icon({
      iconUrl: url,
      iconSize: [30, 30],
      iconAnchor: [15, 28],
      popupAnchor: [0, -26],
    });
  }
  const PATIENT_ICON = () => markerIcon("/static/assets/markers/patient.svg");
  const HOSPITAL_ICON = () => markerIcon("/static/assets/markers/hospital.svg");
  const AMBULANCE_ICON = () => markerIcon("/static/assets/markers/ambulance.svg");

  function initMap() {
    map = L.map("map", { zoomControl: true, attributionControl: true, scrollWheelZoom: false })
      .setView([20.5937, 78.9629], 5);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; OpenStreetMap contributors',
    }).addTo(map);
  }

  async function drawRoute(from, to, { color = "#2563EB", existingLine = null } = {}) {
    if (existingLine) { map.removeLayer(existingLine); }
    try {
      const url = `https://router.project-osrm.org/route/v1/driving/${from.lng},${from.lat};${to.lng},${to.lat}?overview=full&geometry=geojson`;
      const res = await fetch(url);
      if (!res.ok) throw new Error("routing unavailable");
      const data = await res.json();
      const coords = data?.routes?.[0]?.geometry?.coordinates;
      if (!coords) throw new Error("no route geometry");
      const latlngs = coords.map(([lng, lat]) => [lat, lng]);
      return L.polyline(latlngs, { color, weight: 4, opacity: 0.85 }).addTo(map);
    } catch {
      return L.polyline([from, to], { color, weight: 3, opacity: 0.6, dashArray: "6 8" }).addTo(map);
    }
  }

  async function updateMap(patient, hospital, ambulance) {
    if (!map) initMap();
    const patientLatLng = { lat: patient.latitude, lng: patient.longitude };
    const hospitalLatLng = { lat: hospital.latitude, lng: hospital.longitude };

    if (patientMarker) map.removeLayer(patientMarker);
    if (hospitalMarker) map.removeLayer(hospitalMarker);
    if (ambulanceMarker) { map.removeLayer(ambulanceMarker); ambulanceMarker = null; }

    patientMarker = L.marker(patientLatLng, { icon: PATIENT_ICON() })
      .addTo(map).bindPopup("Patient location");
    hospitalMarker = L.marker(hospitalLatLng, { icon: HOSPITAL_ICON() })
      .addTo(map).bindPopup(hospital.name);

    routeLine = await drawRoute(patientLatLng, hospitalLatLng, { color: "#2563EB", existingLine: routeLine });

    const bounds = [patientLatLng, hospitalLatLng];

    if (ambulance && Number.isFinite(ambulance.ambulance_latitude) && Number.isFinite(ambulance.ambulance_longitude)) {
      const ambulanceLatLng = { lat: ambulance.ambulance_latitude, lng: ambulance.ambulance_longitude };
      ambulanceMarker = L.marker(ambulanceLatLng, { icon: AMBULANCE_ICON() })
        .addTo(map).bindPopup(`${ambulance.driver_name || "Ambulance"} · ${ambulance.ambulance_id || ""}`);
      ambulanceRouteLine = await drawRoute(ambulanceLatLng, patientLatLng, {
        color: "#D97706", existingLine: ambulanceRouteLine,
      });
      bounds.push(ambulanceLatLng);
    } else if (ambulanceRouteLine) {
      map.removeLayer(ambulanceRouteLine);
      ambulanceRouteLine = null;
    }

    map.fitBounds(L.latLngBounds(bounds), { padding: [36, 36], maxZoom: 14 });
    setTimeout(() => map.invalidateSize(), 250);
  }

  // =========================================================================
  // Location handling
  // =========================================================================
  function setLocation(lat, lng, sourceLabel) {
    patientLocation = { latitude: lat, longitude: lng };
    console.debug("[LOC-TRACE][frontend] patientLocation set:", patientLocation, "source:", sourceLabel);
    locationChipText.textContent = `${sourceLabel}: ${lat.toFixed(4)}, ${lng.toFixed(4)}`;
    latInput.value = lat.toFixed(5);
    lngInput.value = lng.toFixed(5);
  }

  function requestBrowserLocation() {
    if (!("geolocation" in navigator)) {
      console.debug("[LOC-TRACE][browser] navigator.geolocation not supported in this browser/context");
      locationChipText.textContent = "Location unavailable — enter manually";
      manualLocation.hidden = false;
      return;
    }
    if (navigator.permissions?.query) {
      navigator.permissions.query({ name: "geolocation" }).then((status) => {
        console.debug("[LOC-TRACE][browser] geolocation permission status:", status.state);
      }).catch(() => {});
    }
    locationChipText.textContent = "Locating…";
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        console.debug(
          "[LOC-TRACE][browser] getCurrentPosition success: lat=%s lon=%s accuracy_m=%s",
          pos.coords.latitude, pos.coords.longitude, pos.coords.accuracy
        );
        setLocation(pos.coords.latitude, pos.coords.longitude, "Live location");
      },
      (err) => {
        console.debug("[LOC-TRACE][browser] getCurrentPosition error:", err.code, err.message);
        locationChipText.textContent = "Location permission denied — enter manually";
        manualLocation.hidden = false;
      },
      { enableHighAccuracy: true, timeout: 8000 }
    );
  }

  editLocationBtn.addEventListener("click", () => {
    manualLocation.hidden = !manualLocation.hidden;
  });

  useLocationBtn.addEventListener("click", () => {
    const lat = parseFloat(latInput.value);
    const lng = parseFloat(lngInput.value);
    if (Number.isNaN(lat) || Number.isNaN(lng)) return;
    setLocation(lat, lng, "Manual location");
    manualLocation.hidden = true;
  });

  // =========================================================================
  // System status
  // =========================================================================
  async function checkHealth() {
    try {
      const res = await fetch(HEALTH_ENDPOINT);
      if (!res.ok) throw new Error();
      statusDot.className = "status-dot online";
      statusLabel.textContent = "Agents online";
    } catch {
      statusDot.className = "status-dot offline";
      statusLabel.textContent = "Agents unreachable";
    }
  }

  // =========================================================================
  // Panel toggle
  // =========================================================================
  panelToggleBtn.addEventListener("click", () => {
    const collapsed = sidePanel.classList.toggle("collapsed");
    panelToggleBtn.setAttribute("aria-expanded", String(!collapsed));
    setTimeout(() => map && map.invalidateSize(), 260);
  });

  // =========================================================================
  // Mic button — UI only
  // =========================================================================
  micBtn.addEventListener("click", () => {
    micBtn.classList.add("mic-btn-active");
    setTimeout(() => micBtn.classList.remove("mic-btn-active"), 400);
  });

  // =========================================================================
  // Send flow
  // =========================================================================
  async function postEmergency(message, location) {
    const body = { message };
    if (location) body.patient_location = location;
    console.debug("[LOC-TRACE][frontend] outgoing payload to", EMERGENCY_ENDPOINT, ":", JSON.stringify(body));
    const res = await fetch(EMERGENCY_ENDPOINT, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      let detail = `Request failed (HTTP ${res.status}).`;
      try {
        const err = await res.json();
        if (err?.detail) detail = err.detail;
      } catch { /* ignore */ }
      throw new Error(detail);
    }
    return res.json();
  }

  function setBusy(isBusy) {
    sendBtn.disabled = isBusy;
    messageInput.disabled = isBusy;
    statusDot.className = `status-dot ${isBusy ? "busy" : "online"}`;
    statusLabel.textContent = isBusy ? "SwiftAid is working…" : "Agents online";
  }

  async function handleSubmit(event) {
    event.preventDefault();
    const text = messageInput.value.trim();
    if (!text) return;

    appendUserMessage(text);
    messageInput.value = "";
    messageInput.style.height = "auto";
    setBusy(true);

    // Kick off the real backend call and SwiftSense's on-screen hand-off
    // in parallel — the single /api/v1/emergency response already contains
    // every agent's result; each stage below just reveals it in sequence,
    // asynchronously, without ever blocking the UI thread.
    let response;
    const senseStage = makeStageController("sense");
    try {
      const [result] = await Promise.all([
        postEmergency(text, patientLocation),
        senseStage.run(),
      ]);
      response = result;
    } catch (err) {
      senseStage.cancel();
      appendError(err.message || "Something went wrong.");
      setBusy(false);
      return;
    }

    appendSenseCard(response.triage);

    await runAgentStage("match");
    appendHospitalCard(response.hospital);

    await runAgentStage("dispatch");
    appendDispatchCard(response.dispatch);

    await runAgentStage("notify");
    if (response.notify) appendNotifyCard(response.notify);

    await runAgentStage("guide");
    appendGuideCard(response.triage);

    updateSummary(response);

    const effectiveLocation = patientLocation || {
      latitude: response.hospital.latitude,
      longitude: response.hospital.longitude,
    };
    updateMap(effectiveLocation, response.hospital, response.dispatch);

    setBusy(false);
    messageInput.focus();
  }

  composerForm.addEventListener("submit", handleSubmit);

  messageInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      composerForm.requestSubmit();
    }
  });

  messageInput.addEventListener("input", () => {
    messageInput.style.height = "auto";
    messageInput.style.height = Math.min(messageInput.scrollHeight, 140) + "px";
  });

  // =========================================================================
  // Init
  // =========================================================================
  function init() {
    appendSystemGreeting();
    initMap();
    requestBrowserLocation();
    checkHealth();
    setInterval(checkHealth, 30000);
  }

  document.addEventListener("DOMContentLoaded", init);
})();
