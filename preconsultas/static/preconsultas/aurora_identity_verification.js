(() => {
  'use strict';
  const card = document.querySelector('#wa-identity-operations');
  const testCard = document.querySelector('#wa-test-identity-operations');
  if (!card) return;
  const $ = (selector, scope = card) => scope.querySelector(selector);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const csrf = document.querySelector('input[name=csrfmiddlewaretoken]')?.value || '';
  const challengeInMemory = new Map();
  const listUrl = '/recepcao/api/whatsapp/verificacoes-identidade/';
  const testListUrl = '/recepcao/api/whatsapp/aceites-homologacao/';
  let refreshTimer;
  let testRefreshTimer;

  async function request(url, options = {}) {
    const headers = {'Accept':'application/json', ...(options.body ? {'Content-Type':'application/json','X-CSRFToken':csrf} : {})};
    const response = await fetch(url, {credentials:'same-origin', headers, ...options});
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.status || `Falha (${response.status})`);
    return data;
  }

  function eventCard(item) {
    const clinic = `<span>${esc(item.clinic_name)}</span>`;
    const expiry = new Date(item.expires_at).toLocaleString('pt-BR', {dateStyle:'short', timeStyle:'short'});
    const challenge = challengeInMemory.get(item.event);
    let body = '';
    if (item.result === 'reprocessed') {
      const stage = item.current_stage === 'P1' ? 'P1 iniciada' : (item.interview_state === 'in_progress' ? 'entrevista em andamento' : 'consentimento processado');
      const delivery = ({pending:'pergunta na fila', sending:'pergunta sendo enviada', accepted:'pergunta aceita pelo provedor', uncertain:'resultado do envio incerto', failed:'falha no envio'})[item.first_question_delivery] || 'pergunta ainda não registrada na fila';
      body = `<div class="identity-outcome"><strong>Identidade associada e evento original reprocessado</strong><p>Entrevista: ${esc(stage)} · primeira pergunta: ${esc(delivery)}.</p><small>O status confirma processamento e aceite pelo provedor quando disponível; não representa confirmação de leitura pelo destinatário.</small></div>`;
    } else if (challenge) {
      body = `<div class="identity-step"><strong>1. Faça a ligação agora</strong><p>Ligue para o telefone cadastrado <b>${esc(item.masked_phone)}</b>, leia o desafio abaixo e peça que a pessoa o repita. Confirme também que ela enviou o ACEITO preservado. Não use WhatsApp para transmitir o desafio.</p><output class="identity-challenge" aria-label="Desafio temporário">${esc(challenge.code)}</output><small>Válido até ${esc(new Date(challenge.expires_at).toLocaleTimeString('pt-BR', {hour:'2-digit',minute:'2-digit'}))}. O código fica somente nesta tela e não pode ser recuperado após fechá-la.</small>
        <form class="identity-complete" data-proof="${challenge.proof}"><label>Referência do registro externo da ligação<input name="call_reference" required minlength="6" maxlength="120" autocomplete="off" placeholder="Referência no sistema de chamadas"></label><label>SHA-256 do artefato revisável<input name="evidence_sha256" required minlength="64" maxlength="64" pattern="[a-f0-9]{64}" autocomplete="off" placeholder="64 caracteres hexadecimais"></label><p class="identity-hint">Guarde o áudio ou registro em local corporativo com acesso controlado. A Aurora armazena somente a referência e o hash.</p><button class="primary" type="submit">Registrar ligação para revisão</button><span class="identity-error" role="alert"></span></form></div>`;
    } else if (item.can_start) {
      const reviewRule = item.single_operator
        ? 'No modo piloto, a mesma pessoa autorizada pode revisar a própria evidência após a ligação.'
        : 'O padrão exige revisão por outra pessoa da recepção.';
      body = `<p>O ACEITO autenticado está preservado, mas o PN recebido não corresponde de forma verificável ao cadastro. Faça uma ligação para o número cadastrado, confirme o desafio durante a chamada e guarde uma referência verificável. ${reviewRule}</p><button class="primary" type="button" data-identity-start="${item.event}" data-patient="${item.patient}" data-clinic="${item.clinic}">Iniciar verificação por ligação</button>`;
    } else if (item.proof_state === 'awaiting_review' && item.can_review) {
      const reviewHeading = item.single_operator ? 'Conferência da evidência da chamada · piloto' : 'Revisão por segundo operador';
      const reviewInstructions = item.single_operator
        ? 'Confira o registro externo da ligação e o desafio confirmado. A referência é'
        : 'Peça a outro operador para conferir o registro externo da ligação. A referência é';
      body = `<div class="identity-step"><strong>${reviewHeading}</strong><p>${reviewInstructions} <code>${esc(item.call_reference || 'consultar detalhes')}</code>. ${item.single_operator ? 'Este modo é restrito ao piloto e depende de configuração explícita; o padrão do sistema exige revisão independente.' : 'Quem iniciou ou registrou a ligação não pode revisar.'}</p><button type="button" class="outline" data-identity-details="${item.proof}">Abrir conferência</button><div class="identity-review" id="identity-review-${item.proof}"></div></div>`;
    } else if (item.proof_state === 'awaiting_review') {
      body = '<p class="identity-hint">A confirmação da ligação foi registrada. A revisão precisa ser feita por outra pessoa da recepção vinculada a esta clínica.</p>';
    } else {
      body = '<p class="identity-hint">Uma verificação já foi iniciada. Conclua a ligação na mesma sessão do navegador; o desafio não pode ser recuperado.</p>';
    }
    return `<article class="identity-item"><div class="identity-person"><span class="identity-avatar" aria-hidden="true">${esc((item.patient_name || '?').trim().split(/\s+/).slice(0,2).map(x=>x[0]).join('').toUpperCase())}</span><div><h3>${esc(item.patient_name)}</h3><p>${clinic} · ${esc(item.masked_phone)}</p><small>Recebida ${esc(new Date(item.received_at).toLocaleString('pt-BR', {dateStyle:'short',timeStyle:'short'}))} · retenção até ${esc(expiry)}</small></div></div><div class="identity-content">${body}</div></article>`;
  }

  async function load() {
    try {
      const data = await request(listUrl);
      if (data.status === 'disabled') {
        card.hidden = true;
        clearTimeout(refreshTimer);
        return;
      }
      card.hidden = !data.events?.length && !$('#wa-identity-result').textContent;
      $('#wa-identity-items').innerHTML = (data.events || []).map(eventCard).join('');
      if (data.events?.length) clearTimeout(refreshTimer);
      else refreshTimer = setTimeout(load, 12000);
    } catch (error) {
      card.hidden = true;
      clearTimeout(refreshTimer);
      refreshTimer = setTimeout(load, 30000);
    }
  }

  function testEventCard(item) {
    const time = new Date(item.received_at).toLocaleString('pt-BR', {dateStyle:'short', timeStyle:'short'});
    if (item.result === 'reprocessed') {
      const stage = item.current_stage === 'P1' ? 'P1 iniciada' : (item.interview_state || 'aguardando worker');
      const delivery = ({pending:'na fila', sending:'sendo enviada', accepted:'aceita pelo provedor', uncertain:'resultado incerto', failed:'falhou'})[item.first_question_delivery] || 'ainda não enfileirada';
      return `<article class="identity-item"><div class="identity-person"><div><h3>Evento ${esc(item.correlation)}</h3><p>${esc(item.patient_name)} · ${esc(item.masked_phone)} · ${esc(item.clinic_name)}</p><small>Consulta ${Number(item.consultation)} · recebido ${esc(time)} · inbox ${esc(item.inbox_state || 'registrado')}</small></div></div><div class="identity-content"><div class="identity-outcome"><strong>Resposta preservada reprocessada</strong><p>Entrevista: ${esc(stage)} · P1: ${esc(delivery)}. Aceita pelo provedor não significa entregue ou lida.</p></div></div></article>`;
    }
    return `<article class="identity-item"><div class="identity-person"><div><h3>Resposta pendente · ${esc(item.correlation)}</h3><p>${esc(item.patient_name)} · ${esc(item.masked_phone)} · ${esc(item.clinic_name)}</p><small>Consulta ${Number(item.consultation)} · recebida ${esc(time)}</small></div></div><div class="identity-content"><form class="test-identity-link-form" data-event="${Number(item.event)}"><div class="identity-step"><p>O remetente será associado exatamente como recebido ao cadastro permitido deste piloto. A ação fica registrada para seu usuário e pode aplicar o consentimento e enviar a primeira pergunta ao número mascarado.</p><button class="primary" type="submit">Corrigir vínculo e continuar</button><span class="identity-error" role="alert"></span></div></form></div></article>`;
  }

  async function loadTest() {
    if (!testCard) return;
    try {
      const data = await request(testListUrl);
      $('#wa-test-identity-items', testCard).innerHTML = (data.events || []).map(testEventCard).join('');
      testCard.hidden = !data.events?.length && !$('#wa-test-identity-result', testCard).textContent;
      clearTimeout(testRefreshTimer);
      const waiting = (data.events || []).some(item => item.result === 'pending'
        || (item.result === 'reprocessed' && item.current_stage !== 'P1'
            && !['declined','cancelled','completed'].includes(item.interview_state))
        || ['pending','sending'].includes(item.first_question_delivery));
      if (waiting) testRefreshTimer = setTimeout(loadTest, 5000);
    } catch {
      testCard.hidden = true;
      clearTimeout(testRefreshTimer);
      testRefreshTimer = setTimeout(loadTest, 30000);
    }
  }

  card.addEventListener('click', async event => {
    const start = event.target.closest('[data-identity-start]');
    if (start) {
      start.disabled = true;
      try {
        const result = await request('/pilot/whatsapp/identity-proof/', {method:'POST', body:JSON.stringify({
          event:Number(start.dataset.identityStart), patient:Number(start.dataset.patient), clinic:Number(start.dataset.clinic),
        })});
        challengeInMemory.set(Number(start.dataset.identityStart), {proof:result.proof,code:result.challenge,expires_at:result.expires_at});
        await load();
      } catch (error) {
        start.disabled = false;
        window.alert(`Não foi possível iniciar: ${error.message}`);
      }
      return;
    }
    const detailsButton = event.target.closest('[data-identity-details]');
    if (detailsButton) {
      detailsButton.disabled = true;
      try {
        const proof = Number(detailsButton.dataset.identityDetails);
        const details = await request(`/pilot/whatsapp/identity-proof/${proof}/`);
        const pane = $(`#identity-review-${proof}`);
        pane.innerHTML = `<p>Ligação registrada em ${esc(new Date(details.call_verified_at).toLocaleString('pt-BR'))}. Confira o artefato corporativo associado à referência acima e informe o SHA-256 calculado diretamente do artefato.</p><form class="identity-review-form" data-proof="${proof}"><label>SHA-256 conferido no artefato externo<input name="evidence_sha256" required minlength="64" maxlength="64" pattern="[a-f0-9]{64}" autocomplete="off" placeholder="64 caracteres hexadecimais"></label><label class="identity-confirm"><input type="checkbox" required> Conferi a evidência externa e confirmei o desafio da ligação.</label><button class="primary" type="submit">Confirmar associação e reprocessar</button><span class="identity-error" role="alert"></span></form>`;
      } catch (error) {
        window.alert(`A revisão não está disponível: ${error.message}`);
        await load();
      }
    }
  });

  card.addEventListener('submit', async event => {
    const form = event.target.closest('.identity-complete, .identity-review-form');
    if (!form) return;
    event.preventDefault();
    const button = form.querySelector('button[type=submit]');
    const errorNode = form.querySelector('.identity-error');
    button.disabled = true;
    errorNode.textContent = '';
    const hash = form.elements.evidence_sha256.value.trim();
    try {
      if (form.matches('.identity-complete')) {
        const eventId = [...challengeInMemory.entries()].find(([, active]) =>
          active.proof === Number(form.dataset.proof))?.[0];
        const challenge = challengeInMemory.get(eventId);
        if (!challenge || challenge.proof !== Number(form.dataset.proof)) throw new Error('Desafio indisponível; atualize a verificação.');
        const completed = await request(`/pilot/whatsapp/identity-proof/${challenge.proof}/complete/`, {method:'POST', body:JSON.stringify({
          challenge:challenge.code, call_reference:form.elements.call_reference.value.trim(), evidence_sha256:hash,
        })});
        challengeInMemory.delete(eventId);
        $('#wa-identity-result').textContent = completed.single_operator_review
          ? 'Ligação e evidência registradas. Confira o registro externo na conferência do piloto para concluir o vínculo e reprocessar o evento.'
          : 'Ligação registrada. O evento permanece preservado enquanto aguarda revisão independente.';
      } else {
        const result = await request(`/pilot/whatsapp/identity-proof/${form.dataset.proof}/review/`, {method:'POST', body:JSON.stringify({evidence_sha256:hash})});
        $('#wa-identity-result').textContent = result.replay === 'queued_for_worker'
          ? 'Associação auditada. O evento original foi reprocessado e entrou no fluxo do worker; a Aurora atualizará o acompanhamento operacional.'
          : 'Revisão registrada.';
      }
      await load();
    } catch (error) {
      errorNode.textContent = `Não foi possível concluir: ${error.message}`;
      button.disabled = false;
    }
  });

  if (testCard) {
    testCard.addEventListener('submit', async event => {
      const form = event.target.closest('.test-identity-link-form');
      if (!form) return;
      event.preventDefault();
      const button = form.querySelector('button[type=submit]');
      const errorNode = form.querySelector('.identity-error');
      button.disabled = true;
      errorNode.textContent = '';
      try {
        const result = await request('/recepcao/api/whatsapp/aceites-homologacao/continuar/', {
          method:'POST', body:JSON.stringify({event:Number(form.dataset.event), confirm:true}),
        });
        $('#wa-test-identity-result', testCard).textContent = result.status === 'recorded'
          ? 'Vínculo operacional registrado. A resposta original foi reprocessada; aguardando o Celery e o estado da P1.'
          : 'A resposta original já foi reprocessada. Acompanhe o envio da P1 abaixo.';
        await loadTest();
      } catch (error) {
        errorNode.textContent = `Não foi possível vincular: ${error.message}`;
        button.disabled = false;
      }
    });
    $('#wa-test-identity-refresh', testCard)?.addEventListener('click', loadTest);
    loadTest();
  }

  $('#wa-identity-refresh').addEventListener('click', load);
  load();
})();
