(() => {
  const page = document.body;
  const endpoint = page.dataset.statusUrl;
  const initialVersion = page.dataset.currentVersion;
  const label = document.querySelector("[data-live-label]");
  let checking = false;
  document.querySelector("[data-refresh-page]")?.addEventListener("click", () => window.location.reload());
  document.querySelector("[data-print-workspace]")?.addEventListener("click", () => window.print());
  document.querySelector("[data-rail-search]")?.addEventListener("input", (event) => {
    const query = event.currentTarget.value.toLocaleLowerCase("pt-BR");
    document.querySelectorAll("[data-rail-name]").forEach((row) => {
      row.hidden = !row.dataset.railName.includes(query);
    });
  });

  async function refreshStatus() {
    if (checking || document.visibilityState !== "visible" || !endpoint) return;
    checking = true;
    try {
      const response = await fetch(endpoint, {
        credentials: "same-origin",
        cache: "no-store",
        headers: { Accept: "application/json" },
      });
      if (!response.ok) return;
      const status = await response.json();
      const version = String(status.version ?? status.revision ?? "0");
      if (version !== initialVersion) {
        if (document.querySelector("dialog[open], .voice.playing")) {
          label.textContent = "Novas informações disponíveis";
          return;
        }
        if (label) label.textContent = "Novas informações recebidas — atualizando a consulta";
        const notice = document.getElementById("live-update");
        if (notice) notice.dataset.updated = "true";
        window.setTimeout(() => window.location.reload(), 700);
      }
    } catch {
      if (label) label.textContent = "Atualização automática indisponível; use Atualizar página";
    } finally {
      checking = false;
    }
  }

  window.setInterval(refreshStatus, 15000);
  document.addEventListener("visibilitychange", refreshStatus);
})();
(() => {
  const tabs = document.querySelector(".workspace-tabs");
  if (!tabs) return;
  function activate() {
    const section = Array.from(tabs.children).find(el => el.dataset.section === location.hash.slice(1))?.dataset.section || "overview";
    for (const tab of tabs.children) {
      tab.classList.toggle("on", tab.dataset.section === section);
      tab.setAttribute("aria-pressed", String(tab.dataset.section === section));
    }
    for (const panel of document.querySelectorAll("[data-panel]")) {
      panel.classList.toggle("inactive", panel.dataset.panel !== (section === "documents" ? "overview" : section));
    }
  }
  for (const button of document.querySelectorAll("[data-section]")) {
    button.addEventListener("click", () => {
      location.hash = button.dataset.section;
      if (!tabs.contains(button)) tabs.scrollIntoView({block:"start"});
    });
  }
  window.addEventListener("hashchange", activate);
  activate();
})();
(() => {
  const split = document.querySelector(".workspace .split");
  if (!split) return;
  for (const btn of split.querySelectorAll("[data-toggle-view]")) {
    btn.onclick = () => {
      btn.setAttribute("aria-pressed", String(split.classList.toggle(btn.dataset.toggleView)));
    };
  }
  const all = split.querySelector("[data-all-sources]");
  const sources = [...split.querySelectorAll(".motive details, .source")];
  all.hidden = !sources.length;
  all.onclick = () => {
    const open = sources.some(el => !el.open);
    sources.forEach(el => el.open = open);
  };
  for (const el of sources) el.ontoggle = () => {
    all.textContent = sources.every(item => item.open) ? "Ocultar fontes" : "Ver fontes";
  };
  const evidence = split.querySelector(".evidence");
  const back = evidence.querySelector("[data-return]");
  let previous;
  function show(view, navigate = false) {
    split.classList.remove("focus");
    split.querySelector('[data-toggle-view="focus"]').setAttribute("aria-pressed", "false");
    for (const button of evidence.querySelectorAll("[data-view]")) {
      const selected = button.dataset.view === view;
      button.classList.toggle("on", selected);
      button.setAttribute("aria-pressed", String(selected));
    }
    for (const panel of evidence.querySelectorAll("[data-evidence]")) {
      panel.hidden = panel.dataset.evidence !== view;
    }
    if (navigate) evidence.scrollIntoView({block:"nearest"});
  }
  for (const button of evidence.querySelectorAll("[data-view]")) {
    button.onclick = () => show(button.dataset.view);
  }
  function syncPanel() {
    show(location.hash === "#documents" ? "documents" : "chat", location.hash === "#documents");
    back.hidden = true;
  }
  syncPanel();
  window.addEventListener("hashchange", syncPanel);
  split.querySelectorAll("[data-stage]").forEach(button => {
    button.onclick = () => {
      location.hash = "interview";
      const stage = document.getElementById("stage-" + button.dataset.stage);
      stage.open = true;
      requestAnimationFrame(() => stage.querySelector("summary").focus());
    };
  });
  back.onclick = () => {
    previous.focus();
    previous.scrollIntoView({block:"center"});
    back.hidden = true;
  };
  document.querySelector('[data-section="documents"]').addEventListener("click", () => show("documents", true));
  const assisted = new Set([...split.querySelectorAll("[data-assisted]")].map(el => el.dataset.assisted));
  const messages = [...evidence.querySelectorAll(".bubble.patient")];
  for (const button of split.querySelectorAll("[data-origin]")) {
    const source = button.parentElement.querySelector(".source");
    const matches = messages.filter(message => button.dataset.origin &&
      message.dataset.at === button.dataset.origin &&
      (message.querySelector("[data-quote]") || message.querySelector("p"))?.textContent === source.querySelector("p").textContent);
    if (matches.length === 1 && assisted.has(button.dataset.origin)) {
      const badge = document.createElement("span");
      badge.className = "badge forest";
      badge.textContent = "Estruturado com IA";
      source.before(badge);
    }
    button.onclick = () => {
      if (matches.length !== 1) {
        source.open = true;
        source.scrollIntoView({block:"center"});
        return;
      }
      previous = button;
      show("chat", true);
      back.hidden = false;
      const message = matches[0];
      const transcript = message.querySelector("details[data-extract]");
      if (transcript) transcript.open = true;
      const thread = message.parentElement;
      thread.scrollTop += message.getBoundingClientRect().top - thread.getBoundingClientRect().top -
        Math.max(0, (thread.clientHeight - message.offsetHeight) / 2);
      message.focus({preventScroll:true});
      evidence.querySelector(".highlight")?.classList.remove("highlight");
      message.classList.add("highlight");
    };
  }
})();
