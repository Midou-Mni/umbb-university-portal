/**
 * UMBB Portal — Lightweight Progressive Enhancement
 * Floating toast stack, mobile drawer, password toggle, copy-link,
 * client form validation feedback, native <dialog> delete modal, and table filter.
 */
(function () {
  "use strict";

  const prefersReducedMotion =
    window.matchMedia &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* 1. Floating Toast Notification System */
  const toastContainer = document.getElementById("toast-container");

  const dismissToast = (toastEl) => {
    if (!toastEl || toastEl.dataset.dismissed === "true") return;
    toastEl.dataset.dismissed = "true";
    if (prefersReducedMotion) {
      toastEl.remove();
      return;
    }
    toastEl.classList.add("is-dismissing");
    window.setTimeout(() => toastEl.remove(), 200);
  };

  const wireToast = (toastEl, durationMs) => {
    const kind = toastEl.getAttribute("data-toast-kind") || "info";
    const total =
      typeof durationMs === "number" && durationMs > 0
        ? durationMs
        : kind === "error"
          ? 6500
          : 4500;

    toastEl.style.setProperty("--toast-duration", `${total}ms`);

    const closeBtn = toastEl.querySelector("[data-dismiss-toast]");
    if (closeBtn) {
      closeBtn.addEventListener("click", () => dismissToast(toastEl));
    }

    let remaining = total;
    let startedAt = Date.now();
    let timerId = window.setTimeout(() => dismissToast(toastEl), remaining);

    const pause = () => {
      if (toastEl.dataset.dismissed === "true") return;
      window.clearTimeout(timerId);
      remaining = Math.max(400, remaining - (Date.now() - startedAt));
      toastEl.classList.add("is-paused");
    };

    const resume = () => {
      if (toastEl.dataset.dismissed === "true") return;
      startedAt = Date.now();
      toastEl.classList.remove("is-paused");
      timerId = window.setTimeout(() => dismissToast(toastEl), remaining);
    };

    toastEl.addEventListener("mouseenter", pause);
    toastEl.addEventListener("focusin", pause);
    toastEl.addEventListener("mouseleave", resume);
    toastEl.addEventListener("focusout", resume);
  };

  const showToast = (message, kind = "info", durationMs) => {
    if (!toastContainer || !message) return null;
    const safeKind = ["success", "error", "info"].includes(kind) ? kind : "info";
    const toast = document.createElement("div");
    toast.className = `toast toast--${safeKind}`;
    toast.setAttribute("role", safeKind === "error" ? "alert" : "status");
    toast.setAttribute("data-toast", "");
    toast.setAttribute("data-toast-kind", safeKind);

    const msgSpan = document.createElement("span");
    msgSpan.className = "toast-message";
    msgSpan.textContent = String(message);

    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "toast-close";
    closeBtn.setAttribute("data-dismiss-toast", "");
    closeBtn.setAttribute("aria-label", "Dismiss notification");
    closeBtn.textContent = "\u00d7";

    const progress = document.createElement("span");
    progress.className = "toast-progress";
    progress.setAttribute("aria-hidden", "true");

    toast.append(msgSpan, closeBtn, progress);
    toastContainer.appendChild(toast);
    wireToast(toast, durationMs);
    return toast;
  };

  window.showToast = showToast;

  document.querySelectorAll("[data-toast]").forEach((el) => wireToast(el));

  try {
    const pending = window.sessionStorage.getItem("umbb_pending_toast");
    if (pending) {
      window.sessionStorage.removeItem("umbb_pending_toast");
      const parsed = JSON.parse(pending);
      if (parsed && parsed.message) {
        showToast(parsed.message, parsed.kind || "info");
      }
    }
  } catch (_err) {
    /* sessionStorage unavailable */
  }

  /* 2. Clear Filters Feedback */
  document.querySelectorAll("[data-clear-filters]").forEach((link) => {
    link.addEventListener("click", () => {
      try {
        window.sessionStorage.setItem(
          "umbb_pending_toast",
          JSON.stringify({ message: "Filters cleared.", kind: "info" })
        );
      } catch (_err) {
        /* ignore */
      }
    });
  });

  /* 3. Copy Link Button (Announcement Detail) */
  document.querySelectorAll("[data-copy-link]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const url = window.location.href;
      const done = () => showToast("Link copied to clipboard.", "success", 3200);

      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard
          .writeText(url)
          .then(done)
          .catch(() => showToast("Could not copy link automatically.", "error"));
      } else {
        const temp = document.createElement("input");
        temp.value = url;
        document.body.appendChild(temp);
        temp.select();
        const ok = document.execCommand && document.execCommand("copy");
        temp.remove();
        if (ok) done();
        else showToast("Could not copy link automatically.", "error");
      }
    });
  });

  /* 4. Mobile Navigation Drawer */
  const menuBtn = document.getElementById("mobile-menu-btn");
  const mobileDrawer = document.getElementById("mobile-nav");

  if (menuBtn && mobileDrawer) {
    const closeMenu = () => {
      menuBtn.setAttribute("aria-expanded", "false");
      mobileDrawer.classList.remove("is-open");
      mobileDrawer.setAttribute("aria-hidden", "true");
    };

    menuBtn.addEventListener("click", () => {
      const nextOpen = menuBtn.getAttribute("aria-expanded") !== "true";
      menuBtn.setAttribute("aria-expanded", String(nextOpen));
      mobileDrawer.classList.toggle("is-open", nextOpen);
      mobileDrawer.setAttribute("aria-hidden", String(!nextOpen));
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && mobileDrawer.classList.contains("is-open")) {
        closeMenu();
        menuBtn.focus();
      }
    });

    window.addEventListener("resize", () => {
      if (window.innerWidth > 720 && mobileDrawer.classList.contains("is-open")) {
        closeMenu();
      }
    });
  }

  /* 5. Password Visibility Toggle */
  document.querySelectorAll("[data-toggle-password]").forEach((btn) => {
    const targetId = btn.getAttribute("data-toggle-password");
    const input = targetId ? document.getElementById(targetId) : null;
    if (!input) return;

    btn.addEventListener("click", () => {
      const showing = input.type === "text";
      input.type = showing ? "password" : "text";
      btn.setAttribute("aria-pressed", String(!showing));
      btn.textContent = showing ? "Show" : "Hide";
      input.focus();
    });
  });

  /* 6. Client-Side Required Field Toast Validation */
  document.querySelectorAll("form[data-toast-validate]").forEach((form) => {
    form.noValidate = true;

    form.addEventListener("submit", (event) => {
      const fields = Array.from(
        form.querySelectorAll("input[required], select[required], textarea[required]")
      );
      let firstInvalid = null;

      fields.forEach((field) => {
        const empty = !field.value || !field.value.trim();
        field.classList.toggle("is-invalid", empty);
        if (empty && !firstInvalid) {
          firstInvalid = field;
        }
      });

      if (firstInvalid) {
        event.preventDefault();
        const label = form.querySelector(`label[for="${firstInvalid.id}"]`);
        const name = label
          ? label.textContent.replace("*", "").trim()
          : "All required fields";
        showToast(`Please complete: ${name}.`, "error", 4500);
        firstInvalid.focus();
      }
    });

    form.addEventListener("input", (event) => {
      const target = event.target;
      if (target && target.classList && target.classList.contains("is-invalid")) {
        if (target.value && target.value.trim()) {
          target.classList.remove("is-invalid");
        }
      }
    });
  });

  /* 7. Native <dialog> Delete Confirmation Modal */
  const deleteDialog = document.getElementById("delete-dialog");
  const deleteForm = document.getElementById("delete-confirm-form");
  const deleteTitleEl = document.getElementById("delete-dialog-title-text");

  if (deleteDialog && deleteForm && deleteTitleEl) {
    let lastTrigger = null;

    document.querySelectorAll("[data-delete-trigger]").forEach((trigger) => {
      trigger.addEventListener("click", () => {
        const actionUrl = trigger.getAttribute("data-delete-url");
        const itemTitle =
          trigger.getAttribute("data-delete-title") || "this announcement";
        if (!actionUrl) return;

        lastTrigger = trigger;
        deleteForm.setAttribute("action", actionUrl);
        deleteTitleEl.textContent = itemTitle;

        if (typeof deleteDialog.showModal === "function") {
          deleteDialog.showModal();
        } else {
          deleteDialog.setAttribute("open", "");
        }
      });
    });

    deleteDialog.querySelectorAll("[data-dialog-close]").forEach((closeBtn) => {
      closeBtn.addEventListener("click", () => {
        if (typeof deleteDialog.close === "function") {
          deleteDialog.close();
        } else {
          deleteDialog.removeAttribute("open");
        }
      });
    });

    deleteDialog.addEventListener("click", (event) => {
      if (event.target === deleteDialog && typeof deleteDialog.close === "function") {
        deleteDialog.close();
      }
    });

    deleteDialog.addEventListener("close", () => {
      if (lastTrigger) {
        lastTrigger.focus();
        lastTrigger = null;
      }
    });
  }

  /* 8. Live Character Counters */
  document.querySelectorAll("[data-char-counter-for]").forEach((counter) => {
    const fieldId = counter.getAttribute("data-char-counter-for");
    const field = fieldId ? document.getElementById(fieldId) : null;
    if (!field) return;
    const maxLen = field.getAttribute("maxlength");

    const update = () => {
      const len = field.value.length;
      counter.textContent = maxLen ? `${len} / ${maxLen}` : `${len} chars`;
    };

    update();
    field.addEventListener("input", update);
  });

  /* 9. Admin Dashboard Quick Table Filter */
  const adminSearch = document.getElementById("admin-table-search");
  const adminTableBody = document.getElementById("admin-announcements-tbody");
  const adminEmptyFilterRow = document.getElementById("admin-filter-empty-row");

  if (adminSearch && adminTableBody) {
    const rows = Array.from(
      adminTableBody.querySelectorAll("tr[data-search-text]")
    );

    adminSearch.addEventListener("input", () => {
      const query = adminSearch.value.trim().toLowerCase();
      let visibleCount = 0;

      rows.forEach((row) => {
        const haystack = (row.getAttribute("data-search-text") || "").toLowerCase();
        const matches = !query || haystack.includes(query);
        row.hidden = !matches;
        if (matches) visibleCount += 1;
      });

      if (adminEmptyFilterRow) {
        adminEmptyFilterRow.hidden = visibleCount > 0 || rows.length === 0;
      }
    });
  }
})();

/* Header shadow on scroll + staggered scroll reveal */
(function () {
  "use strict";
  const header = document.querySelector(".site-header");
  if (header) {
    const onScroll = () => header.classList.toggle("is-scrolled", window.scrollY > 4);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }
  const items = document.querySelectorAll("[data-reveal]");
  items.forEach((el, i) => {
    el.classList.add("reveal");
    el.style.setProperty("--d", `${(i % 3) * 70}ms`);
  });
  if (!("IntersectionObserver" in window)) {
    items.forEach((el) => el.classList.add("is-visible"));
    return;
  }
  const io = new IntersectionObserver((entries) => {
    entries.forEach((e) => {
      if (e.isIntersecting) { e.target.classList.add("is-visible"); io.unobserve(e.target); }
    });
  }, { threshold: 0.08, rootMargin: "0px 0px -30px 0px" });
  items.forEach((el) => io.observe(el));
})();
