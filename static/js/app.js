/* CampusNexus Frontend Interactivity: Theme Toggle, Sidebar, Toasts, Searchable Tables, Confirmations */

document.addEventListener("DOMContentLoaded", () => {
    // 1. Dark / Light Theme Persistence
    const savedTheme = localStorage.getItem("cn_theme") || "light";
    document.documentElement.setAttribute("data-theme", savedTheme);
    updateThemeIcon(savedTheme);

    document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
        btn.addEventListener("click", () => {
            const current = document.documentElement.getAttribute("data-theme") || "light";
            const next = current === "dark" ? "light" : "dark";
            document.documentElement.setAttribute("data-theme", next);
            localStorage.setItem("cn_theme", next);
            updateThemeIcon(next);
        });
    });

    function updateThemeIcon(theme) {
        document.querySelectorAll("[data-theme-toggle] i").forEach((icon) => {
            icon.className = theme === "dark" ? "fa-solid fa-sun" : "fa-solid fa-moon";
        });
    }

    // 2. Collapsible Sidebar & Mobile Drawer
    const sidebar = document.getElementById("cnSidebar");
    const mainContent = document.getElementById("cnMainContent");
    const collapseBtn = document.getElementById("sidebarCollapseBtn");
    const mobileToggleBtn = document.getElementById("mobileSidebarToggle");

    if (sidebar && mainContent && localStorage.getItem("cn_sidebar_collapsed") === "1") {
        sidebar.classList.add("collapsed");
        mainContent.classList.add("expanded");
    }

    if (collapseBtn && sidebar && mainContent) {
        collapseBtn.addEventListener("click", () => {
            sidebar.classList.toggle("collapsed");
            mainContent.classList.toggle("expanded");
            localStorage.setItem(
                "cn_sidebar_collapsed",
                sidebar.classList.contains("collapsed") ? "1" : "0"
            );
        });
    }

    if (mobileToggleBtn && sidebar) {
        mobileToggleBtn.addEventListener("click", () => {
            sidebar.classList.toggle("mobile-open");
        });
    }

    // 3. Auto-activate Bootstrap Toasts
    document.querySelectorAll(".toast").forEach((toastEl) => {
        if (window.bootstrap && window.bootstrap.Toast) {
            const toast = new bootstrap.Toast(toastEl, { delay: 4500 });
            toast.show();
        }
    });

    // 4. Client-side instant table filter (`data-table-search`)
    document.querySelectorAll("[data-table-search]").forEach((input) => {
        const targetSelector = input.getAttribute("data-table-search");
        const table = document.querySelector(targetSelector);
        if (!table) return;
        input.addEventListener("input", () => {
            const term = input.value.trim().toLowerCase();
            table.querySelectorAll("tbody tr").forEach((row) => {
                const text = row.textContent.toLowerCase();
                row.style.display = text.includes(term) ? "" : "none";
            });
        });
    });

    // 5. Confirmation dialog for destructive actions (`data-confirm`)
    document.querySelectorAll("[data-confirm]").forEach((el) => {
        el.addEventListener("submit", (e) => {
            const msg = el.getAttribute("data-confirm") || "Are you sure you want to proceed?";
            if (!window.confirm(msg)) {
                e.preventDefault();
            }
        });
    });

    // 6. Loading indicator on forms with `data-loading`
    const loader = document.getElementById("cnLoaderOverlay");
    document.querySelectorAll("form[data-loading]").forEach((form) => {
        form.addEventListener("submit", () => {
            if (loader) loader.classList.add("active");
        });
    });

    // 7. Staggered entrance delay for KPI & feature cards
    document.querySelectorAll(".cn-kpi-card, .cn-card-hover").forEach((card, idx) => {
        card.style.animationDelay = `${Math.min(idx * 45, 360)}ms`;
    });

    // 8. Smooth count-up animation for integer KPIs/stats
    document.querySelectorAll(".cn-kpi-card .h2, .cn-hero .h3").forEach((el) => {
        const raw = el.textContent.trim();
        const match = raw.match(/^(\d+)(\+?)$/);
        if (!match) return;
        const target = parseInt(match[1], 10);
        const suffix = match[2] || "";
        if (!target || target > 50000) return;
        let current = 0;
        const steps = 18;
        const inc = Math.max(1, Math.ceil(target / steps));
        const timer = setInterval(() => {
            current += inc;
            if (current >= target) {
                el.textContent = `${target}${suffix}`;
                clearInterval(timer);
            } else {
                el.textContent = `${current}${suffix}`;
            }
        }, 22);
    });
});
