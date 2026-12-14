(() => {
  'use strict';
  const root = document.querySelector('#aurora');
  if (!root) return;
  const $ = (selector, scope = document) => scope.querySelector(selector);
  const $$ = (selector, scope = document) => [...scope.querySelectorAll(selector)];
  const esc = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const api = root.dataset.api;
  const testAutomationEnabled = root.dataset.waTestAutomation === 'true';
  const csrf = $('input[name=csrfmiddlewaretoken]')?.value || '';
  const today = new Date(); today.setHours(0,0,0,0);
  const iso = date => `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}-${String(date.getDate()).padStart(2,'0')}`;
  const dateFrom = value => { const [y,m,d] = value.split('-').map(Number); return new Date(y,m-1,d); };
  const shift = (date, n) => { const value = new Date(date); value.setDate(value.getDate()+n); return value; };
  const humanDate = value => dateFrom(value).toLocaleDateString('pt-BR',{day:'2-digit',month:'short',year:'numeric'}).replace('.','');
  const fmtTime = value => value || '—';
  const initials = name => String(name || '?').trim().split(/\s+/).slice(0,2).map(part=>part[0]||'').join('').toUpperCase();
  const colors = ['#deeee4 #18654e','#efede5 #705f49','#fcf0d9 #976019','#e5edfc #365eab','#dcf1e6 #167552','#fbe7e1 #b13e31','#f4e7f6 #835297'];
  const tint = index => { const [bg,fg]=colors[index%colors.length].split(' '); return `style="background:${bg};color:${fg}"`; };
  const stateTone = state => /concluída|realizado|recebido|confirmado/i.test(state||'')?'good':/falha|conferir|atrasad|recusad/i.test(state||'')?'alert':'';
  const stateBadge = state => `<span class="operational-badge ${stateTone(state)}">${esc(state||'Agendada')}</span>`;
  const progressLabel = appointment => appointment.has_interview
    ? `${appointment.current_stage?`Etapa atual ${appointment.current_stage} · `:''}${appointment.completed_stages} de ${appointment.total_stages} concluídas · ${appointment.pending_stages} pendentes · ${Number(appointment.progress).toLocaleString('pt-BR',{maximumFractionDigits:1})}% concluído`
    : 'Pré-consulta ainda não iniciada';
  const modal = $('#aurora-modal'), modalContent=$('#modal-content'), modalActions=$('#modal-actions');
  let reference={clinics:[],doctors:[]}, appointments=[], patients=[], selected=null, view='central', period='today';
  let selectedDay=iso(today), weekOffset=0, dirState={q:'',clinic:'',filter:'all',patient:null}, queueState={q:'',clinic:'',doctor:'',status:''};
  let refreshTimer=null, toastTimer=null;

  async function request(url, options={}) {
    const headers={'Accept':'application/json',...(options.body?{'Content-Type':'application/json','X-CSRFToken':csrf}:{}),...(options.headers||{})};
    const response=await fetch(url,{credentials:'same-origin',headers,...options});
    const data=await response.json().catch(()=>({error:'Resposta inválida do servidor.'}));
    if(!response.ok) throw new Error(data.error||data.status||`Falha (${response.status})`);
    return data;
  }
  const uuidKey = () => crypto.randomUUID?.()||'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c=>{const r=Math.random()*16|0;return(c==='x'?r:(r&3|8)).toString(16);});
  async function appointmentIdempotencyKey(payload){
    const stable={patient_id:payload.patient_id,patient_name:payload.patient_name,phone:payload.phone,
      duplicate_choice:payload.duplicate_choice,clinic_id:payload.clinic_id,doctor_id:payload.doctor_id,
      date:payload.date,time:payload.time,duration_minutes:payload.duration_minutes,
      appointment_type:payload.appointment_type,test_contact_authorized:payload.test_contact_authorized};
    let signature=null;
    try{if(crypto.subtle){const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(stable)));signature=[...new Uint8Array(digest)].map(n=>n.toString(16).padStart(2,'0')).join('');}}catch{}
    try{if(signature){const saved=JSON.parse(sessionStorage.getItem('lume-appointment-pending')||'null');if(saved?.signature===signature)return saved.key;}}
    catch{}
    const key=uuidKey();
    try{if(signature)sessionStorage.setItem('lume-appointment-pending',JSON.stringify({signature,key}));}catch{}
    return key;
  }
  function clearAppointmentIdempotencyKey(key){try{const saved=JSON.parse(sessionStorage.getItem('lume-appointment-pending')||'null');if(saved?.key===key)sessionStorage.removeItem('lume-appointment-pending');}catch{}}
  const toast = message => { const el=$('#toast'); el.textContent=message; el.classList.add('show'); clearTimeout(toastTimer); toastTimer=setTimeout(()=>el.classList.remove('show'),3200); $('#announcer').textContent=message; };
  const setBusy = (button,busy) => { if(button){button.disabled=busy;button.setAttribute('aria-busy',String(busy));} };
  const clinics = () => reference.clinics;
  const doctors = clinicId => reference.doctors.filter(d=>!clinicId||d.clinic_ids.includes(Number(clinicId)));
  const apptUrl = (start,end) => `${api}consultas/?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`;
  async function loadReference(){ reference=await request(`${api}referencia/`); fillReferenceFilters(); }
  function fillReferenceFilters(){
    const clinic=$('#clinic-filter'),doctor=$('#doctor-filter');
    clinic.innerHTML='<option value="">Todas as clínicas</option>'+clinics().map(c=>`<option value="${c.id}">${esc(c.name)}</option>`).join('');
    doctor.innerHTML='<option value="">Todos os médicos</option>'+doctors().map(d=>`<option value="${d.id}">${esc(d.name)}</option>`).join('');
    $('#header-clinic').innerHTML='<option value="">Todas as clínicas</option>'+clinics().map(c=>`<option value="${c.id}">${esc(c.name)}</option>`).join('');
    $$('.select-wrap select,[data-theme-select]').forEach(el=>el.classList.add('aurora-select'));
  }
  async function loadAppointments(){
    const start=iso(shift(today,-27)),end=iso(shift(today,35));
    const data=await request(apptUrl(start,end)); appointments=data.appointments||[];
    drawSummary(); drawQueue(); if(view==='agenda')drawAgenda(); if(view==='patients'&&dirState.patient)openPatient(dirState.patient,false);
    $('#connection-state').textContent='Dados atualizados';
  }
  function drawSummary(){
    const todayItems=appointments.filter(a=>a.date===iso(today)&&!a.appointment_cancelled);
    const pending=appointments.filter(a=>!a.appointment_cancelled&&/pendente|não iniciada/i.test(a.status));
    const awaiting=appointments.filter(a=>!a.appointment_cancelled&&/aguardando/i.test(a.status));
    const running=appointments.filter(a=>!a.appointment_cancelled&&/em coleta|em andamento/i.test(a.status));
    const done=appointments.filter(a=>a.date===iso(today)&&/concluída/i.test(a.status));
    const failures=appointments.filter(a=>!a.appointment_cancelled&&/falha|conferir/i.test(a.status));
    const late=appointments.filter(a=>a.date<iso(today)&&!a.appointment_cancelled&&!/concluída/i.test(a.status));
    const metrics=[[todayItems.length,'Atendimentos'],[pending.length,'Pendentes'],[awaiting.length,'Aguardando'],[running.length,'Em andamento'],[done.length,'Concluídas'],[failures.length,'Com falha'],[late.length,'Atrasados']];
    $('#summary').innerHTML=metrics.map(([count,label])=>`<span class="stat-chip"><b>${count}</b>${label}</span>`).join('');
  }
  function activeAppointments(){
    const q=queueState.q.trim().toLocaleLowerCase('pt-BR'),clinic=queueState.clinic,doctor=queueState.doctor,status=queueState.status;
    return appointments.filter(a=>{
      if(a.appointment_cancelled)return false;
      if(clinic&&String(a.clinic_id)!==clinic)return false;
      if(doctor&&String(a.doctor_id)!==doctor)return false;
      if(status&&a.status!==status)return false;
      if(q&&!`${a.patient} ${a.phone} ${a.doctor} ${a.clinic}`.toLocaleLowerCase('pt-BR').includes(q))return false;
      if(period==='today')return a.date===iso(today);
      if(period==='upcoming')return a.date>=iso(today);
      if(period==='overdue')return a.date<iso(today)&&!/concluída|cancelada/i.test(a.status);
      return true;
    }).sort((a,b)=>(a.date+a.time).localeCompare(b.date+b.time));
  }
  function drawQueue(){
    const rows=activeAppointments(); $('#queue-count').textContent=rows.length;
    if(!rows.some(a=>a.id===selected))selected=rows[0]?.id||null;
    $('#queue-rows').innerHTML=rows.length?rows.map((a,index)=>`<article class="grid entry ${selected===a.id?'selected':''}" data-appointment="${a.id}">
      <div class="time-cell"><b>${esc(fmtTime(a.time))}</b><small>${a.date<iso(today)?'Atrasado':esc(humanDate(a.date))}</small></div>
      <div class="patient-cell"><span class="avatar" ${tint(index)} aria-hidden="true">${esc(initials(a.patient))}</span><span><button type="button" class="patient-link dir-name" data-open-patient="${a.patient_id}">${esc(a.patient)}</button><small>${esc(a.doctor)} · ${esc(a.clinic)}</small></span></div>
      <div>${stateBadge(a.status)}<small class="progress-label">${esc(progressLabel(a))}</small></div>
      <div class="pending-label">${esc(a.document_status==='Sem solicitação'?'Sem documento solicitado':a.document_status)}</div>
      <div class="channel-label">${a.has_interview?'WhatsApp vinculado':'Não iniciado'}</div>
      <div class="row-actions"><button class="icon-button" type="button" data-open-operation="${a.id}" aria-label="Ver acompanhamento de ${esc(a.patient)}">›</button></div>
    </article>`).join(''):'<div class="empty-state">Nenhum atendimento corresponde a esta seleção.</div>';
    $('#queue-footnote').textContent=`${rows.length} atendimento${rows.length===1?'':'s'} · atualizado agora`;
    if(view==='central'){const panel=$('#operation-panel');panel.hidden=!selected;if(selected)drawOperation(selected,false);}
  }
  function showView(next){
    view=next; $$('.app-header [data-view]').forEach(btn=>{btn.classList.toggle('chosen',btn.dataset.view===next);btn.setAttribute('aria-current',btn.dataset.view===next?'page':'false');});
    $('#central-view').hidden=next!=='central'; $('#agenda-view').hidden=next!=='agenda'; $('#patients-view').hidden=next!=='patients';
    $('#view-title').textContent=next==='central'?'Central da recepção':next==='agenda'?'Agenda clínica':'Gestão de pacientes';
    $('#view-subtitle').textContent=next==='central'?'Atendimentos e próximos passos em um só lugar.':next==='agenda'?'Uma visão simples dos horários e profissionais.':'Cadastros, contatos e histórico administrativo.';
    $('#operation-panel').hidden=true;
    if(next==='central')drawQueue(); if(next==='agenda')drawAgenda(); if(next==='patients')drawDirectory();
  }
  function drawAgenda(){
    const panel=$('#agenda-view'), monday=shift(dateFrom(selectedDay),-((dateFrom(selectedDay).getDay()+6)%7));
    const days=Array.from({length:7},(_,i)=>shift(monday,i));
    const dayData=appointments.filter(a=>a.date===selectedDay&&!a.appointment_cancelled).sort((a,b)=>a.time.localeCompare(b.time));
    panel.innerHTML=`<div class="agenda-toolbar"><div><p class="eyebrow">SEMANA DE ${esc(humanDate(iso(monday)).toUpperCase())}</p><h2>${esc(humanDate(selectedDay))}</h2></div><div class="row"><button class="outline" data-action="week-prev">← Semana anterior</button><button class="outline" data-action="week-today">Hoje</button><button class="outline" data-action="week-next">Próxima semana →</button><button class="primary" data-action="new-appointment">+ Agendar</button></div></div>
      <div class="agenda-days" role="group" aria-label="Dias da semana">${days.map(d=>{const key=iso(d),n=appointments.filter(a=>a.date===key&&!a.appointment_cancelled).length;return `<button class="agenda-day ${key===selectedDay?'active':''}" data-day="${key}" aria-pressed="${key===selectedDay}"><small>${d.toLocaleDateString('pt-BR',{weekday:'short'}).replace('.','')}</small><b>${d.getDate()}</b><small>${n} consulta${n===1?'':'s'}</small></button>`}).join('')}</div>
      <div class="tools"><label>Clínica<select data-theme-select id="agenda-clinic"><option value="">Todas as clínicas</option>${clinics().map(c=>`<option value="${c.id}">${esc(c.name)}</option>`).join('')}</select></label><label>Médico<select data-theme-select id="agenda-doctor"><option value="">Todos os médicos</option>${doctors().map(d=>`<option value="${d.id}">${esc(d.name)}</option>`).join('')}</select></label></div>
      <div class="agenda-slots">${dayData.filter(a=>(!$('#agenda-clinic')?.value||String(a.clinic_id)===$('#agenda-clinic').value)&&(!$('#agenda-doctor')?.value||String(a.doctor_id)===$('#agenda-doctor').value)).map(a=>`<div class="agenda-slot"><time>${esc(a.time)}</time><button class="patient-link" data-open-patient="${a.patient_id}">${esc(a.patient)}<small>${esc(a.doctor)} · ${esc(a.clinic)} · ${esc(a.type)}</small></button>${stateBadge(a.status)}<button class="small-button" data-open-operation="${a.id}">Acompanhar</button></div>`).join('')||'<div class="empty-state">Não há consultas agendadas para este dia.</div>'}</div>`;
  }
  function filteredPatients(){
    const q=dirState.q.trim().toLocaleLowerCase('pt-BR');
    return patients.filter(p=>(!q||`${p.name} ${p.phone}`.toLocaleLowerCase('pt-BR').includes(q))&&(!dirState.clinic||p.clinic_ids?.includes(Number(dirState.clinic)))&&(dirState.filter!=='without_appointments'||p.consultation_count===0));
  }
  async function loadPatients(){
    const params=new URLSearchParams();if(dirState.q)params.set('q',dirState.q);if(dirState.filter==='without_appointments')params.set('filter',dirState.filter);
    if(dirState.clinic)params.set('clinic',dirState.clinic);
    const data=await request(`${api}pacientes/?${params}`);patients=data.patients||[];drawDirectory();
  }
  function drawDirectory(){
    const panel=$('#patients-view');
    panel.innerHTML=`<div class="directory-toolbar"><div><p class="eyebrow">RELACIONAMENTO ADMINISTRATIVO</p><h2>Pacientes</h2></div><button class="primary" data-action="new-patient">+ Novo paciente</button></div>
      <div class="directory-layout"><section class="directory-list"><label class="field"><span class="sr-only">Pesquisar pacientes</span><input id="patient-search" type="search" placeholder="Nome ou telefone" value="${esc(dirState.q)}"></label><div class="tools"><select data-theme-select id="patient-clinic"><option value="">Todas as clínicas acessíveis</option>${clinics().map(c=>`<option value="${c.id}" ${dirState.clinic===String(c.id)?'selected':''}>${esc(c.name)}</option>`).join('')}</select><select data-theme-select id="patient-filter"><option value="all">Todos</option><option value="without_appointments" ${dirState.filter==='without_appointments'?'selected':''}>Sem consultas</option></select></div><div id="patient-results" aria-live="polite"></div></section>
      <section class="directory-profile" id="patient-profile"><div class="empty-state">Selecione um paciente para ver cadastro, consultas e contatos administrativos.</div></section></div>`;
    const list=$('#patient-results',panel),rows=filteredPatients();
    list.innerHTML=rows.length?rows.map(p=>`<button class="patient-result" data-patient="${p.id}" aria-current="${dirState.patient===p.id}"><span class="avatar" ${tint(p.id)}>${esc(initials(p.name))}</span><span><b>${esc(p.name)}</b><small>${esc(p.phone||'Telefone não informado')} · ${p.consultation_count} consulta${p.consultation_count===1?'':'s'}</small></span></button>`).join(''):'<div class="empty-state">Nenhum cadastro encontrado. Você pode criar um novo paciente.</div>';
    if(dirState.patient&&rows.some(p=>p.id===dirState.patient))openPatient(dirState.patient,false);
  }
  async function openPatient(id,rerender=true){
    dirState.patient=Number(id); if(rerender)drawDirectory();
    try{
      const p=await request(`${api}pacientes/${id}/`); const profile=$('#patient-profile'); if(!profile)return;
      profile.innerHTML=`<div class="profile-heading"><span class="avatar" ${tint(p.id)}>${esc(initials(p.name))}</span><div><p class="eyebrow">PERFIL ADMINISTRATIVO</p><h2>${esc(p.name)}</h2><p>${esc(p.phone||'Telefone não informado')}</p></div></div>
        <div class="profile-actions"><button class="outline" data-action="edit-patient" data-patient-id="${p.id}">Editar cadastro</button><button class="outline" data-action="record-contact" data-patient-id="${p.id}">Registrar contato</button><button class="primary" data-action="new-appointment" data-patient-id="${p.id}">Agendar consulta</button></div>
        <section class="profile-section"><h3>Unidades relacionadas</h3><div class="dir-matches">${(p.clinics||[]).map(c=>`<span class="stat-chip">${esc(c.name)}</span>`).join('')||'<span class="stat-chip">Sem unidade vinculada</span>'}</div></section>
        <section class="profile-section"><h3>Consultas</h3>${p.appointments?.length?p.appointments.map(a=>`<button class="history-row patient-link" data-open-operation="${a.id}"><span>${esc(humanDate(a.date))} · ${esc(a.time)}</span><span>${esc(a.doctor)} · ${esc(a.clinic)}</span>${stateBadge(a.appointment_cancelled?'Cancelada':a.status)}</button>`).join(''):'<p class="muted">Este cadastro ainda não possui consultas.</p>'}</section>
        <section class="profile-section"><h3>Atividade administrativa</h3>${p.activities?.length?p.activities.map(item=>`<div class="history-row"><span>${esc(item.label)}</span><span>${esc(item.clinic)}${item.actor?' · '+esc(item.actor):''}</span><small>${esc(new Date(item.occurred_at).toLocaleString('pt-BR'))}</small></div>`).join(''):'<p class="muted">Ainda não há contatos ou alterações registrados.</p>'}</section>`;
    }catch(error){toast(error.message);}
  }
  function drawOperation(id,repaintRows=true){
    const appointment=appointments.find(a=>a.id===Number(id)); if(!appointment)return;
    selected=appointment.id; const panel=$('#operation-panel');panel.hidden=false;
    const timeline=appointment.timeline||[];
    panel.innerHTML=`<div class="operation-head"><div><p class="eyebrow">ACOMPANHAMENTO OPERACIONAL</p><h2>${esc(appointment.patient)}</h2><small>${esc(humanDate(appointment.date))} · ${esc(appointment.time)} · ${esc(appointment.clinic)} · ${esc(appointment.doctor)}</small></div><button class="icon-button" data-action="close-operation" aria-label="Fechar acompanhamento">×</button></div>
      <div class="operation-summary"><div>${stateBadge(appointment.status)}</div><p>Pré-consulta: <b>${esc(progressLabel(appointment))}</b></p><p>Documentos: <b>${esc(appointment.document_status)}</b></p></div>
      <div class="operation-timeline"><h3>Histórico operacional</h3>${timeline.length?timeline.map(event=>`<div class="operation-event"><span>${esc(event.label)}</span><time>${event.occurred_at?esc(new Date(event.occurred_at).toLocaleString('pt-BR')):''}</time></div>`).join(''):'<p class="muted">Nenhuma atualização operacional registrada.</p>'}</div>
      <div class="profile-actions"><button class="outline" data-action="reschedule" data-id="${appointment.id}" ${appointment.appointment_cancelled?'disabled':''}>Reagendar</button><button class="outline" data-action="record-contact" data-patient-id="${appointment.patient_id}" data-consultation-id="${appointment.id}">Registrar contato</button>${appointment.invite_recovery_available?`<button class="primary" data-action="recover-invite" data-id="${appointment.id}">Recuperar convite incerto</button>`:appointment.has_interview?`<button class="outline" data-action="whatsapp-status" data-id="${appointment.id}">Atualizar acompanhamento</button>`:`<button class="outline" data-action="send-invite" data-id="${appointment.id}" ${appointment.appointment_cancelled?'disabled':''}>Preparar convite WhatsApp</button>`}<button class="text danger" data-action="cancel-appointment" data-id="${appointment.id}" ${appointment.appointment_cancelled?'disabled':''}>Cancelar consulta</button></div>
      <p class="muted">A recepção visualiza somente o andamento operacional. Respostas, conversas e documentos clínicos permanecem restritos à equipe médica.</p>`;
    if(repaintRows){panel.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth',block:'nearest'});drawQueue();}
  }
  function showModal(title,content,actions){ $('#modal-title').textContent=title;modalContent.innerHTML=content;modalActions.innerHTML=actions;modal.showModal(); }
  const cancelButton='<button type="button" class="outline" data-action="modal-close">Cancelar</button>';
  const saveButton=(label,formId)=>`<button type="submit" form="${formId}" class="primary">${label}</button>`;
  async function candidateList(name,phone){
    const digits=phone.replace(/\D/g,'');if(name.trim().split(/\s+/).length<2||digits.length<8)return [];
    const query=new URLSearchParams({name,phone});return (await request(`${api}pacientes/duplicidades/?${query}`)).candidates||[];
  }
  function newPatient(patient=null){
    const editing=!!patient; const unitOptions=clinics().map(c=>`<option value="${c.id}" ${patient?.clinic_id===c.id?'selected':''}>${esc(c.name)}</option>`).join('');
    showModal(editing?'Editar paciente':'Novo paciente',`<form id="patient-form" data-id="${patient?.id||''}"><label>Nome completo<input name="name" required maxlength="160" autocomplete="name" value="${esc(patient?.name||'')}"></label><label>Telefone<input name="phone" required inputmode="tel" autocomplete="tel" placeholder="(DD) 9xxxx-xxxx" data-whatsapp-phone value="${esc(patient?.phone||'')}"></label><label>Clínica de relacionamento<select name="clinic_id" required data-theme-select>${unitOptions}</select></label><div id="duplicate-options" class="duplicate-choice" hidden></div><div class="modal-error" role="alert"></div></form>`,`${cancelButton}${saveButton(editing?'Salvar alterações':'Cadastrar paciente','patient-form')}`);
    const form=$('#patient-form'),phoneWidget=window.AuroraPhone.attach(form.elements.phone);let duplicateChoice='';let candidatesTimer;
    form.addEventListener('input',e=>{if(!['name','phone'].includes(e.target.name))return;clearTimeout(candidatesTimer);candidatesTimer=setTimeout(async()=>{
      const box=$('#duplicate-options',form);try{const candidates=await candidateList(form.elements.name.value,phoneWidget.getValue());if(!candidates.length){box.hidden=true;return;}box.hidden=false;box.innerHTML='<b>Encontramos cadastros com mesmo nome e telefone.</b>'+(editing?'<p>A edição mantém este cadastro separado; não fazemos mesclagem.</p>':'')+(!editing?candidates.map(c=>`<label><input type="radio" name="duplicate_choice" value="${c.id}"> Reutilizar ${esc(c.name)} · ${esc(c.phone)}</label>`).join(''):'')+`<label><input type="radio" name="duplicate_choice" value="new"> ${editing?'Manter os cadastros separados':'Criar um cadastro separado'}</label>`;box.onchange=e=>{if(e.target.name==='duplicate_choice')duplicateChoice=e.target.value;};}catch{box.hidden=true;}},300);});
    form.addEventListener('submit',async e=>{e.preventDefault();if(!phoneWidget.valid()){phoneWidget.input.focus();return;}const body={id:patient?.id||null,name:form.elements.name.value,phone:phoneWidget.getValue(),clinic_id:form.elements.clinic_id.value,duplicate_choice:duplicateChoice};const submit=$('button[type=submit]',modal);setBusy(submit,true);try{const result=await request(`${api}pacientes/salvar/`,{method:'POST',body:JSON.stringify(body)});modal.close();dirState.patient=result.patient.id;await Promise.all([loadPatients(),loadAppointments()]);showView('patients');toast(editing?'Cadastro atualizado.':'Paciente cadastrado. Nenhuma mensagem foi enviada.');}catch(error){$('.modal-error',form).textContent=error.message;}finally{setBusy(submit,false);}});
  }
  async function appointmentModal(existing=null,patientId=null){
    let patient=patientId?patients.find(p=>p.id===Number(patientId)):null;
    if(patientId&&!patient){try{patient=await request(`${api}pacientes/${patientId}/`)}catch{}}
    const item=existing||{},clinicId=String(item.clinic_id||patient?.clinics?.[0]?.id||clinics()[0]?.id||''),doctorOptions=doctors(clinicId);
    let searchTimer,selectedPatient=item.patient_id?{id:item.patient_id,name:item.patient,phone:item.phone}:patient||null,mode=selectedPatient?'selected':'search',duplicateChoice='';
    const patientFields=selectedPatient?`<div class="selected-patient"><b>${esc(selectedPatient.name)}</b> · ${esc(window.AuroraPhone.display(selectedPatient.phone||''))} <button type="button" class="small-button" data-clear-patient>Trocar</button></div>`:`<label>Buscar paciente<input name="patient_search" autocomplete="off" placeholder="Digite nome ou telefone"></label><div id="patient-options" class="patient-options"></div><div id="new-patient-fields" hidden><label>Nome completo<input name="patient_name" maxlength="160"></label><label>Telefone<input name="phone" inputmode="tel" placeholder="(DD) 9xxxx-xxxx" data-whatsapp-phone></label><div id="appointment-duplicates" class="duplicate-choice" hidden></div><button type="button" class="small-button" data-mode-search>Selecionar paciente cadastrado</button></div><button type="button" class="small-button" data-mode-new>+ Cadastrar novo paciente</button>`;
    const dateValue=item.date||iso(today),timeValue=item.time||'09:00';
    const automaticInviteOption=testAutomationEnabled&&!existing?`<label class="test-contact-opt-in"><input type="checkbox" name="test_contact_authorized"><span><b>Homologação:</b> autorizo o envio automático do convite para este atendimento fictício. Marque somente se o participante concordou em receber o convite.</span></label>`:'';
    showModal(existing?'Reagendar consulta':'Novo agendamento',`<form id="appointment-form" data-id="${existing?.id||''}">${patientFields}<div class="form-grid"><label>Clínica<select name="clinic_id" required data-theme-select>${clinics().map(c=>`<option value="${c.id}" ${String(c.id)===clinicId?'selected':''}>${esc(c.name)}</option>`).join('')}</select></label><label>Médico<select name="doctor_id" required data-theme-select>${doctorOptions.map(d=>`<option value="${d.id}" ${Number(d.id)===Number(item.doctor_id||doctorOptions[0]?.id)?'selected':''}>${esc(d.name)}</option>`).join('')}</select></label><label>Data<input name="date" type="date" required value="${dateValue}"></label><label>Horário<input name="time" type="time" required value="${timeValue}"></label><label>Duração<select name="duration_minutes" data-theme-select>${[15,20,30,40,45,60,90].map(n=>`<option value="${n}" ${n===(item.duration||30)?'selected':''}>${n} min</option>`).join('')}</select></label><label>Tipo<select name="appointment_type" data-theme-select>${['Primeira consulta','Retorno','Acompanhamento','Consulta clínica'].map(n=>`<option ${n===(item.type||'Primeira consulta')?'selected':''}>${n}</option>`).join('')}</select></label></div>${automaticInviteOption}<div class="modal-error" role="alert"></div><p class="muted">${testAutomationEnabled&&!existing?'Sem autorização, nenhuma mensagem é enviada ao salvar.':'Salvar o agendamento não envia mensagens.'}</p></form>`,`${cancelButton}${saveButton(existing?'Salvar reagendamento':'Salvar agendamento','appointment-form')}`);
    const form=$('#appointment-form'),phoneInput=form.querySelector('[data-whatsapp-phone]'),phoneWidget=phoneInput?window.AuroraPhone.attach(phoneInput):null;
    function renderPatientOptions(rows){const box=$('#patient-options',form);box.innerHTML=rows.slice(0,8).map(p=>`<button type="button" class="patient-result" data-pick-patient="${p.id}"><b>${esc(p.name)}</b><small>${esc(p.phone)} · ${p.consultation_count??0} consultas</small></button>`).join('')+(rows.length?'':'<p class="muted">Nenhum cadastro encontrado.</p>');}
    async function searchPatients(q){try{const d=await request(`${api}pacientes/?q=${encodeURIComponent(q)}`);renderPatientOptions(d.patients||[]);}catch(error){$('.modal-error',form).textContent=error.message;}}
    if(!selectedPatient)renderPatientOptions([]);
    form.addEventListener('input',e=>{if(e.target.name==='patient_search'){clearTimeout(searchTimer);searchTimer=setTimeout(()=>searchPatients(e.target.value),220);}if(['patient_name','phone'].includes(e.target.name)){clearTimeout(searchTimer);searchTimer=setTimeout(async()=>{const box=$('#appointment-duplicates',form);try{const rows=await candidateList(form.elements.patient_name.value,phoneWidget?.getValue()||'');if(!rows.length){box.hidden=true;return;}box.hidden=false;box.innerHTML='<b>Cadastro possivelmente existente:</b>'+rows.map(p=>`<label><input type="radio" name="duplicate_choice" value="${p.id}"> Reutilizar ${esc(p.name)} · ${esc(p.phone)}</label>`).join('')+'<label><input type="radio" name="duplicate_choice" value="new"> Criar cadastro separado</label>';box.onchange=event=>{if(event.target.name==='duplicate_choice')duplicateChoice=event.target.value;};}catch{box.hidden=true;}},300);}});
    form.addEventListener('click',async e=>{const pick=e.target.closest('[data-pick-patient]');if(pick){try{selectedPatient=await request(`${api}pacientes/${pick.dataset.pickPatient}/`);mode='selected';$('.selected-patient',form)?.remove();$('#patient-options',form).innerHTML=`<div class="selected-patient"><b>${esc(selectedPatient.name)}</b> · ${esc(window.AuroraPhone.display(selectedPatient.phone))} <button type="button" class="small-button" data-clear-patient>Trocar</button></div>`;$('#new-patient-fields',form).hidden=true;if(phoneInput){phoneInput.required=false;phoneInput.dispatchEvent(new Event('input',{bubbles:true}));}}catch(error){$('.modal-error',form).textContent=error.message;}}if(e.target.closest('[data-clear-patient]')){selectedPatient=null;mode='search';$('#patient-options',form).innerHTML='';form.elements.patient_search?.focus();}if(e.target.closest('[data-mode-new]')){$('#new-patient-fields',form).hidden=false;mode='new';if(phoneInput){phoneInput.required=true;phoneInput.dispatchEvent(new Event('input',{bubbles:true}));}}if(e.target.closest('[data-mode-search]')){$('#new-patient-fields',form).hidden=true;mode='search';if(phoneInput){phoneInput.required=false;phoneInput.dispatchEvent(new Event('input',{bubbles:true}));}}});
    form.elements.clinic_id.addEventListener('change',()=>{const ds=doctors(form.elements.clinic_id.value);form.elements.doctor_id.innerHTML=ds.map(d=>`<option value="${d.id}">${esc(d.name)}</option>`).join('');});
    form.addEventListener('submit',async e=>{e.preventDefault();if(mode==='new'&&phoneWidget&&!phoneWidget.valid()){phoneWidget.input.focus();return;}const payload={id:existing?.id||null,patient_id:selectedPatient?.id||null,patient_name:mode==='new'?form.elements.patient_name?.value:'',phone:mode==='new'?phoneWidget?.getValue():'',duplicate_choice:duplicateChoice,clinic_id:form.elements.clinic_id.value,doctor_id:form.elements.doctor_id.value,date:form.elements.date.value,time:form.elements.time.value,duration_minutes:form.elements.duration_minutes.value,appointment_type:form.elements.appointment_type.value,test_contact_authorized:!!form.elements.test_contact_authorized?.checked};const requestKey=existing?null:await appointmentIdempotencyKey(payload);payload.idempotency_key=requestKey;const button=$('button[type=submit]',modal);setBusy(button,true);try{const result=await request(`${api}consultas/salvar/`,{method:'POST',body:JSON.stringify(payload)});clearAppointmentIdempotencyKey(requestKey);modal.close();await Promise.all([loadAppointments(),loadPatients()]);toast(result.whatsapp_invitation_requested?'Agendamento salvo; convite de teste enviado à fila.':'Agendamento salvo. Nenhuma mensagem foi enviada.');}catch(error){$('.modal-error',form).textContent=error.message;}finally{setBusy(button,false);}});
  }
  function contactModal(patientId,consultationId=null){
    const patient=patients.find(p=>p.id===Number(patientId)); const units=clinics();
    showModal('Registrar contato',`<form id="contact-form"><p>${esc(patient?.name||'Paciente')}</p><label>Clínica<select name="clinic_id" data-theme-select>${units.map(c=>`<option value="${c.id}">${esc(c.name)}</option>`).join('')}</select></label><label>Resultado<select name="result" data-theme-select><option value="completed">Contato realizado</option><option value="no_answer">Sem resposta</option><option value="callback">Retorno combinado</option><option value="wrong_number">Número incorreto</option></select></label><div class="modal-error" role="alert"></div></form>`,`${cancelButton}${saveButton('Salvar registro','contact-form')}`);
    $('#contact-form').addEventListener('submit',async e=>{e.preventDefault();const f=e.currentTarget;try{await request(`${api}pacientes/${patientId}/contatos/`,{method:'POST',body:JSON.stringify({clinic_id:f.elements.clinic_id.value,result:f.elements.result.value,consultation_id:consultationId})});modal.close();await Promise.all([loadPatients(),loadAppointments()]);toast('Contato administrativo registrado.');}catch(error){$('.modal-error',f).textContent=error.message;}});
  }
  async function sendInvite(appointmentId){
    const a=appointments.find(item=>item.id===Number(appointmentId)); if(!a)return;
    showModal('Confirmar convite de pré-consulta',`<div class="confirmation"><p>O convite será enviado pelo WhatsApp para <b>${esc(a.patient)}</b>, no telefone <b>${esc(window.AuroraPhone.display(a.phone))}</b>.</p><p>Esta ação cria ou retoma a jornada da pré-consulta para a consulta existente. Nenhum conteúdo clínico será exibido nesta tela.</p><div class="modal-error" role="alert"></div></div>`,`${cancelButton}<button type="button" class="primary" data-confirm-send="${a.id}">Confirmar e enviar convite</button>`);
  }
  function recoverInvite(appointmentId){
    const a=appointments.find(item=>item.id===Number(appointmentId));if(!a||!a.invite_recovery_available)return;
    showModal('Confirmar recuperação do convite',`<div class="confirmation"><p>A primeira tentativa não teve resultado confirmado. Ela será preservada no histórico.</p><p>Autorizar uma única nova tentativa para <b>${esc(a.patient)}</b>, no número atualizado <b>${esc(window.AuroraPhone.display(a.phone))}</b>?</p><p>Se a mensagem anterior tiver sido entregue, o paciente poderá receber o convite novamente. Uma resposta tardia será deduplicada e não criará outra consulta ou entrevista.</p><div class="modal-error" role="alert"></div></div>`,`${cancelButton}<button type="button" class="primary" data-confirm-recovery="${a.id}">Autorizar uma nova tentativa</button>`);
  }
  async function cancelAppointment(id){
    const a=appointments.find(item=>item.id===Number(id));if(!a)return;
    showModal('Cancelar consulta',`<p>Confirme o cancelamento da consulta de <b>${esc(a.patient)}</b>, em ${esc(humanDate(a.date))} às ${esc(a.time)}.</p><div class="modal-error" role="alert"></div>`,`${cancelButton}<button type="button" class="primary" data-confirm-cancel="${a.id}">Confirmar cancelamento</button>`);
  }
  async function postCancel(id,button){
    setBusy(button,true);try{await request(`${api}consultas/${id}/cancelar/`,{method:'POST',body:JSON.stringify({})});modal.close();await Promise.all([loadAppointments(),loadPatients()]);$('#operation-panel').hidden=true;toast('Consulta cancelada. O histórico foi preservado.');}
    catch(error){$('.modal-error',modal).textContent=error.message;setBusy(button,false);}
  }
  async function postInvite(id,button){
    const a=appointments.find(item=>item.id===Number(id));if(!a)return;setBusy(button,true);
    try{await request(a.whatsapp_start_url,{method:'POST',body:JSON.stringify({recipient:a.phone,confirm_send:true})});modal.close();await loadAppointments();toast('Convite colocado na fila de envio.');drawOperation(id);}
    catch(error){$('.modal-error',modal).textContent=error.message;setBusy(button,false);}
  }
  async function postRecovery(id,button){
    const a=appointments.find(item=>item.id===Number(id));if(!a?.whatsapp_recovery_url)return;setBusy(button,true);
    try{await request(a.whatsapp_recovery_url,{method:'POST',body:JSON.stringify({confirm_send:true})});modal.close();await loadAppointments();toast('Uma única recuperação foi autorizada e colocada na fila.');drawOperation(id);}
    catch(error){$('.modal-error',modal).textContent=error.message;setBusy(button,false);}
  }
  function onClick(event){
    const nav=event.target.closest('[data-view]');if(nav){showView(nav.dataset.view);return;}
    const periodButton=event.target.closest('[data-period]');if(periodButton){period=periodButton.dataset.period;$$('[data-period]').forEach(b=>{b.classList.toggle('active',b===periodButton);b.setAttribute('aria-pressed',String(b===periodButton));});drawQueue();return;}
    const day=event.target.closest('[data-day]');if(day){selectedDay=day.dataset.day;drawAgenda();return;}
    const patientButton=event.target.closest('[data-open-patient],[data-patient]');if(patientButton){const id=patientButton.dataset.openPatient||patientButton.dataset.patient;dirState.patient=Number(id);showView('patients');openPatient(id);return;}
    const operation=event.target.closest('[data-open-operation]');if(operation){drawOperation(operation.dataset.openOperation);return;}
    const row=event.target.closest('[data-appointment]');if(row){selected=Number(row.dataset.appointment);drawOperation(selected);return;}
    const action=event.target.closest('[data-action]');if(action){const name=action.dataset.action;
      if(name==='new-patient'){newPatient();return;} if(name==='new-appointment'){appointmentModal(null,action.dataset.patientId||null);return;}
      if(name==='edit-patient'){request(`${api}pacientes/${action.dataset.patientId}/`).then(p=>newPatient({...p,clinic_id:p.clinics?.[0]?.id})).catch(error=>toast(error.message));return;}
      if(name==='record-contact'){contactModal(action.dataset.patientId,action.dataset.consultationId||null);return;}
      if(name==='reschedule'){const a=appointments.find(x=>x.id===Number(action.dataset.id));appointmentModal(a);return;}
      if(name==='send-invite'){sendInvite(action.dataset.id);return;}
      if(name==='recover-invite'){recoverInvite(action.dataset.id);return;}
      if(name==='whatsapp-status'){const a=appointments.find(x=>x.id===Number(action.dataset.id));request(a.whatsapp_status_url).then(data=>{const labels={sem_pre_consulta:'não iniciada',pendente:'preparação pendente',convite_na_fila:'convite na fila',enviando_convite:'enviando convite',convite_aguardando_retentativa:'aguardando nova tentativa',falha_no_convite:'falha no convite',confirmar_resultado_do_convite:'conferir resultado do convite',aguardando_aceite:'aguardando aceite',em_andamento:'em andamento',aguardando_confirmacao:'aguardando confirmação',pausada:'pausada',concluida:'concluída',recusada:'recusada',cancelada:'cancelada'};toast(`Pré-consulta: ${labels[data.status]||'em acompanhamento'}.`);}).catch(error=>toast(error.message));return;}
      if(name==='cancel-appointment'){cancelAppointment(action.dataset.id);return;}
      if(name==='close-operation'){selected=null;$('#operation-panel').hidden=true;drawQueue();return;}
      if(name==='toggle-filters'){$('#queue-filters').hidden=!$('#queue-filters').hidden;return;}
      if(name==='clear-filters'){queueState={q:'',clinic:'',doctor:'',status:''};$('#queue-search').value='';$('#clinic-filter').value='';$('#doctor-filter').value='';$('#status-filter').value='';drawQueue();return;}
      if(name==='refresh'){loadAppointments().then(()=>toast('Dados atualizados.')).catch(error=>toast(error.message));return;}
      if(name==='week-prev'||name==='week-next'){selectedDay=iso(shift(dateFrom(selectedDay),name==='week-prev'?-7:7));drawAgenda();return;}
      if(name==='week-today'){selectedDay=iso(today);drawAgenda();return;}
      if(name==='modal-close'){modal.close();return;}
    }
    const confirm=event.target.closest('[data-confirm-send]');if(confirm){postInvite(confirm.dataset.confirmSend,confirm);return;}
    const recovery=event.target.closest('[data-confirm-recovery]');if(recovery){postRecovery(recovery.dataset.confirmRecovery,recovery);return;}
    const cancel=event.target.closest('[data-confirm-cancel]');if(cancel){postCancel(cancel.dataset.confirmCancel,cancel);return;}
  }
  function onInput(event){
    if(event.target.id==='queue-search'){queueState.q=event.target.value;drawQueue();}
    if(event.target.id==='patient-search'){dirState.q=event.target.value;clearTimeout(refreshTimer);refreshTimer=setTimeout(()=>loadPatients().catch(error=>toast(error.message)),220);}
  }
  function onChange(event){
    if(event.target.id==='header-clinic'){queueState.clinic=event.target.value;dirState.clinic=event.target.value;$('#clinic-filter').value=event.target.value;const doctor=$('#doctor-filter');doctor.innerHTML='<option value="">Todos os médicos</option>'+doctors(event.target.value).map(d=>`<option value="${d.id}">${esc(d.name)}</option>`).join('');drawQueue();if(view==='agenda')drawAgenda();if(view==='patients')loadPatients().catch(error=>toast(error.message));}
    if(event.target.id==='clinic-filter'){queueState.clinic=event.target.value;const doctor=$('#doctor-filter');doctor.innerHTML='<option value="">Todos os médicos</option>'+doctors(event.target.value).map(d=>`<option value="${d.id}">${esc(d.name)}</option>`).join('');drawQueue();}
    if(event.target.id==='doctor-filter'){queueState.doctor=event.target.value;drawQueue();}
    if(event.target.id==='status-filter'){queueState.status=event.target.value;drawQueue();}
    if(event.target.id==='patient-clinic'){dirState.clinic=event.target.value;loadPatients().catch(error=>toast(error.message));}
    if(event.target.id==='patient-filter'){dirState.filter=event.target.value;loadPatients().catch(error=>toast(error.message));}
    if(event.target.id==='agenda-clinic'||event.target.id==='agenda-doctor')drawAgenda();
  }
  document.addEventListener('click',onClick);document.addEventListener('input',onInput);document.addEventListener('change',onChange);
  window.addEventListener('keydown',event=>{if(event.key==='Escape'&&$('#operation-panel')&&!$('#operation-panel').hidden){$('#operation-panel').hidden=true;selected=null;drawQueue();}});
  window.setInterval(()=>{if(document.visibilityState==='visible')loadAppointments().catch(()=>{});},15000);
  async function init(){
    try{await loadReference();await Promise.all([loadAppointments(),loadPatients()]);showView(location.hash==='#agenda'?'agenda':'central');}
    catch(error){$('#connection-state').textContent='Falha ao carregar';$('#queue-rows').innerHTML=`<div class="empty-state" role="alert">Não foi possível carregar os dados: ${esc(error.message)} <button class="outline" data-action="refresh">Tentar novamente</button></div>`;}
  }
  init();
})();
