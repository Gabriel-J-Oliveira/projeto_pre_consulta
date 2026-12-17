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
