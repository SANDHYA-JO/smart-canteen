/* ==========================================================================
   SMART CANTEEN — Frontend Interactive Logic
   ========================================================================== */

(function () {
  "use strict";

  // Format currency cleanly (INR)
  window.formatPrice = function (amount) {
    const num = Number(amount || 0);
    return Number.isInteger(num) ? `₹${num}` : `₹${num.toFixed(2)}`;
  };

  // Escape HTML to prevent XSS when rendering dynamic DB strings
  window.escapeHtml = function (str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  };

  // Unified Toast Notification
  window.showToast = function (message, type = "success") {
    const container = document.getElementById("scToastContainer");
    if (!container) return;

    const palette = {
      success: { bg: "bg-success", icon: "bi-check-circle-fill" },
      error: { bg: "bg-danger", icon: "bi-exclamation-triangle-fill" },
      warning: { bg: "bg-warning text-dark", icon: "bi-exclamation-circle-fill" },
      info: { bg: "bg-dark", icon: "bi-info-circle-fill" },
    };
    const cfg = palette[type] || palette.info;

    const toastEl = document.createElement("div");
    toastEl.className = `toast align-items-center text-white ${cfg.bg} border-0 shadow-lg mb-2`;
    toastEl.setAttribute("role", "alert");
    toastEl.setAttribute("aria-live", "assertive");
    toastEl.setAttribute("aria-atomic", "true");

    toastEl.innerHTML = `
      <div class="d-flex align-items-center px-2 py-1">
        <div class="toast-body d-flex align-items-center gap-2 fw-medium">
          <i class="bi ${cfg.icon} fs-5"></i>
          <span>${escapeHtml(message)}</span>
        </div>
        <button type="button" class="btn-close ${type === "warning" ? "" : "btn-close-white"} me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button>
      </div>
    `;

    container.appendChild(toastEl);
    const toast = new bootstrap.Toast(toastEl, { delay: 3600 });
    toast.show();
    toastEl.addEventListener("hidden.bs.toast", () => toastEl.remove());
  };

  // Unified JSON Fetch Helper
  window.apiFetch = async function (url, options = {}) {
    const opts = { ...options };
    if (!(opts.body instanceof FormData)) {
      opts.headers = {
        "Content-Type": "application/json",
        ...(opts.headers || {}),
      };
    }
    const response = await fetch(url, opts);
    let data = {};
    try {
      data = await response.json();
    } catch (_) {
      data = {};
    }
    if (!response.ok) {
      const err = new Error(data.error || `Request failed (${response.status})`);
      err.status = response.status;
      err.data = data;
      throw err;
    }
    return data;
  };

  // Update Navbar Cart Badge
  window.updateCartBadge = function (count) {
    const badge = document.getElementById("navCartBadge");
    if (!badge) return;
    badge.textContent = count;
    badge.classList.remove("bump");
    void badge.offsetWidth;
    badge.classList.add("bump");
  };

  // Add item to cart from Home or Menu
  window.addToCart = async function (foodId, qty = 1, btnEl = null) {
    const originalHtml = btnEl ? btnEl.innerHTML : null;
    if (btnEl) {
      btnEl.disabled = true;
      btnEl.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span>Adding...`;
    }
    try {
      const res = await apiFetch("/api/cart", {
        method: "POST",
        body: JSON.stringify({ food_id: foodId, quantity: qty }),
      });
      updateCartBadge(res.total_items);
      showToast(res.message || "Added to cart!", "success");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      if (btnEl && originalHtml !== null) {
        btnEl.disabled = false;
        btnEl.innerHTML = originalHtml;
      }
    }
  };

  // Global Logout
  window.performLogout = async function () {
    try {
      await apiFetch("/api/logout", { method: "POST" });
      window.location.href = "/";
    } catch (err) {
      window.location.href = "/logout";
    }
  };

  // Navbar shadow on scroll & bind logout button
  document.addEventListener("DOMContentLoaded", () => {
    const nav = document.querySelector(".sc-navbar");
    if (nav) {
      window.addEventListener("scroll", () => {
        nav.classList.toggle("scrolled", window.scrollY > 12);
      });
    }

    const logoutBtn = document.getElementById("navLogoutBtn");
    if (logoutBtn) {
      logoutBtn.addEventListener("click", (e) => {
        e.preventDefault();
        performLogout();
      });
    }
  });
})();
