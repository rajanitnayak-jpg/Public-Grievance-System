const API_BASE = "https://public-grievance-system-1-gou1.onrender.com";

const API = {
  register: API_BASE + "/auth/register",
  login: API_BASE + "/auth/login",
  logout: API_BASE + "/auth/logout",
  profile: API_BASE + "/auth/profile",
  myComplaints: API_BASE + "/my-complaints",
  complaints: API_BASE + "/complaints",
  followed: API_BASE + "/followed-complaints",
  adminLogin: API_BASE + "/admin/login",
  adminCheck: API_BASE + "/admin/check",
  adminLogout: API_BASE + "/admin/logout",
  analytics: API_BASE + "/admin/analytics",
  delayed: API_BASE + "/admin/delayed-complaints"
};

let currentUser = null;
let allAdminComplaints = [];
let currentStep = 0;

const $ = id => document.getElementById(id);

function escapeHTML(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#039;"
  })[char]);
}

function showMessage(elementId, message, type = "normal") {
  const element = $(elementId);
  if (!element) return;

  element.textContent = message;
  element.className = "message";

  if (type === "error") element.classList.add("error");
  if (type === "success") element.classList.add("success-msg");

  element.classList.remove("hidden");
}

function hideMessage(elementId) {
  const element = $(elementId);
  if (element) element.classList.add("hidden");
}

async function apiRequest(url, options = {}) {
  const config = {
    method: options.method || "GET",
    credentials: "include",
    headers: { ...(options.headers || {}) }
  };

  if (options.body !== undefined) {
    config.body = options.body;

    if (!(options.body instanceof FormData)) {
      config.headers["Content-Type"] = "application/json";

      if (typeof options.body !== "string") {
        config.body = JSON.stringify(options.body);
      }
    }
  }

  let response;

  try {
    response = await fetch(url, config);
  } catch (error) {
    throw new Error(
      "Cannot connect to server. Check internet connection or backend status."
    );
  }

  let data = {};
  const responseText = await response.text();

  try {
    data = responseText ? JSON.parse(responseText) : {};
  } catch {
    data = { message: responseText || "Unexpected server response." };
  }

  if (!response.ok) {
    const error = new Error(
      data.message || data.error || `Request failed (${response.status})`
    );
    error.status = response.status;
    error.data = data;
    throw error;
  }

  return data;
}

/* DASHBOARD NAVIGATION */

function showAuth() {
  $("authSection").classList.remove("hidden");
  $("citizenSection").classList.add("hidden");
  $("adminSection").classList.add("hidden");
  $("headerUser").textContent = "Citizen Portal";
}

function showCitizenDashboard() {
  $("authSection").classList.add("hidden");
  $("citizenSection").classList.remove("hidden");
  $("adminSection").classList.add("hidden");

  const name = currentUser?.name || "Citizen";

  $("welcomeText").textContent = "Welcome, " + name;
  $("headerUser").textContent = name;
  $("complaintName").value = name;

  showCitizenTab("submitSection");
}

function showAdminDashboard() {
  $("authSection").classList.add("hidden");
  $("citizenSection").classList.add("hidden");
  $("adminSection").classList.remove("hidden");

  $("headerUser").textContent = "Administrator";

  showAdminTab("adminComplaintsSection");
  loadAdminComplaints();
}

function showCitizenTab(sectionId) {
  document.querySelectorAll(".citizenTab").forEach(section => {
    section.classList.add("hidden");
  });

  const section = $(sectionId);
  if (section) section.classList.remove("hidden");
}

function showAdminTab(sectionId) {
  document.querySelectorAll(".adminTab").forEach(section => {
    section.classList.add("hidden");
  });

  const section = $(sectionId);
  if (section) section.classList.remove("hidden");
}

/* CITIZEN REGISTRATION */

$("registerForm").addEventListener("submit", async event => {
  event.preventDefault();
  hideMessage("authMessage");

  const body = {
    name: $("registerName").value.trim(),
    email: $("registerEmail").value.trim(),
    phone: $("registerPhone").value.trim(),
    password: $("registerPassword").value
  };

  try {
    const data = await apiRequest(API.register, {
      method: "POST",
      body
    });

    showMessage(
      "authMessage",
      data.message || "Registration successful. Please login.",
      "success"
    );

    $("registerForm").reset();

  } catch (error) {
    showMessage("authMessage", error.message, "error");
  }
});

/* CITIZEN LOGIN */

$("loginForm").addEventListener("submit", async event => {
  event.preventDefault();
  hideMessage("authMessage");

  try {
    const data = await apiRequest(API.login, {
      method: "POST",
      body: {
        email: $("loginEmail").value.trim(),
        password: $("loginPassword").value
      }
    });

    currentUser = data.user || data;

    if (!currentUser.name) {
      try {
        const profile = await apiRequest(API.profile);
        currentUser = profile.user || profile;
      } catch {}
    }

    showCitizenDashboard();
    $("loginForm").reset();

  } catch (error) {
    showMessage("authMessage", error.message, "error");
  }
});

/* ADMIN LOGIN */

$("adminLoginForm").addEventListener("submit", async event => {
  event.preventDefault();
  hideMessage("authMessage");

  try {
    await apiRequest(API.adminLogin, {
      method: "POST",
      body: {
        username: $("adminUsername").value.trim(),
        password: $("adminPassword").value
      }
    });

    $("adminLoginForm").reset();
    showAdminDashboard();

  } catch (error) {
    showMessage("authMessage", error.message, "error");
  }
});

/* LOGOUT */

async function logoutCitizen() {
  try {
    await apiRequest(API.logout, { method: "POST" });
  } catch (error) {
    console.error(error);
  }

  currentUser = null;
  showAuth();
}

async function logoutAdmin() {
  try {
    await apiRequest(API.adminLogout, { method: "POST" });
  } catch (error) {
    console.error(error);
  }

  showAuth();
}

/* PROFILE */

async function loadProfile() {
  try {
    const data = await apiRequest(API.profile);
    const user = data.user || data;

    currentUser = user;

    $("profileName").value = user.name || "";
    $("profileEmail").value = user.email || "";
    $("profilePhone").value = user.phone || "";

  } catch (error) {
    showMessage("profileMessage", error.message, "error");
  }
}

$("profileForm").addEventListener("submit", async event => {
  event.preventDefault();

  try {
    const data = await apiRequest(API.profile, {
      method: "PATCH",
      body: {
        name: $("profileName").value.trim(),
        phone: $("profilePhone").value.trim()
      }
    });

    currentUser = data.user || data;

    showMessage(
      "profileMessage",
      data.message || "Profile updated successfully.",
      "success"
    );

    $("welcomeText").textContent =
      "Welcome, " + $("profileName").value.trim();

  } catch (error) {
    showMessage("profileMessage", error.message, "error");
  }
});

/* COMPLAINT FORM STEPS */

function showStep(step) {
  const steps = document.querySelectorAll("#complaintForm .step");

  steps.forEach((element, index) => {
    element.classList.toggle("active", index === step);
  });

  currentStep = step;

  $("backBtn").disabled = step === 0;

  $("nextBtn").classList.toggle(
    "hidden",
    step === steps.length - 1
  );

  $("submitBtn").classList.toggle(
    "hidden",
    step !== steps.length - 1
  );

  $("progressBar").style.width =
    ((step + 1) / steps.length * 100) + "%";
}

function validateCurrentStep() {
  const step = document.querySelectorAll(
    "#complaintForm .step"
  )[currentStep];

  const fields = step.querySelectorAll(
    "input[required], select[required], textarea[required]"
  );

  for (const field of fields) {
    if (!field.checkValidity()) {
      field.reportValidity();
      return false;
    }
  }

  return true;
}

function nextStep() {
  if (!validateCurrentStep()) return;

  const total = document.querySelectorAll(
    "#complaintForm .step"
  ).length;

  if (currentStep < total - 1) {
    showStep(currentStep + 1);
  }
}

function previousStep() {
  if (currentStep > 0) {
    showStep(currentStep - 1);
  }
}

showStep(0);

/* GPS LOCATION */

function getCurrentLocation() {
  const message = $("gpsMessage");

  if (!navigator.geolocation) {
    message.textContent = "GPS is not supported by this browser.";
    return;
  }

  message.textContent = "Getting your current location...";

  navigator.geolocation.getCurrentPosition(
    position => {
      const latitude = position.coords.latitude;
      const longitude = position.coords.longitude;

      $("latitude").value = latitude;
      $("longitude").value = longitude;

      message.textContent =
        "GPS location captured successfully.";

      if (!$("location").value.trim()) {
        $("location").value =
          "GPS coordinates: " +
          latitude.toFixed(6) + ", " +
          longitude.toFixed(6);
      }
    },

    error => {
      let messageText =
        "Could not get GPS location. Enter location manually.";

      if (error.code === 1) {
        messageText =
          "Location permission denied. Enter location manually.";
      }

      if (error.code === 3) {
        messageText =
          "GPS timed out. Try again or enter location manually.";
      }

      message.textContent = messageText;
    },

    {
      enableHighAccuracy: true,
      timeout: 15000,
      maximumAge: 0
    }
  );
}

/* SUBMIT COMPLAINT */

$("complaintForm").addEventListener("submit", async event => {
  event.preventDefault();
  hideMessage("submitMessage");

  if (!validateCurrentStep()) return;

  const photo = $("photo").files[0];

  if (photo && photo.size > 5 * 1024 * 1024) {
    showMessage(
      "submitMessage",
      "Photo must be 5 MB or smaller.",
      "error"
    );
    return;
  }

  if (
    photo &&
    !["image/png", "image/jpeg"].includes(photo.type)
  ) {
    showMessage(
      "submitMessage",
      "Only PNG, JPG and JPEG photos are allowed.",
      "error"
    );
    return;
  }

  const formData = new FormData();

  formData.append("name", $("complaintName").value.trim());
  formData.append("category", $("category").value);
  formData.append("description", $("description").value.trim());
  formData.append("location", $("location").value.trim());
  formData.append("latitude", $("latitude").value);
  formData.append("longitude", $("longitude").value);

  if (photo) {
    formData.append("photo", photo);
  }

  $("submitBtn").disabled = true;
  $("submitBtn").textContent = "Submitting...";

  try {
    const data = await apiRequest(API.complaints, {
      method: "POST",
      body: formData
    });

    const complaint = data.complaint || data;
    const complaintId = complaint.id || data.complaint_id;

    showMessage(
      "submitMessage",
      "Complaint submitted successfully. Complaint ID: " +
      (complaintId || "Check My Complaints"),
      "success"
    );

    $("complaintForm").reset();
    $("complaintName").value = currentUser?.name || "";
    $("latitude").value = "";
    $("longitude").value = "";

    showStep(0);
    loadMyComplaints();

  } catch (error) {

    if (error.status === 409 && error.data?.duplicate) {
      const existing = error.data.existing_complaint || {};
      const existingId = Number(existing.id);

      $("submitMessage").className = "message";

      $("submitMessage").innerHTML =
        "A similar complaint already exists." +
        (existingId
          ? `<p>Existing Complaint ID: <strong>${existingId}</strong></p>
             <button type="button" onclick="trackComplaint(${existingId})">View Existing Complaint</button>
             <button type="button" onclick="followComplaint(${existingId})">Follow Complaint</button>`
          : "");

      $("submitMessage").classList.remove("hidden");

    } else {
      showMessage("submitMessage", error.message, "error");
    }

  } finally {
    $("submitBtn").disabled = false;
    $("submitBtn").textContent = "Submit Complaint";
  }
});
/* COMPLAINT CARD */

function complaintCard(complaint, showFollow = true) {
  const id = Number(complaint.id);

  return `
    <div class="item">
      <h3>Complaint #${escapeHTML(id)}</h3>

      <p><strong>Category:</strong>
        ${escapeHTML(complaint.category)}
      </p>

      <p><strong>Description:</strong>
        ${escapeHTML(complaint.description)}
      </p>

      <p><strong>Location:</strong>
        ${escapeHTML(complaint.location)}
      </p>

      <p><strong>Status:</strong>
        <span class="status">
          ${escapeHTML(complaint.status || "Pending")}
        </span>
      </p>

      ${complaint.assigned_worker
        ? `<p><strong>Assigned Worker:</strong>
            ${escapeHTML(complaint.assigned_worker)}</p>`
        : ""}

      ${complaint.photo
        ? `<p>
            <a href="${API_BASE}/uploads/${encodeURIComponent(complaint.photo)}"
               target="_blank" rel="noopener">
              View Complaint Photo
            </a>
          </p>`
        : ""}

      <div class="actions">
        <button onclick="trackComplaint(${id})">Track / History</button>

        ${showFollow
          ? `<button onclick="followComplaint(${id})">Follow</button>`
          : ""}
      </div>
    </div>
  `;
}

/* MY COMPLAINTS */

async function loadMyComplaints() {
  const container = $("myComplaintsList");

  container.innerHTML = "<p>Loading complaints...</p>";

  try {
    const data = await apiRequest(API.myComplaints);

    const complaints = Array.isArray(data)
      ? data
      : (data.complaints || []);

    if (!complaints.length) {
      container.innerHTML =
        "<p>You have not submitted any complaints yet.</p>";
      return;
    }

    container.innerHTML = complaints
      .map(item => complaintCard(item, true))
      .join("");

  } catch (error) {
    container.innerHTML =
      `<p class="error">${escapeHTML(error.message)}</p>`;
  }
}

/* FOLLOW COMPLAINT */

async function followComplaint(id) {
  try {
    const data = await apiRequest(
      API_BASE + "/complaints/" + Number(id) + "/follow",
      { method: "POST" }
    );

    alert(data.message || "Complaint followed successfully.");

    await loadFollowedComplaints();

  } catch (error) {
    alert(error.message);
  }
}

/* UNFOLLOW COMPLAINT */

async function unfollowComplaint(id) {
  try {
    const data = await apiRequest(
      API_BASE + "/complaints/" + Number(id) + "/follow",
      { method: "DELETE" }
    );

    alert(data.message || "Complaint unfollowed.");

    loadFollowedComplaints();

  } catch (error) {
    alert(error.message);
  }
}

/* FOLLOWED COMPLAINTS */

async function loadFollowedComplaints() {
  const container = $("followedComplaintsList");

  container.innerHTML =
    "<p>Loading followed complaints...</p>";

  try {
    const data = await apiRequest(API.followed);

    const complaints = Array.isArray(data)
      ? data
      : (data.complaints || data.followed_complaints || []);

    if (!complaints.length) {
      container.innerHTML =
        "<p>You are not following any complaints yet. " +
        "Open My Complaints and press Follow.</p>";
      return;
    }

    container.innerHTML = complaints.map(complaint => {
      const id = Number(complaint.id);

      return `
        <div class="item">
          <h3>Complaint #${escapeHTML(id)}</h3>

          <p><strong>Category:</strong>
            ${escapeHTML(complaint.category)}
          </p>

          <p><strong>Description:</strong>
            ${escapeHTML(complaint.description)}
          </p>

          <p><strong>Location:</strong>
            ${escapeHTML(complaint.location)}
          </p>

          <p><strong>Status:</strong>
            <span class="status">
              ${escapeHTML(complaint.status || "Pending")}
            </span>
          </p>

          <div class="actions">
            <button onclick="trackComplaint(${id})">Track</button>
            <button class="danger"
              onclick="unfollowComplaint(${id})">
              Unfollow
            </button>
          </div>
        </div>
      `;
    }).join("");

  } catch (error) {
    container.innerHTML =
      `<p class="error">${escapeHTML(error.message)}</p>`;
  }
}

/* TRACK COMPLAINT */

$("trackForm").addEventListener("submit", event => {
  event.preventDefault();

  trackComplaint(
    Number($("trackComplaintId").value)
  );
});

async function trackComplaint(id) {
  id = Number(id);

  if (!Number.isInteger(id) || id < 1) {
    alert("Enter a valid Complaint ID.");
    return;
  }

  showCitizenTab("trackSection");

  $("trackComplaintId").value = id;

  $("trackResult").innerHTML =
    "<p>Loading complaint details...</p>";

  try {
    const complaint = await apiRequest(
      API.complaints + "/" + id
    );

    $("trackResult").innerHTML = `
      <div class="item">
        <h3>Complaint #${escapeHTML(complaint.id)}</h3>

        <p><strong>Name:</strong>
          ${escapeHTML(complaint.name)}
        </p>

        <p><strong>Category:</strong>
          ${escapeHTML(complaint.category)}
        </p>

        <p><strong>Description:</strong>
          ${escapeHTML(complaint.description)}
        </p>

        <p><strong>Location:</strong>
          ${escapeHTML(complaint.location)}
        </p>

        <p><strong>Status:</strong>
          <span class="status">
            ${escapeHTML(complaint.status || "Pending")}
          </span>
        </p>

        ${complaint.assigned_worker
          ? `<p><strong>Assigned Worker:</strong>
              ${escapeHTML(complaint.assigned_worker)}</p>`
          : ""}
      </div>

      <h3>Status History</h3>
      <div id="historyResult">Loading history...</div>
    `;

    loadComplaintHistory(id);

  } catch (error) {
    $("trackResult").innerHTML =
      `<p class="error">${escapeHTML(error.message)}</p>`;
  }
}

/* COMPLAINT HISTORY */

async function loadComplaintHistory(id) {
  const container = $("historyResult");

  if (!container) return;

  try {
    const data = await apiRequest(
      API_BASE + "/complaints/" + Number(id) + "/history"
    );

    const history = Array.isArray(data)
      ? data
      : (data.history || []);

    if (!history.length) {
      container.innerHTML =
        "<p>No status history available.</p>";
      return;
    }

    container.innerHTML = history.map(item => `
      <div class="item">
        <strong>${escapeHTML(item.status || "Update")}</strong>

        <p>${escapeHTML(item.note || "")}</p>

        <p class="small">
          ${escapeHTML(item.created_at || "")}
        </p>
      </div>
    `).join("");

  } catch (error) {
    container.innerHTML =
      `<p>${escapeHTML(error.message)}</p>`;
  }
}

/* CITIZEN FEEDBACK FUNCTION */

async function submitFeedback(id) {
  const ratingElement = $("rating-" + id);
  const commentElement = $("comment-" + id);

  if (!ratingElement) return;

  const rating = Number(ratingElement.value);
  const comment = commentElement
    ? commentElement.value.trim()
    : "";

  if (rating < 1 || rating > 5) {
    alert("Select a rating between 1 and 5.");
    return;
  }

  try {
    const data = await apiRequest(
      API_BASE + "/complaints/" + Number(id) + "/feedback",
      {
        method: "POST",
        body: { rating, comment }
      }
    );

    alert(data.message || "Feedback submitted successfully.");

  } catch (error) {
    alert(error.message);
  }
}

/* ADMIN COMPLAINTS */

async function loadAdminComplaints() {
  const container = $("adminComplaintsList");

  container.innerHTML = "<p>Loading complaints...</p>";

  try {
    const data = await apiRequest(API.complaints);

    allAdminComplaints = Array.isArray(data)
      ? data
      : (data.complaints || []);

    updateAdminStatistics();
    filterAdminComplaints();

  } catch (error) {
    container.innerHTML =
      `<p class="error">${escapeHTML(error.message)}</p>`;
  }
}

/* ADMIN STATISTICS */

function updateAdminStatistics() {
  $("totalCount").textContent =
    allAdminComplaints.length;

  $("pendingCount").textContent =
    allAdminComplaints.filter(c =>
      String(c.status).toLowerCase() === "pending"
    ).length;

  $("progressCount").textContent =
    allAdminComplaints.filter(c =>
      String(c.status).toLowerCase() === "in progress"
    ).length;

  $("resolvedCount").textContent =
    allAdminComplaints.filter(c =>
      String(c.status).toLowerCase() === "resolved"
    ).length;
}

/* ADMIN SEARCH AND FILTER */

function filterAdminComplaints() {
  const search = $("searchInput").value.trim().toLowerCase();
  const status = $("statusFilter").value.toLowerCase();

  const filtered = allAdminComplaints.filter(complaint => {
    const combined = [
      complaint.id,
      complaint.name,
      complaint.category,
      complaint.description,
      complaint.location
    ].join(" ").toLowerCase();

    const matchesSearch = combined.includes(search);

    const matchesStatus =
      !status ||
      String(complaint.status).toLowerCase() === status;

    return matchesSearch && matchesStatus;
  });

  displayAdminComplaints(filtered);
}

/* DISPLAY ADMIN COMPLAINTS */

function displayAdminComplaints(complaints) {
  const container = $("adminComplaintsList");

  if (!complaints.length) {
    container.innerHTML = "<p>No complaints found.</p>";
    return;
  }

  container.innerHTML = complaints.map(complaint => {
    const id = Number(complaint.id);
    const status = complaint.status || "Pending";

    return `
      <div class="item">

        <h3>Complaint #${escapeHTML(id)}</h3>

        <p><strong>Citizen:</strong>
          ${escapeHTML(complaint.name)}
        </p>

        <p><strong>Category:</strong>
          ${escapeHTML(complaint.category)}
        </p>

        <p><strong>Description:</strong>
          ${escapeHTML(complaint.description)}
        </p>

        <p><strong>Location:</strong>
          ${escapeHTML(complaint.location)}
        </p>

        <p><strong>Citizen Email:</strong>
          ${escapeHTML(complaint.citizen_email || "")}
        </p>

        <p><strong>Citizen Phone:</strong>
          ${escapeHTML(complaint.citizen_phone || "")}
        </p>

        <p><strong>Current Status:</strong>
          <span class="status">${escapeHTML(status)}</span>
        </p>

        <label>Update Status</label>

        <select id="status-${id}">
          <option ${status === "Pending" ? "selected" : ""}>Pending</option>
          <option ${status === "In Progress" ? "selected" : ""}>In Progress</option>
          <option ${status === "Resolved" ? "selected" : ""}>Resolved</option>
        </select>

        <label>Status Note</label>

        <input id="note-${id}"
          type="text"
          placeholder="Enter update note">

        <button onclick="updateComplaintStatus(${id})">
          Update Status
        </button>

        <hr>

        <label>Assign Worker</label>

        <input id="worker-${id}"
          type="text"
          value="${escapeHTML(complaint.assigned_worker || "")}"
          placeholder="Worker name">

        <button class="secondary"
          onclick="assignWorker(${id})">
          Assign Worker
        </button>

        <button class="secondary"
          onclick="adminViewHistory(${id})">
          View History
        </button>

        <div id="admin-history-${id}"></div>

      </div>
    `;
  }).join("");
}

/* UPDATE COMPLAINT STATUS */

async function updateComplaintStatus(id) {
  const status = $("status-" + id).value;
  const note = $("note-" + id).value.trim();

  try {
    const data = await apiRequest(
      API.complaints + "/" + Number(id),
      {
        method: "PATCH",
        body: { status, note }
      }
    );

    alert(data.message || "Complaint status updated.");

    loadAdminComplaints();

  } catch (error) {
    alert(error.message);
  }
}

/* ASSIGN WORKER */

async function assignWorker(id) {
  const worker = $("worker-" + id).value.trim();

  if (!worker) {
    alert("Enter worker name.");
    return;
  }

  try {
    const data = await apiRequest(
      API.complaints + "/" + Number(id) + "/assign",
      {
        method: "PATCH",
        body: { worker }
      }
    );

    alert(data.message || "Worker assigned successfully.");

    loadAdminComplaints();

  } catch (error) {
    alert(error.message);
  }
}

/* ADMIN HISTORY */

async function adminViewHistory(id) {
  const container = $("admin-history-" + id);

  container.innerHTML = "<p>Loading history...</p>";

  try {
    const data = await apiRequest(
      API_BASE + "/complaints/" + Number(id) + "/history"
    );

    const history = Array.isArray(data)
      ? data
      : (data.history || []);

    if (!history.length) {
      container.innerHTML = "<p>No history available.</p>";
      return;
    }

    container.innerHTML = history.map(item => `
      <div class="item">
        <strong>${escapeHTML(item.status || "Update")}</strong>
        <p>${escapeHTML(item.note || "")}</p>
        <p class="small">${escapeHTML(item.created_at || "")}</p>
      </div>
    `).join("");

  } catch (error) {
    container.innerHTML =
      `<p class="error">${escapeHTML(error.message)}</p>`;
  }
}

/* ADMIN ANALYTICS */

async function loadAnalytics() {
  const container = $("analyticsResult");

  container.innerHTML = "<p>Loading analytics...</p>";

  try {
    const data = await apiRequest(API.analytics);

    container.innerHTML = `
      <div class="item">
        <pre style="white-space:pre-wrap;overflow-wrap:anywhere">
${escapeHTML(JSON.stringify(data, null, 2))}
        </pre>
      </div>
    `;

  } catch (error) {
    container.innerHTML =
      `<p class="error">${escapeHTML(error.message)}</p>`;
  }
}

/* DELAYED COMPLAINTS */

async function loadDelayedComplaints() {
  const container = $("delayedResult");

  const days = Math.max(
    1,
    Number($("delayDays").value) || 7
  );

  container.innerHTML =
    "<p>Checking delayed complaints...</p>";

  try {
    const data = await apiRequest(
      API.delayed + "?days=" + encodeURIComponent(days)
    );

    const complaints = Array.isArray(data)
      ? data
      : (data.complaints || []);

    if (!complaints.length) {
      container.innerHTML =
        "<p>No delayed complaints found.</p>";
      return;
    }

    container.innerHTML = complaints
      .map(complaint => complaintCard(complaint, false))
      .join("");

  } catch (error) {
    container.innerHTML =
      `<p class="error">${escapeHTML(error.message)}</p>`;
  }
}

/* INITIAL SETUP */

showAuth();
