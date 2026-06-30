// Global App State
const state = {
    token: localStorage.getItem("auth_token") || null,
    username: localStorage.getItem("auth_username") || null,
    role: localStorage.getItem("auth_role") || null,
    currentView: "dashboard",
    charts: {}
};

const BASE_URL = window.location.origin;

/* ============================================================
   ANIMATION UTILITIES
   ============================================================ */

/**
 * Animates a numeric value from 0 to `target` over `duration` ms.
 * Supports optional prefix (e.g. "$") and decimal places.
 */
function animateCounter(el, target, duration = 900, prefix = "", decimals = 0) {
    const start = performance.now();
    const startVal = 0;
    function step(now) {
        const elapsed = now - start;
        const progress = Math.min(elapsed / duration, 1);
        // Ease-out cubic
        const eased = 1 - Math.pow(1 - progress, 3);
        const current = startVal + (target - startVal) * eased;
        el.textContent = prefix + current.toFixed(decimals).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
        if (progress < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
}

/**
 * Animates a progress bar width from 0 to `targetPct`% over `duration` ms.
 */
function animateProgressBar(el, targetPct, duration = 800) {
    el.style.width = "0%";
    const start = performance.now();
    function step(now) {
        const elapsed = now - start;
        const progress = Math.min(elapsed / duration, 1);
        const eased = 1 - Math.pow(1 - progress, 3);
        el.style.width = `${targetPct * eased}%`;
        el.textContent = `${Math.round(targetPct * eased)}%`;
        if (progress < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
}

/**
 * Adds a ripple click animation to all .btn-primary-custom and
 * .btn-secondary-custom elements — called once on DOMContentLoaded.
 */
function setupRippleEffect() {
    document.addEventListener("click", (e) => {
        const btn = e.target.closest(".btn-primary-custom, .btn-secondary-custom, .btn-sm");
        if (!btn) return;
        const ripple = document.createElement("span");
        const rect = btn.getBoundingClientRect();
        const size = Math.max(rect.width, rect.height);
        ripple.style.cssText = `
            position: absolute;
            border-radius: 50%;
            background: rgba(255,255,255,0.3);
            width: ${size}px;
            height: ${size}px;
            left: ${e.clientX - rect.left - size / 2}px;
            top: ${e.clientY - rect.top - size / 2}px;
            transform: scale(0);
            animation: rippleEffect 0.55s ease-out forwards;
            pointer-events: none;
        `;
        // Ensure btn is positioned
        if (getComputedStyle(btn).position === "static") btn.style.position = "relative";
        btn.style.overflow = "hidden";
        btn.appendChild(ripple);
        ripple.addEventListener("animationend", () => ripple.remove());
    });
}

/**
 * Typewriter effect — types `text` into `el` character by character.
 */
function typeWriter(el, text, speed = 55) {
    el.textContent = "";
    let i = 0;
    function type() {
        if (i < text.length) {
            el.textContent += text[i++];
            setTimeout(type, speed);
        }
    }
    type();
}

/**
 * Smoothly crossfades between views instead of instant show/hide.
 */
function fadeInView(el) {
    el.style.opacity = "0";
    el.style.transform = "translateY(12px)";
    el.style.transition = "opacity 0.35s ease, transform 0.35s ease";
    requestAnimationFrame(() => {
        el.style.opacity = "1";
        el.style.transform = "translateY(0)";
    });
}

const BASE_URL = window.location.origin;

// Helper: API Request wrapper with Auth headers
async function apiFetch(endpoint, options = {}) {
    options.headers = options.headers || {};
    if (state.token) {
        options.headers["Authorization"] = `Bearer ${state.token}`;
    }
    
    try {
        const response = await fetch(`${BASE_URL}${endpoint}`, options);
        if (response.status === 401) {
            // Unauthorized - auto-logout
            logout();
            throw new Error("Session expired. Please log in again.");
        }
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.detail || "API Request Failed.");
        }
        return data;
    } catch (err) {
        showToast(err.message, "danger");
        throw err;
    }
}

// Toast Notifications
function showToast(message, type = "success") {
    const container = document.getElementById("toast-container");
    if (!container) return;
    
    const toast = document.createElement("div");
    toast.className = `alert alert-${type} glass-panel border-0 text-white shadow-lg mb-2`;
    toast.style.animation = "slideIn 0.3s ease forwards";
    toast.style.borderRadius = "8px";
    toast.innerHTML = message;
    
    container.appendChild(toast);
    setTimeout(() => {
        toast.style.animation = "slideOut 0.3s ease forwards";
        setTimeout(() => toast.remove(), 300);
    }, 4000);
}

// Session Auth Handlers
function checkAuth() {
    const loginSection = document.getElementById("login-section");
    const appSection = document.getElementById("app-section");
    
    if (state.token) {
        loginSection.classList.add("d-none");
        appSection.classList.remove("d-none");
        document.getElementById("profile-username").textContent = state.username;
        document.getElementById("profile-role").textContent = state.role;
        document.getElementById("profile-avatar").textContent = state.username.substring(0,2).toUpperCase();
        
        // Custom Role Adjustments in Sidebar
        adjustSidebarByRole();
        
        // Go to initial view
        switchView(state.currentView);
    } else {
        loginSection.classList.remove("d-none");
        appSection.classList.add("d-none");
    }
}

function adjustSidebarByRole() {
    const adminLinks = document.querySelectorAll(".admin-only");
    const auditorLinks = document.querySelectorAll(".auditor-only");
    
    if (state.role === "Administrator") {
        adminLinks.forEach(el => el.classList.remove("d-none"));
        auditorLinks.forEach(el => el.classList.remove("d-none"));
    } else if (state.role === "Auditor" || state.role === "Manager") {
        adminLinks.forEach(el => el.classList.add("d-none"));
        auditorLinks.forEach(el => el.classList.remove("d-none"));
    } else {
        // Employee
        adminLinks.forEach(el => el.classList.add("d-none"));
        auditorLinks.forEach(el => el.classList.add("d-none"));
    }
}

function logout() {
    localStorage.clear();
    state.token = null;
    state.username = null;
    state.role = null;
    state.currentView = "dashboard";
    checkAuth();
}

// Single Page Application View Switcher
function switchView(viewName) {
    state.currentView = viewName;
    
    // Update sidebar active link
    document.querySelectorAll(".sidebar .nav-link").forEach(link => {
        link.classList.remove("active");
        if (link.getAttribute("data-view") === viewName) {
            link.classList.add("active");
        }
    });
    
    // Hide all view content
    document.querySelectorAll(".view-content").forEach(el => el.classList.add("d-none"));
    
    // Show active view with fade-in
    const activeEl = document.getElementById(`${viewName}-view`);
    if (activeEl) {
        activeEl.classList.remove("d-none");
        fadeInView(activeEl);
    }
    
    // Load view specific data
    if (viewName === "dashboard") {
        loadDashboardStats();
    } else if (viewName === "upload") {
        resetUploadForm();
    } else if (viewName === "audit") {
        loadAuditClaims();
    } else if (viewName === "admin") {
        loadAdminPanel();
    }
}

// Load Dashboard Analytics Stats
async function loadDashboardStats() {
    try {
        const stats = await apiFetch("/api/dashboard/stats");
        
        // Bind Metric Cards with animated counter
        const totalClaims = stats.total_claims;
        const totalAmount = stats.total_amount;
        const pendingCount = stats.pending_count + stats.review_count;
        const fraudAlerts = stats.fraud_alerts;

        animateCounter(document.getElementById("stat-total-claims"),  totalClaims,  900);
        animateCounter(document.getElementById("stat-total-amount"),  totalAmount,  1000, "$", 2);
        animateCounter(document.getElementById("stat-pending-reviews"), pendingCount, 900);
        animateCounter(document.getElementById("stat-fraud-alerts"),  fraudAlerts,  900);
        
        // Render Category Chart
        renderCategoryChart(stats.category_summary);
        
        // Render Status Chart
        renderStatusChart(stats);
        
        // Pop Recent Submissions
        const tbody = document.getElementById("recent-submissions-tbody");
        tbody.innerHTML = "";
        
        if (stats.recent_submissions.length === 0) {
            tbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted">No expenses submitted yet.</td></tr>`;
            return;
        }
        
        stats.recent_submissions.forEach(exp => {
            const tr = document.createElement("tr");
            tr.innerHTML = `
                <td>#${exp.id}</td>
                <td><div class="fw-bold">${exp.merchant}</div><div class="text-muted" style="font-size: 11px;">${exp.date}</div></td>
                <td>${exp.username}</td>
                <td><strong>$${exp.amount.toFixed(2)}</strong></td>
                <td><span class="status-badge ${exp.status.toLowerCase()}">${exp.status}</span></td>
                <td><span class="risk-badge ${getRiskClass(exp.risk_score)}">${exp.risk_score}/100</span></td>
                <td>
                    <button class="btn btn-sm btn-secondary-custom" onclick="openExpenseDetails(${exp.id})">Inspect</button>
                </td>
            `;
            tbody.appendChild(tr);
        });
    } catch (err) {
        console.error(err);
    }
}

function getRiskClass(score) {
    if (score >= 70) return "high";
    if (score >= 35) return "medium";
    return "low";
}

// Chart.js Rendering
function renderCategoryChart(data) {
    const ctx = document.getElementById("categoryChart").getContext("2d");
    if (state.charts.category) state.charts.category.destroy();
    
    const labels = data.map(d => d.category);
    const amounts = data.map(d => d.amount);
    
    state.charts.category = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: labels,
            datasets: [{
                data: amounts,
                backgroundColor: ['#00f2fe', '#05c46b', '#ff9f43', '#ff3f34', '#a18cd1', '#6b7280'],
                borderWidth: 0
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: 'right',
                    labels: { color: '#9ca3af', font: { family: 'Inter' } }
                }
            }
        }
    });
}

function renderStatusChart(stats) {
    const ctx = document.getElementById("statusChart").getContext("2d");
    if (state.charts.status) state.charts.status.destroy();
    
    state.charts.status = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: ['Approved', 'Pending', 'Review Required', 'Rejected'],
            datasets: [{
                label: 'Claims',
                data: [stats.approved_count, stats.pending_count, stats.review_count, stats.rejected_count],
                backgroundColor: ['#05c46b', '#ff9f43', '#a18cd1', '#ff3f34'],
                borderRadius: 6
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                y: { grid: { color: 'rgba(255, 255, 255, 0.05)' }, ticks: { color: '#9ca3af' } },
                x: { grid: { display: false }, ticks: { color: '#9ca3af' } }
            },
            plugins: {
                legend: { display: false }
            }
        }
    });
}

// Upload Page Reset
function resetUploadForm() {
    document.getElementById("expense-upload-form").reset();
    document.getElementById("file-name-display").textContent = "Drag & Drop receipt image or PDF here";
    document.getElementById("upload-progress").classList.add("d-none");
}

// File drop/upload interactions
function setupUploadInteraction() {
    const zone = document.getElementById("dropzone");
    const input = document.getElementById("receipt-file");
    
    zone.addEventListener("click", () => input.click());
    
    input.addEventListener("change", () => {
        if (input.files.length > 0) {
            document.getElementById("file-name-display").textContent = `Selected: ${input.files[0].name}`;
        }
    });
    
    zone.addEventListener("dragover", (e) => {
        e.preventDefault();
        zone.style.borderColor = "#00f2fe";
    });
    
    zone.addEventListener("dragleave", () => {
        zone.style.borderColor = "rgba(255, 255, 255, 0.15)";
    });
    
    zone.addEventListener("drop", (e) => {
        e.preventDefault();
        zone.style.borderColor = "rgba(255, 255, 255, 0.15)";
        if (e.dataTransfer.files.length > 0) {
            input.files = e.dataTransfer.files;
            document.getElementById("file-name-display").textContent = `Dropped: ${input.files[0].name}`;
        }
    });
    
    // Form Submit
    document.getElementById("expense-upload-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        
        const formData = new FormData();
        const file = input.files[0];
        
        if (file) formData.append("file", file);
        
        // Manual override inputs
        const merchant = document.getElementById("manual-merchant").value;
        const date = document.getElementById("manual-date").value;
        const amount = document.getElementById("manual-amount").value;
        const category = document.getElementById("manual-category").value;
        const desc = document.getElementById("manual-desc").value;
        
        if (merchant) formData.append("merchant", merchant);
        if (date) formData.append("date", date);
        if (amount) formData.append("amount", amount);
        if (category) formData.append("category", category);
        if (desc) formData.append("description", desc);
        
        document.getElementById("upload-progress").classList.remove("d-none");
        
        try {
            const res = await apiFetch("/api/expenses/submit", {
                method: "POST",
                body: formData // Content-Type is auto set by browser for FormData
            });
            
            showToast("Expense claim successfully audited and submitted!");
            resetUploadForm();
            // Open detailed results modal
            openExpenseDetails(res.expense_id);
        } catch (err) {
            console.error(err);
        } finally {
            document.getElementById("upload-progress").classList.add("d-none");
        }
    });
}

// Load Auditor Claims Queue
async function loadAuditClaims() {
    try {
        const claims = await apiFetch("/api/expenses/all");
        const tbody = document.getElementById("audit-claims-tbody");
        tbody.innerHTML = "";
        
        if (claims.length === 0) {
            tbody.innerHTML = `<tr><td colspan="7" class="text-center text-muted">No expense claims logged.</td></tr>`;
            return;
        }
        
        claims.forEach(claim => {
            const tr = document.createElement("tr");
            tr.innerHTML = `
                <td>#${claim.id}</td>
                <td><div class="fw-bold">${claim.merchant}</div><div class="text-muted" style="font-size: 11px;">${claim.date}</div></td>
                <td>${claim.username}</td>
                <td><strong>$${claim.amount.toFixed(2)}</strong></td>
                <td><span class="status-badge ${claim.status.toLowerCase()}">${claim.status}</span></td>
                <td><span class="risk-badge ${getRiskClass(claim.risk_score)}">${claim.risk_score}/100</span></td>
                <td>
                    <button class="btn btn-sm btn-primary-custom" onclick="openExpenseDetails(${claim.id})">Review Audit</button>
                </td>
            `;
            tbody.appendChild(tr);
        });
    } catch (err) {
        console.error(err);
    }
}

// Detailed Expense Audit Review Modal
async function openExpenseDetails(id) {
    try {
        const detail = await apiFetch(`/api/expenses/${id}`);
        const exp = detail.expense;
        const receipt = detail.receipt;
        const results = detail.agent_results;
        
        // Set basic details
        document.getElementById("detail-id").textContent = exp.id;
        document.getElementById("detail-merchant").textContent = exp.merchant;
        document.getElementById("detail-date").textContent = exp.date;
        document.getElementById("detail-amount").textContent = `$${exp.amount.toFixed(2)}`;
        document.getElementById("detail-tax").textContent = receipt && receipt.extracted_data ? `$${(receipt.extracted_data.tax || 0).toFixed(2)}` : "$0.00";
        document.getElementById("detail-category").textContent = exp.category;
        document.getElementById("detail-desc").textContent = exp.description || "N/A";
        document.getElementById("detail-submitter").textContent = `${exp.username} (${exp.email})`;
        document.getElementById("detail-status-badge").className = `status-badge ${exp.status.toLowerCase()}`;
        document.getElementById("detail-status-badge").textContent = exp.status;
        
        // Progress Bar Risk Score — animated fill
        const riskBar = document.getElementById("detail-risk-bar");
        riskBar.style.width = "0%";
        riskBar.className = "progress-bar";
        if (exp.risk_score >= 70) {
            riskBar.classList.add("bg-danger");
        } else if (exp.risk_score >= 35) {
            riskBar.classList.add("bg-warning");
        } else {
            riskBar.classList.add("bg-success");
        }
        // Delay to let modal open, then animate
        setTimeout(() => animateProgressBar(riskBar, exp.risk_score, 900), 350);
        
        // Load OCR Text Masked
        const maskedText = receipt && receipt.masked_data ? receipt.masked_data.masked_text : "No electronic receipt text parsed.";
        document.getElementById("detail-ocr-masked").textContent = maskedText;
        
        // Render Agent Timeline Nodes
        renderAgentTimeline(results);
        
        // Policy violations card
        const policyCard = document.getElementById("detail-violations-list");
        policyCard.innerHTML = "";
        
        const policyAgentRes = results.find(r => r.agent_name === "Expense Policy Agent");
        const violations = policyAgentRes && policyAgentRes.findings && policyAgentRes.findings.violations ? policyAgentRes.findings.violations : [];
        
        if (violations.length === 0) {
            policyCard.innerHTML = `<li class="list-group-item bg-transparent border-0 text-success"><i class="bi bi-patch-check-fill me-2"></i>Conforms to corporate policy.</li>`;
        } else {
            violations.forEach(v => {
                const li = document.createElement("li");
                li.className = "list-group-item bg-transparent text-white border-0 d-flex justify-content-between align-items-center mb-1";
                li.innerHTML = `
                    <div>
                        <div class="fw-bold text-warning">${v.rule}</div>
                        <div class="text-muted" style="font-size:12px;">${v.explanation}</div>
                    </div>
                    <span class="badge bg-danger rounded-pill">${v.severity}</span>
                `;
                policyCard.appendChild(li);
            });
        }
        
        // Duplicate Checker card
        const dupCard = document.getElementById("detail-duplicates-list");
        dupCard.innerHTML = "";
        
        const fraudAgentRes = results.find(r => r.agent_name === "Fraud Detection Agent");
        const duplicates = fraudAgentRes && fraudAgentRes.findings && fraudAgentRes.findings.duplicates ? fraudAgentRes.findings.duplicates : [];
        
        if (duplicates.length === 0) {
            dupCard.innerHTML = `<li class="list-group-item bg-transparent border-0 text-success"><i class="bi bi-patch-check-fill me-2"></i>No duplicate claims detected.</li>`;
        } else {
            duplicates.forEach(d => {
                const li = document.createElement("li");
                li.className = "list-group-item bg-transparent text-white border-0 mb-1";
                li.innerHTML = `
                    <div class="text-danger fw-bold"><i class="bi bi-exclamation-triangle-fill me-2"></i>${d.type}</div>
                    <div class="text-muted" style="font-size:12px;">
                        Matches expense ID #${d.expense_id} submitted by employee ${d.submitted_by} (Merchant: ${d.merchant}, Amount: $${d.amount.toFixed(2)}, Status: ${d.status}).
                    </div>
                `;
                dupCard.appendChild(li);
            });
        }
        
        // Action Panel visibility based on user role (Only Manager, Auditor, Admin can change status)
        const actionPanel = document.getElementById("detail-action-panel");
        if (state.role === "Employee") {
            actionPanel.classList.add("d-none");
        } else {
            actionPanel.classList.remove("d-none");
            // Set action handler
            document.getElementById("btn-approve").onclick = () => submitAuditorAction(exp.id, "Approve");
            document.getElementById("btn-reject").onclick = () => submitAuditorAction(exp.id, "Reject");
            document.getElementById("btn-review").onclick = () => submitAuditorAction(exp.id, "Review");
        }
        
        // Show Modal
        const modal = new bootstrap.Modal(document.getElementById('auditDetailModal'));
        modal.show();
        
    } catch (err) {
        console.error(err);
    }
}

function renderAgentTimeline(results) {
    const container = document.getElementById("detail-agent-timeline");
    container.innerHTML = "";
    
    // Sort agent results in standard chain: Extraction -> Policy -> Fraud -> Manager Recommendation
    const order = ["Receipt Extraction Agent", "Expense Policy Agent", "Fraud Detection Agent", "Manager Recommendation Agent"];
    
    order.forEach((agentName, index) => {
        const agent = results.find(r => r.agent_name === agentName);
        if (!agent) return;
        
        const node = document.createElement("div");
        const nodeClass = agent.status === "Passed" ? "success" : (agent.status === "Failed" ? "failed" : "warning");
        node.className = `agent-node ${nodeClass}`;
        // Stagger entrance animation
        node.style.opacity = "0";
        node.style.transform = "translateX(-16px)";
        node.style.transition = `opacity 0.4s ease ${index * 0.15}s, transform 0.4s ease ${index * 0.15}s`;
        
        const findings = agent.findings && agent.findings.findings ? agent.findings.findings : agent.findings;
        const llmBadge = agent.findings && agent.findings.llm_reasoning ? `<span class="badge bg-info text-dark ms-2" style="font-size:9px;">LLM Reasoning</span>` : "";
        
        node.innerHTML = `
            <div class="agent-header">
                <span class="agent-name">${agent.agent_name} ${llmBadge}</span>
                <span class="text-muted" style="font-size:11px;">${agent.created_at.replace("T", " ").substring(0, 16)}</span>
            </div>
            <div class="agent-body">
                ${findings}
            </div>
        `;
        
        container.appendChild(node);
        // Trigger entrance after paint
        requestAnimationFrame(() => requestAnimationFrame(() => {
            node.style.opacity = "1";
            node.style.transform = "translateX(0)";
        }));
    });
}

// Manager Actions
async function submitAuditorAction(expenseId, actionType) {
    const formData = new FormData();
    formData.append("action", actionType);
    
    try {
        await apiFetch(`/api/expenses/${expenseId}/action`, {
            method: "POST",
            body: formData
        });
        
        showToast(`Expense successfully marked as ${actionType === "Approve" ? "Approved" : (actionType === "Reject" ? "Rejected" : "Pending Review")}`);
        
        // Hide Modal
        const modalEl = document.getElementById('auditDetailModal');
        const modal = bootstrap.Modal.getInstance(modalEl);
        if (modal) modal.hide();
        
        // Refresh Current View
        if (state.currentView === "dashboard") {
            loadDashboardStats();
        } else if (state.currentView === "audit") {
            loadAuditClaims();
        }
    } catch (err) {
        console.error(err);
    }
}

// ADMIN PANEL MODULES
async function loadAdminPanel() {
    loadPolicies();
    loadUsers();
    loadAuditLogs();
}

// Admin Panel: Policies CRUD
async function loadPolicies() {
    try {
        const policies = await apiFetch("/api/policies");
        const tbody = document.getElementById("admin-policies-tbody");
        tbody.innerHTML = "";
        
        policies.forEach(p => {
            const tr = document.createElement("tr");
            tr.innerHTML = `
                <td>#${p.id}</td>
                <td><strong>${p.category}</strong></td>
                <td>$${p.limit_amount.toFixed(2)}</td>
                <td><code class="text-info">${p.rule_type}</code></td>
                <td>${p.description || ""}</td>
                <td>
                    <button class="btn btn-sm btn-secondary-custom me-1" onclick="editPolicyModal(${JSON.stringify(p).replace(/"/g, '&quot;')})">Edit</button>
                    <button class="btn btn-sm btn-danger text-white border-0" onclick="deletePolicy(${p.id})">Delete</button>
                </td>
            `;
            tbody.appendChild(tr);
        });
    } catch (err) {
        console.error(err);
    }
}

function resetPolicyForm() {
    document.getElementById("policy-form").reset();
    document.getElementById("policy-id").value = "";
}

document.getElementById("btn-add-policy").addEventListener("click", () => {
    resetPolicyForm();
    new bootstrap.Modal(document.getElementById('policyModal')).show();
});

async function savePolicy() {
    const id = document.getElementById("policy-id").value;
    const category = document.getElementById("policy-category").value;
    const limit = document.getElementById("policy-limit").value;
    const ruleType = document.getElementById("policy-rule-type").value;
    const desc = document.getElementById("policy-desc").value;
    
    const formData = new FormData();
    if (id) formData.append("id", id);
    formData.append("category", category);
    formData.append("limit_amount", limit);
    formData.append("rule_type", ruleType);
    formData.append("description", desc);
    
    try {
        await apiFetch("/api/policies", {
            method: "POST",
            body: formData
        });
        
        showToast("Company policy setting saved.");
        bootstrap.Modal.getInstance(document.getElementById('policyModal')).hide();
        loadPolicies();
    } catch (err) {
        console.error(err);
    }
}

function editPolicyModal(policy) {
    document.getElementById("policy-id").value = policy.id;
    document.getElementById("policy-category").value = policy.category;
    document.getElementById("policy-limit").value = policy.limit_amount;
    document.getElementById("policy-rule-type").value = policy.rule_type;
    document.getElementById("policy-desc").value = policy.description;
    
    new bootstrap.Modal(document.getElementById('policyModal')).show();
}

async function deletePolicy(id) {
    if (!confirm("Are you sure you want to delete this corporate policy limit rule?")) return;
    
    try {
        await apiFetch(`/api/policies/${id}`, {
            method: "DELETE"
        });
        
        showToast("Policy deleted.");
        loadPolicies();
    } catch (err) {
        console.error(err);
    }
}

// Admin Panel: User roles management
async function loadUsers() {
    try {
        const users = await apiFetch("/api/admin/users");
        const tbody = document.getElementById("admin-users-tbody");
        tbody.innerHTML = "";
        
        users.forEach(u => {
            const tr = document.createElement("tr");
            tr.innerHTML = `
                <td>#${u.id}</td>
                <td><strong>${u.username}</strong></td>
                <td>${u.email}</td>
                <td>
                    <select class="form-select form-select-sm bg-transparent border-secondary text-white w-auto" onchange="updateUserRole(${u.id}, this.value)">
                        <option value="Employee" ${u.role === 'Employee' ? 'selected' : ''}>Employee</option>
                        <option value="Auditor" ${u.role === 'Auditor' ? 'selected' : ''}>Auditor</option>
                        <option value="Manager" ${u.role === 'Manager' ? 'selected' : ''}>Manager</option>
                        <option value="Administrator" ${u.role === 'Administrator' ? 'selected' : ''}>Administrator</option>
                    </select>
                </td>
                <td>${u.created_at.replace("T", " ").substring(0, 16)}</td>
            `;
            tbody.appendChild(tr);
        });
    } catch (err) {
        console.error(err);
    }
}

async function updateUserRole(userId, newRole) {
    const formData = new FormData();
    formData.append("role", newRole);
    
    try {
        await apiFetch(`/api/admin/users/${userId}/role`, {
            method: "POST",
            body: formData
        });
        showToast("User authorization role updated.");
    } catch (err) {
        console.error(err);
    }
}

// Admin Panel: Live scrolling audit logs
async function loadAuditLogs() {
    try {
        const logs = await apiFetch("/api/admin/audit-logs");
        const container = document.getElementById("audit-logs-container");
        container.innerHTML = "";
        
        logs.forEach(log => {
            const entry = document.createElement("div");
            entry.className = "log-entry";
            entry.innerHTML = `
                <span class="log-time">[${log.timestamp.replace("T", " ").substring(0, 19)}]</span>
                <span class="log-action">&lt;${log.action}&gt;</span>
                <span class="log-details">${log.details} ${log.username ? `(User: ${log.username})` : ""}</span>
            `;
            container.appendChild(entry);
        });
    } catch (err) {
        console.error(err);
    }
}

// Document Startup Bindings
document.addEventListener("DOMContentLoaded", () => {
    // Bind Sidebar view selectors
    document.querySelectorAll(".sidebar .nav-link").forEach(link => {
        link.addEventListener("click", () => {
            const view = link.getAttribute("data-view");
            if (view) switchView(view);
        });
    });
    
    // Auth Form submissions
    document.getElementById("login-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const username = document.getElementById("login-username").value;
        const password = document.getElementById("login-password").value;
        
        const formData = new FormData();
        formData.append("username", username);
        formData.append("password", password);
        
        try {
            const res = await apiFetch("/api/auth/login", {
                method: "POST",
                body: formData
            });
            
            localStorage.setItem("auth_token", res.access_token);
            localStorage.setItem("auth_username", res.username);
            localStorage.setItem("auth_role", res.role);
            
            state.token = res.access_token;
            state.username = res.username;
            state.role = res.role;
            
            showToast(`Welcome back, ${res.username}!`);
            checkAuth();
        } catch (err) {
            console.error(err);
        }
    });

    document.getElementById("register-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const username = document.getElementById("register-username").value;
        const email = document.getElementById("register-email").value;
        const password = document.getElementById("register-password").value;
        
        const formData = new FormData();
        formData.append("username", username);
        formData.append("email", email);
        formData.append("password", password);
        
        try {
            const res = await apiFetch("/api/auth/register", {
                method: "POST",
                body: formData
            });
            
            localStorage.setItem("auth_token", res.access_token);
            localStorage.setItem("auth_username", res.username);
            localStorage.setItem("auth_role", res.role);
            
            state.token = res.access_token;
            state.username = res.username;
            state.role = res.role;
            
            showToast(`Registration successful. Logged in as ${res.username}!`);
            checkAuth();
        } catch (err) {
            console.error(err);
        }
    });
    
    // Show Register View toggle
    document.getElementById("show-register-btn").addEventListener("click", () => {
        document.getElementById("login-panel").classList.add("d-none");
        document.getElementById("register-panel").classList.remove("d-none");
    });
    
    document.getElementById("show-login-btn").addEventListener("click", () => {
        document.getElementById("register-panel").classList.add("d-none");
        document.getElementById("login-panel").classList.remove("d-none");
    });

    // Save policy button in modal
    document.getElementById("btn-save-policy").addEventListener("click", savePolicy);

    // Initial check
    checkAuth();
    
    // Setup File Upload interaction
    setupUploadInteraction();

    // Setup global button ripple effect
    setupRippleEffect();

    // Typewriter on auth heading — fires on page load (login visible)
    const authHeading = document.querySelector("#login-panel h4");
    if (authHeading) {
        const originalText = authHeading.textContent.trim();
        // Wait for card scale-in animation (~0.55s) then type
        setTimeout(() => typeWriter(authHeading, originalText, 50), 650);
    }
});
