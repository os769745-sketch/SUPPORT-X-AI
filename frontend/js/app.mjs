const TOKEN_STORAGE_KEY = "support-x-access-token";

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
    return { state: "error", message: "API unavailable", error };
  }
}

export function formatApiError(responseBody, fallbackMessage) {
  const detail = responseBody?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        const field = Array.isArray(item.loc) ? item.loc.slice(1).join(".") : "";
        return field ? `${field}: ${item.msg}` : item.msg;
      })
      .join("; ");
  }
  return fallbackMessage;
}

export async function requestApi(fetcher, baseUrl, path, options = {}) {
  const response = await fetcher(`${baseUrl.replace(/\/$/, "")}${path}`, {
    ...options,
    headers: {
      Accept: "application/json",
      ...options.headers,
    },
  });
  const payload =
    response.status === 204 ? null : await response.json().catch(() => null);

  if (!response.ok) {
    const error = new Error(
      response.status >= 500
        ? "The support service could not complete the request. Please try again."
        : formatApiError(payload, "The request could not be completed."),
    );
    error.status = response.status;
    const retryAfter = response.headers?.get?.("Retry-After");
    error.retryAfter = retryAfter && /^\d+$/.test(retryAfter) ? Number(retryAfter) : null;
    throw error;
  }
  return payload;
}

function updateStatus(element, state, message) {
  if (!element) return;
  element.textContent = message;
  element.dataset.state = state;
}

function apiBaseUrl() {
  return (
    document.querySelector('meta[name="support-x-api-base-url"]')?.content ??
    "http://localhost:8000"
  );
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

  checkApiHealth(window.fetch.bind(window), apiBaseUrl()).then((result) => {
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

function initializePreviewForms() {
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
        `${form.dataset.unavailableForm} is not connected yet. Nothing was sent or saved.`,
      );
    });
  });
}

function setFormBusy(form, busy, label) {
  const button = form.querySelector('button[type="submit"]');
  if (!button) return;
  if (busy) {
    button.dataset.originalLabel = button.textContent.trim();
    button.textContent = label;
    button.disabled = true;
    button.setAttribute("aria-busy", "true");
  } else {
    button.textContent = button.dataset.originalLabel ?? button.textContent;
    delete button.dataset.originalLabel;
    button.disabled = false;
    button.removeAttribute("aria-busy");
  }
}

function setAccountProfile(profile) {
  const sessionPanel = document.querySelector("[data-account-session]");
  const accountName = document.querySelector("[data-account-name]");
  if (accountName) accountName.textContent = `Signed in as ${profile.full_name}.`;
  if (sessionPanel) sessionPanel.hidden = false;
}

function initializeAccountSession() {
  const form = document.querySelector('[data-auth-form="login"]');
  if (!form) return;

  const status = form.querySelector("[data-auth-status]");
  const logoutButton = document.querySelector("[data-logout]");
  const sessionPanel = document.querySelector("[data-account-session]");
  const readProfile = () =>
    requestApi(window.fetch.bind(window), apiBaseUrl(), "/api/v1/customers/me", {
      headers: {
        Authorization: `Bearer ${window.sessionStorage.getItem(TOKEN_STORAGE_KEY)}`,
      },
    });

  const storedToken = window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
  if (storedToken) {
    updateStatus(status, "loading", "Checking your customer session…");
    readProfile()
      .then((profile) => {
        setAccountProfile(profile);
        updateStatus(status, "success", "Your customer session is active.");
      })
      .catch((error) => {
        if (error.status === 401) {
          window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
          updateStatus(status, "error", "Your session expired. Please log in again.");
          return;
        }
        updateStatus(status, "error", error.message);
      });
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!form.checkValidity()) {
      form.reportValidity();
      updateStatus(status, "error", "Check the highlighted fields and try again.");
      return;
    }

    const data = Object.fromEntries(new FormData(form).entries());
    updateStatus(status, "loading", "Signing in securely…");
    setFormBusy(form, true, "Signing in…");
    try {
      const login = await requestApi(
        window.fetch.bind(window),
        apiBaseUrl(),
        "/api/v1/auth/login",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        },
      );
      if (!login?.access_token) {
        throw new Error("The server did not return an access token.");
      }

      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, login.access_token);
      const profile = await readProfile();
      setAccountProfile(profile);
      form.elements.namedItem("password").value = "";
      updateStatus(status, "success", "You are signed in.");
    } catch (error) {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
      if (sessionPanel) sessionPanel.hidden = true;
      updateStatus(
        status,
        "error",
        error instanceof TypeError
          ? "Unable to reach the support service. Check the API connection and try again."
          : error.message,
      );
    } finally {
      setFormBusy(form, false);
    }
  });

  logoutButton?.addEventListener("click", async () => {
    const token = window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
    if (!token) return;

    logoutButton.disabled = true;
    updateStatus(status, "loading", "Signing out…");
    let revoked = false;
    try {
      await requestApi(
        window.fetch.bind(window),
        apiBaseUrl(),
        "/api/v1/auth/logout",
        {
          method: "POST",
          headers: { Authorization: `Bearer ${token}` },
        },
      );
      revoked = true;
    } catch (error) {
      console.error("SUPPORT-X API logout failed:", error);
    } finally {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
      if (sessionPanel) sessionPanel.hidden = true;
      logoutButton.disabled = false;
      updateStatus(
        status,
        revoked ? "success" : "error",
        revoked
          ? "You have been signed out."
          : "Signed out in this browser, but server revocation could not be confirmed. The token will expire automatically.",
      );
    }
  });
}

function initializeRegistration() {
  const form = document.querySelector('[data-auth-form="register"]');
  if (!form) return;

  const status = form.querySelector("[data-auth-status]");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!form.checkValidity()) {
      form.reportValidity();
      updateStatus(status, "error", "Check the highlighted fields and try again.");
      return;
    }

    const data = Object.fromEntries(new FormData(form).entries());
    updateStatus(status, "loading", "Creating your account…");
    setFormBusy(form, true, "Creating account…");
    try {
      const profile = await requestApi(
        window.fetch.bind(window),
        apiBaseUrl(),
        "/api/v1/auth/register",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        },
      );
      form.reset();
      updateStatus(
        status,
        "success",
        `Account created for ${profile.full_name}. You can now log in.`,
      );
    } catch (error) {
      updateStatus(
        status,
        "error",
        error instanceof TypeError
          ? "Unable to reach the support service. Check the API connection and try again."
          : error.message,
      );
    } finally {
      setFormBusy(form, false);
    }
  });
}

function initializeChat() {
  const form = document.querySelector("[data-chat-form]");
  if (!form) return;

  const messageInput = form.elements.namedItem("message");
  const sendButton = form.querySelector('button[type="submit"]');
  const statusText = document.querySelector("[data-chat-status]");
  const statusDot = document.querySelector("[data-chat-status-dot]");
  const errorStatus = document.querySelector("[data-chat-error]");
  const emptyState = document.querySelector("[data-chat-empty]");
  const emptyDescription = document.querySelector("[data-chat-empty-description]");
  const loginLink = document.querySelector("[data-chat-login]");
  const messageList = document.querySelector("[data-chat-messages]");
  let retryButton;
  let retryCount = 0;

  const setChatEnabled = (enabled) => {
    messageInput.disabled = !enabled;
    sendButton.disabled = !enabled;
    messageInput.placeholder = enabled
      ? "Write your message…"
      : "Sign in to send a message";
    if (loginLink) loginLink.hidden = enabled;
    if (statusText) statusText.textContent = enabled ? "Customer session active" : "Sign in required";
    if (statusDot) statusDot.dataset.state = enabled ? "ready" : "offline";
  };

  const appendMessage = (role, content) => {
    const item = document.createElement("li");
    item.className = "chat-message";
    item.dataset.role = role;
    item.textContent = content;
    messageList.append(item);
  };

  const removeRetryButton = () => {
    if (retryButton?.retryTimer) window.clearInterval(retryButton.retryTimer);
    retryButton?.remove();
    retryButton = undefined;
  };

  const showError = (error, canRetry) => {
    updateStatus(errorStatus, "error", error.message);
    if (!canRetry) return;
    removeRetryButton();
    retryButton = document.createElement("button");
    retryButton.type = "button";
    retryButton.className = "chat-retry";
    let remaining = error.retryAfter ?? 0;
    retryButton.disabled = remaining > 0;
    retryButton.textContent = remaining ? `Retry in ${remaining}s` : "Retry once";
    if (remaining > 0) {
      retryButton.retryTimer = window.setInterval(() => {
        remaining -= 1;
        if (remaining <= 0) {
          window.clearInterval(retryButton.retryTimer);
          delete retryButton.retryTimer;
          retryButton.disabled = false;
          retryButton.textContent = "Retry once";
          return;
        }
        retryButton.textContent = `Retry in ${remaining}s`;
      }, 1000);
    }
    retryButton.addEventListener("click", () => submitMessage(true), { once: true });
    errorStatus.append(" ");
    errorStatus.append(retryButton);
  };

  const loadExistingConversation = async (token) => {
    const conversationId = window.sessionStorage.getItem("support-x-chat-conversation");
    if (!conversationId) return;
    try {
      const history = await requestApi(
        window.fetch.bind(window),
        apiBaseUrl(),
        `/api/v1/chat/${encodeURIComponent(conversationId)}`,
        { headers: { Authorization: `Bearer ${token}` } },
      );
      if (!Array.isArray(history.messages)) {
        throw new Error("Conversation history has an invalid response.");
      }
      for (const item of history.messages) {
        if (item.role === "user" || item.role === "model") {
          appendMessage(item.role, item.content);
        }
      }
      if (history.messages.length) {
        emptyState.hidden = true;
        messageList.hidden = false;
        messageList.scrollTop = messageList.scrollHeight;
      }
    } catch (error) {
      if (error.status === 401) {
        window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
        window.sessionStorage.removeItem("support-x-chat-conversation");
        setChatEnabled(false);
        updateStatus(errorStatus, "error", "Your session expired. Please log in again.");
      } else if (error.status === 404) {
        window.sessionStorage.removeItem("support-x-chat-conversation");
      } else {
        showError(error, false);
      }
    }
  };

  const token = window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
  if (!token) {
    setChatEnabled(false);
    return;
  }

  setChatEnabled(true);
  if (emptyDescription) {
    emptyDescription.textContent =
      "Messages are saved to your customer account so the assistant can follow conversation context.";
  }
  void loadExistingConversation(token);

  async function submitMessage(isRetry = false) {
    const message = messageInput.value.trim();
    if (!message || !form.checkValidity()) {
      form.reportValidity();
      return;
    }

    removeRetryButton();
    errorStatus.textContent = "";
    updateStatus(errorStatus, "loading", isRetry ? "Retrying your message…" : "Getting a support response…");
    messageInput.disabled = true;
    sendButton.disabled = true;
    sendButton.setAttribute("aria-busy", "true");
    const headers = {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    };

    try {
      const response = await requestApi(
        window.fetch.bind(window),
        apiBaseUrl(),
        "/api/v1/chat",
        {
          method: "POST",
          headers,
          body: JSON.stringify({
            message,
            conversation_id:
              window.sessionStorage.getItem("support-x-chat-conversation") || null,
          }),
          signal: AbortSignal.timeout(25_000),
        },
      );
      if (!response?.reply || !response?.conversation_id) {
        throw new Error("The support service returned an invalid response.");
      }

      window.sessionStorage.setItem("support-x-chat-conversation", response.conversation_id);
      if (emptyState) emptyState.hidden = true;
      messageList.hidden = false;
      appendMessage("user", message);
      appendMessage("model", response.reply);
      messageList.scrollTop = messageList.scrollHeight;
      messageInput.value = "";
      retryCount = 0;
      updateStatus(errorStatus, "success", "Response received.");
    } catch (error) {
      const isUnauthorized = error.status === 401;
      if (isUnauthorized) {
        window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
        window.sessionStorage.removeItem("support-x-chat-conversation");
        setChatEnabled(false);
      }
      const isRetryable =
        !isUnauthorized &&
        retryCount === 0 &&
        (error.status === 503 || error.status === 504) &&
        error.retryAfter !== null;
      if (isRetryable) retryCount = 1;
      showError(error, isRetryable);
    } finally {
      if (window.sessionStorage.getItem(TOKEN_STORAGE_KEY)) {
        messageInput.disabled = false;
        sendButton.disabled = false;
      }
      sendButton.removeAttribute("aria-busy");
      if (isRetry) retryCount = 1;
      if (!errorStatus.textContent || errorStatus.dataset.state === "success") {
        removeRetryButton();
      }
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    retryCount = 0;
    void submitMessage();
  });
}

function initializePage() {
  initializeNavigation();
  initializeApiStatus();
  initializePreviewForms();
  initializeAccountSession();
  initializeRegistration();
  initializeChat();
  document.querySelectorAll("[data-current-year]").forEach((element) => {
    element.textContent = String(new Date().getFullYear());
  });
}

if (typeof document !== "undefined") {
  initializePage();
}
