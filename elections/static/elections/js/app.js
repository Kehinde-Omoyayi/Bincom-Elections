(() => {
  "use strict";

  const root = document.documentElement;
  const motionPreference = window.matchMedia
    ? window.matchMedia("(prefers-reduced-motion: reduce)")
    : null;

  /*
   * Reveal content once as it enters the viewport.
   * Motion is progressive enhancement: without IntersectionObserver, content
   * is immediately visible. Reduced-motion preferences disable the effects.
   */
  const revealTargets = document.querySelectorAll(
    ".hero, .page-intro, .stats-grid, .stat-card, .action-grid, .action-card, " +
    ".recent-section, .filter-panel, .result-heading, .table-wrap, .detail-cards, " +
    ".comparison-section, .entry-form, .form-section, .data-note, .form-errors"
  );

  let revealObserver = null;

  function stopMotion() {
    root.classList.remove("motion-enabled");
    if (revealObserver) {
      revealObserver.disconnect();
      revealObserver = null;
    }
    revealTargets.forEach((element) => element.classList.add("is-revealed"));
  }

  function startMotion() {
    if (motionPreference && motionPreference.matches) {
      stopMotion();
      return;
    }

    if (!("IntersectionObserver" in window) || !revealTargets.length) return;

    revealTargets.forEach((element, index) => {
      element.classList.add("reveal-pending");
      element.classList.remove("is-revealed");
      element.style.setProperty("--reveal-delay", `${Math.min(index % 4, 3) * 45}ms`);
    });

    root.classList.add("motion-enabled");
    revealObserver = new IntersectionObserver((entries, observer) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add("is-revealed");
        observer.unobserve(entry.target);
      });
    }, {
      threshold: 0.08,
      rootMargin: "0px 0px -20px 0px",
    });

    revealTargets.forEach((element) => revealObserver.observe(element));
  }

  startMotion();
  if (motionPreference && typeof motionPreference.addEventListener === "function") {
    motionPreference.addEventListener("change", (event) => {
      if (event.matches) stopMotion();
      else startMotion();
    });
  }

  /* LGA -> Ward dependency. Requests are cancellable and status is announced. */
  const newUnitForm = document.getElementById("new-polling-unit-form");
  if (!newUnitForm) return;

  const lgaSelect = document.getElementById("id_lga");
  const wardSelect = document.getElementById("id_ward");
  const wardHelp = document.getElementById("ward-help");
  const urlTemplate = newUnitForm.dataset.wardUrlTemplate;
  let activeWardRequest = null;

  if (!lgaSelect || !wardSelect || !urlTemplate) return;

  function setWardState(message, state) {
    if (wardHelp) {
      wardHelp.textContent = message;
      wardHelp.dataset.state = state || "neutral";
    }
  }

  function setWardPlaceholder(message) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = message;
    wardSelect.replaceChildren(option);
  }

  async function loadWards(lgaId) {
    if (activeWardRequest) {
      activeWardRequest.abort();
      activeWardRequest = null;
    }

    wardSelect.disabled = true;
    wardSelect.setAttribute("aria-busy", "true");

    if (!lgaId) {
      setWardPlaceholder("Select a local government first");
      wardSelect.removeAttribute("aria-busy");
      setWardState("Choose an LGA to load its wards.", "neutral");
      return;
    }

    setWardPlaceholder("Loading wards…");
    setWardState("Loading wards for the selected local government.", "loading");

    const controller = new AbortController();
    activeWardRequest = controller;
    const url = urlTemplate.replace("999999", encodeURIComponent(lgaId));

    try {
      const response = await fetch(url, {
        headers: { "X-Requested-With": "XMLHttpRequest" },
        signal: controller.signal,
      });
      if (!response.ok) throw new Error("Ward request failed");

      const data = await response.json();
      if (activeWardRequest !== controller) return;

      const firstOption = document.createElement("option");
      firstOption.value = "";
      firstOption.textContent = "Select a ward";
      wardSelect.replaceChildren(firstOption);

      const wards = Array.isArray(data.wards) ? data.wards : [];
      wards.forEach((ward) => {
        const option = document.createElement("option");
        option.value = String(ward.id);
        option.textContent = String(ward.name);
        wardSelect.appendChild(option);
      });

      wardSelect.disabled = wards.length === 0;
      setWardState(
        wards.length
          ? `${wards.length} ward${wards.length === 1 ? "" : "s"} available for this LGA.`
          : "No wards were found for this LGA.",
        wards.length ? "success" : "empty"
      );
    } catch (error) {
      if (error.name === "AbortError") return;
      setWardPlaceholder("Ward list unavailable");
      wardSelect.disabled = true;
      setWardState("Could not load wards. Please change the LGA and try again.", "error");
    } finally {
      if (activeWardRequest === controller) {
        wardSelect.removeAttribute("aria-busy");
        activeWardRequest = null;
      }
    }
  }

  lgaSelect.addEventListener("change", () => loadWards(lgaSelect.value));

  /* Preserve the selected ward after a server-side validation response. */
  if (lgaSelect.value) {
    const selectedWard = wardSelect.value;
    loadWards(lgaSelect.value).then(() => {
      if (selectedWard && Array.from(wardSelect.options).some((option) => option.value === selectedWard)) {
        wardSelect.value = selectedWard;
      }
    });
  }

  /* Prevent accidental double submission and communicate the save state. */
  newUnitForm.addEventListener("submit", () => {
    const submitButton = newUnitForm.querySelector('button[type="submit"]');
    if (!submitButton || submitButton.disabled) return;
    submitButton.dataset.originalLabel = submitButton.textContent.trim();
    submitButton.textContent = "Saving results…";
    submitButton.disabled = true;
    submitButton.setAttribute("aria-busy", "true");
  });
})();
