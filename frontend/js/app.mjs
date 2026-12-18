export async function checkApiHealth(fetcher, baseUrl) {
  try {
    const response = await fetcher(`${baseUrl.replace(/\/$/, "")}/api/v1/health`, {
      headers: { Accept: "application/json" },
    });
    if (!response.ok) {
      throw new Error(`Health endpoint returned ${response.status}`);
    }

    const health = await response.json();
    if (health.status !== "ok") {
      throw new Error("Health endpoint returned an unexpected response");
    }

    return { state: "success", message: "API connected" };
  } catch (error) {
    return {
      state: "error",
      message: "API unavailable",
      error,
    };
  }
}

export function getIntegrationMessage(feature) {
  return `${feature} is not connected yet. Nothing was sent or saved.`;
}

function updateStatus(element, state, message) {
  if (!element) return;
  element.textContent = message;
  element.dataset.state = state;
}

function initializeNavigation() {
  const toggle = document.querySelector(".menu-toggle");
  const navigation = document.querySelector("#primary-nav");
  if (!toggle || !navigation) return;

  toggle.addEventListener("click", () => {
    const isOpen = toggle.getAttribute("aria-expanded") === "true";
    toggle.setAttribute("aria-expanded", String(!isOpen));
    navigation.classList.toggle("is-open", !isOpen);
  });

  navigation.addEventListener("click", (event) => {
    if (event.target.closest("a")) {
      toggle.setAttribute("aria-expanded", "false");
      navigation.classList.remove("is-open");
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      toggle.setAttribute("aria-expanded", "false");
      navigation.classList.remove("is-open");
      toggle.focus();
    }
  });
}

function initializeApiStatus() {
  const navigation = document.querySelector("#primary-nav");
  const status = document.createElement("span");
  status.className = "api-indicator";
  status.dataset.state = "loading";
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");
  status.textContent = "Checking API…";
  navigation?.append(status);

  const baseUrl =
    document.querySelector('meta[name="support-x-api-base-url"]')?.content ??
    "http://localhost:8000";

  checkApiHealth(window.fetch.bind(window), baseUrl).then((result) => {
    if (result.state === "error") {
      console.error("SUPPORT-X API health check failed:", result.error);
    }
    updateStatus(status, result.state, result.message);

    const homeStatus = document.querySelector("#api-status-text");
    if (homeStatus) {
      updateStatus(
        homeStatus,
        result.state,
        result.state === "success"
          ? "API connected"
          : "API unavailable — support tools are not connected",
      );
    }
  });
}

function initializeForms() {
  document.querySelectorAll("[data-unavailable-form]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const status = form.querySelector("[data-form-status]");
      if (!form.checkValidity()) {
        form.reportValidity();
        updateStatus(status, "error", "Check the highlighted fields and try again.");
        return;
      }

      updateStatus(
        status,
        "error",
        getIntegrationMessage(form.dataset.unavailableForm),
      );
    });
  });
}

function initializePage() {
  initializeNavigation();
  initializeApiStatus();
  initializeForms();
  document.querySelectorAll("[data-current-year]").forEach((element) => {
    element.textContent = String(new Date().getFullYear());
  });
}

if (typeof document !== "undefined") {
  initializePage();
}
