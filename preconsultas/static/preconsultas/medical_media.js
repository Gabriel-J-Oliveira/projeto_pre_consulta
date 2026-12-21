(() => {
  const template = document.querySelector("#media-turns");
  if (!template) return;
  const chat = document.querySelector(".thread");
  const files = document.querySelector('[data-evidence="documents"]');
  const viewer = document.querySelector("#media-viewer");
  const canvas = viewer.querySelector(".viewer-body");
  const link = viewer.querySelector("a");
  const make = (tag, cls, text = "") => {
    const element = document.createElement(tag);
    element.className = cls;
    element.textContent = text;
    return element;
  };
  const label = {audio:"Áudio", pdf:"PDF", image:"Imagem"};
  let activeAudio, resource;
  viewer.querySelector("button").onclick = () => viewer.close();
  viewer.onclose = () => {
    if (viewer.open) return;
    canvas.replaceChildren();
    if (resource) URL.revokeObjectURL(resource);
    resource = null;
    link.removeAttribute("href");
  };

  async function load(url, kind) {
    const response = await fetch(url, {mode:"same-origin", redirect:"error", cache:"no-store"});
    const blob = await response.blob();
    const formats = {pdf:["application/pdf"], image:["image/jpeg","image/png","image/webp"],
                     audio:["audio/ogg","audio/opus","audio/webm","audio/mpeg","audio/mp4","audio/wav"]};
    if (!response.ok || !blob.size || !formats[kind].includes(blob.type.split(";")[0])) throw Error();
    return blob;
  }

  function preview(blob, kind, name) {
    activeAudio?.pause();
    viewer.querySelector("strong").textContent = name;
    resource = URL.createObjectURL(blob);
    link.href = resource;
    link.download = name;
    const el = make(kind === "image" ? "img" : "iframe", "original");
    el.title = name;
    if (kind === "image") {
      el.alt = name;
      el.onclick = () => el.classList.toggle("zoom");
    } else if (!navigator.pdfViewerEnabled) {
      canvas.textContent = "Para ler o PDF neste navegador, baixe o original.";
      viewer.showModal();
      return;
    }
    el.src = resource;
    canvas.replaceChildren(el);
    viewer.showModal();
  }

  function voice(url) {
    const row = make("div", "voice");
    const audio = new Audio(url);
    const play = make("button", "listen");
    const seek = make("input", "seek");
    const clock = make("span", "duration", "–:––");
    const speed = make("button", "rate", "1×");
    const stamp = n => Math.floor(n / 60) + ":" + String(Math.floor(n % 60)).padStart(2, "0");
    seek.type = "range";
    seek.min = seek.value = 0;
    seek.step = 0.01;
    seek.disabled = true;
    seek.setAttribute("aria-label", "Posição do áudio");
    speed.setAttribute("aria-label", "Velocidade de reprodução");
    function update() {
      row.classList.toggle("playing", !audio.paused);
      play.setAttribute("aria-label", audio.paused ? "Reproduzir áudio" : "Pausar áudio");
      if (!Number.isFinite(audio.duration) || !audio.duration) return;
      seek.disabled = false;
      seek.max = audio.duration;
      seek.value = audio.currentTime;
      seek.style.setProperty("--played", 100 * audio.currentTime / audio.duration + "%");
      clock.textContent = stamp(audio.currentTime) + " / " + stamp(audio.duration);
      seek.setAttribute("aria-valuetext", clock.textContent);
    }
    const fail = () => row.replaceChildren(make("small", "media-error", "Não foi possível reproduzir o áudio."));
    play.onclick = () => {
      if (!audio.paused) return audio.pause();
      activeAudio?.pause();
      activeAudio = audio;
      audio.play().catch(fail);
    };
    audio.onerror = fail;
    audio.onplay = audio.onpause = audio.ontimeupdate = audio.ondurationchange = update;
    seek.oninput = () => audio.currentTime = Number(seek.value);
    speed.onclick = () => {
      audio.playbackRate = audio.playbackRate >= 2 ? 1 : audio.playbackRate + 0.5;
      speed.textContent = String(audio.playbackRate).replace(".", ",") + "×";
    };
    update();
    row.append(play, seek, clock, speed);
    return row;
  }

  function attach(slot, url, kind, name) {
    if (!url || new URL(url, location.href).origin !== location.origin || !/^https?:$/.test(new URL(url, location.href).protocol)) {
      slot.textContent = name + " · Original indisponível";
      return;
    }
    const state = make("span", "file-state", "Carregando…");
    state.setAttribute("role", "status");
    const download = make("a", "link", "Baixar original");
    download.href = url;
    download.download = name;
    slot.append(state, download);
    async function start() {
      state.textContent = "Carregando…";
      try {
        const blob = await load(url, kind);
        download.href = URL.createObjectURL(blob);
        if (kind === "audio") return state.replaceChildren(voice(download.href));
        const open = make("button", "file-open " + kind);
        open.setAttribute("aria-label", "Abrir " + name);
        if (kind === "image") {
          const img = make("img", "thumb");
          img.alt = name;
          img.src = download.href;
          await img.decode();
          open.append(img);
        } else {
          open.append(make("b", "pdf-icon", "PDF"), make("strong", "", name));
        }
        open.append(make("span", "enlarge", "↗"));
        open.onclick = () => preview(blob, kind, name);
        state.replaceChildren(open);
      } catch {
        const retry = make("button", "link", "Tentar novamente");
        retry.onclick = start;
        state.replaceChildren("Falha ao abrir. ", retry);
      }
    }
    const observer = new IntersectionObserver(entries => {
      if (!entries.some(entry => entry.isIntersecting)) return;
      observer.disconnect();
      start();
    });
    observer.observe(slot);
  }

  for (const doc of files.querySelectorAll("[data-mime]")) {
    const kind = doc.dataset.mime === "application/pdf" ? "pdf" : doc.dataset.mime.startsWith("image/") ? "image" : "";
    if (!kind) continue;
    const slot = make("div", "file-slot");
    const a = doc.querySelector("a");
    a.replaceWith(slot);
    doc.querySelector(".line").classList.add("file-stack");
    attach(slot, a.href, kind, doc.querySelector("strong").textContent);
  }
  const turns = [...template.content.children].sort((a,b) => a.dataset.sort - b.dataset.sort);
  if (!turns.length) return;
  files.querySelector("h2").textContent = "Arquivos enviados";
  chat.querySelector("[data-empty-thread]")?.remove();
  files.querySelector("[data-empty-files]")?.remove();
  const total = files.querySelectorAll(".document").length + turns.length;
  document.querySelectorAll('[data-view="documents"] span,[data-section="documents"] span,#documents-title + span,.evidence .line .badge.gray').forEach(el => el.textContent = total);
  for (const turn of turns) {
    const {kind, file, at} = turn.dataset;
    const name = turn.dataset.name || label[kind] || "Anexo";
    const slot = turn.querySelector(".file-slot");
    if (slot) attach(slot, file, kind, name);
    const next = [...chat.querySelectorAll("[data-sort]")].find(el => +el.dataset.sort > +turn.dataset.sort);
    chat.insertBefore(turn, next || chat.querySelector(".flow-events"));
    const jump = make("button", "file-jump");
    jump.append(make("strong", "", name), make("small", "", turn.querySelector("time").textContent + "   ↗"));
    jump.onclick = () => {
      document.querySelector('[data-view="chat"]').click();
      turn.focus({preventScroll:true});
      turn.scrollIntoView({block:"center"});
    };
    if (!slot) jump.querySelector("strong").append(make("small", "pending-label", turn.querySelector("small").textContent));
    files.append(jump);
    if (!at) continue;
    for (const btn of document.querySelectorAll("[data-origin]")) {
      if (btn.dataset.origin !== at) continue;
      const source = btn.parentElement.querySelector(".source");
      if (source.querySelector("p").textContent !== turn.querySelector("[data-quote]").textContent) continue;
      const origin = kind === "audio" ? "Relato em áudio" : "Documento · " + label[kind];
      btn.textContent = (kind === "audio" ? "Áudio" : label[kind]) + " ↗";
      btn.title = "Ver origem · " + origin;
      source.querySelector("summary").textContent = origin;
      source.querySelector("small").textContent = turn.querySelector("time").textContent;
    }
  }
})();
