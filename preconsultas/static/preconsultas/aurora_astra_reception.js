(() => {
  "use strict";
  const root = document.querySelector("#aurora-live");
  if (!root) return;
  const api = root.dataset.api,
    csrf =
      document.querySelector("#csrf-source input[name=csrfmiddlewaretoken]")
        ?.value || "";
  const $ = (s, p = document) => p.querySelector(s),
    esc = (s) =>
      String(s ?? "").replace(
        /[&<>"']/g,
        (c) =>
          ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;",
          })[c],
      );
  const icons = {
    edit: '<path d="M3 21l5-1L21 7l-4-4L4 16z"/>',
    "sliders-horizontal":
      '<path d="M3 6h18M3 12h18M3 18h18M8 3v6m8 0v6m-8 0v6"/>',
    calendar:
      '<rect x="3" y="4" width="18" height="17" rx="2"/><path d="M8 2v4m8-4v4M3 9h18"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    building:
      '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 7h2m4 0h2M8 11h2m4 0h2M8 15h2m4 0h2"/>',
    phone:
      '<path d="M5 3h4l2 5-3 2a14 14 0 0 0 6 6l2-3 5 2v4c0 1-1 2-2 2C10 21 3 14 3 5c0-1 1-2 2-2z"/>',
    file: '<path d="M6 2h8l5 5v15H6zM14 2v6h5M9 13h7m-7 4h7"/>',
    shield:
      '<path d="M12 2 20 5v6c0 5-3 8-8 11-5-3-8-6-8-11V5z"/><path d="m9 12 2 2 4-4"/>',
    flag: '<path d="M5 21V4m0 1c7-5 9 4 15 0v10c-6 4-8-5-15 0"/>',
    more: '<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
    check: '<path d="m5 12 4 4L19 6"/>',
    alert: '<circle cx="12" cy="12" r="9"/><path d="M12 7v6m0 4h.01"/>',
    chev: '<path d="m9 18 6-6-6-6"/>',
    x: '<path d="m6 6 12 12M18 6 6 18"/>',
    plus: '<path d="M12 5v14m-7-7h14"/>',
    edit: '<path d="m4 16-.7 4.7L8 20l11-11-4-4zM13 6l4 4"/>',
    heart:
      '<path d="M20 8c0 5-8 11-8 11S4 13 4 8a4 4 0 0 1 8-1 4 4 0 0 1 8 1z"/>',
  };
  const I = (n) =>
    `<svg viewBox="0 0 24 24" aria-hidden="true">${icons[n] || icons.check}</svg>`;
  const B = (a, label, icon = "") =>
    `<button type="button" class="${a === "invite" ? "primary" : "outline"}" data-live-action="${a}">${icon ? I(icon) : ""}${label}</button>`;
  const dialog = $("dialog"),
    main = $("main"),
    queue = $(".queue"),
    schedule = $("#schedule"),
    aside = $("aside");
  const state = {
    ref: { clinics: [], doctors: [] },
    items: [],
    patients: [],
    view: "central",
    period: "today",
    date: new Date(),
    query: "",
    clinic: "",
    doctor: "",
    status: "",
    metric: "",
    priorityOnly: false,
    selected: null,
    wide: false,
    loading: true,
    error: "",
    dir: { q: "", patient: null, clinic: "" },
  };
  const today = () => {
      const d = new Date();
      d.setHours(0, 0, 0, 0);
      return d;
    },
    iso = (d) =>
      `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const escDate = (s) =>
    new Date(`${s}T12:00:00`).toLocaleDateString("pt-BR", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
    });
  const timeNow = () =>
    new Date().toLocaleTimeString("pt-BR", {
      hour: "2-digit",
      minute: "2-digit",
    });
  const request = async (url, options = {}) => {
    const headers = {
      Accept: "application/json",
      ...(options.body
        ? { "Content-Type": "application/json", "X-CSRFToken": csrf }
        : {}),
      ...(options.headers || {}),
    };
    const response = await fetch(url, {
      credentials: "same-origin",
      headers,
      ...options,
    });
    const data = await response
      .json()
      .catch(() => ({ error: "Resposta inválida do servidor." }));
    if (!response.ok)
      throw new Error(
        data.error || data.status || `Falha (${response.status})`,
      );
    return data;
  };
  const toast = (message) => {
    const el = $("#toast");
    el.textContent = message;
    setTimeout(() => {
      if (el.textContent === message) el.textContent = "";
    }, 3200);
  };
  const clinicName = (id) =>
    state.ref.clinics.find((x) => x.id === Number(id))?.name || "—";
  const doctorName = (id) =>
    state.ref.doctors.find((x) => x.id === Number(id))?.name || "—";
  const stateIndex = (a) => {
    const s = (a.status || "").toLocaleLowerCase("pt-BR");
    if (/cancelad/.test(s)) return 8;
    if (/recusad/.test(s)) return 9;
    if (/concluíd/.test(s)) return 4;
    if (/falha|conferir resultado|incerto/.test(s)) return 5;
    if (
      /em coleta|em andamento|em acompanhamento|pausada|aguardando confirmação/.test(
        s,
      )
    )
      return 3;
    if (/aguardando|na fila|enviando/.test(s)) return 2;
    return 1;
  };
  const palette = [
    "#deeee4 #18654e",
    "#efede5 #705f49",
    "#fcf0d9 #976019",
    "#e5edfc #365eab",
    "#dcf1e6 #167552",
    "#fbe7e1 #b13e31",
    "#f4e7f6 #835297",
  ];
  const tint = (i) => {
    const p = palette[i % palette.length].split(" ");
    return `style="--bg:${p[0]};--ink:${p[1]}"`;
  };
  const badge = (a) => {
    const i = stateIndex(a);
    return `<span class="badge" ${tint(i)}><i class="dot"></i>${esc(a.status)}</span>`;
  };
  const initials = (s) =>
    String(s || "?")
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((x) => x[0] || "")
      .join("")
      .toUpperCase();
  const scoped = (a) =>
    !a.appointment_cancelled &&
    (!state.clinic || String(a.clinic_id) === state.clinic) &&
    (!state.doctor || String(a.doctor_id) === state.doctor);
  const late = (a) =>
    new Date(a.scheduled_for) < new Date() &&
    ![4, 8, 9].includes(stateIndex(a));
  const metrics = [
    "all",
    "pending",
    "waiting",
    "running",
    "done",
    "failed",
    "late",
  ];
  function filtered(counting = false) {
    const q = state.query.trim().toLocaleLowerCase("pt-BR");
    return state.items.filter(
      (a) =>
        scoped(a) &&
        (!state.priorityOnly || a.priority) &&
        (!state.status || a.status === state.status) &&
        (!q ||
          [a.patient, a.clinic, a.doctor, a.phone].some((v) =>
            String(v).toLocaleLowerCase("pt-BR").includes(q),
          )) &&
        (state.period === "today"
          ? a.date === iso(today())
          : state.period === "upcoming"
            ? new Date(a.scheduled_for) >= new Date()
            : late(a)) &&
        (counting ||
          !state.metric ||
          (state.metric === "late"
            ? late(a)
            : metrics[stateIndex(a)] === state.metric)),
    );
  }
  const pick = (name, options, selected, label) =>
    `<label class="pick">${I(name.includes("clinic") ? "building" : "user")}${esc(options.find((c) => String(c.id) === selected)?.name || label)}${I("chev")}<select aria-label="${label}" id="${name}"><option value="">${label}</option>${options.map((c) => `<option value="${c.id}" ${String(c.id) === selected ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select></label>`;
  const doctors = () =>
    state.ref.doctors.filter(
      (d) => !state.clinic || d.clinic_ids.includes(Number(state.clinic)),
    );
  const shift = (d, n) =>
    new Date(d.getFullYear(), d.getMonth(), d.getDate() + n, 12);
  function renderAgenda() {
    const date = state.date,
      month = state.month,
      day = iso(date),
      first = month ? new Date(date.getFullYear(), date.getMonth(), 1) : date;
    const start = shift(first, -((first.getDay() + 6) % 7));
    const days = Array.from({ length: month ? 42 : 7 }, (_, i) =>
      shift(start, i),
    );
    const items = state.items.filter(scoped),
      rows = items.filter((a) => a.date === day);
    const docs = doctors().filter(
      (d) => !state.doctor || d.id === Number(state.doctor),
    );
    const selected = rows.find((x) => x.id === state.selected) || rows[0];
    state.selected = selected?.id;
    schedule.innerHTML = `<div class="calendarbar"><button class="tiny" data-calendar="prev" aria-label="Anterior">‹</button><button class="title" data-live-action="jump"><h2>${date.toLocaleDateString("pt-BR", { month: "long", year: "numeric" })}</h2>⌄</button><button class="tiny" data-calendar="next" aria-label="Próximo">›</button><button class="outline" data-calendar="today">Hoje</button><div class="grow"></div><div class="tabs"><button data-mode="day" class="${month ? "" : "on"}">Dia</button><button data-mode="month" class="${month ? "on" : ""}">Mês</button></div><div class="launch">${$(".queue-nav .launch").innerHTML}</div></div>
 <div class="week ${month ? "month-grid" : ""}">${days
   .map((d) => {
     const count = items.filter((a) => a.date === iso(d)).length;
     return `<button class="${iso(d) === day ? "chosen" : ""} ${iso(d) === iso(today()) ? "today" : ""}" data-day="${iso(d)}"><span>${d.toLocaleDateString("pt-BR", { weekday: "short" })}</span><b>${d.getDate()}</b><small>${count ? count + " atend." : "—"}</small></button>`;
   })
   .join("")}</div>
 <div class="tools"><label class="field">${I("search")}<input type="search" id="term" placeholder="Paciente ou médico" value="${esc(state.term)}"></label>${pick("agenda-doctor", doctors(), state.doctor, "Todos os médicos")}${B("jump", "Buscar em outras datas", "calendar")}</div>
 <div class="board"><div class="matrix" style="--cols:${docs.length || 1}"><div class="doctors"><span>${I("clock")}</span>${docs.map((d, i) => `<button data-doc="${d.id}"><span class="avatar" ${tint(i)}>${esc(initials(d.name))}</span><span>${esc(d.name)}<small>${rows.filter((a) => a.doctor_id === d.id).length} atendimentos</small></span></button>`).join("")}</div>
 ${[...new Set(rows.map((a) => a.time))]
   .sort()
   .map(
     (time) =>
       `<div class="band"><time>${esc(time)}</time>${docs
         .map(
           (doc, i) =>
             `<div>${
               rows
                 .filter((a) => a.time === time && a.doctor_id === doc.id)
                 .map(
                   (a) =>
                     `<button class="appt ${a === selected ? "sel" : ""}" data-appointment="${a.id}" ${tint(i)}><b>${esc(a.patient)}</b><small>${esc(a.clinic)} · ${a.duration} min</small><small><i class="dot" ${tint(stateIndex(a))}></i>${esc(a.status)}</small></button>`,
                 )
                 .join("") ||
               `<button class="vacant" data-slot="${time}" data-physician="${doc.id}">+ Agendar</button>`
             }</div>`,
         )
         .join("")}</div>`,
   )
   .join(
     "",
   )}</div>${rows.length ? "" : '<div class="empty">Nenhum agendamento neste dia.</div>'}</div>`;
    if (selected) renderOperation(selected);
    else aside.hidden = true;
    searchBoard();
  }
  function searchBoard() {
    for (const row of schedule.querySelectorAll(".band")) {
      let match = false;
      for (const el of row.querySelectorAll(".appt")) {
        const a = state.items.find(
          (x) => x.id === Number(el.dataset.appointment),
        );
        el.hidden = !(a.patient + " " + a.doctor)
          .toLowerCase()
          .includes((state.term || "").toLowerCase());
        match ||= !el.hidden;
      }
      row.hidden = !match;
    }
  }

  const summary = () => {
    const d = iso(today()),
      active = filtered(true),
      metrics = [
        [active.length, "Atendimentos", "calendar", "all"],
        [
          active.filter((a) => stateIndex(a) === 1).length,
          "Pendentes",
          "clock",
          "pending",
        ],
        [
          active.filter((a) => stateIndex(a) === 2).length,
          "Aguardando",
          "clock",
          "waiting",
        ],
        [
          active.filter((a) => stateIndex(a) === 3).length,
          "Em andamento",
          "clock",
          "running",
        ],
        [
          active.filter((a) => stateIndex(a) === 4).length,
          "Concluídas",
          "check",
          "done",
        ],
        [
          active.filter((a) => stateIndex(a) === 5).length,
          "Com falha",
          "alert",
          "failed",
        ],
        [active.filter(late).length, "Risco de atraso", "clock", "late"],
      ];
    $(".stats").innerHTML = metrics
      .map(
        ([n, l, i, k], ix) =>
          `<button data-live-filter="${k}" class="metric ${(state.metric || "all") === k ? "on" : ""}" ${tint(ix)}><span class="ico">${I(i)}</span><span><b>${n}</b><small>${l}</small></span></button>`,
      )
      .join("");
  };
  const fillHeader = () => {
    const logo =
      '<svg viewBox="0 0 40 40" aria-hidden="true"><path d="M20 18Q5 15 11 2Q25 3 20 18Z"/><path transform="rotate(90 20 20)" d="M20 18Q5 15 11 2Q25 3 20 18Z"/><path transform="rotate(180 20 20)" d="M20 18Q5 15 11 2Q25 3 20 18Z"/><path transform="rotate(270 20 20)" d="M20 18Q5 15 11 2Q25 3 20 18Z"/></svg>Lume<span>saúde</span>';
    $("header").innerHTML =
      `<a class="brand" href="/aurora/">${logo}</a><nav class="switch" aria-label="Navegação principal"><button data-view="central" class="${state.view === "central" ? "chosen" : ""}">${I("file")}Central</button><button data-view="agenda" class="${state.view === "agenda" ? "chosen" : ""}">${I("calendar")}Agenda</button><button data-view="patients" class="${state.view === "patients" ? "chosen" : ""}">${I("user")}Pacientes</button></nav><div class="grow"></div>${pick("header-clinic", state.ref.clinics, state.clinic, "Todas as clínicas")}${root.dataset.policyUi === "true" ? '<a class="outline" href="/aurora/politica-groq/">Autorizações Groq</a>' : ""}<div class="row divider user"><div><b>${esc(root.dataset.user || "Usuário")}</b><br><small>Recepção</small></div></div><div class="avatar">${esc(initials(root.dataset.user))}</div><form method="post" action="/accounts/logout/" class="logout">${$("#csrf-source").innerHTML}<button class="outline">Sair</button></form>`;
    $(".hero h1").textContent =
      state.view === "central"
        ? "Central da recepção"
        : state.view === "agenda"
          ? "Agenda clínica"
          : "Pacientes";
    $(".date").innerHTML =
      `${I("calendar")} ${new Date().toLocaleDateString("pt-BR", { weekday: "long", day: "2-digit", month: "long" })} <span class="live"></span> ${timeNow()}`;
  };
  const renderToolbar = () => {
    const tools = $(".tools", queue);
    tools.innerHTML = `<label class="field">${I("search")}<input id="queue-query" type="search" placeholder="Buscar paciente ou telefone" value="${esc(state.query)}"></label>${pick("doctor-filter", doctors(), state.doctor, "Todos os médicos")}${B("filters", "Filtros", "sliders-horizontal")}${B("toggle-priority", "Prioridade", "flag")}`;
    const periods = $(".queue-nav .tabs");
    periods.innerHTML = ["Hoje", "Próximos", "Atrasados"]
      .map(
        (x, i) =>
          `<button data-period="${["today", "upcoming", "overdue"][i]}" class="${state.period === ["today", "upcoming", "overdue"][i] ? "on" : ""}">${x}</button>`,
      )
      .join("");
    if (!$(".queue-nav .launch"))
      $(".queue-nav").insertAdjacentHTML(
        "afterbegin",
        `<div class="launch">${B("new-appointment", "+ Novo agendamento", "plus")}${B("new-patient", "Novo paciente", "plus")}</div>`,
      );
    if (!$(".queue-nav .daylink"))
      $(".queue-nav").insertAdjacentHTML(
        "beforeend",
        B("goto-agenda", "Agenda", "calendar"),
      );
    $(".filters").innerHTML =
      state.status ||
      state.priorityOnly ||
      state.metric ||
      state.query ||
      state.doctor
        ? B("clear", "Limpar filtros")
        : "";
  };
  const renderRows = () => {
    const rows = filtered();
    $(".queue .count").textContent = rows.length;
    const selected = rows.find((x) => x.id === state.selected) || rows[0];
    state.selected = selected?.id || null;
    $("#list").innerHTML = rows.length
      ? `<div class="grid head"><span>Horário</span><span>Paciente / Médico</span><span>Pré-consulta</span><span>Pendência</span><span>Canal · Doc.</span></div>${rows.map((a, i) => `<div tabindex="0" role="button" data-appointment="${a.id}" class="grid entry ${a.id === state.selected ? "active" : ""}"><time>${esc(a.time)}${state.period !== "today" ? `<small>${escDate(a.date)}</small>` : late(a) ? "<small>Atrasado</small>" : ""}</time><div class="who"><span class="avatar" ${tint(i)}>${esc(initials(a.patient))}</span><div><b>${esc(a.patient)}</b>${a.priority ? ` <span class="priority">${I("flag")}</span>` : ""}<small>${esc(a.doctor)} · ${esc(a.clinic)}</small></div></div><div>${badge(a)}<small class="progress">${a.has_interview ? `${a.completed_stages} de ${a.total_stages} etapas · ${Number(a.progress).toLocaleString("pt-BR")}%` : ""}</small></div><div class="issue">${esc(a.has_interview ? a.document_status : "—")}</div><div class="channel"><span title="${esc(a.has_interview ? "WhatsApp vinculado" : "Não iniciado")}">${I(a.has_interview ? "phone" : "clock")}</span>${I("file")} ${I("shield")}</div><button class="tiny" data-appointment-open="${a.id}" aria-label="Abrir acompanhamento">${I("more")}</button></div>`).join("")}<div class="foot between"><small>${rows.length} de ${filtered(true).length} atendimentos</small><small>Horário da consulta ↑</small></div>`
      : '<div class="empty">' +
        I("search") +
        "<p>Nenhum atendimento encontrado.</p>" +
        B("clear", "Limpar filtros") +
        "</div>";
    if (selected && state.view === "central") renderOperation(selected);
    else if (!selected) aside.hidden = true;
  };

  const renderOperation = (a) => {
    aside.hidden = false;
    const events = a.timeline || [];
    aside.innerHTML = `<div class="op-head"><div class="between"><span class="eyebrow">${escDate(a.date)} · ${esc(a.time)} · ${a.duration} MIN</span><div class="row"><button class="text" data-live-action="expand">${document.body.classList.contains("deep") ? "Recolher" : "Expandir"} ${I("chev")}</button><button class="mobile tiny" data-live-action="close-operation">×</button></div></div><div class="row profile"><span class="avatar">${esc(initials(a.patient))}</span><div class="grow"><h2><button class="dir-name" data-live-action="profile">${esc(a.patient)} ${I("chev")}</button></h2><p>${esc(window.AuroraPhone?.display(a.phone) || a.phone)} · WhatsApp</p></div><button class="tiny ${a.priority ? "priority" : ""}" data-live-action="priority" data-id="${a.id}" title="${a.priority ? "Remover" : "Marcar"} prioridade">${I("flag")}</button></div></div><div class="op-main"><div class="op-top"><div><div class="between">${badge(a)}<span class="urg">${late(a) ? "Horário ultrapassado" : ""}</span></div><div class="info">${I("building")}${esc(a.clinic)}</div><div class="info">${I("user")}${esc(a.doctor)}</div><div class="manage">${B("reschedule", "Editar / reagendar", "edit")}${B("cancel", "Cancelar", "x")}</div></div><div class="box"><h3>${esc(a.status)}</h3><p>${a.has_interview ? `${a.completed_stages} etapas concluídas · ${a.pending_stages} pendentes` : "A pré-consulta ainda não foi iniciada."}</p></div></div><div class="quick">${a.invite_recovery_available ? B("recover", "Recuperar convite incerto", "rotate") : a.has_interview || [8, 9, 4].includes(stateIndex(a)) ? B("refresh-status", "Atualizar acompanhamento", "check") : B("invite", "Preparar convite WhatsApp", "phone")} ${B("contact", "Registrar contato", "phone")} ${B("reminder", "Registrar lembrete", "clock")}</div><div class="op-strip">${Array.from({ length: a.total_stages || 8 }, (_, i) => `<i class="${i < a.completed_stages ? "done" : i + 1 === Number((a.current_stage || "P0").replace(/\D/g, "")) ? "wait" : "future"}"></i>`).join("")}</div><div class="op-facts"><div><small>${I("phone")} Convite</small>${esc(a.invite_status || "Não enviado")}</div><div><small>${I("check")} Estado operacional</small>${esc(a.status)}</div><div><small>${I("shield")} Consentimento</small>${esc(a.consent_status || "Sem evidência")}</div><div><small>${I("file")} Documentos</small>${esc(a.document_status)}</div></div>${events.length ? `<div class="last"><div class="between"><span class="eyebrow">Última interação</span><small>${stamp(events[0].occurred_at)}</small></div><p>${esc(events[0].label)}</p></div>` : ""}<details ${state.history ? "open" : ""}><summary class="op-more">Jornada e histórico · ${events.length}</summary><div class="feed">${feed(events)}</div></details></div>`;
    $("details", aside).ontoggle = (e) => {
      if (e.target.isConnected) state.history = e.target.open;
    };
  };
  const directory = $("#directory");
  const phone = (p) => esc(window.AuroraPhone.display(p.phone));
  const stamp = (d) =>
    new Date(d).toLocaleString("pt-BR", {
      dateStyle: "short",
      timeStyle: "short",
    });
  let requestNumber = 0,
    profileNumber = 0;
  function renderPatients() {
    directory.innerHTML = `<div class="dir-hero between">${art("directory")}<div><h1>Pacientes</h1><p>Cadastro e relacionamento</p></div><button class="primary" data-live-action="new-patient">+ Novo paciente</button></div>
 <div class="dir-layout ${state.dir.read ? "read" : ""}"><div class="card dir-directory"><div class="dir-search"><div class="between"><h2>Diretório</h2>${pick("patient-clinic", state.ref.clinics, state.clinic, "Todas as clínicas")}</div>
 <label class="field">${I("search")}<input type="search" id="dirQ" placeholder="Nome ou telefone" value="${esc(state.dir.q)}"></label>
 <div class="tabs" id="dirTabs">${["Todos", "Sem consultas", "Duplicidades"].map((v, i) => `<button class="${(state.dir.filter || 0) === i ? "on" : ""}" data-dir-filter="${i}">${v}</button>`).join("")}</div></div><div class="dir-list">Carregando…</div></div><div class="dir-panel"></div></div>`;
    return listPatients();
  }
  async function listPatients() {
    const token = ++requestNumber;
    const params = new URLSearchParams({
      q: state.dir.q,
      clinic: state.clinic,
      filter: ["all", "without_appointments", "duplicates"][
        state.dir.filter || 0
      ],
    });
    const { patients } = await request(`${api}pacientes/?${params}`);
    if (token !== requestNumber || state.view !== "patients") return;
    state.patients = patients;
    $(".dir-list").innerHTML =
      `<div class="between"><small>${patients.length} cadastros</small></div>` +
      patients
        .map(
          (p, i) =>
            `<button data-patient="${p.id}"><span class="avatar" ${tint(i)}>${esc(initials(p.name))}</span><span class="grow"><b>${esc(p.name)}</b><small>${phone(p)}</small></span><span class="stamp">${p.consultation_count} consulta(s)</span></button>`,
        )
        .join("");
    if (!patients.length) {
      profileNumber++;
      state.dir.patient = null;
      $(".dir-list").insertAdjacentHTML(
        "beforeend",
        '<p class="empty">Nenhum paciente encontrado.</p>',
      );
      $(".dir-panel").innerHTML = "";
      $(".dir-layout").classList.remove("read");
      return;
    }
    await openPatient(
      patients.find((p) => p.id === state.dir.patient)?.id || patients[0].id,
    );
  }
  async function openPatient(id) {
    const token = ++profileNumber;
    const p = await request(`${api}pacientes/${id}/`);
    if (token !== profileNumber || state.view !== "patients") return;
    state.dir.patient = id;
    directory
      .querySelectorAll("[data-patient]")
      .forEach((el) =>
        el.classList.toggle("current", +el.dataset.patient === id),
      );
    const visits = p.appointments.filter(
      (a) => !state.clinic || String(a.clinic_id) === state.clinic,
    );
    const next = visits.filter(
      (a) =>
        new Date(a.scheduled_for) >= new Date() && !a.appointment_cancelled,
    );
    const last = p.activities.find((a) => a.kind === "contact_recorded");
    const row = (a) =>
      `<button class="dir-visit" data-visit="${a.id}" data-date="${a.date}" ${a.appointment_cancelled ? "disabled" : ""}><span class="dir-date"><b>${a.date.slice(8)}</b>${new Date(a.scheduled_for).toLocaleDateString("pt-BR", { month: "short" })}</span><span><strong>${esc(a.doctor)}</strong><small>${esc(a.clinic)} · ${a.time} · ${a.date.slice(0, 4)}</small></span>${a.appointment_cancelled ? "Cancelada" : badge(a)}${I("chev")}</button>`;
    $(".dir-panel").innerHTML =
      `<button class="text dir-back" data-live-action="back-list">${I("chev")} Diretório</button><div class="card dir-card"><div class="dir-id"><span class="avatar" ${tint(3)}>${esc(initials(p.name))}</span><div class="grow"><h2>${esc(p.name)}</h2><small>${I("phone")} ${phone(p)}</small></div><button class="text" data-live-action="edit-patient">${I("edit")} Editar cadastro</button></div><div class="dir-actions">${B("patient-contact", "Registrar contato", "phone")}${B("copy-phone", "Copiar telefone", "file")}<div class="grow"></div><button class="primary" data-live-action="new-appointment">+ Novo agendamento</button></div>
 <div class="dir-summary"><div><div class="eyebrow">${I("calendar")} Próxima consulta</div><h3>${next.length ? escDate(next[0].date) + " às " + next[0].time : "Sem agendamento"}</h3><small>${esc(next[0]?.doctor)}</small></div><div><div class="eyebrow">${I("phone")} Último contato</div><h3>${esc(last?.label || "Sem contato registrado")}</h3><small>${last ? stamp(last.occurred_at) : ""}</small></div></div></div>
 <div class="card dir-records"><div class="between"><h2>Histórico</h2><div class="tabs"><button data-history="visits" class="${state.dir.activities ? "" : "on"}">Consultas · ${visits.length}</button><button data-history="contacts" class="${state.dir.activities ? "on" : ""}">Atividade</button></div></div>
 ${
   state.dir.activities
     ? feed(p.activities)
     : `<div class="eyebrow">Próximas · ${next.length}</div>${next.map(row).join("")}<div class="eyebrow">Anteriores e canceladas</div>${
         visits
           .filter((a) => !next.includes(a))
           .reverse()
           .map(row)
           .join("") || "<p>Sem registros.</p>"
       }`
 }</div>`;
  }
  function art(prefix) {
    return $(".hero .land")
      .outerHTML.replaceAll("sky", prefix + "sky")
      .replaceAll("hill", prefix + "hill");
  }
  function feed(items) {
    return (
      items
        .map(
          (ev) =>
            `<div class="eventline"><div><b>${esc(ev.label)}</b><small>${esc(ev.actor)} ${esc(ev.clinic)}</small></div><time>${stamp(ev.occurred_at)}</time></div>`,
        )
        .join("") || "<p>Sem registros.</p>"
    );
  }

  function draw() {
    document.body.classList.toggle("planning", state.view === "agenda");
    document.body.classList.toggle("directory", state.view === "patients");
    main.dataset.view = state.view;
    fillHeader();
    summary();
    renderToolbar();
    queue.hidden = state.view !== "central";
    schedule.hidden = state.view !== "agenda";
    if (state.view === "agenda") renderAgenda();
    else if (state.view === "central") renderRows();
    else renderPatients().catch(showError);
  }
  let loadId = 0;
  const load = async () => {
    const cursor = state.view === "agenda" ? state.date : today();
    const start =
      state.view === "agenda"
        ? shift(new Date(cursor.getFullYear(), cursor.getMonth(), 1), -7)
        : shift(cursor, -27);
    const serial = ++loadId;
    state.loading = true;
    $("#live-state").textContent = "Atualizando dados…";
    try {
      const [ref, bookings] = await Promise.all([
        request(`${api}referencia/`),
        request(
          `${api}consultas/?start=${iso(start)}&end=${iso(shift(start, 62))}`,
        ),
      ]);
      if (serial !== loadId) return;
      state.ref = ref;
      state.items = bookings.appointments || [];
      state.error = "";
      state.loading = false;
      $("#load-error")?.remove();
      draw();
      $("#live-state").textContent = `Dados atualizados às ${timeNow()}`;
    } catch (e) {
      if (serial !== loadId) return;
      state.loading = false;
      state.error = e.message;
      $("#load-error")?.remove();
      main.insertAdjacentHTML(
        "beforebegin",
        `<section id="load-error" class="card empty" role="alert"><h2>Não foi possível carregar os dados</h2><p>${esc(e.message)}</p><button class="primary" data-live-action="retry">Tentar novamente</button></section>`,
      );
      $("#live-state").textContent = "Falha ao carregar";
    }
  };
  const showError = (e) => {
    const message = e?.message || "Falha na operação.";
    toast(message);
    const live = document.querySelector("#live-state");
    if (live) live.textContent = message;
  };
  function decorateVisit(form, existing) {
    dialog.id = "newVisit";
    const fields = $(".form-grid", form),
      patient = $("#patient-choice-label", form),
      inline = $("#new-patient-inline", form)?.parentElement;
    const submit = $("[type=submit]", form);
    dialog.insertAdjacentHTML(
      "afterbegin",
      `<div class="nv-head between"><div><div class="eyebrow">Lume Saúde / Recepção</div><h2>${$("h2", form).textContent}</h2></div><button class="outline" aria-label="Fechar" data-live-action="close-modal">×</button></div>`,
    );
    form.replaceChildren();
    form.className = "nv-grid";
    form.innerHTML = `<div class="nv-body"><div id="identity"><div class="between"><h3><span class="step">1</span>Paciente</h3></div><label class="field">${I("search")}<input type="search" placeholder="Buscar por nome ou telefone"></label><div class="nv-results"></div></div><div class="nv-section"><h3><span class="step">2</span>Atendimento</h3><div class="nv-days"></div><div id="busy"></div></div></div>
 <div class="nv-side"><div class="eyebrow">Resumo do atendimento</div><div id="receipt"></div><div><h3><span class="step">3</span>Pré-consulta</h3><p class="row">${I("phone")} WhatsApp</p><p id="invHint">Agendar não envia mensagens. Confirme o convite no acompanhamento após salvar.</p></div><div class="nv-banner"><div class="modal-error" role="alert"></div></div></div>`;
    $(".nv-banner", form).append(submit);
    fields.className = "nv-pair";
    $(".nv-days", form).before(fields);
    const identity = $("#identity", form);
    identity.append(patient);
    if (inline) identity.append(inline);
    const f = form.elements,
      search = $("[type=search]", form),
      list = $(".nv-results", form);
    if (existing) {
      f.patient_id.disabled = true;
      search.parentElement.hidden = true;
    }
    function results() {
      if (existing) return;
      const q = search.value.trim().toLowerCase();
      list.innerHTML = state.patients
        .filter((p) => (p.name + " " + p.phone).toLowerCase().includes(q))
        .slice(0, 3)
        .map(
          (p) =>
            `<button type="button" class="nv-result" data-choice="${p.id}"><span class="avatar" ${tint(0)}>${esc(initials(p.name))}</span><span>${esc(p.name)}<small>${phone(p)}</small></span>${I("chev")}</button>`,
        )
        .join("");
    }
    function preview() {
      const date = new Date(f.date.value + "T12:00:00");
      if (!f.date.value || !Number.isFinite(+date)) return;
      const selected =
        f.patient_id.disabled && !existing
          ? f.patient_name.value
          : f.patient_id.value
            ? f.patient_id.selectedOptions[0]?.textContent
            : "";
      $("#receipt", form).innerHTML =
        `<div class="ticket"><div class="ticket-top">${art("ticket")}<div class="eyebrow">${escDate(f.date.value)}</div><h2>${esc(f.time.value)} <small>· ${esc(f.duration_minutes.value)} min</small></h2></div><div class="ticket-info"><strong>${esc(selected || "Paciente a selecionar")}</strong><div class="info">${I("user")}${esc(doctorName(f.doctor_id.value))}</div><div class="info">${I("building")}${esc(clinicName(f.clinic_id.value))}</div></div></div>`;
      $(".nv-days", form).innerHTML = Array.from({ length: 7 }, (_, i) =>
        shift(date, i - date.getDay() + 1),
      )
        .map(
          (d) =>
            `<button type="button" class="${iso(d) === f.date.value ? "on" : ""}" data-pick-date="${iso(d)}"><b>${d.getDate()}</b>${d.toLocaleDateString("pt-BR", { weekday: "short" })}</button>`,
        )
        .join("");
      const times = state.items.filter(
        (a) =>
          a.date === f.date.value &&
          a.doctor_id === +f.doctor_id.value &&
          !a.appointment_cancelled &&
          a.id !== existing?.id,
      );
      $("#busy", form).textContent = times.length
        ? "Inícios já agendados · " + times.map((a) => a.time).join(" · ")
        : "O horário será validado ao salvar.";
    }
    function scope() {
      for (const op of f.doctor_id.options)
        op.disabled = op.hidden = !state.ref.doctors
          .find((d) => d.id === +op.value)
          ?.clinic_ids.includes(+f.clinic_id.value);
      if (!f.doctor_id.value || f.doctor_id.selectedOptions[0]?.disabled)
        f.doctor_id.value =
          Array.from(f.doctor_id.options).find((o) => !o.disabled)?.value || "";
      preview();
    }
    form.addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.choice) f.patient_id.value = b.dataset.choice;
      if (b.dataset.pickDate) f.date.value = b.dataset.pickDate;
      preview();
    });
    form.addEventListener("input", preview);
    form.addEventListener("change", scope);
    search.oninput = results;
    results();
    scope();
  }
  function registration(form) {
    dialog.id = "registration";
    const head = form.firstElementChild;
    head.className = "reg-head";
    head.insertAdjacentHTML(
      "afterbegin",
      art("register") + '<div class="eyebrow">Central / Pacientes</div>',
    );
    form.lastElementChild.className = "reg-foot";
    const body = document.createElement("div");
    body.className = "reg-body";
    while (head.nextElementSibling !== form.lastElementChild)
      body.append(head.nextElementSibling);
    head.after(body);
    body.insertAdjacentHTML(
      "afterbegin",
      '<div class="tabs"><button type="button" class="on">Cadastro</button><button type="button" data-live-action="find">Buscar cadastro</button></div>',
    );
    body.insertAdjacentHTML(
      "beforeend",
      "<small>Salvar o cadastro não agenda consultas nem envia mensagens.</small>",
    );
  }

  const openDialog = (title, body, submit) => {
    dialog.removeAttribute("id");
    dialog.innerHTML = `<form id="live-form"><div class="between"><h2>${title}</h2><button type="button" data-live-action="close-modal">×</button></div>${body}<div class="modal-error" role="alert"></div><div class="between"><button type="button" class="outline" data-live-action="close-modal">Cancelar</button><button type="submit" class="primary">${submit}</button></div></form>`;
    dialog.showModal();
  };
  const duplicateChoices = async (name, phone, scope) => {
    const params = new URLSearchParams({ name, phone });
    const data = await request(`${api}pacientes/duplicidades/?${params}`);
    return data.candidates || [];
  };
  const patientForm = async (patient) => {
    const clinics = state.ref.clinics
      .map(
        (c) =>
          `<option value="${c.id}" ${(Number(state.clinic) || patient?.clinics?.[0]?.id) === c.id ? "selected" : ""}>${esc(c.name)}</option>`,
      )
      .join("");
    openDialog(
      patient ? "Editar paciente" : "Novo paciente",
      `<label>Nome completo<input required name="name" value="${esc(patient?.name || "")}"></label><label>WhatsApp<input required name="phone" data-whatsapp-phone value="${esc(patient?.phone || "")}"></label><label>Clínica<select required name="clinic_id">${clinics}</select></label><div id="dupe-choice"></div>`,
      patient ? "Salvar alterações" : "Salvar paciente",
    );
    const form = $("#live-form");
    registration(form);
    const widget = window.AuroraPhone?.attach($("[data-whatsapp-phone]", form));
    form.addEventListener("input", async (e) => {
      if (e.target.name !== "name" && e.target.name !== "phone") return;
      const n = form.elements.name.value,
        ph = widget?.getValue();
      $("#dupe-choice", form).replaceChildren();
      if (n.length > 2 && ph) {
        try {
          const candidates = (await duplicateChoices(n, ph)).filter(
            (x) => x.id !== patient?.id,
          );
          if (widget.getValue() !== ph || form.elements.name.value !== n)
            return;
          $("#dupe-choice", form).innerHTML = candidates.length
            ? `<fieldset><legend>Cadastros semelhantes</legend>${candidates.map((p) => `<label><input type="radio" name="duplicate_choice" value="${p.id}" required> Reutilizar ${esc(p.name)} (${esc(window.AuroraPhone?.display(p.phone) || p.phone)})</label>`).join("")}<label><input type="radio" name="duplicate_choice" value="new" required>Criar um cadastro separado</label></fieldset>`
            : "";
        } catch (error) {
          $(".modal-error", form).textContent = error.message;
        }
      }
    });
    form.onsubmit = async (e) => {
      e.preventDefault();
      if (widget && !widget.valid()) return;
      const fd = new FormData(form),
        body = {
          id: patient?.id || null,
          name: fd.get("name"),
          phone: widget?.getValue(),
          clinic_id: fd.get("clinic_id"),
          duplicate_choice: fd.get("duplicate_choice") || "",
        };
      try {
        const saved = await request(`${api}pacientes/salvar/`, {
          method: "POST",
          body: JSON.stringify(body),
        });
        state.dir.patient = saved.patient.id;
        state.dir.read = true;
        state.dir.q = "";
        state.dir.filter = 0;
        dialog.close();
        await load();
        toast(patient ? "Cadastro atualizado." : "Paciente cadastrado.");
      } catch (error) {
        $(".modal-error", form).textContent = error.message;
      }
    };
  };
  const appointmentForm = async (existing) => {
    {
      const p = await request(`${api}pacientes/?filter=all`);
      state.patients = p.patients || [];
    }
    const doctors = state.ref.doctors;
    const clinics = state.ref.clinics;
    const selectedPatient =
      existing?.patient_id ||
      (state.view === "patients" ? state.dir.patient : null);
    const dt = existing
      ? `${existing.date}T${existing.time}`
      : `${iso(state.view === "agenda" ? state.date : today())}T09:00`;
    openDialog(
      existing ? "Reagendar consulta" : "Novo agendamento",
      `<label id="patient-choice-label">Paciente<select ${existing ? "required" : ""} name="patient_id"><option value="">Selecione paciente</option>${state.patients.map((p) => `<option value="${p.id}" ${selectedPatient === p.id ? "selected" : ""}>${esc(p.name)} · ${esc(window.AuroraPhone?.display(p.phone) || p.phone)}</option>`).join("")}</select></label>${existing ? "" : '<div><button type="button" class="outline" data-live-action="inline-patient">Cadastrar novo paciente</button><div id="new-patient-inline" hidden><label>Nome completo<input name="patient_name"></label><label>WhatsApp<input name="phone" data-whatsapp-phone></label><div id="appointment-dupes" aria-live="polite"></div></div></div>'}<div class="form-grid"><label>Clínica<select required name="clinic_id">${clinics.map((c) => `<option value="${c.id}" ${existing?.clinic_id === c.id ? "selected" : !existing && state.clinic === String(c.id) ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select></label><label>Médico<select required name="doctor_id">${doctors.map((d) => `<option value="${d.id}" ${existing?.doctor_id === d.id ? "selected" : !existing && state.doctor === String(d.id) ? "selected" : ""}>${esc(d.name)}</option>`).join("")}</select></label><label>Data<input required type="date" name="date" value="${dt.slice(0, 10)}"></label><label>Horário<input required type="time" name="time" value="${dt.slice(11, 16)}"></label><label>Duração<select name="duration_minutes">${[15, 20, 30, 40, 45, 60, 90].map((n) => `<option value="${n}" ${n === (existing?.duration || 30) ? "selected" : ""}>${n} minutos</option>`).join("")}</select></label><label>Tipo<input name="appointment_type" value="${esc(existing?.type || "Primeira consulta")}"></label></div><p>Agendar não envia convite. O envio WhatsApp exige confirmação numa ação posterior.</p>`,
      existing ? "Salvar reagendamento" : "Confirmar agendamento",
    );
    const form = $("#live-form"),
      phoneInput = $("[data-whatsapp-phone]", form),
      widget = phoneInput ? window.AuroraPhone?.attach(phoneInput) : null,
      patientSelect = form.elements.patient_id,
      newPatient = $("#new-patient-inline", form);
    let duplicateChoice = "";
    const key =
      crypto.randomUUID?.() ||
      "10000000-1000-4000-8000-100000000000".replace(/[018]/g, (c) =>
        (
          Number(c) ^
          (crypto.getRandomValues(new Uint8Array(1))[0] &
            (15 >> (Number(c) / 4)))
        ).toString(16),
      );
    const setNewPatient = (enabled) => {
      if (!newPatient) return;
      newPatient.hidden = !enabled;
      phoneInput.disabled = !enabled;
      patientSelect.disabled = enabled;
      patientSelect.required = !enabled;
      if (enabled) {
        patientSelect.value = "";
        form.elements.patient_name.required = true;
        widget.refresh();
        phoneInput.required = true;
      } else {
        form.elements.patient_name.required = false;
        phoneInput.required = false;
        duplicateChoice = "";
        $("#appointment-dupes", form).innerHTML = "";
        $("[type=submit]", form).disabled = false;
      }
    };
    form.addEventListener("click", (e) => {
      if (e.target.closest("[data-live-action=inline-patient]"))
        setNewPatient(newPatient.hidden);
    });
    form.addEventListener("input", async (e) => {
      if (e.target.name !== "patient_name" && e.target.name !== "phone") return;
      const n = form.elements.patient_name.value.trim(),
        ph = widget?.getValue();
      if (n.length < 3 || !ph) {
        $("#appointment-dupes", form).innerHTML = "";
        duplicateChoice = "";
        return;
      }
      try {
        const candidates = await duplicateChoices(
          n,
          ph,
          form.elements.clinic_id.value,
        );
        duplicateChoice = "";
        $("#appointment-dupes", form).innerHTML = candidates.length
          ? `<fieldset><legend>Cadastro semelhante</legend>${candidates.map((p) => `<label><input type="radio" name="duplicate_choice" value="${p.id}" required> Reutilizar ${esc(p.name)}</label>`).join("")}<label><input type="radio" name="duplicate_choice" value="new" required> Criar novo registro</label></fieldset>`
          : "<p>Não encontramos cadastro igual. Um novo paciente será criado.</p>";
      } catch (error) {
        $(".modal-error", form).textContent = error.message;
      }
    });
    form.addEventListener("change", (e) => {
      if (e.target.name === "duplicate_choice")
        duplicateChoice = e.target.value;
      if (e.target.name === "clinic_id") {
        const selected = Number(e.target.value);
        for (const option of form.elements.doctor_id.options) {
          const doctor = doctors.find((d) => d.id === Number(option.value));
          option.hidden = !!doctor && !doctor.clinic_ids.includes(selected);
          if (option.hidden && option.selected)
            form.elements.doctor_id.value = "";
        }
      }
    });
    form.onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(form),
        creating = !!newPatient && !newPatient.hidden;
      if (
        creating &&
        (!form.elements.patient_name.value.trim() || !widget?.valid())
      )
        return;
      if (
        creating &&
        $("#appointment-dupes", form).querySelector("fieldset") &&
        !duplicateChoice
      ) {
        $(".modal-error", form).textContent =
          "Escolha reutilizar o cadastro ou criar um novo.";
        return;
      }
      const body = {
        id: existing?.id || null,
        patient_id:
          existing?.patient_id ||
          (creating ? null : fd.get("patient_id") || null),
        patient_name: creating ? fd.get("patient_name") : "",
        phone: creating ? widget?.getValue() || "" : "",
        duplicate_choice: creating ? duplicateChoice : "",
        clinic_id: fd.get("clinic_id"),
        doctor_id: fd.get("doctor_id"),
        date: fd.get("date"),
        time: fd.get("time"),
        duration_minutes: fd.get("duration_minutes"),
        appointment_type: fd.get("appointment_type") || "Consulta clínica",
        idempotency_key: key,
      };
      try {
        const saved = await request(`${api}consultas/salvar/`, {
          method: "POST",
          body: JSON.stringify(body),
        });
        state.selected = saved.appointment.id;
        state.date = new Date(saved.appointment.date + "T12:00:00");
        state.doctor = "";
        state.clinic = String(saved.appointment.clinic_id);
        state.view = "agenda";
        dialog.close();
        await load();
        toast(
          existing
            ? "Consulta reagendada."
            : "Consulta agendada. Nenhuma mensagem enviada.",
        );
      } catch (error) {
        $(".modal-error", form).textContent = error.message;
      }
    };
    setNewPatient(false);
    decorateVisit(form, existing);
  };
  const updateAction = async (kind, id, body = {}) => {
    const route = {
      priority: `consultas/${id}/prioridade/`,
      reminder: `consultas/${id}/lembrete/`,
      cancel: `consultas/${id}/cancelar/`,
    }[kind];
    return request(`${api}${route}`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  };
  const eventElement = (event) =>
    event.target instanceof Element
      ? event.target
      : event.target?.parentElement || null;
  const onClick = async (e, knownTarget = null) => {
    const target = knownTarget || eventElement(e);
    if (!target) return;
    const view = target.closest("button[data-view]");
    if (view) {
      state.view = view.dataset.view;
      aside.classList.remove("show");
      document.body.classList.remove("deep");
      await load();
      return;
    }
    const period = target.closest("[data-period]");
    if (period) {
      state.period = period.dataset.period;
      state.history = false;
      state.metric = "";
      draw();
      return;
    }
    const ap = target.closest("[data-appointment-open],[data-appointment]");
    if (ap) {
      state.selected = Number(
        ap.dataset.appointmentOpen || ap.dataset.appointment,
      );
      aside.classList.add("show");
      draw();
      if (innerWidth <= 920) aside.scrollIntoView();
      return;
    }
    const patient = target.closest(".dir-list [data-patient]");
    if (patient) {
      state.dir.read = true;
      $(".dir-layout").classList.add("read");
      state.dir.patient = Number(patient.dataset.patient);
      await openPatient(state.dir.patient);
      return;
    }
    const action = target.closest("[data-live-action]");
    if (!action) return;
    const id = Number(action.dataset.id) || state.selected,
      a = state.items.find((x) => x.id === id);
    try {
      switch (action.dataset.liveAction) {
        case "expand":
          document.body.classList.toggle("deep");
          state.history = document.body.classList.contains("deep");
          renderOperation(a);
          break;
        case "profile":
          state.dir = { patient: a.patient_id, q: "", read: true };
          state.view = "patients";
          draw();
          break;
        case "back-list":
          state.dir.read = false;
          $(".dir-layout").classList.remove("read");
          break;
        case "copy-phone":
          await navigator.clipboard.writeText(
            state.patients.find((p) => p.id === state.dir.patient).phone,
          );
          toast("Telefone copiado.");
          break;
        case "patient-contact": {
          const p = state.patients.find((x) => x.id === state.dir.patient);
          contactForm({
            patient_id: p.id,
            patient: p.name,
            clinic_id: +state.clinic || p.clinic_ids[0],
            clinic_ids: p.clinic_ids,
          });
          break;
        }
        case "jump":
          openDialog(
            "Ir para data",
            `<label>Data<input name="date" type="date" required value="${iso(state.date)}"></label>`,
            "Ver agenda",
          );
          $("#live-form").onsubmit = (e) => {
            e.preventDefault();
            state.date = new Date(e.target.elements.date.value + "T12:00:00");
            dialog.close();
            load();
          };
          break;
        case "find":
          dialog.close();
          state.view = "patients";
          state.dir.read = false;
          draw();
          $("#dirQ").focus();
          break;
        case "retry":
          await load();
          break;
        case "new-patient":
          await patientForm();
          break;
        case "edit-patient":
          await patientForm(
            await request(`${api}pacientes/${state.dir.patient}/`),
          );
          break;
        case "new-appointment":
          await appointmentForm();
          break;
        case "reschedule":
          if (a) await appointmentForm(a);
          break;
        case "close-operation":
          aside.classList.remove("show");
          document.body.classList.remove("deep");
          break;
        case "priority":
          if (a) {
            await updateAction("priority", id, { enabled: !a.priority });
            await load();
          }
          break;
        case "reminder":
          if (
            a &&
            confirm(
              "Registrar um lembrete administrativo para a equipe? Nenhuma mensagem será enviada.",
            )
          ) {
            await updateAction("reminder", id, {});
            await load();
            toast(
              "Lembrete registrado no histórico operacional. Nenhuma mensagem foi enviada.",
            );
          }
          break;
        case "cancel":
          if (
            a &&
            confirm(
              "Cancelar o agendamento e encerrar a pré-consulta ativa? Convites e mensagens pendentes serão cancelados; envios feitos ou incertos permanecerão no histórico.",
            )
          ) {
            await updateAction("cancel", id, {});
            await load();
            toast("Consulta cancelada.");
          }
          break;
        case "invite":
          if (
            a &&
            confirm(
              `Enviar convite WhatsApp para ${window.AuroraPhone?.display(a.phone) || a.phone}? Esta ação envia uma mensagem real.`,
            )
          ) {
            await request(a.whatsapp_start_url, {
              method: "POST",
              body: JSON.stringify({ recipient: a.phone, confirm_send: true }),
            });
            await load();
            toast("Convite colocado na fila.");
          }
          break;
        case "recover":
          if (
            a &&
            confirm("Autorizar a única recuperação deste convite incerto?")
          ) {
            await request(a.whatsapp_recovery_url, {
              method: "POST",
              body: JSON.stringify({ confirm_send: true }),
            });
            await load();
            toast("Recuperação colocada na fila.");
          }
          break;
        case "refresh-status":
          if (a) {
            const status = await request(a.whatsapp_status_url);
            toast(`Estado operacional atualizado: ${status.status}`);
            await load();
          }
          break;
        case "contact":
          if (a) contactForm(a);
          break;
        case "goto-agenda":
          state.view = "agenda";
          draw();
          break;
        case "filters":
          openDialog(
            "Filtrar atendimentos",
            `<label>Estado operacional<select name="status"><option value="">Todos os estados</option>${[
              ...new Set(state.items.map((x) => x.status)),
            ]
              .sort()
              .map(
                (x) =>
                  `<option ${x === state.status ? "selected" : ""}>${esc(x)}</option>`,
              )
              .join(
                "",
              )}</select></label><label>Médico<select name="doctor"><option value="">Todos os médicos</option>${state.ref.doctors
              .filter(
                (d) =>
                  !state.clinic || d.clinic_ids.includes(Number(state.clinic)),
              )
              .map(
                (d) =>
                  `<option value="${d.id}" ${state.doctor === String(d.id) ? "selected" : ""}>${esc(d.name)}</option>`,
              )
              .join(
                "",
              )}</select></label><label><input type="checkbox" name="priority" ${state.priorityOnly ? "checked" : ""}> Somente prioritários</label>`,
            "Aplicar filtros",
          );
          $("#live-form").onsubmit = (e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            state.status = f.get("status") || "";
            state.doctor = f.get("doctor") || "";
            state.priorityOnly = f.has("priority");
            state.metric = "";
            dialog.close();
            draw();
          };
          break;
        case "toggle-priority":
          state.priorityOnly = !state.priorityOnly;
          state.metric = "";
          draw();
          break;
        case "clear":
          state.query = "";
          state.status = "";
          state.metric = "";
          state.priorityOnly = false;
          state.doctor = "";
          state.clinic = "";
          state.period = "today";
          draw();
          break;
        case "close-modal":
          dialog.close();
          break;
        case "inline-patient":
          break;
        default:
          break;
      }
    } catch (error) {
      showError(error);
    }
  };
  const contactForm = (a) => {
    openDialog(
      "Registrar contato",
      `<p>${esc(a.patient)}</p><label>Resultado<select name="result" required><option value="completed">Contato realizado</option><option value="no_answer">Sem resposta</option><option value="callback">Retorno combinado</option><option value="wrong_number">Número incorreto</option></select></label><label>Clínica<select name="clinic_id">${state.ref.clinics
        .filter((c) =>
          a.clinic_ids ? a.clinic_ids.includes(c.id) : c.id === a.clinic_id,
        )
        .map(
          (c) =>
            `<option value="${c.id}" ${c.id === a.clinic_id ? "selected" : ""}>${esc(c.name)}</option>`,
        )
        .join("")}</select></label>`,
      "Salvar registro",
    );
    $("#live-form").onsubmit = async (e) => {
      e.preventDefault();
      const f = new FormData(e.currentTarget);
      try {
        await request(`${api}pacientes/${a.patient_id}/contatos/`, {
          method: "POST",
          body: JSON.stringify({
            clinic_id: f.get("clinic_id"),
            result: f.get("result"),
            consultation_id: a.id,
          }),
        });
        dialog.close();
        await load();
        toast("Contato registrado.");
      } catch (error) {
        $(".modal-error").textContent = error.message;
      }
    };
  };
  root.addEventListener("click", async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const d = b.dataset;
    try {
      if (d.liveFilter) {
        state.metric = d.liveFilter === "all" ? "" : d.liveFilter;
        draw();
      }
      if (d.history) {
        state.dir.activities = d.history === "contacts";
        await openPatient(state.dir.patient);
      }
      if (d.visit) {
        state.selected = +d.visit;
        state.date = new Date(d.date + "T12:00:00");
        state.view = "agenda";
        state.doctor = "";
        state.term = "";
        await load();
      }
      if (d.dirFilter) {
        state.dir.filter = +d.dirFilter;
        state.dir.read = false;
        await renderPatients();
      }
      if (d.mode) {
        state.month = d.mode === "month";
        await load();
      }
      if (d.day) {
        state.date = new Date(d.day + "T12:00:00");
        state.month = false;
        await load();
      }
      if (d.doc) {
        state.doctor = state.doctor === d.doc ? "" : d.doc;
        renderAgenda();
      }
      if (d.slot) {
        await appointmentForm();
        const f = $("#live-form").elements;
        f.time.value = d.slot;
        f.doctor_id.value = d.physician;
        f.time.dispatchEvent(new Event("change", { bubbles: true }));
      }
      if (d.calendar) {
        const delta = d.calendar === "next" ? 1 : -1;
        state.date =
          d.calendar === "today"
            ? today()
            : state.month
              ? new Date(
                  state.date.getFullYear(),
                  state.date.getMonth() + delta,
                  1,
                )
              : shift(state.date, 7 * delta);
        await load();
      }
    } catch (err) {
      showError(err);
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.target.matches(".entry") && ["Enter", " "].includes(e.key)) {
      e.preventDefault();
      e.target.click();
    }
    if (e.key === "Escape" && !dialog.open) {
      aside.classList.remove("show");
      document.body.classList.remove("deep");
    }
  });
  let searchTimer;
  document.addEventListener("input", (e) => {
    const { id, value } = e.target;
    if (id === "queue-query") {
      state.query = value;
      renderRows();
      summary();
    }
    if (id === "dirQ") {
      state.dir.q = value;
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => listPatients().catch(showError), 180);
    }
    if (id === "term") {
      state.term = value;
      searchBoard();
    }
  });
  document.addEventListener("change", (e) => {
    const { id, value } = e.target;
    if (["patient-clinic", "header-clinic"].includes(id)) {
      state.clinic = value;
      state.doctor = "";
      state.dir.read = false;
      draw();
    }
    if (["doctor-filter", "agenda-doctor"].includes(id)) {
      state.doctor = value;
      draw();
    }
  });
  document.addEventListener("click", (e) => onClick(e).catch(showError));
  dialog.addEventListener("click", (e) => {
    if (e.target === dialog) dialog.close();
  });
  dialog.addEventListener("close", () => {
    if (!dialog.open) {
      dialog.removeAttribute("id");
      dialog.replaceChildren();
    }
  });

  load();
  const flash = $("#server-messages");
  if (flash) {
    const notices = [...flash.querySelectorAll("span")]
      .map((node) => node.textContent.trim())
      .filter(Boolean);
    if (notices.length) toast(notices.join(" "));
  }
  setInterval(() => {
    if (
      document.visibilityState === "visible" &&
      !dialog.open &&
      !state.loading &&
      state.view !== "patients" &&
      !document.activeElement.matches("input,select,textarea") &&
      !$("aside:hover")
    )
      load().catch(() => {});
  }, 15000);
})();
