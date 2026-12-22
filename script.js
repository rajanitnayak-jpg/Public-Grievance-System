const API_BASE = "https://public-grievance-system-1-gou1.onrender.com";

const API = {
    register: API_BASE + "/auth/register",
    login: API_BASE + "/auth/login",
    logout: API_BASE + "/auth/logout",
    profile: API_BASE + "/auth/profile",
    myComplaints: API_BASE + "/my-complaints",
    complaints: API_BASE + "/complaints",

    followComplaint: (id) =>
        API_BASE + "/complaints/" + id + "/follow",

    unfollowComplaint: (id) =>
        API_BASE + "/complaints/" + id + "/follow",

    followedComplaints: API_BASE + "/followed-complaints"
};

let currentStep = 0;
let isSubmitting = false;
let currentUser = null;

// ======================================
// COMMON API REQUEST
// ======================================

async function apiRequest(url, options = {}) {
    const response = await fetch(url, {
        ...options,
        credentials: "include",
        headers: {
            ...(options.body instanceof FormData
                ? {}
                : { "Content-Type": "application/json" }),
            ...options.headers
        }
    });

    const result = await response.json().catch(() => ({}));

    if (!response.ok) {
        const error = new Error(
            result.error || result.message || "Request failed"
        );

        error.status = response.status;
        error.data = result;

        throw error;
    }

    return result;
}

// ======================================
// MESSAGE
// ======================================

function showMessage(id, text, type) {
    const element = document.getElementById(id);

    if (!element) return;

    element.textContent = text;
    element.className = "message " + type;
}

function clearMessage(id) {
    const element = document.getElementById(id);

    if (!element) return;

    element.textContent = "";
    element.className = "message";
}

// ======================================
// PAGE NAVIGATION
// ======================================

function showPage(pageId) {
    document.querySelectorAll(".page").forEach(page => {
        page.classList.remove("active");
    });

    const page = document.getElementById(pageId);

    if (page) {
        page.classList.add("active");
    }
}

function showSection(sectionId, button) {
    const sections = [
        "submitSection",
        "mySection",
        "trackSection",
        "profileSection"
    ];

    sections.forEach(id => {
        const section = document.getElementById(id);

        if (section) {
            section.style.display =
                id === sectionId ? "block" : "none";
        }
    });

    document.querySelectorAll(".navigation button").forEach(btn => {
        btn.classList.remove("active");
    });

    if (button) button.classList.add("active");

    if (sectionId === "mySection") {
        loadMyComplaints();
    }

    if (sectionId === "profileSection") {
        loadProfile();
    }
}

// ======================================
// REGISTER
// ======================================

document.getElementById("registerForm")
.addEventListener("submit", async function(event) {

    event.preventDefault();

    const name = document.getElementById("regName").value.trim();
    const email = document.getElementById("regEmail").value.trim();
    const phone = document.getElementById("regPhone").value.trim();
    const password = document.getElementById("regPassword").value;
    const confirmPassword =
        document.getElementById("confirmPassword").value;

    if (password.length < 8) {
        showMessage(
            "registerMessage",
            "Password must contain at least 8 characters.",
            "error"
        );
        return;
    }

    if (password !== confirmPassword) {
        showMessage(
            "registerMessage",
            "Passwords do not match.",
            "error"
        );
        return;
    }

    const button = document.getElementById("registerBtn");

    try {
        button.disabled = true;
        button.textContent = "Registering...";

        const result = await apiRequest(API.register, {
            method: "POST",
            body: JSON.stringify({
                name,
                email,
                phone,
                password
            })
        });

        showMessage(
            "registerMessage",
            result.message + ". Please login.",
            "success"
        );

        document.getElementById("registerForm").reset();

        setTimeout(() => {
            showPage("loginPage");
        }, 1200);

    } catch (error) {
        showMessage("registerMessage", error.message, "error");

    } finally {
        button.disabled = false;
        button.textContent = "Register";
    }
});

// ======================================
// CITIZEN LOGIN
// ======================================

document.getElementById("loginForm")
.addEventListener("submit", async function(event) {

    event.preventDefault();

    const email = document.getElementById("loginEmail").value.trim();
    const password = document.getElementById("loginPassword").value;

    const button = document.getElementById("loginBtn");

    try {
        button.disabled = true;
        button.textContent = "Logging in...";

        const result = await apiRequest(API.login, {
            method: "POST",
            body: JSON.stringify({ email, password })
        });

        currentUser = result.user;

        document.getElementById("userWelcome").textContent =
            "Welcome, " + currentUser.name;

        document.getElementById("complaintName").value =
            currentUser.name;

        document.getElementById("loginForm").reset();

        showPage("dashboardPage");

        showSection(
            "submitSection",
            document.getElementById("navSubmit")
        );

    } catch (error) {
        showMessage("loginMessage", error.message, "error");

    } finally {
        button.disabled = false;
        button.textContent = "Login";
    }
});

// ======================================
// CHECK SESSION
// ======================================

async function checkSession() {
    try {
        const user = await apiRequest(API.profile);

        currentUser = user;

        document.getElementById("userWelcome").textContent =
            "Welcome, " + user.name;

        document.getElementById("complaintName").value = user.name;

        showPage("dashboardPage");

        showSection(
            "submitSection",
            document.getElementById("navSubmit")
        );

    } catch (error) {
        currentUser = null;
        showPage("loginPage");
    }
}

// ======================================
// PROFILE
// ======================================

async function loadProfile() {
    try {
        const user = await apiRequest(API.profile);

        currentUser = user;

        document.getElementById("profileName").value = user.name;
        document.getElementById("profileEmail").value = user.email;
        document.getElementById("profilePhone").value = user.phone;

    } catch (error) {
        showMessage("profileMessage", error.message, "error");
    }
}

document.getElementById("profileForm")
.addEventListener("submit", async function(event) {

    event.preventDefault();

    const name = document.getElementById("profileName").value.trim();
    const phone = document.getElementById("profilePhone").value.trim();

    try {
        const result = await apiRequest(API.profile, {
            method: "PATCH",
            body: JSON.stringify({ name, phone })
        });

        showMessage("profileMessage", result.message, "success");

        currentUser = await apiRequest(API.profile);

        document.getElementById("userWelcome").textContent =
            "Welcome, " + currentUser.name;

        document.getElementById("complaintName").value =
            currentUser.name;

    } catch (error) {
        showMessage("profileMessage", error.message, "error");
    }
});

// ======================================
// LOGOUT
// ======================================

document.getElementById("logoutBtn")
.addEventListener("click", async function() {

    try {
        await apiRequest(API.logout, {
            method: "POST"
        });

        currentUser = null;

        document.getElementById("loginForm").reset();

        clearMessage("loginMessage");

        showPage("loginPage");

    } catch (error) {
        showMessage("profileMessage", error.message, "error");
    }
});

// ======================================
// COMPLAINT MULTI-STEP FORM
// ======================================

const complaintForm = document.getElementById("complaintForm");

const steps = document.querySelectorAll("#complaintForm .step");

const progress = document.querySelectorAll(
    "#submitSection .progress span"
);

const nextBtn = document.getElementById("nextBtn");
const backBtn = document.getElementById("backBtn");
const submitBtn = document.getElementById("submitBtn");

function showStep(index) {
    steps.forEach((step, i) => {
        step.classList.toggle("active", i === index);
    });

    progress.forEach((bar, i) => {
        bar.classList.toggle("active", i <= index);
    });

    backBtn.style.display = index === 0 ? "none" : "block";

    nextBtn.style.display =
        index === steps.length - 1 ? "none" : "block";

    submitBtn.style.display =
        index === steps.length - 1 ? "block" : "none";
}

function validateStep(index) {
    const inputs = steps[index].querySelectorAll(
        "input, select, textarea"
    );

    for (const input of inputs) {
        if (!input.checkValidity()) {
            input.reportValidity();
            return false;
        }
    }

    return true;
}

nextBtn.addEventListener("click", function() {
    if (!validateStep(currentStep)) return;

    if (currentStep < steps.length - 1) {
        currentStep++;
        showStep(currentStep);
    }
});

backBtn.addEventListener("click", function() {
    if (currentStep > 0) {
        currentStep--;
        showStep(currentStep);
    }
});
// ======================================
// FOLLOW EXISTING COMPLAINT
// ======================================

function showDuplicateComplaint(existing) {

    const messageBox =
        document.getElementById("complaintMessage");

    messageBox.replaceChildren();
    messageBox.className = "message error";

    const heading = document.createElement("h3");
    heading.textContent =
        "A similar complaint already exists!";

    const details = document.createElement("p");

    details.textContent =
        "Existing Complaint ID: " + existing.id +
        "\nCategory: " + existing.category +
        "\nLocation: " + existing.location +
        "\nCurrent Status: " + existing.status +
        "\n\nYou can view or follow this complaint.";

    const viewButton = document.createElement("button");

    viewButton.type = "button";
    viewButton.textContent = "View Existing Complaint";

    viewButton.addEventListener("click", function() {

        document.getElementById("trackComplaintId").value =
            existing.id;

        showSection(
            "trackSection",
            document.getElementById("navTrack")
        );

        document.getElementById("trackForm").requestSubmit();
    });

    const followButton = document.createElement("button");

    followButton.type = "button";
    followButton.textContent = "Follow This Complaint";

    followButton.addEventListener("click", async function() {

        try {
            followButton.disabled = true;
            followButton.textContent = "Following...";

            const result = await apiRequest(
                API.followComplaint(existing.id),
                {
                    method: "POST"
                }
            );

            followButton.textContent = "Following";

            alert(
                result.message ||
                "You are now following complaint #" + existing.id
            );

        } catch (error) {

            followButton.disabled = false;
            followButton.textContent = "Follow This Complaint";

            alert(error.message);
        }
    });

    messageBox.appendChild(heading);
    messageBox.appendChild(details);
    messageBox.appendChild(viewButton);
    messageBox.appendChild(followButton);
}

// ======================================
// SUBMIT COMPLAINT + DUPLICATE DETECTION
// ======================================

complaintForm.addEventListener("submit", async function(event) {

    event.preventDefault();

    clearMessage("complaintMessage");

    if (!currentUser) {
        showPage("loginPage");

        showMessage(
            "loginMessage",
            "Please login before submitting a complaint.",
            "error"
        );

        return;
    }

    if (isSubmitting) return;

    for (let i = 0; i < steps.length; i++) {
        if (!validateStep(i)) {
            currentStep = i;
            showStep(i);
            return;
        }
    }

    try {
        isSubmitting = true;
        submitBtn.disabled = true;
        submitBtn.textContent = "Checking and submitting...";

        const formData = new FormData(complaintForm);

        let result;

        try {
            result = await apiRequest(API.complaints, {
                method: "POST",
                body: formData
            });

        } catch (error) {

            if (
                error.status === 409 &&
                error.data &&
                error.data.duplicate === true
            ) {

                const existing =
                    error.data.existing_complaint;

                showDuplicateComplaint(existing);

                return;
            }

            throw error;
        }

        alert(
            "Complaint submitted successfully!\n\n" +
            "Your Complaint ID: " + result.complaint_id +
            "\n\nPlease save this ID."
        );

        complaintForm.reset();

        document.getElementById("complaintName").value =
            currentUser.name;

        currentStep = 0;
        showStep(currentStep);

        showMessage(
            "complaintMessage",
            "Complaint submitted successfully! ID: " +
            result.complaint_id,
            "success"
        );

    } catch (error) {

        showMessage(
            "complaintMessage",
            error.message,
            "error"
        );

    } finally {
        isSubmitting = false;
        submitBtn.disabled = false;
        submitBtn.textContent = "Submit Complaint";
    }
});

// ======================================
// MY COMPLAINTS
// ======================================

async function loadMyComplaints() {

    const container =
        document.getElementById("myComplaintsList");

    container.textContent = "Loading your complaints...";

    try {
        const complaints = await apiRequest(API.myComplaints);

        container.replaceChildren();

        if (!complaints.length) {
            container.textContent =
                "You have not submitted any complaints yet.";
            return;
        }

        complaints.forEach(complaint => {

            const card = document.createElement("div");
            card.className = "card";

            const details = document.createElement("p");

            details.textContent =
                "Complaint ID: " + complaint.id +
                "\nCategory: " + complaint.category +
                "\nDescription: " + complaint.description +
                "\nLocation: " + complaint.location +
                "\nStatus: " + complaint.status;

            card.appendChild(details);
            container.appendChild(card);
        });

    } catch (error) {
        container.textContent = error.message;
    }
}

document.getElementById("refreshComplaints")
.addEventListener("click", loadMyComplaints);

// ======================================
// TRACK COMPLAINT
// ======================================

document.getElementById("trackForm")
.addEventListener("submit", async function(event) {

    event.preventDefault();

    const id =
        document.getElementById("trackComplaintId").value.trim();

    const resultBox =
        document.getElementById("trackResult");

    const button =
        document.getElementById("trackBtn");

    if (!/^[1-9]\d*$/.test(id)) {
        resultBox.textContent = "Enter a valid complaint ID.";
        resultBox.className = "track-result error";
        return;
    }

    try {
        button.disabled = true;
        button.textContent = "Checking...";

        const complaint = await apiRequest(
            API.complaints + "/" + encodeURIComponent(id)
        );

        resultBox.textContent =
            "Complaint ID: " + complaint.id +
            "\nCategory: " + complaint.category +
            "\nDescription: " + complaint.description +
            "\nLocation: " + complaint.location +
            "\nStatus: " + (complaint.status || "Pending");

        resultBox.className = "track-result success";

    } catch (error) {

        resultBox.textContent = error.message;
        resultBox.className = "track-result error";

    } finally {
        button.disabled = false;
        button.textContent = "Check Status";
    }
});

// ======================================
// FOLLOWED COMPLAINTS
// ======================================

async function loadFollowedComplaints() {

    try {
        const complaints =
            await apiRequest(API.followedComplaints);

        console.log("Followed complaints:", complaints);

    } catch (error) {
        console.error(
            "Could not load followed complaints:",
            error.message
        );
    }
}

// ======================================
// INITIALIZE
// ======================================

showStep(currentStep);

checkSession();

console.log("Public Grievance System loaded successfully");
