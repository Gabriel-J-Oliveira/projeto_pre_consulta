const fs = require("node:fs");
const path = require("node:path");
const { launchBrowser } = require("./smoke_browser.cjs");

async function prototypeFrame(page, key) {
  await page.waitForFunction(target => Array.from(document.querySelectorAll("iframe")).some(frame => {
    try {
      return frame.contentWindow.location.pathname === `/demo/prototipo/${target}/`
        && frame.contentDocument?.readyState === "complete";
    } catch { return false; }
  }), key);
  const frame = page.frames().find(candidate => {
    try { return new URL(candidate.url()).pathname === `/demo/prototipo/${key}/`; }
    catch { return false; }
  });
  if (!frame) {
    const paths = page.frames().map(item => { try { return new URL(item.url()).pathname; } catch { return "about:blank"; } });
    const markup = await page.locator(`#frame-${key}`).evaluate(element => element.innerHTML);
    throw new Error(`A tela ${key} não carregou no frame. Frames atuais: ${paths.join(", ")}; painel=${markup.slice(0, 400)}`);
  }
  return frame;
}

async function main() {
  const base = process.env.SMOKE_BASE_URL;
  const username = process.env.SMOKE_USERNAME;
  const password = process.env.SMOKE_PASSWORD;
  const output = process.env.SMOKE_OUTPUT_DIR;
  if (![base, username, password, output].every(Boolean)) {
    throw new Error("Configure as variáveis obrigatórias do smoke Aurora.");
  }
  fs.mkdirSync(output, { recursive: true });
  const browser = await launchBrowser();
  const errors = [];
  const failedResponses = [];
  const externalRequests = [];
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1018 }, deviceScaleFactor: 1 });
    const page = await context.newPage();
    page.on("pageerror", error => errors.push(error.message));
    page.on("console", message => {
      if (message.type() === "error") errors.push(message.text());
    });
    page.on("request", request => {
      try {
        const url = new URL(request.url());
        if (["http:", "https:"].includes(url.protocol) && url.origin !== new URL(base).origin) {
          externalRequests.push(url.origin);
        }
      } catch { /* browser-internal/data URLs are not network dependencies */ }
    });
    page.on("requestfailed", request => failedResponses.push(`${request.method()} ${new URL(request.url()).pathname}`));
    page.on("response", response => {
      if (response.status() >= 400) failedResponses.push(`${response.status()} ${new URL(response.url()).pathname}`);
      if (new URL(response.url()).pathname.startsWith("/demo/prototipo/")) {
        console.log(`prototype HTTP ${response.status()} ${new URL(response.url()).pathname}`);
      }
    });
    await page.goto(new URL("/accounts/login/", base).href, { waitUntil: "networkidle" });
    await page.locator('input[name="username"]').fill(username);
    await page.locator('input[name="password"]').fill(password);
    await page.getByRole("button", { name: "Entrar" }).click();
    await page.waitForURL(url => !url.pathname.startsWith("/accounts/login/"));

    await page.goto(new URL("/demo/", base).href, { waitUntil: "networkidle" });
    await page.getByRole("heading", { name: "Entrevista real · somente leitura" }).waitFor();
    const liveCard = await page.locator(".live").innerText();
    if (!liveCard.includes("Etapa P1")) throw new Error("Projeção real fictícia não mostrou a etapa esperada.");

    const tabs = [
      ["recepcao", "Central da Recepção"],
      ["agendamentos", "Novo Agendamento"],
      ["pacientes", "Gestão de Pacientes"],
      ["acompanhamento", "Acompanhamento Operacional"],
      ["agenda-medica", "Dashboard Médico"],
      ["workspace-medico", "Workspace Médico"],
    ];
    for (const [key, label] of tabs) {
      const tab = page.getByRole("tab", { name: label });
      await tab.click();
      let frame;
      try { frame = await prototypeFrame(page, key); }
      catch (error) { throw new Error(`${error.message}; pageerrors=${errors.join(" | ")}`); }
      const text = await frame.locator("body").innerText();
      if (text.trim().length < 20) throw new Error(`A tela ${key} está vazia.`);
      if (key === "recepcao") {
        await page.locator("#frame-recepcao iframe").screenshot({ path: path.join(output, "aurora-original-recepcao-served-desktop.png"), animations: "disabled" });
      }
    }
    await page.getByRole("tab", { name: "Central da Recepção" }).click();
    const desktopPrototypeWidth = await page.locator("#frame-recepcao iframe").evaluate(frame => frame.contentWindow.innerWidth);
    await page.screenshot({ path: path.join(output, "aurora-demo-hub-desktop.png"), fullPage: true, animations: "disabled" });

    const originalPage = await context.newPage();
    originalPage.on("pageerror", error => errors.push(error.message));
    originalPage.on("console", message => {
      if (message.type() === "error") errors.push(message.text());
    });
    originalPage.on("request", request => {
      try {
        const url = new URL(request.url());
        if (["http:", "https:"].includes(url.protocol) && url.origin !== new URL(base).origin) {
          externalRequests.push(url.origin);
        }
      } catch { /* browser-internal/data URLs are not network dependencies */ }
    });
    originalPage.on("requestfailed", request => failedResponses.push(`${request.method()} ${new URL(request.url()).pathname}`));
    originalPage.on("response", response => {
      if (response.status() >= 400) failedResponses.push(`${response.status()} ${new URL(response.url()).pathname}`);
    });
    await originalPage.setViewportSize({ width: desktopPrototypeWidth, height: 850 });
    await originalPage.goto(new URL("/demo/prototipo/recepcao/", base).href, { waitUntil: "networkidle" });
    await originalPage.screenshot({ path: path.join(output, "aurora-original-recepcao-desktop.png"), animations: "disabled" });
    await originalPage.goto(new URL("/demo/prototipo/workspace-medico/", base).href, { waitUntil: "networkidle" });
    await originalPage.screenshot({ path: path.join(output, "aurora-original-workspace-desktop.png"), animations: "disabled" });
    await page.getByRole("tab", { name: "Workspace Médico" }).click();
    await prototypeFrame(page, "workspace-medico");
    await page.locator("#frame-workspace-medico iframe").screenshot({ path: path.join(output, "aurora-original-workspace-served-desktop.png"), animations: "disabled" });

    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(new URL("/demo/", base).href, { waitUntil: "networkidle" });
    await prototypeFrame(page, "recepcao");
    await page.locator("#frame-recepcao iframe").screenshot({ path: path.join(output, "aurora-original-recepcao-served-mobile.png"), animations: "disabled" });
    await page.screenshot({ path: path.join(output, "aurora-demo-hub-mobile.png"), fullPage: true, animations: "disabled" });

    const mobilePrototypeWidth = await page.locator("#frame-recepcao iframe").evaluate(frame => frame.contentWindow.innerWidth);
    await originalPage.setViewportSize({ width: mobilePrototypeWidth, height: 618 });
    await originalPage.goto(new URL("/demo/prototipo/recepcao/", base).href, { waitUntil: "networkidle" });
    await originalPage.screenshot({ path: path.join(output, "aurora-original-recepcao-mobile.png"), animations: "disabled" });
    await originalPage.goto(new URL("/demo/prototipo/workspace-medico/", base).href, { waitUntil: "networkidle" });
    await originalPage.screenshot({ path: path.join(output, "aurora-original-workspace-mobile.png"), animations: "disabled" });
    await page.getByRole("tab", { name: "Workspace Médico" }).click();
    await prototypeFrame(page, "workspace-medico");
    await page.locator("#frame-workspace-medico iframe").screenshot({ path: path.join(output, "aurora-original-workspace-served-mobile.png"), animations: "disabled" });
    if (errors.length) throw new Error(`Erros no console: ${errors.join(" | ")}`);
    if (failedResponses.length) throw new Error(`Falhas HTTP/rede: ${failedResponses.join(" | ")}`);
    if (externalRequests.length) throw new Error(`Dependências externas inesperadas: ${[...new Set(externalRequests)].join(" | ")}`);
    console.log("Smoke Aurora original: login, entrevista isolada, seis páginas, desktop/mobile, sem erros, falhas de rede ou dependências externas.");
    await context.close();
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error.message); process.exitCode = 1; });
