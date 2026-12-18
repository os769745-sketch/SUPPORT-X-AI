const API_BASE_URL = "http://localhost:8000";

async function updateApiStatus() {
  const statusText = document.querySelector("#api-status-text");
  const statusDot = document.querySelector("#api-status-dot");

  try {
    const response = await fetch(`${API_BASE_URL}/api/v1/health`, {
      headers: { Accept: "application/json" },
    });

    if (!response.ok) {
      throw new Error(`API responded with ${response.status}`);
    }

    const health = await response.json();
    if (health.status !== "ok") {
      throw new Error("API health check returned an unexpected status");
    }

    statusText.textContent = "Support services are connected";
    statusDot.classList.replace("status-dot-muted", "status-dot-connected");
  } catch (error) {
    console.error("SUPPORT-X API health check failed:", error);
    statusText.textContent = "Support services are offline right now";
    statusDot.classList.replace("status-dot-muted", "status-dot-error");
  }
}

document.querySelector("#current-year").textContent = new Date().getFullYear();
updateApiStatus();
