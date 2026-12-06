
/* =====================================================
   CIVICTWIN AI
   COMPLETE FRONTEND APPLICATION

   1. Overview Dashboard
   2. Asset Monitoring
   3. AI Risk Prediction
   4. Maintenance Planner
   5. Field Inspection
   6. GPS and Live Camera
   7. AI Inspection Reports
===================================================== */


/* =====================================================
   1. GLOBAL VARIABLES
===================================================== */

let allAssets = [];
let maintenanceAssets = [];

let assetChart = null;
let riskChart = null;

let currentLatitude = null;
let currentLongitude = null;
let currentAccuracy = null;

let cameraStream = null;
let previewURL = null;


/* =====================================================
   2. COMMON HELPERS
===================================================== */

function getElement(id) {
    return document.getElementById(id);
}


function escapeHTML(value) {

    return String(value ?? "").replace(/[&<>"']/g, character => {

        const entities = {
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        };

        return entities[character];
    });

}


function riskBadge(level) {

    const cssClass = {
        High: "risk-high",
        Critical: "risk-high",
        Medium: "risk-medium",
        Low: "risk-low",
        Uncertain: ""
    };

    return `
        <span class="risk-tag ${cssClass[level] || ""}">
            ${escapeHTML(level || "Uncertain")}
        </span>
    `;

}


function showMessage(element, message) {

    if (element) {
        element.textContent = message;
    }

}


function showTableMessage(table, message, columns) {

    if (table) {
        table.innerHTML = `
            <tr>
                <td colspan="${columns}">
                    ${escapeHTML(message)}
                </td>
            </tr>
        `;
    }

}


/* =====================================================
   3. PAGE NAVIGATION
===================================================== */

const navigationButtons =
    document.querySelectorAll(".nav-link");


navigationButtons.forEach(button => {

    button.addEventListener("click", () => {

        const pageName = button.dataset.page;
        const targetPage = getElement(pageName);

        if (!targetPage) {
            console.error("Page not found:", pageName);
            return;
        }

        document.querySelectorAll(".page").forEach(page => {
            page.classList.remove("active");
        });

        targetPage.classList.add("active");

        navigationButtons.forEach(item => {
            item.classList.remove("active");
        });

        button.classList.add("active");

        const pageTitle = getElement("page-title");

        if (pageTitle) {
            pageTitle.textContent = button.textContent.trim();
        }

        if (pageName === "dashboard") {
            loadDashboard();
        }

        if (pageName === "assets") {
            loadAssets();
        }

        if (pageName === "maintenance") {
            loadMaintenance();
        }

        if (pageName === "field-inspection") {
            getCurrentLocation();
            loadFieldReports();
        }

        if (pageName !== "field-inspection") {
            stopCamera();
        }

    });

});


/* =====================================================
   4. DASHBOARD
===================================================== */

async function loadDashboard() {

    try {

        const [response] = await Promise.all([
            fetch("/api/dashboard"),
            loadPriorityTable()
        ]);

        if (!response.ok) {
            throw new Error("Dashboard data could not be loaded.");
        }

        const data = await response.json();

        getElement("total-assets").textContent =
            data.total_assets ?? 0;

        getElement("high-risk").textContent =
            data.high_risk ?? 0;

        getElement("medium-risk").textContent =
            data.medium_risk ?? 0;

        getElement("low-risk").textContent =
            data.low_risk ?? 0;

        createCharts(data);

    } catch (error) {

        console.error("Dashboard error:", error);

    }

}


/* =====================================================
   5. DASHBOARD CHARTS
===================================================== */

function createCharts(data) {

    if (typeof Chart === "undefined") {
        console.error("Chart.js is not loaded.");
        return;
    }

    const assetCanvas = getElement("assetChart");
    const riskCanvas = getElement("riskChart");

    if (!assetCanvas || !riskCanvas) {
        return;
    }

    const assetLabels =
        Object.keys(data.type_counts || {});

    const assetValues =
        Object.values(data.type_counts || {});

    if (assetChart) {
        assetChart.destroy();
    }

    assetChart = new Chart(assetCanvas, {

        type: "doughnut",

        data: {

            labels: assetLabels,

            datasets: [{

                data: assetValues,

                backgroundColor: [
                    "#377eb8",
                    "#29a77b",
                    "#e5a33b",
                    "#8c72c6"
                ],

                borderWidth: 2

            }]

        },

        options: {

            responsive: true,
            maintainAspectRatio: false,

            plugins: {

                legend: {
                    position: "top"
                }

            }

        }

    });


    if (riskChart) {
        riskChart.destroy();
    }

    riskChart = new Chart(riskCanvas, {

        type: "bar",

        data: {

            labels: [
                "Low Risk",
                "Medium Risk",
                "High Risk"
            ],

            datasets: [{

                label: "Number of Assets",

                data: [
                    data.low_risk || 0,
                    data.medium_risk || 0,
                    data.high_risk || 0
                ],

                backgroundColor: [
                    "#29a77b",
                    "#e5a33b",
                    "#df5555"
                ]

            }]

        },

        options: {

            responsive: true,
            maintainAspectRatio: false,

            plugins: {
                legend: {
                    display: true
                }
            },

            scales: {

                y: {
                    beginAtZero: true,

                    ticks: {
                        precision: 0
                    }
                }

            }

        }

    });

}


/* =====================================================
   6. PRIORITY ASSET TABLE
===================================================== */

async function loadPriorityTable() {

    const table = getElement("priority-table");

    try {

        const response = await fetch("/api/assets");

        if (!response.ok) {
            throw new Error("Unable to load priority assets.");
        }

        const assets = await response.json();

        assets.sort((a, b) =>
            Number(b.risk_probability) -
            Number(a.risk_probability)
        );

        const topAssets = assets.slice(0, 8);

        if (!topAssets.length) {
            showTableMessage(table, "No assets available.", 6);
            return;
        }

        table.innerHTML = topAssets.map(asset => `

            <tr>

                <td>${escapeHTML(asset.asset_code)}</td>

                <td>${escapeHTML(asset.asset_type)}</td>

                <td>${escapeHTML(asset.location)}</td>

                <td>${escapeHTML(asset.condition_score)}%</td>

                <td>${escapeHTML(asset.risk_probability)}%</td>

                <td>${riskBadge(asset.risk_level)}</td>

            </tr>

        `).join("");

    } catch (error) {

        console.error("Priority table error:", error);

        showTableMessage(
            table,
            "Unable to load priority assets.",
            6
        );

    }

}


/* =====================================================
   7. ASSET MONITORING
===================================================== */

async function loadAssets() {

    const table = getElement("assets-table");

    showTableMessage(table, "Loading infrastructure assets...", 7);

    try {

        const response = await fetch("/api/assets");

        if (!response.ok) {
            throw new Error("Asset records could not be loaded.");
        }

        allAssets = await response.json();

        filterAssets();

    } catch (error) {

        console.error("Asset monitoring error:", error);

        showTableMessage(
            table,
            "Unable to load infrastructure assets.",
            7
        );

    }

}


/* =====================================================
   8. ASSET FILTERS
===================================================== */

function filterAssets() {

    const typeFilter = getElement("type-filter");
    const zoneFilter = getElement("zone-filter");
    const table = getElement("assets-table");

    if (!typeFilter || !zoneFilter || !table) {
        return;
    }

    const type = typeFilter.value;
    const zone = zoneFilter.value;

    const filtered = allAssets.filter(asset => {

        const typeMatch =
            type === "All" ||
            asset.asset_type === type;

        const zoneMatch =
            zone === "All" ||
            asset.location === zone;

        return typeMatch && zoneMatch;

    });

    if (!filtered.length) {

        showTableMessage(
            table,
            "No assets match the selected filters.",
            7
        );

        return;
    }

    table.innerHTML = filtered.map(asset => `

        <tr>

            <td>${escapeHTML(asset.asset_code)}</td>

            <td>${escapeHTML(asset.asset_type)}</td>

            <td>${escapeHTML(asset.location)}</td>

            <td>${escapeHTML(asset.age)} years</td>

            <td>${escapeHTML(asset.condition_score)}%</td>

            <td>${escapeHTML(asset.risk_probability)}%</td>

            <td>${riskBadge(asset.risk_level)}</td>

        </tr>

    `).join("");

}


const typeFilter = getElement("type-filter");

if (typeFilter) {
    typeFilter.addEventListener("change", filterAssets);
}


const zoneFilter = getElement("zone-filter");

if (zoneFilter) {
    zoneFilter.addEventListener("change", filterAssets);
}


/* =====================================================
   9. AI RISK PREDICTION
===================================================== */

const predictionForm = getElement("prediction-form");


if (predictionForm) {

    predictionForm.addEventListener("submit", async function(event) {

        event.preventDefault();

        const resultPanel = getElement("prediction-result");

        const input = {

            age: getElement("age").value,

            condition: getElement("condition").value,

            usage: getElement("usage").value,

            incidents: getElement("incidents").value,

            inspection: getElement("inspection").value

        };

        try {

            const response = await fetch("/api/predict", {

                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify(input)

            });

            const result = await response.json();

            if (!response.ok) {
                throw new Error(
                    result.error || "Prediction failed."
                );
            }

            // Display prediction result

            if (resultPanel) {
                resultPanel.classList.remove("hidden");
                resultPanel.style.display = "block";
            }

            getElement("risk-probability").textContent =
                result.risk_probability + "%";

            const badge = getElement("risk-level");

            badge.textContent =
                result.risk_level + " RISK";

            badge.className = "risk-badge";

            if (result.risk_level === "High") {

                badge.classList.add("risk-high");

            } else if (result.risk_level === "Medium") {

                badge.classList.add("risk-medium");

            } else {

                badge.classList.add("risk-low");

            }

            getElement("recommendation").textContent =
                result.recommendation;

        } catch (error) {

            console.error("Prediction error:", error);

            alert(error.message);

        }

    });

}


/* =====================================================
   10. MAINTENANCE PLANNER
===================================================== */

async function loadMaintenance() {

    const table = getElement("maintenance-table");

    showTableMessage(
        table,
        "Loading maintenance records...",
        6
    );

    try {

        const response = await fetch("/api/maintenance");

        if (!response.ok) {
            throw new Error("Maintenance records could not be loaded.");
        }

        maintenanceAssets = await response.json();

        if (!maintenanceAssets.length) {

            showTableMessage(
                table,
                "No high-risk or medium-risk assets require maintenance.",
                6
            );

            return;
        }

        table.innerHTML = maintenanceAssets.map(asset => {

            const action = asset.risk_level === "High"

                ? "Priority professional inspection"

                : "Schedule preventive inspection";

            return `

                <tr>

                    <td>${escapeHTML(asset.asset_code)}</td>

                    <td>${escapeHTML(asset.asset_type)}</td>

                    <td>${escapeHTML(asset.location)}</td>

                    <td>${escapeHTML(asset.risk_probability)}%</td>

                    <td>${riskBadge(asset.risk_level)}</td>

                    <td>${escapeHTML(action)}</td>

                </tr>

            `;

        }).join("");

    } catch (error) {

        console.error("Maintenance error:", error);

        showTableMessage(
            table,
            "Unable to load maintenance records.",
            6
        );

    }

}


/* =====================================================
   11. DOWNLOAD MAINTENANCE CSV
===================================================== */

const downloadCSV = getElement("download-csv");


if (downloadCSV) {

    downloadCSV.addEventListener("click", function() {

        if (!maintenanceAssets.length) {

            alert("No maintenance records available to download.");

            return;

        }

        const headers = [

            "Asset ID",
            "Asset Type",
            "Location",
            "Risk Probability",
            "Risk Level",
            "Recommendation"

        ];

        const rows = maintenanceAssets.map(asset => [

            asset.asset_code,

            asset.asset_type,

            asset.location,

            asset.risk_probability,

            asset.risk_level,

            asset.risk_level === "High"

                ? "Priority professional inspection"

                : "Schedule preventive inspection"

        ]);

        const csvContent = [

            headers,

            ...rows

        ].map(row =>

            row.map(value =>

                `"${String(value ?? "").replace(/"/g, '""')}"`

            ).join(",")

        ).join("\n");

        const blob = new Blob(

            ["\uFEFF" + csvContent],

            { type: "text/csv;charset=utf-8;" }

        );

        const url = URL.createObjectURL(blob);

        const link = document.createElement("a");

        link.href = url;

        link.download = "CivicTwin_Maintenance_Report.csv";

        document.body.appendChild(link);

        link.click();

        link.remove();

        URL.revokeObjectURL(url);

    });

}


/* =====================================================
   12. GPS LOCATION
===================================================== */

function getCurrentLocation() {

    const status = getElement("gps-status");

    if (!navigator.geolocation) {

        showMessage(
            status,
            "GPS is not supported by this browser."
        );

        return;

    }

    showMessage(
        status,
        "Detecting your current location..."
    );

    navigator.geolocation.getCurrentPosition(

        function(position) {

            currentLatitude = position.coords.latitude;

            currentLongitude = position.coords.longitude;

            currentAccuracy = position.coords.accuracy;

            getElement("latitude").value =
                currentLatitude;

            getElement("longitude").value =
                currentLongitude;

            getElement("accuracy").value =
                currentAccuracy.toFixed(2);

            showMessage(

                status,

                "Location captured successfully. Accuracy: " +
                currentAccuracy.toFixed(2) + " metres."

            );

        },

        function(error) {

            const messages = {

                1: "Location permission denied. Allow location access in your browser.",

                2: "Your current location is unavailable.",

                3: "GPS request timed out. Please try again."

            };

            showMessage(

                status,

                messages[error.code] ||
                "Unable to detect GPS location."

            );

        },

        {

            enableHighAccuracy: true,

            timeout: 20000,

            maximumAge: 0

        }

    );

}


const locationButton = getElement("get-location");

if (locationButton) {
    locationButton.addEventListener("click", getCurrentLocation);
}


/* =====================================================
   13. PHOTO AND VIDEO PREVIEW
===================================================== */

const photoInput = getElement("field-photo");

const videoInput = getElement("field-video");

const mediaPreview = getElement("media-preview");


function previewFieldMedia(file) {

    if (!mediaPreview) return;

    mediaPreview.innerHTML = "";

    if (previewURL) {

        URL.revokeObjectURL(previewURL);

        previewURL = null;

    }

    if (!file) return;

    previewURL = URL.createObjectURL(file);

    const heading = document.createElement("p");

    heading.textContent = "Selected media: " + file.name;

    mediaPreview.appendChild(heading);

    if (file.type.startsWith("image/")) {

        const image = document.createElement("img");

        image.src = previewURL;

        image.alt = "Infrastructure inspection photograph";

        mediaPreview.appendChild(image);

    } else if (file.type.startsWith("video/")) {

        const video = document.createElement("video");

        video.src = previewURL;

        video.controls = true;

        mediaPreview.appendChild(video);

    }

}


if (photoInput) {

    photoInput.addEventListener("change", function() {

        if (this.files.length > 0) {

            if (videoInput) {
                videoInput.value = "";
            }

            previewFieldMedia(this.files[0]);

        }

    });

}


if (videoInput) {

    videoInput.addEventListener("change", function() {

        if (this.files.length > 0) {

            if (photoInput) {
                photoInput.value = "";
            }

            previewFieldMedia(this.files[0]);

        }

    });

}


/* =====================================================
   14. LIVE CAMERA INSPECTION
===================================================== */

async function startCamera() {

    const video = getElement("camera-video");

    const status = getElement("camera-status");

    const captureButton = getElement("capture-photo");

    if (!navigator.mediaDevices ||
        !navigator.mediaDevices.getUserMedia) {

        showMessage(
            status,
            "Camera access is not supported by this browser."
        );

        return;

    }

    try {

        stopCamera();

        showMessage(status, "Starting camera...");

        cameraStream = await navigator.mediaDevices.getUserMedia({

            video: {
                facingMode: {
                    ideal: "environment"
                }
            },

            audio: false

        });

        video.srcObject = cameraStream;

        video.style.display = "block";

        await video.play();

        if (captureButton) {
            captureButton.disabled = false;
        }

        showMessage(
            status,
            "Camera started. You can now capture an inspection photograph."
        );

    } catch (error) {

        console.error(error);

        let message = "Unable to start the camera.";

        if (error.name === "NotAllowedError") {

            message = "Camera permission denied. Allow camera access in your browser.";

        } else if (error.name === "NotFoundError") {

            message = "No camera was found on this device.";

        } else if (error.name === "NotReadableError") {

            message = "Camera is being used by another application.";

        }

        showMessage(status, message);

    }

}


function stopCamera() {

    const video = getElement("camera-video");

    const captureButton = getElement("capture-photo");

    if (cameraStream) {

        cameraStream.getTracks().forEach(track => {
            track.stop();
        });

        cameraStream = null;

    }

    if (video) {

        video.pause();

        video.srcObject = null;

        video.style.display = "none";

    }

    if (captureButton) {
        captureButton.disabled = true;
    }

    showMessage(
        getElement("camera-status"),
        "Camera is not active."
    );

}


function capturePhoto() {

    const video = getElement("camera-video");

    const canvas = getElement("camera-canvas");

    const status = getElement("camera-status");

    if (!video || !canvas ||
        !video.videoWidth || !video.videoHeight) {

        showMessage(
            status,
            "Start the camera before capturing a photograph."
        );

        return;

    }

    canvas.width = video.videoWidth;

    canvas.height = video.videoHeight;

    const context = canvas.getContext("2d");

    context.drawImage(
        video,
        0,
        0,
        canvas.width,
        canvas.height
    );

    canvas.toBlob(function(blob) {

        if (!blob) {

            showMessage(
                status,
                "Unable to capture the photograph."
            );

            return;

        }

        const file = new File(

            [blob],

            "CivicTwin_Field_Inspection_" +
            Date.now() + ".jpg",

            {
                type: "image/jpeg"
            }

        );

        try {

            const transfer = new DataTransfer();

            transfer.items.add(file);

            photoInput.files = transfer.files;

            if (videoInput) {
                videoInput.value = "";
            }

            photoInput.dispatchEvent(
                new Event("change", { bubbles: true })
            );

            showMessage(
                status,
                "Photograph captured successfully. Review the preview before submitting."
            );

        } catch (error) {

            console.error(error);

            showMessage(
                status,
                "Unable to prepare the captured photograph for upload."
            );

        }

    }, "image/jpeg", 0.90);

}


const startCameraButton = getElement("start-camera");

const capturePhotoButton = getElement("capture-photo");

const stopCameraButton = getElement("stop-camera");


if (startCameraButton) {
    startCameraButton.addEventListener("click", startCamera);
}

if (capturePhotoButton) {
    capturePhotoButton.addEventListener("click", capturePhoto);
}

if (stopCameraButton) {
    stopCameraButton.addEventListener("click", stopCamera);
}


/* =====================================================
   15. FORMAT AI RESPONSE
===================================================== */

function parseAIReport(description) {

    const labels = [

        "Infrastructure Type",

        "Visible Damage",

        "Detailed Observations",

        "Severity",

        "Recommended Maintenance Action"

    ];

    const headingPattern = new RegExp(

        "\\*{0,2}\\s*(" +
        labels.join("|") +
        ")\\s*\\*{0,2}\\s*[:：]\\s*",

        "gi"

    );

    const matches = [
        ...String(description || "").matchAll(headingPattern)
    ];

    const sections = {};

    if (matches.length === 0) {

        return {
            sections: {},
            fallback: description || "No AI description available."
        };

    }

    matches.forEach((match, index) => {

        const matchedLabel = match[1];
        const label = labels.find(
            item => item.toLowerCase() === matchedLabel.toLowerCase()
        ) || matchedLabel;

        const start = match.index + match[0].length;

        const end = index + 1 < matches.length

            ? matches[index + 1].index

            : description.length;

        const content = description
            .slice(start, end)
            .trim()
            .replace(/\*{1,2}/g, "")
            .replace(/\s+/g, " ");

        sections[label] = content;

    });

    return {
        sections,
        fallback: null
    };

}


/* =====================================================
   16. DISPLAY AI INSPECTION REPORT
===================================================== */

function displayAIReport(result) {

    const aiResults = getElement("field-ai-results");

    if (!aiResults) return;

    const report = parseAIReport(
        result.description || ""
    );

    const sections = report.sections;

    const severity = result.severity || "Uncertain";

    const severityClass = {

        High: "risk-high",
        Critical: "risk-high",
        Medium: "risk-medium",
        Low: "risk-low",
        Uncertain: ""

    };

    function reportSection(title, value) {

        if (!value) return "";

        return `

            <div class="ai-report-section">

                <h4>${escapeHTML(title)}</h4>

                <p>${escapeHTML(value)}</p>

            </div>

        `;

    }

    let descriptionHTML = "";

    if (report.fallback) {

        descriptionHTML = `

            <div class="ai-report-section">

                <h4>AI Observations</h4>

                <p>${escapeHTML(report.fallback)}</p>

            </div>

        `;

    } else {

        descriptionHTML += reportSection(
            "Infrastructure Type",
            sections["Infrastructure Type"]
        );

        descriptionHTML += reportSection(
            "Visible Damage",
            sections["Visible Damage"]
        );

        descriptionHTML += reportSection(
            "Detailed Observations",
            sections["Detailed Observations"]
        );

        descriptionHTML += reportSection(
            "Recommended Maintenance Action",
            sections["Recommended Maintenance Action"]
        );

    }

    aiResults.innerHTML = `

        <div class="ai-report-header">

            <div>

                <span class="ai-report-eyebrow">
                    CIVICTWIN AI
                </span>

                <h3>Infrastructure Inspection Report</h3>

                <p>AI-assisted visual assessment</p>

            </div>

            <span class="risk-tag ${severityClass[severity] || ""}">
                ${escapeHTML(severity)} Severity
            </span>

        </div>

        <div class="ai-report-metadata">

            <div>
                <span>Report ID</span>
                <strong>${escapeHTML(result.report_id)}</strong>
            </div>

            <div>
                <span>Media Type</span>
                <strong>${escapeHTML(result.media_type)}</strong>
            </div>

            <div>
                <span>Inspection Date</span>
                <strong>${escapeHTML(result.created_at || "Just submitted")}</strong>
            </div>

        </div>

        <div class="ai-report-body">
            ${descriptionHTML}
        </div>

        <div class="ai-report-location">

            <h4>Inspection Location</h4>

            <div class="ai-location-grid">

                <p>
                    <strong>Latitude:</strong>
                    ${escapeHTML(result.latitude ?? "Not captured")}
                </p>

                <p>
                    <strong>Longitude:</strong>
                    ${escapeHTML(result.longitude ?? "Not captured")}
                </p>

                <p>
                    <strong>GPS Accuracy:</strong>
                    ${escapeHTML(
                        result.accuracy !== null && result.accuracy !== undefined
                            ? `${result.accuracy} metres`
                            : "Not captured"
                    )}
                </p>

            </div>

        </div>

        <p class="ai-report-disclaimer">

            AI-generated visual assessment only.
            On-site professional inspection may be required
            to confirm the actual infrastructure condition.

        </p>

    `;

    aiResults.style.display = "block";
    aiResults.scrollIntoView({ behavior: "smooth", block: "nearest" });

}


/* =====================================================
   17. SUBMIT FIELD INSPECTION
===================================================== */

const submitReportButton =
    getElement("submit-field-report");


if (submitReportButton) {

    submitReportButton.addEventListener("click", async function() {

        const uploadStatus = getElement("upload-status");

        const photo = photoInput?.files[0];

        const video = videoInput?.files[0];

        const media = photo || video;

        if (!media) {

            showMessage(
                uploadStatus,
                "Please capture a photograph or select a video."
            );

            return;

        }

        const maxUploadBytes = 25 * 1024 * 1024;

        if (media.size > maxUploadBytes) {

            showMessage(
                uploadStatus,
                "Selected file exceeds the 25 MB upload limit."
            );

            return;

        }

        const allowedTypes = photo

            ? [
                "image/jpeg",
                "image/jpg",
                "image/png",
                "image/webp"
            ]

            : [
                "video/mp4",
                "video/quicktime",
                "video/webm"
            ];

        const allowedExtensions = photo

            ? [".jpg", ".jpeg", ".png", ".webp"]

            : [".mp4", ".mov", ".webm"];

        const lowerName = (media.name || "").toLowerCase();

        const hasValidExtension = allowedExtensions.some(
            ext => lowerName.endsWith(ext)
        );

        const hasValidMime = media.type && allowedTypes.includes(media.type);

        if (!hasValidMime && !hasValidExtension) {

            showMessage(
                uploadStatus,
                "Unsupported media format."
            );

            return;

        }

        const latValue = (getElement("latitude")?.value ?? "").trim();
        const lngValue = (getElement("longitude")?.value ?? "").trim();
        const accValue = (getElement("accuracy")?.value ?? "").trim();

        const latitude = latValue || (currentLatitude !== null ? String(currentLatitude) : "");
        const longitude = lngValue || (currentLongitude !== null ? String(currentLongitude) : "");
        const accuracy = accValue || (currentAccuracy !== null ? String(currentAccuracy) : "");

        if ((latitude && !longitude) || (!latitude && longitude)) {

            showMessage(
                uploadStatus,
                "Please provide both latitude and longitude, or leave both blank."
            );

            return;

        }

        const formData = new FormData();

        formData.append("media", media);

        if (latitude && longitude) {

            formData.append("latitude", latitude);

            formData.append("longitude", longitude);

            if (accuracy) {
                formData.append("accuracy", accuracy);
            }

        }

        showMessage(
            uploadStatus,
            "Uploading media and processing AI inspection..."
        );

        submitReportButton.disabled = true;

        try {

            const response = await fetch(
                "/api/field-reports",
                {
                    method: "POST",
                    body: formData
                }
            );

            const rawText = await response.text();
            let result = {};

            try {
                result = rawText ? JSON.parse(rawText) : {};
            } catch {
                result = { error: rawText || "Unexpected server response." };
            }

            if (!response.ok) {

                const details = result.details ? ` (${result.details})` : "";

                throw new Error(
                    (result.error || "Field report submission failed.") + details
                );

            }

            if (result.ai_status === "fallback") {

                showMessage(
                    uploadStatus,
                    "Field inspection saved! AI vision service is unavailable, so a fallback report was recorded for manual review."
                );

            } else {

                showMessage(
                    uploadStatus,
                    "Field inspection submitted successfully!"
                );

            }

            displayAIReport(result);

            if (photoInput) {
                photoInput.value = "";
            }

            if (videoInput) {
                videoInput.value = "";
            }

            if (mediaPreview) {
                mediaPreview.innerHTML = "";
            }

            if (previewURL) {

                URL.revokeObjectURL(previewURL);

                previewURL = null;

            }

            stopCamera();

            await loadFieldReports();

        } catch (error) {

            showMessage(
                uploadStatus,
                "Error: " + error.message
            );

            console.error(error);

        } finally {

            submitReportButton.disabled = false;

        }

    });

}


/* =====================================================
   18. PREVIOUS FIELD INSPECTION REPORTS
===================================================== */

async function loadFieldReports() {

    const reportList = getElement("field-report-list");

    if (!reportList) return;

    reportList.textContent =
        "Loading previous inspection reports...";

    try {

        const response = await fetch("/api/field-reports");

        if (!response.ok) {

            throw new Error(
                "Unable to retrieve field reports."
            );

        }

        const reports = await response.json();

        if (!reports.length) {

            reportList.textContent =
                "No field inspections submitted yet.";

            return;

        }

        reportList.innerHTML = reports.map(report => {

            const date = report.created_at

                ? new Date(report.created_at).toLocaleString()

                : "Date unavailable";

            const severity = report.severity || "Uncertain";

            const reportData = parseAIReport(
                report.description || ""
            );

            const infrastructure =
                reportData.sections["Infrastructure Type"] ||
                "Not identified";

            const damage =
                reportData.sections["Visible Damage"] ||
                report.description ||
                "No description available";

            const action =
                reportData.sections["Recommended Maintenance Action"] ||
                "Professional inspection recommended";

            const severityClass = {

                High: "risk-high",
                Critical: "risk-high",
                Medium: "risk-medium",
                Low: "risk-low",
                Uncertain: ""

            };

            return `

                <div class="panel inspection-history-card">

                    <div class="history-header">

                        <h4>Infrastructure Inspection</h4>

                        <span class="risk-tag ${severityClass[severity] || ""}">
                            ${escapeHTML(severity)}
                        </span>

                    </div>

                    <div class="history-details">

                        <p>
                            <strong>Report ID:</strong>
                            ${escapeHTML(report.report_id)}
                        </p>

                        <p>
                            <strong>Infrastructure:</strong>
                            ${escapeHTML(infrastructure)}
                        </p>

                        <p>
                            <strong>Detected Damage:</strong>
                            ${escapeHTML(damage)}
                        </p>

                        <p>
                            <strong>Recommended Action:</strong>
                            ${escapeHTML(action)}
                        </p>

                        <p>
                            <strong>Media Type:</strong>
                            ${escapeHTML(report.media_type)}
                        </p>

                        <p>
                            <strong>Latitude:</strong>
                            ${escapeHTML(report.latitude ?? "Not captured")}
                        </p>

                        <p>
                            <strong>Longitude:</strong>
                            ${escapeHTML(report.longitude ?? "Not captured")}
                        </p>

                        <p>
                            <strong>Reported At:</strong>
                            ${escapeHTML(date)}
                        </p>

                    </div>

                </div>

            `;

        }).join("");

    } catch (error) {

        reportList.textContent = error.message;

        console.error("Field reports error:", error);

    }

}


/* =====================================================
   19. INITIALIZE APPLICATION
===================================================== */

document.addEventListener("DOMContentLoaded", function() {

    loadDashboard();

});
