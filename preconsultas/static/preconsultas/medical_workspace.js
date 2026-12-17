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
      panel.classList.toggle("inactive", panel.dataset.panel !== section);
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
  for (const btn of split.querySelectorAll("[data-source]")) btn.onclick = () => {
    const source = btn.closest(".visit").querySelector(".source");
    source.open = !source.open;
  };
})();
