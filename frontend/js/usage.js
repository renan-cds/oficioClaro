/**
 * Telemetria leve de uso (busca, PDF, feedback) → /api/usage/events.
 * Nome do tester padronizado: "TESTE OficioClaro" (is_test=1 no servidor).
 */
(function () {
  const CLIENT_KEY = "oficio_claro_feedback_cid";
  const NAME_KEY = "oficio_claro_display_name";
  const TESTER_FLAG = "oficio_claro_is_tester";
  const TESTER_NAME = "TESTE OficioClaro";
  const queue = [];
  let flushTimer = null;

  function uuid() {
    if (window.crypto?.randomUUID) return window.crypto.randomUUID().replaceAll("-", "");
    return `c${Date.now().toString(16)}${Math.random().toString(16).slice(2, 10)}`;
  }

  function getClientId() {
    try {
      let id = localStorage.getItem(CLIENT_KEY);
      if (!id || id.length < 8) {
        id = uuid();
        localStorage.setItem(CLIENT_KEY, id);
      }
      return id;
    } catch {
      return uuid();
    }
  }

  function getDisplayName() {
    try {
      return (localStorage.getItem(NAME_KEY) || "").trim();
    } catch {
      return "";
    }
  }

  function setDisplayName(name) {
    const cleaned = String(name || "").trim().slice(0, 80);
    try {
      if (cleaned) localStorage.setItem(NAME_KEY, cleaned);
      else localStorage.removeItem(NAME_KEY);
    } catch {
      /* ignore */
    }
    try {
      document.dispatchEvent(
        new CustomEvent("oficio:namechange", { detail: { name: cleaned } })
      );
    } catch {
      /* ignore */
    }
    return cleaned;
  }

  function syncNameInputs() {
    const value = getDisplayName();
    ["visitor-name", "visitor-name-mobile"].forEach((id) => {
      const el = document.getElementById(id);
      if (el && el.value !== value) el.value = value;
    });
  }

  function clearNameRequiredHint() {
    document.querySelectorAll("[data-visitor-identity]").forEach((box) => {
      box.classList.remove("is-missing");
      const hint = box.querySelector("[data-name-required-hint]");
      const msg = box.querySelector("[data-name-required-msg]");
      if (hint) hint.hidden = true;
      if (msg) msg.hidden = true;
    });
  }

  function showNameRequiredHint(focusEl) {
    document.querySelectorAll("[data-visitor-identity]").forEach((box) => {
      box.classList.add("is-missing");
      const hint = box.querySelector("[data-name-required-hint]");
      const msg = box.querySelector("[data-name-required-msg]");
      if (hint) hint.hidden = false;
      if (msg) msg.hidden = false;
    });
    if (focusEl) {
      focusEl.focus();
      focusEl.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }

  function resolveLiveName(layout) {
    const mobile = document.getElementById("visitor-name-mobile");
    const desktop = document.getElementById("visitor-name");
    const narrow = document.querySelector(".app-narrow");
    const useMobile =
      layout === "mobile" ||
      (narrow && getComputedStyle(narrow).display !== "none");
    const el = useMobile && mobile ? mobile : desktop || mobile;
    const live = String(el?.value || getDisplayName() || "").trim();
    return { name: live, input: el };
  }

  /** Persiste o nome se válido; se vazio, mostra aviso e bloqueia a busca. */
  function requireNameForSearch(layout) {
    const { name, input } = resolveLiveName(layout);
    if (name.length >= 2) {
      setDisplayName(name);
      syncNameInputs();
      clearNameRequiredHint();
      return true;
    }
    showNameRequiredHint(input);
    return false;
  }

  function bindNameInputs() {
    ["visitor-name", "visitor-name-mobile"].forEach((id) => {
      const el = document.getElementById(id);
      if (!el || el.dataset.boundName === "1") return;
      el.dataset.boundName = "1";
      const mirrorRaw = () => {
        const raw = el.value;
        ["visitor-name", "visitor-name-mobile"].forEach((otherId) => {
          const other = document.getElementById(otherId);
          if (other && other !== el && other.value !== raw) other.value = raw;
        });
        if (String(raw || "").trim().length >= 2) clearNameRequiredHint();
      };
      const persist = () => {
        setDisplayName(el.value);
        syncNameInputs();
        if (getDisplayName().length >= 2) clearNameRequiredHint();
      };
      el.addEventListener("input", mirrorRaw);
      el.addEventListener("change", persist);
      el.addEventListener("blur", persist);
    });
    syncNameInputs();
  }

  function isTester() {
    try {
      if (localStorage.getItem(TESTER_FLAG) === "1") return true;
    } catch {
      /* ignore */
    }
    const params = new URLSearchParams(window.location.search);
    if (params.get("tester") === "1") {
      try {
        localStorage.setItem(TESTER_FLAG, "1");
        if (!getDisplayName()) setDisplayName(TESTER_NAME);
      } catch {
        /* ignore */
      }
      return true;
    }
    return getDisplayName().toLowerCase() === TESTER_NAME.toLowerCase();
  }

  function enqueue(eventType, payload) {
    if (window.OficioClaroSearch?.preferStaticMode?.()) return;
    queue.push({
      event_type: eventType,
      payload: payload || {},
      path: window.location.pathname || "/",
    });
    if (!flushTimer) {
      flushTimer = setTimeout(flush, 600);
    }
    if (queue.length >= 8) flush();
  }

  async function flush() {
    if (flushTimer) {
      clearTimeout(flushTimer);
      flushTimer = null;
    }
    if (!queue.length) return;
    const batch = queue.splice(0, 40);
    const body = {
      client_id: getClientId(),
      display_name: getDisplayName() || null,
      is_test: isTester() || undefined,
      events: batch.map((ev) => ({
        event_type: ev.event_type,
        payload: ev.payload,
        path: ev.path,
      })),
    };
    try {
      await fetch("/api/usage/events", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        credentials: "same-origin",
        body: JSON.stringify(body),
        keepalive: true,
      });
    } catch {
      /* silencioso — não atrapalha a UI */
    }
  }

  window.OficioClaroUsage = {
    track: enqueue,
    flush,
    getClientId,
    getDisplayName,
    setDisplayName,
    syncNameInputs,
    bindNameInputs,
    requireNameForSearch,
    clearNameRequiredHint,
    showNameRequiredHint,
    isTester,
    TESTER_NAME,
  };

  function init() {
    if (window.OficioClaroSearch?.preferStaticMode?.()) return;
    isTester(); // aplica ?tester=1
    bindNameInputs();
    enqueue("session_start", {
      referrer: document.referrer || "",
      layout: document.documentElement.classList.contains("layout-app")
        ? "desktop"
        : "unknown",
    });
    window.addEventListener("pagehide", () => {
      flush();
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
