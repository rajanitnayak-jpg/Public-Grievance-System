// ==========================================
// PUBLIC GRIEVANCE SYSTEM - FINAL SCRIPT.JS
// ==========================================

const API_URL = "http://10.69.71.185:5000/complaints";

// Form elements
const form = document.getElementById("complaintForm");
const steps = document.querySelectorAll(".step");
const progress = document.querySelectorAll(".progress span");

const nextBtn = document.getElementById("nextBtn");
const backBtn = document.getElementById("backBtn");
const submitBtn = document.getElementById("submitBtn");
const message = document.getElementById("message");

// Navigation elements
const complaintSection = document.getElementById("complaintSection");
const trackSection = document.getElementById("trackSection");
const showSubmitBtn = document.getElementById("showSubmitBtn");
const showTrackBtn = document.getElementById("showTrackBtn");

// Tracking elements
const trackForm = document.getElementById("trackForm");
const trackComplaintId = document.getElementById("trackComplaintId");
const trackBtn = document.getElementById("trackBtn");
const trackResult = document.getElementById("trackResult");

let currentStep = 0;
let isSubmitting = false;

// ==========================================
// SHOW STEP
// ==========================================

function showStep(index) {
    steps.forEach((step, i) => {
        step.classList.toggle("active", i === index);
    });

    progress.forEach((bar, i) => {
        bar.classList.toggle("active", i <= index);
    });

    backBtn.style.display = index === 0 ? "none" : "block";
    nextBtn.style.display = index === steps.length - 1 ? "none" : "block";
    submitBtn.style.display = index === steps.length - 1 ? "block" : "none";
}

// ==========================================
// DISPLAY MESSAGE
// ==========================================

function showMessage(text, type) {
    message.textContent = text;
    message.className = "message " + type;
}

// ==========================================
// NAVIGATION
// ==========================================

showSubmitBtn.addEventListener("click", function () {
    complaintSection.style.display = "block";
    trackSection.style.display = "none";

    showSubmitBtn.classList.add("active");
    showTrackBtn.classList.remove("active");
});

showTrackBtn.addEventListener("click", function () {
    complaintSection.style.display = "none";
    trackSection.style.display = "block";

    showTrackBtn.classList.add("active");
    showSubmitBtn.classList.remove("active");
});

// ==========================================
// VALIDATE STEP
// ==========================================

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

// ==========================================
// NEXT BUTTON
// ==========================================

nextBtn.addEventListener("click", function () {
    if (!validateStep(currentStep)) return;

    if (currentStep < steps.length - 1) {
        currentStep++;
        showStep(currentStep);
    }
});

// ==========================================
// BACK BUTTON
// ==========================================

backBtn.addEventListener("click", function () {
    if (currentStep > 0) {
        currentStep--;
        showStep(currentStep);
    }
});

// ==========================================
// SUBMIT COMPLAINT
// ==========================================

async function submitComplaint(event) {
    if (event) event.preventDefault();

    if (isSubmitting) return;

    // Validate all steps
    for (let i = 0; i < steps.length; i++) {
        if (!validateStep(i)) {
            currentStep = i;
            showStep(currentStep);
            return;
        }
    }

    isSubmitting = true;
    submitBtn.disabled = true;
    submitBtn.textContent = "Submitting...";

    showMessage("Submitting your complaint...", "success");

    try {
        const formData = new FormData(form);

        const response = await fetch(API_URL, {
            method: "POST",
            body: formData
        });

        const result = await response.json();

        console.log("Backend response:", result);

        if (!response.ok) {
            throw new Error(
                result.error || result.message ||
                "Complaint submission failed"
            );
        }

        const complaintId =
            result.complaint_id ??
            result.id ??
            result.complaint?.id;

        if (complaintId === null || complaintId === undefined) {
            throw new Error("Backend did not return a Complaint ID.");
        }

        // Reset form
        form.reset();
        currentStep = 0;
        showStep(currentStep);

        // Display success and ID
        showMessage(
            "Complaint submitted successfully! Your Complaint ID is: " +
            complaintId,
            "success"
        );

        alert(
            "Complaint Submitted Successfully!\n\n" +
            "Your Complaint ID is: " + complaintId +
            "\n\nPlease save this ID."
        );

        console.log("Generated Complaint ID:", complaintId);

    } catch (error) {
        console.error("Submission error:", error);

        showMessage(
            "Unable to submit complaint: " + error.message,
            "error"
        );

    } finally {
        isSubmitting = false;
        submitBtn.disabled = false;
        submitBtn.textContent = "Submit Complaint";
    }
}

// Direct button click handler
submitBtn.addEventListener("click", submitComplaint);

// Prevent normal form submission/reload
form.addEventListener("submit", function (event) {
    event.preventDefault();
});

// ==========================================
// TRACK COMPLAINT
// ==========================================

trackForm.addEventListener("submit", async function (event) {
    event.preventDefault();

    const complaintId = trackComplaintId.value.trim();

    if (!/^[1-9]\d*$/.test(complaintId)) {
        trackResult.textContent = "Please enter a valid Complaint ID.";
        trackResult.className = "track-result error";
        return;
    }

    try {
        trackBtn.disabled = true;
        trackBtn.textContent = "Checking...";

        trackResult.textContent = "Checking complaint status...";
        trackResult.className = "track-result";

        const response = await fetch(
            API_URL + "/" + encodeURIComponent(complaintId)
        );

        const complaint = await response.json();

        console.log("Tracking response:", complaint);

        if (!response.ok) {
            throw new Error(
                complaint.error || "Complaint not found"
            );
        }

        trackResult.textContent =
            "Complaint ID: " + complaint.id + "\n" +
            "Name: " + complaint.name + "\n" +
            "Category: " + complaint.category + "\n" +
            "Description: " + complaint.description + "\n" +
            "Location: " + complaint.location + "\n" +
            "Status: " + (complaint.status || "Pending");

        trackResult.className = "track-result success";

    } catch (error) {
        console.error("Tracking error:", error);

        trackResult.textContent = error.message;
        trackResult.className = "track-result error";

    } finally {
        trackBtn.disabled = false;
        trackBtn.textContent = "Check Status";
    }
});

// ==========================================
// INITIALIZE
// ==========================================

showStep(currentStep);

console.log("Public Grievance JavaScript loaded successfully");