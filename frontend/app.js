"use strict";

const API_BASE = (window.CATARACTAI_API_BASE || "http://127.0.0.1:8000").replace(/\/$/, "");
const TOKEN_KEY = "cataractai_access_token";
const MAX_IMAGE_BYTES = 10 * 1024 * 1024;
const ACCEPTED_TYPES = new Set(["image/jpeg", "image/png"]);

const state = {
  token: sessionStorage.getItem(TOKEN_KEY),
  doctor: null,
  patients: [],
  examinations: [],
  selectedImage: null,
  imagePreviewUrl: null,
  authMode: "login",
  currentView: "dashboard",
  toastTimeout: null,
};

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

function refreshIcons() {
  if (window.lucide) window.lucide.createIcons();
}

function setHidden(element, hidden) {
  element.classList.toggle("hidden", hidden);
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function initials(name) {
  const parts = String(name || "Doctor").trim().split(/\s+/).filter(Boolean);
  return parts.slice(0, 2).map((part) => part[0].toUpperCase()).join("") || "DR";
}

function displayDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(date);
}

function arrayFromResponse(data) {
  if (Array.isArray(data)) return data;
  if (data && Array.isArray(data.items)) return data.items;
  if (data && Array.isArray(data.results)) return data.results;
  return [];
}

function apiErrorMessage(detail, fallback) {
  if (typeof detail === "string" && detail.length < 300) return detail;
  if (Array.isArray(detail)) {
    const messages = detail.map((item) => item && item.msg).filter(Boolean);
    if (messages.length) return messages.join(". ");
  }
  return fallback;
}

async function apiRequest(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (state.token) headers.set("Authorization", `Bearer ${state.token}`);
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, { ...options, headers });
  } catch {
    $("#connection-label").textContent = "API unavailable";
    $(".connection-status .status-dot").classList.remove("online");
    throw new Error("Cannot connect to the CataractAI API. Start the backend and try again.");
  }
  $("#connection-label").textContent = "API connected";
  $(".connection-status .status-dot").classList.add("online");
  if (response.status === 401 && state.token) {
    signOut("Your session has expired. Please sign in again.");
    throw new Error("Your session has expired. Please sign in again.");
  }
  if (!response.ok) {
    let payload = {};
    try { payload = await response.json(); } catch { /* Response may not contain JSON. */ }
    const fallback = `The request failed (${response.status}). Please try again.`;
    throw new Error(apiErrorMessage(payload.detail || payload.message, fallback));
  }
  if (response.status === 204) return null;
  const contentType = response.headers.get("content-type") || "";
  return contentType.includes("application/json") ? response.json() : response;
}

function showToast(message) {
  const toast = $("#toast");
  toast.textContent = message;
  setHidden(toast, false);
  window.clearTimeout(state.toastTimeout);
  state.toastTimeout = window.setTimeout(() => setHidden(toast, true), 3800);
}

function setAuthMode(mode) {
  state.authMode = mode;
  const registering = mode === "register";
  $("#auth-title").textContent = registering ? "Create your account" : "Welcome back";
  $("#auth-subtitle").textContent = registering
    ? "Register your doctor account to access the clinical workspace."
    : "Sign in to securely access your clinical workspace.";
  $("#auth-submit span").textContent = registering ? "Create doctor account" : "Sign in securely";
  $("#password").autocomplete = registering ? "new-password" : "current-password";
  $("#doctor-name").required = registering;
  setHidden($("#doctor-name-field"), !registering);
  $("#login-tab").classList.toggle("active", !registering);
  $("#register-tab").classList.toggle("active", registering);
  $("#login-tab").setAttribute("aria-selected", String(!registering));
  $("#register-tab").setAttribute("aria-selected", String(registering));
  setHidden($("#auth-error"), true);
}

function showAuthError(message) {
  const error = $("#auth-error");
  error.textContent = message;
  setHidden(error, false);
}

async function submitAuth(event) {
  event.preventDefault();
  const button = $("#auth-submit");
  const registering = state.authMode === "register";
  const body = {
    email: $("#email").value.trim(),
    password: $("#password").value,
  };
  if (registering) body.name = $("#doctor-name").value.trim();
  if (!$("#auth-form").reportValidity()) return;

  button.disabled = true;
  setHidden($("#auth-error"), true);
  try {
    const payload = await apiRequest(registering ? "/register" : "/login", {
      method: "POST",
      body: JSON.stringify(body),
    });
    const token = payload && (payload.access_token || payload.token);
    if (!token) throw new Error("The API response did not include an access token.");
    state.token = token;
    state.doctor = payload.doctor || payload.user || (registering ? { name: body.name, email: body.email } : { email: body.email });
    sessionStorage.setItem(TOKEN_KEY, token);
    $("#password").value = "";
    await enterWorkspace();
  } catch (error) {
    showAuthError(error.message || "Unable to authenticate. Please try again.");
  } finally {
    button.disabled = false;
  }
}

function signOut(message) {
  state.token = null;
  state.doctor = null;
  state.patients = [];
  state.examinations = [];
  sessionStorage.removeItem(TOKEN_KEY);
  clearSelectedImage();
  $("#analysis-result").innerHTML = "";
  setHidden($("#analysis-result"), true);
  $("#patient-form").reset();
  $("#analysis-form").reset();
  $("#patient-search").value = "";
  $("#examination-search").value = "";
  $("#patients-table").innerHTML = "";
  $("#examinations-table").innerHTML = "";
  $("#recent-examinations").innerHTML = "";
  $("#doctor-display-name").textContent = "Doctor";
  $("#greeting-name").textContent = "Doctor";
  hideGlobalNotice();
  if ($("#patient-dialog").open) $("#patient-dialog").close();
  if ($("#patient-detail-dialog").open) $("#patient-detail-dialog").close();
  setAuthMode("login");
  $("#app-shell").classList.add("hidden");
  $("#auth-screen").classList.remove("hidden");
  if (message) showAuthError(message);
}

async function enterWorkspace() {
  $("#auth-screen").classList.add("hidden");
  $("#app-shell").classList.remove("hidden");
  if (!state.doctor && state.token) {
    try {
      state.doctor = await apiRequest("/doctors/me");
    } catch (error) {
      if (state.token) showGlobalNotice(`Doctor profile could not be loaded: ${error.message}`);
    }
  }
  const name = state.doctor && (state.doctor.name || state.doctor.full_name);
  const label = name || (state.doctor && state.doctor.email) || "Doctor";
  $("#doctor-display-name").textContent = label;
  $("#greeting-name").textContent = name ? name.split(/\s+/)[0] : "Doctor";
  $("#doctor-avatar").textContent = initials(label);
  $("#copyright-year").textContent = new Date().getFullYear();
  await loadWorkspaceData();
}

async function loadWorkspaceData() {
  const [patientResult, examinationResult] = await Promise.allSettled([
    apiRequest("/patients"),
    apiRequest("/examinations"),
  ]);
  if (patientResult.status === "fulfilled") {
    state.patients = arrayFromResponse(patientResult.value);
  } else {
    state.patients = [];
    showGlobalNotice(`Patient records could not be loaded: ${patientResult.reason.message}`);
  }
  if (examinationResult.status === "fulfilled") {
    state.examinations = arrayFromResponse(examinationResult.value);
  } else {
    state.examinations = [];
    showGlobalNotice(`Examinations could not be loaded: ${examinationResult.reason.message}`);
  }
  renderAll();
}

function showGlobalNotice(message) {
  const notice = $("#global-notice");
  notice.textContent = message;
  setHidden(notice, false);
}

function hideGlobalNotice() {
  setHidden($("#global-notice"), true);
}

function patientId(patient) {
  return patient.patient_id ?? patient.id ?? "";
}

function examinationResult(exam) {
  const result = exam.prediction ?? exam.result ?? exam.label ?? exam.classification ?? "";
  return String(result).toLowerCase();
}

function isNormal(exam) {
  return /\bnormal\b/.test(examinationResult(exam));
}

function isSuspected(exam) {
  const value = examinationResult(exam);
  return value.includes("cataract") || value.includes("suspect");
}

function resultLabel(exam) {
  if (isNormal(exam)) return { label: "Normal", className: "result-normal" };
  if (isSuspected(exam)) return { label: "Cataract suspected", className: "result-suspected" };
  return { label: "Unavailable", className: "result-unknown" };
}

function examinationPatientName(exam) {
  return exam.patient_name || (exam.patient && exam.patient.name) || "—";
}

function examinationPatientId(exam) {
  return exam.patient_id || (exam.patient && patientId(exam.patient)) || "—";
}

function examinationDate(exam) {
  return exam.examination_date || exam.created_at || exam.date || null;
}

function renderAll() {
  renderDashboard();
  renderPatients();
  renderExaminations();
  renderPatientOptions();
  refreshIcons();
}

function renderDashboard() {
  $("#metric-patients").textContent = String(state.patients.length);
  $("#metric-examinations").textContent = String(state.examinations.length);
  $("#metric-normal").textContent = String(state.examinations.filter(isNormal).length);
  $("#metric-suspected").textContent = String(state.examinations.filter(isSuspected).length);

  const latest = [...state.examinations].sort((a, b) => new Date(examinationDate(b) || 0) - new Date(examinationDate(a) || 0)).slice(0, 5);
  const body = $("#recent-examinations");
  body.innerHTML = latest.map((exam) => {
    const result = resultLabel(exam);
    const name = examinationPatientName(exam);
    const reportId = exam.id ?? exam.examination_id;
    return `<tr>
      <td><div class="patient-cell"><span class="avatar">${escapeHtml(initials(name))}</span><strong>${escapeHtml(name)}</strong></div></td>
      <td>${escapeHtml(examinationPatientId(exam))}</td>
      <td>${escapeHtml(displayDate(examinationDate(exam)))}</td>
      <td><span class="result-badge ${result.className}">${result.label}</span></td>
      <td>${reportId ? `<button class="table-action report-button" type="button" data-report-id="${escapeHtml(reportId)}"><i data-lucide="file-down"></i> Report</button>` : ""}</td>
    </tr>`;
  }).join("");
  setHidden($("#recent-empty"), latest.length !== 0);
  setHidden(body.closest(".table-scroll"), latest.length === 0);
  renderActivity();
  renderDistribution();
}

function renderActivity() {
  const host = $("#activity-chart");
  if (!state.examinations.length) {
    host.innerHTML = '<div class="empty-chart"><i data-lucide="chart-no-axes-column-increasing"></i><span>Activity will appear when examinations are recorded.</span></div>';
    return;
  }
  const today = new Date();
  const days = [];
  for (let offset = 6; offset >= 0; offset -= 1) {
    const day = new Date(today.getFullYear(), today.getMonth(), today.getDate() - offset);
    const count = state.examinations.filter((exam) => {
      const date = new Date(examinationDate(exam) || "");
      return !Number.isNaN(date.getTime()) && date.toDateString() === day.toDateString();
    }).length;
    days.push({ day, count });
  }
  const max = Math.max(1, ...days.map((item) => item.count));
  host.innerHTML = `<div class="chart-bars">${days.map(({ day, count }) => {
    const height = count ? Math.max(5, (count / max) * 100) : 2;
    return `<div class="chart-day"><div class="chart-bar-track"><span class="chart-bar" style="height:${height}%"></span></div><span>${escapeHtml(new Intl.DateTimeFormat(undefined, { weekday: "short" }).format(day))}</span></div>`;
  }).join("")}</div>`;
}

function renderDistribution() {
  const normal = state.examinations.filter(isNormal).length;
  const suspected = state.examinations.filter(isSuspected).length;
  const total = normal + suspected;
  const host = $("#result-distribution");
  if (!total) {
    host.innerHTML = '<div class="empty-chart"><i data-lucide="chart-pie"></i><span>No saved results yet.</span></div>';
    return;
  }
  const normalPercent = Math.round((normal / total) * 100);
  host.innerHTML = `<div class="distribution-ring" style="--normal-angle:${normalPercent * 3.6}deg"><div class="distribution-hole"><strong>${total}</strong><span>classified</span></div></div>`;
}

function renderPatients(search = $("#patient-search").value.trim().toLowerCase()) {
  const patients = state.patients.filter((patient) => {
    const name = patient.name || patient.full_name || "";
    return `${name} ${patientId(patient)}`.toLowerCase().includes(search);
  });
  $("#patient-count-label").textContent = `${patients.length} patient${patients.length === 1 ? "" : "s"}`;
  const body = $("#patients-table");
  body.innerHTML = patients.map((patient) => {
    const name = patient.name || patient.full_name || "—";
    const id = patientId(patient);
    const count = state.examinations.filter((exam) => String(examinationPatientId(exam)) === String(id)).length;
    return `<tr><td><div class="patient-cell"><span class="avatar">${escapeHtml(initials(name))}</span><button class="patient-name-link patient-detail-button" type="button" data-patient-id="${escapeHtml(id)}">${escapeHtml(name)}</button></div></td>
      <td>${escapeHtml(id || "—")}</td><td>${escapeHtml(patient.age ?? "—")}</td>
      <td>${escapeHtml(patient.gender || "—")}</td><td>${count} examination${count === 1 ? "" : "s"}</td></tr>`;
  }).join("");
  setHidden($("#patients-empty"), patients.length !== 0);
  setHidden(body.closest(".table-scroll"), patients.length === 0);
}

function renderExaminations(search = $("#examination-search").value.trim().toLowerCase()) {
  const exams = [...state.examinations]
    .filter((exam) => `${examinationPatientName(exam)} ${examinationPatientId(exam)}`.toLowerCase().includes(search))
    .sort((a, b) => new Date(examinationDate(b) || 0) - new Date(examinationDate(a) || 0));
  const body = $("#examinations-table");
  body.innerHTML = exams.map((exam) => {
    const result = resultLabel(exam);
    const confidence = exam.confidence ?? exam.confidence_score;
    const confidenceText = Number.isFinite(Number(confidence)) ? `${(Number(confidence) <= 1 ? Number(confidence) * 100 : Number(confidence)).toFixed(1)}%` : "—";
    const id = exam.id ?? exam.examination_id;
    return `<tr><td><strong>${escapeHtml(examinationPatientName(exam))}</strong></td>
      <td>${escapeHtml(examinationPatientId(exam))}</td><td>${escapeHtml(displayDate(examinationDate(exam)))}</td>
      <td><span class="result-badge ${result.className}">${result.label}</span></td>
      <td>${escapeHtml(confidenceText)}</td><td>${id ? `<button class="table-action report-button" type="button" data-report-id="${escapeHtml(id)}"><i data-lucide="file-down"></i> PDF</button>` : "—"}</td></tr>`;
  }).join("");
  setHidden($("#examinations-empty"), exams.length !== 0);
  setHidden(body.closest(".table-scroll"), exams.length === 0);
}

function renderPatientOptions() {
  const select = $("#analysis-patient");
  const current = select.value;
  select.innerHTML = '<option value="">Choose a patient record</option>' + state.patients.map((patient) => {
    const id = patientId(patient);
    const name = patient.name || patient.full_name || "Patient";
    return `<option value="${escapeHtml(id)}">${escapeHtml(name)} · ${escapeHtml(id)}</option>`;
  }).join("");
  if (state.patients.some((patient) => String(patientId(patient)) === current)) select.value = current;
}

function navigateTo(viewName) {
  const target = $(`#view-${viewName}`);
  if (!target) return;
  state.currentView = viewName;
  $$(".view").forEach((view) => view.classList.toggle("active", view === target));
  $$(".nav-link").forEach((link) => link.classList.toggle("active", link.dataset.viewLink === viewName));
  const titles = { dashboard: "Overview", patients: "Patients", examinations: "Examinations", analyze: "Analyze image" };
  $("#breadcrumb-current").textContent = titles[viewName] || "Workspace";
  $("#sidebar").classList.remove("open");
  hideGlobalNotice();
  if (viewName === "patients") renderPatients();
  if (viewName === "examinations") renderExaminations();
  refreshIcons();
}

function showPatientDialog() {
  $("#patient-form").reset();
  setHidden($("#patient-form-error"), true);
  $("#patient-dialog").showModal();
}

async function openPatientDetail(id) {
  const dialog = $("#patient-detail-dialog");
  const content = $("#patient-detail-content");
  $("#patient-detail-title").textContent = "Patient details";
  $("#patient-detail-subtitle").textContent = "Loading patient record…";
  content.innerHTML = '<div class="patient-history-empty">Loading patient record…</div>';
  dialog.showModal();
  try {
    const patient = await apiRequest(`/patients/${encodeURIComponent(id)}`);
    const examinations = Array.isArray(patient.examinations) ? patient.examinations : [];
    $("#patient-detail-title").textContent = patient.name || "Patient details";
    $("#patient-detail-subtitle").textContent = `${examinations.length} recorded examination${examinations.length === 1 ? "" : "s"}`;
    const rows = examinations.map((exam) => {
      const result = resultLabel(exam);
      const confidence = safeConfidence(exam.confidence);
      const examId = exam.id ?? exam.examination_id;
      return `<tr><td>${escapeHtml(displayDate(exam.examination_date))}</td><td><span class="result-badge ${result.className}">${result.label}</span></td><td>${confidence ? escapeHtml(confidence) : "—"}</td><td>${examId ? `<button class="table-action report-button" type="button" data-report-id="${escapeHtml(examId)}"><i data-lucide="file-down"></i> PDF</button>` : "—"}</td></tr>`;
    }).join("");
    content.innerHTML = `<div class="patient-detail-summary">
      <div><small>PATIENT ID</small><strong>${escapeHtml(patient.patient_id)}</strong></div>
      <div><small>AGE / GENDER</small><strong>${escapeHtml(patient.age)} / ${escapeHtml(patient.gender)}</strong></div>
      <div><small>MEDICAL HISTORY</small><strong class="patient-history-note">${escapeHtml(patient.medical_history || "Not recorded")}</strong></div>
    </div><h3 class="patient-history-heading">Examination history</h3>
    ${examinations.length ? `<div class="table-scroll"><table><thead><tr><th>DATE</th><th>MODEL RESULT</th><th>CONFIDENCE</th><th>REPORT</th></tr></thead><tbody>${rows}</tbody></table></div>` : '<div class="patient-history-empty">No examinations recorded for this patient.</div>'}`;
    refreshIcons();
  } catch (error) {
    content.innerHTML = `<div class="notice notice-error">${escapeHtml(error.message || "Unable to load this patient record.")}</div>`;
  }
}

function setPatientFormError(message) {
  const error = $("#patient-form-error");
  error.textContent = message;
  setHidden(error, false);
}

async function submitPatient(event) {
  event.preventDefault();
  const form = event.currentTarget;
  if (!form.reportValidity()) return;
  const button = $("#save-patient");
  const data = new FormData(form);
  const patient = {
    patient_id: String(data.get("patient_id")).trim(),
    name: String(data.get("name")).trim(),
    age: Number(data.get("age")),
    gender: String(data.get("gender")),
    medical_history: String(data.get("medical_history") || "").trim(),
  };
  button.disabled = true;
  setHidden($("#patient-form-error"), true);
  try {
    await apiRequest("/patients", { method: "POST", body: JSON.stringify(patient) });
    $("#patient-dialog").close();
    showToast("Patient record saved.");
    await loadWorkspaceData();
  } catch (error) {
    setPatientFormError(error.message);
  } finally {
    button.disabled = false;
  }
}

function clearSelectedImage() {
  if (state.imagePreviewUrl) URL.revokeObjectURL(state.imagePreviewUrl);
  state.imagePreviewUrl = null;
  state.selectedImage = null;
  $("#image-input").value = "";
  $("#image-preview").removeAttribute("src");
  setHidden($("#upload-empty"), false);
  setHidden($("#upload-preview"), true);
}

function selectImage(file) {
  if (!file) return;
  const validType = /\.(jpe?g|png)$/i.test(file.name) && (!file.type || ACCEPTED_TYPES.has(file.type));
  if (!validType) {
    showAnalysisError("Choose a JPG, JPEG, or PNG image.");
    return;
  }
  if (file.size > MAX_IMAGE_BYTES) {
    showAnalysisError("The image must be 10 MB or smaller.");
    return;
  }
  setHidden($("#analysis-error"), true);
  if (state.imagePreviewUrl) URL.revokeObjectURL(state.imagePreviewUrl);
  state.selectedImage = file;
  state.imagePreviewUrl = URL.createObjectURL(file);
  $("#image-preview").src = state.imagePreviewUrl;
  $("#image-name").textContent = file.name;
  $("#image-size").textContent = `${(file.size / (1024 * 1024)).toFixed(2)} MB`;
  setHidden($("#upload-empty"), true);
  setHidden($("#upload-preview"), false);
}

function showAnalysisError(message) {
  const error = $("#analysis-error");
  error.textContent = message;
  setHidden(error, false);
}

function safeConfidence(value) {
  const numeric = Number(value);
  if (!Number.isFinite(numeric) || numeric < 0 || numeric > 100) return null;
  return `${(numeric <= 1 ? numeric * 100 : numeric).toFixed(1)}%`;
}

function renderAnalysisResult(data) {
  const result = data.prediction ?? data.result ?? data.label ?? "Result unavailable";
  const confidence = safeConfidence(data.confidence ?? data.confidence_score);
  const severity = data.severity;
  const examId = data.examination_id ?? data.id;
  const panel = $("#analysis-result");
  const resultClass = /normal/i.test(String(result)) ? "result-normal" : /cataract|suspect/i.test(String(result)) ? "result-suspected" : "result-unknown";
  const reportButton = examId ? `<button class="button button-secondary report-button" data-report-id="${escapeHtml(examId)}" type="button"><i data-lucide="file-down"></i> Download report</button>` : "";
  panel.innerHTML = `<div class="panel-heading" style="padding:0"><div><span class="eyebrow">SAVED MODEL OUTPUT</span><h2>Analysis result</h2><p>Review this output as part of a complete clinical assessment.</p></div><span class="result-badge ${resultClass}">${escapeHtml(result)}</span></div>
    <div class="result-grid"><div class="result-detail"><small>Confidence</small><strong>${confidence ? escapeHtml(confidence) : "Not provided"}</strong></div>
    <div class="result-detail"><small>Examination date</small><strong>${escapeHtml(displayDate(data.examination_date || data.created_at || new Date().toISOString()))}</strong></div>
    ${severity ? `<div class="result-detail"><small>Model-supported severity</small><strong>${escapeHtml(severity)}</strong></div>` : ""}
    ${data.model_version ? `<div class="result-detail"><small>Model version</small><strong>${escapeHtml(data.model_version)}</strong></div>` : ""}</div>
    <p>AI decision support only. Not a diagnosis.</p>${reportButton}`;
  setHidden(panel, false);
  panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  refreshIcons();
}

async function submitAnalysis(event) {
  event.preventDefault();
  if (!$("#analysis-form").reportValidity()) return;
  if (!state.selectedImage) {
    showAnalysisError("Choose an eye image before starting analysis.");
    return;
  }
  const button = $("#analyze-button");
  const payload = new FormData();
  payload.append("image", state.selectedImage);
  payload.append("patient_id", $("#analysis-patient").value);
  payload.append("observations", $("#doctor-observations").value.trim());
  button.disabled = true;
  button.querySelector("span").textContent = "Waiting for model service…";
  setHidden($("#analysis-error"), true);
  setHidden($("#analysis-result"), true);
  try {
    const result = await apiRequest("/predict", { method: "POST", body: payload });
    if (!result || typeof result !== "object" || !(result.prediction || result.result || result.label)) {
      throw new Error("The API did not return a model prediction. No result has been displayed.");
    }
    renderAnalysisResult(result);
    clearSelectedImage();
    showToast("The model service returned a result.");
    await loadWorkspaceData();
  } catch (error) {
    showAnalysisError(error.message || "Analysis failed. No result has been generated.");
  } finally {
    button.disabled = false;
    button.querySelector("span").textContent = "Analyze image";
  }
}

async function downloadReport(id) {
  try {
    const response = await apiRequest(`/reports/${encodeURIComponent(id)}`);
    if (!(response instanceof Response)) throw new Error("The report service did not return a downloadable file.");
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `cataractai-report-${id}.pdf`;
    document.body.append(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
  } catch (error) {
    showToast(error.message || "Unable to download the report.");
  }
}

function bindEvents() {
  $("#auth-form").addEventListener("submit", submitAuth);
  $("#login-tab").addEventListener("click", () => setAuthMode("login"));
  $("#register-tab").addEventListener("click", () => setAuthMode("register"));
  $("#password-toggle").addEventListener("click", () => {
    const input = $("#password");
    const visible = input.type === "text";
    input.type = visible ? "password" : "text";
    $("#password-toggle").setAttribute("aria-label", visible ? "Show password" : "Hide password");
  });
  $("#signout-button").addEventListener("click", () => signOut());
  $("#top-signout").addEventListener("click", () => signOut());
  $("#profile-button").addEventListener("click", () => showToast("Doctor profile settings will be available through the connected API."));
  $("#mobile-menu").addEventListener("click", () => $("#sidebar").classList.toggle("open"));
  $$("[data-view-link]").forEach((button) => button.addEventListener("click", (event) => {
    event.preventDefault();
    if (!state.token) return;
    navigateTo(button.dataset.viewLink);
  }));
  $("#add-patient-button").addEventListener("click", showPatientDialog);
  $("#close-patient-dialog").addEventListener("click", () => $("#patient-dialog").close());
  $("#cancel-patient").addEventListener("click", () => $("#patient-dialog").close());
  $("#close-patient-detail").addEventListener("click", () => $("#patient-detail-dialog").close());
  $("#patient-form").addEventListener("submit", submitPatient);
  $("#patient-search").addEventListener("input", (event) => renderPatients(event.target.value.trim().toLowerCase()));
  $("#examination-search").addEventListener("input", (event) => renderExaminations(event.target.value.trim().toLowerCase()));
  $("#analysis-form").addEventListener("submit", submitAnalysis);
  $("#browse-image").addEventListener("click", (event) => {
    event.stopPropagation();
    $("#image-input").click();
  });
  $("#upload-dropzone").addEventListener("click", (event) => {
    if (event.target.closest("#remove-image") || event.target.closest("#browse-image")) return;
    $("#image-input").click();
  });
  $("#upload-dropzone").addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      $("#image-input").click();
    }
  });
  $("#image-input").addEventListener("change", (event) => selectImage(event.target.files[0]));
  $("#remove-image").addEventListener("click", (event) => {
    event.stopPropagation();
    clearSelectedImage();
    setHidden($("#analysis-error"), true);
  });
  const dropzone = $("#upload-dropzone");
  ["dragenter", "dragover"].forEach((name) => dropzone.addEventListener(name, (event) => {
    event.preventDefault();
    dropzone.classList.add("dragover");
  }));
  ["dragleave", "drop"].forEach((name) => dropzone.addEventListener(name, (event) => {
    event.preventDefault();
    dropzone.classList.remove("dragover");
  }));
  dropzone.addEventListener("drop", (event) => selectImage(event.dataTransfer.files[0]));
  document.addEventListener("click", (event) => {
    const patientButton = event.target.closest(".patient-detail-button");
    if (patientButton) openPatientDetail(patientButton.dataset.patientId);
    const reportButton = event.target.closest(".report-button");
    if (reportButton) downloadReport(reportButton.dataset.reportId);
  });
}

async function initialize() {
  $("#copyright-year").textContent = new Date().getFullYear();
  bindEvents();
  refreshIcons();
  if (state.token) {
    await enterWorkspace();
  }
}

initialize();
