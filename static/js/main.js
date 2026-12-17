/**
 * main.js
 * -------
 * Client-side enhancements for MediStock:
 * 1. Mobile sidebar toggle
 * 2. Live search filtering on the Medicines table
 * 3. Instant +/- stock quantity adjustments via Fetch API
 * 4. Delete confirmation prompt
 * 5. Dashboard inventory health chart (Chart.js)
 */

document.addEventListener("DOMContentLoaded", function () {
    initSidebarToggle();
    initLiveSearch();
    initQuickStockButtons();
    initDeleteConfirmations();
    initDashboardChart();
});

function initSidebarToggle() {
    const toggleBtn = document.getElementById("sidebarToggleBtn");
    const sidebar = document.getElementById("appSidebar");
    const backdrop = document.getElementById("sidebarBackdrop");

    if (!toggleBtn || !sidebar) return;

    function closeSidebar() {
        sidebar.classList.remove("show");
        if (backdrop) backdrop.classList.remove("show");
    }

    toggleBtn.addEventListener("click", function () {
        sidebar.classList.toggle("show");
        if (backdrop) backdrop.classList.toggle("show");
    });

    if (backdrop) {
        backdrop.addEventListener("click", closeSidebar);
    }
}

function initLiveSearch() {
    const searchInput = document.getElementById("liveSearchInput");
    const tableBody = document.getElementById("medicinesTableBody");

    if (!searchInput || !tableBody) return;

    searchInput.addEventListener("input", function () {
        const query = searchInput.value.trim().toLowerCase();
        const rows = tableBody.querySelectorAll("tr[data-medicine-row]");

        rows.forEach(function (row) {
            const text = row.getAttribute("data-search-text") || "";
            row.style.display = text.includes(query) ? "" : "none";
        });
    });
}

function initQuickStockButtons() {
    const buttons = document.querySelectorAll(".js-stock-adjust");
    if (!buttons.length) return;

    buttons.forEach(function (btn) {
        btn.addEventListener("click", async function (event) {
            event.preventDefault();
            const medId = btn.getAttribute("data-id");
            const delta = parseInt(btn.getAttribute("data-delta"), 10);

            btn.disabled = true;
            try {
                const response = await fetch(`/medicines/adjust/${encodeURIComponent(medId)}`, {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        Accept: "application/json",
                    },
                    body: JSON.stringify({ delta: delta }),
                });

                const data = await response.json();
                if (response.ok && data.success) {
                    const med = data.medicine;
                    const qtyEl = document.getElementById(`qty-${medId}`);
                    const statusEl = document.getElementById(`stock-badge-${medId}`);

                    if (qtyEl) qtyEl.textContent = med.quantity;
                    if (statusEl) {
                        statusEl.textContent = med.stock_status;
                        statusEl.className = `badge bg-${med.stock_badge}`;
                    }
                }
            } catch (err) {
                console.error("Stock adjustment failed:", err);
            } finally {
                btn.disabled = false;
            }
        });
    });
}

function initDeleteConfirmations() {
    const forms = document.querySelectorAll(".js-delete-form");
    forms.forEach(function (form) {
        form.addEventListener("submit", function (event) {
            const medName = form.getAttribute("data-name") || "this medicine";
            if (!window.confirm(`Are you sure you want to delete ${medName}?`)) {
                event.preventDefault();
            }
        });
    });
}

function initDashboardChart() {
    const canvas = document.getElementById("inventoryHealthChart");
    if (!canvas || typeof Chart === "undefined") return;

    const healthy = parseInt(canvas.dataset.healthy || "0", 10);
    const lowStock = parseInt(canvas.dataset.lowStock || "0", 10);
    const nearing = parseInt(canvas.dataset.nearing || "0", 10);
    const expired = parseInt(canvas.dataset.expired || "0", 10);

    new Chart(canvas, {
        type: "doughnut",
        data: {
            labels: ["Healthy Stock", "Low Stock", "Nearing Expiry", "Expired"],
            datasets: [
                {
                    data: [healthy, lowStock, nearing, expired],
                    backgroundColor: ["#1b9e6b", "#f59e0b", "#0ea5e9", "#dc2626"],
                    borderWidth: 2,
                    borderColor: "#ffffff",
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: "bottom",
                },
            },
        },
    });
}
