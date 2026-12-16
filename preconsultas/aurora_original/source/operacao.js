let wide=false,editor='',historyMode=0,activeOp=-1
const milestones=['Agendamento','Preparação do convite','Envio ao provedor','Entrega','Consentimento','Início da entrevista','Coleta','Confirmação final','Entrevista','Publicação médica']
const captions=['Agendado','Convite preparado','Envio aceito pelo provedor','Entrega confirmada','Consentimento aceito','Entrevista iniciada','Coleta registrada','Confirmação recebida','Entrevista concluída','Disponível ao médico']
const cases={
new:[1,7,1,'Convite pendente','Prepare o convite para que a equipe possa enviá-lo depois.','Preparar convite','ready'],
ready:[1,10,2,'Convite preparado','Confira o destino antes de solicitar o envio.','Solicitar envio','accepted'],
accepted:[2,11,3,'Entrega não confirmada','O provedor aceitou o envio. Aguarde a confirmação de entrega, sem reenviar.','Consultar entrega',''],
uncertain:[2,12,2,'Envio incerto','O provedor não retornou o resultado. Consulte a tentativa antes de qualquer reenvio.','Verificar resultado','accepted'],
failed:[5,5,2,'Falha no envio','O convite não foi aceito. Confira o telefone antes de uma nova tentativa.','Conferir contato','checked'],
checked:[5,5,2,'Contato conferido','A tentativa anterior falhou. Uma nova solicitação está disponível.','Tentar novamente','accepted'],
waiting:[2,1,4,'Sem resposta','O convite foi entregue. Verifique as tentativas anteriores antes de contatar o paciente.','Registrar contato',''],
consent:[2,2,4,'Consentimento pendente','A decisão cabe ao paciente. Aguarde a manifestação dele.','Ver histórico',''],
refused:[7,13,4,'Consentimento recusado','Participação encerrada. A consulta permanece agendada. Não há novo convite previsto.','Ver histórico',''],
running:[3,0,6,'Entrevista em andamento','O paciente está participando. Nenhuma intervenção necessária.','Ver jornada',''],
paused:[3,6,6,'Entrevista pausada','Somente o paciente pode retomar. A recepção pode registrar uma tentativa de contato.','Registrar contato',''],
processing:[3,14,6,'Documento em processamento','Um documento foi recebido. Aguarde o processamento automático.','Consultar processamento','running'],
unreadable:[3,3,6,'Documento ilegível','O processamento falhou. A recepção pode preparar uma solicitação de nova cópia.','Preparar solicitação','replacement'],
replacement:[3,15,6,'Solicitação preparada','O arquivo precisa ser substituído. Registre o contato administrativo com o paciente.','Registrar contato',''],
missing:[3,4,6,'Documento ausente','O paciente ainda precisa enviar o documento solicitado.','Registrar contato',''],
received:[3,8,6,'Documento recebido','A recepção pode registrar o recebimento, sem acessar o conteúdo.','Confirmar recebimento','processing'],
final:[3,16,7,'Confirmação final','O paciente precisa confirmar a entrevista. Aguarde o retorno.','Ver jornada',''],
done:[4,17,9,'Aguarda publicação','A coleta terminou. A disponibilização depende do médico responsável.','Ver jornada',''],
published:[4,0,10,'Sem pendências','Entrevista concluída e material disponibilizado ao médico.','Ver histórico',''],
cancelled:[8,18,1,'Atendimento cancelado','O compromisso foi cancelado. Nenhuma ação de comunicação disponível.','Ver histórico','']
}
states.push('Recusada','Cancelado')
Object.assign(issues,{6:'Entrevista pausada',10:'Convite preparado',11:'Entrega não confirmada',12:'Envio incerto',13:'Consentimento recusado',14:'Em processamento',15:'Solicitação preparada',16:'Confirmação final',17:'Aguarda publicação',18:'Cancelado'})
toneInit()
function toneInit(){colors.push('#f3e9ed #88435e','#e8ebe9 #51635b')}
const caseMap=['waiting','failed','unreadable','done','consent','received','paused','missing','new','published','running','uncertain','published','ready','published','new','published','new']
function assignOp(p,key){
 p.op=key;[p.s,p.k]=cases[key];p.prepared=key==='ready'
 p.file=({received:'Recebido',processing:'Em processamento',missing:'Ausente',replacement:'Nova cópia pendente',unreadable:'Ilegível',done:'2 processados',published:'2 processados'})[key]|| (p.processed?'Processado':'Sem solicitação')
}
function setupOp(p){
 if(p.op)return
 let key=caseMap[p.id]
 if(p.createdHere)key=p.prepared?'ready':'new'
 if(!key)key=p.s===4?'published':'new'
 assignOp(p,key)
 const date=short(p.day<today?p.day:today)
 let ev=[]
 function add(t,msg,who='Sistema',category='Jornada'){ev.unshift([t,msg,who,category,date,false])}
 for(let i=0;i<cases[key][2];i++){
 if(i===2)add('07:12','Envio solicitado','Juliana Mota','Envios')
 add(p.createdHere?now:['07:00','07:10','07:13','07:15','07:32','07:34','08:10','08:26','08:30','08:45'][i],captions[i],i===0?'Juliana Mota':i===2||i===3?'Provedor':i===4||i===7?'Paciente':i===9?'Equipe médica':'Sistema',i>0&&i<4?'Envios':'Jornada')
 if(i===5&&['published','done'].includes(key)){add('07:54','Dois documentos recebidos');add('08:03','Processamento concluído')}
 }
 if(['failed','uncertain'].includes(key)){add('07:12','Envio solicitado','Juliana Mota','Envios');add('07:14',cases[key][3],'Sistema','Envios')}
 if(key==='waiting')add('08:25','Ligação não atendida','Juliana Mota','Contatos')
 if(key==='consent')add('07:40','Retorno recebido · decisão pendente','Paciente')
 if(key==='refused')add('07:41','Participação recusada','Paciente')
 if(key==='paused')add('08:18','Entrevista pausada')
 if(['processing','received','unreadable'].includes(key))add('08:10','Documento recebido')
 if(key==='unreadable')add('08:12','Falha no processamento')
 if(key==='processing')add('08:11','Processamento iniciado')
 if(key==='final')add('08:14','Confirmação final solicitada')
 if(p.createdHere)ev.forEach(e=>e[5]=true)
 p.events=ev
}
people.slice(-3).forEach((p,i)=>caseMap[p.id]=['refused','processing','final'][i])
people.forEach(setupOp)
let archived={...people[8],id:people.length,day:'2026-12-11',cancelled:true,events:[['08:15','Atendimento cancelado','Juliana Mota','Jornada','11/12/2026',false],['07:00','Agendamento criado','Juliana Mota','Jornada','11/12/2026',false]]}
assignOp(archived,'cancelled');people.push(archived)
function journal(p,msg,cat='Jornada',author='Juliana Mota'){
 p.events.unshift([now,msg,author,cat,short(today),true])
}
function flow(p){
 let count=cases[p.op][2]
 return milestones.map((m,i)=>{
 let state=i<count?'done':i===count?'wait':'future',label=i<count?'Confirmado':i===count?'Aguardando':'A seguir'
 if(i>=count&&['refused','cancelled'].includes(p.op)){state='skip';label='Não se aplica'}
 if(p.cancelled){state=i?'skip':'fail';label=i?'Encerrado':'Cancelado'}
 if(i===4&&p.op==='refused'){state='fail';label='Recusado'}
 if(i===2&&['failed','checked'].includes(p.op)){state='fail';label='Falhou'}
 if(i===2&&p.op==='uncertain')label='Incerto'
 if(i===3&&p.op==='accepted')label='Sem confirmação'
 if(i===4&&count>4)label='Aceito'
 if(i===6&&count===6)label=p.op==='paused'?'Pausada':'Em andamento'
 if(i===9&&count===10)label='Disponível'
 return {m,state,label}
 })
}
const contacts=['Tentativa de ligação','Ligação atendida','Ligação não atendida','Contato administrativo realizado','Retorno combinado']
const notes=['Preferência por contato de manhã','Preferência por contato à tarde','Solicitou confirmação do horário','Solicitou orientações de acesso à unidade','Conferir telefone cadastrado','Solicitou informações sobre reagendamento']
function timeline(p){
 let groups=['Tudo','Envios','Contatos','Notas']
 return '<div class="op-tabs">'+groups.map((g,i)=>B('opTab'+i,g,'',i===historyMode?'on':'')).join('')+'</div>'+ (p.events.filter(e=>!historyMode||e[3]===groups[historyMode]).map(([t,msg,who,cat,date,sim])=>'<div class="op-event '+(sim!==false?'sim':'')+'"><b>'+esc(msg)+'</b><small>'+(date||short(today))+' · '+t+' · '+(who||'Juliana Mota')+(sim!==false?' · <em>Simulação</em>':'')+'</small></div>').join('')||'<small>Nenhum registro nesta categoria.</small>')
}
function opForm(p){
 if(!editor)return ''
 if(editor==='reminder')return '<form class="editor" id="opForm"><h3>Preparar lembrete</h3><p>O lembrete ficará pendente de autorização. Nenhuma mensagem será enviada.</p><div class="between">'+B('opDismiss','Voltar')+'<button type="submit" class="primary">Preparar</button></div></form>'
 if(editor==='cancel')return '<form class="editor" id="opForm"><h3>Cancelar este atendimento?</h3><p>'+p.name+' · '+short(p.day)+' · '+p.time+'</p><p>O histórico continuará disponível em Cancelados.</p><div class="between">'+B('opDismiss','Manter consulta')+'<button class="primary">Confirmar cancelamento</button></div></form>'
 let select=editor==='contact'||editor==='note',arr=editor==='note'?notes:contacts
 let label=select?editor==='note'?'Observação administrativa':'Registro de contato':cases[p.op][5]
 return '<form class="editor" id="opForm"><h3>'+label+'</h3>'+(select?'<label>'+(editor==='note'?'Assunto administrativo':'Resultado')+'<select required name="kind">'+opts(arr,'','Selecione')+'</select></label><div id="returnTime"></div>':'<p>'+p.channel+' · '+p.phone+'</p><p>'+({checked:'Confirme que conferiu o telefone. Esta ação não reenvia o convite.',accepted:'A simulação registra o aceite do provedor. A entrega continuará sem confirmação.',running:'Simular consulta ao serviço com retorno de processamento concluído.',replacement:'A solicitação ficará preparada, sem envio.',ready:'O convite ficará pronto, sem envio.',processing:'Registrar apenas o recebimento do documento.'}[cases[p.op][6]]||'Consultar o provedor sem repetir o envio.')+'</p>')+'<div class="between">'+B('opDismiss','Cancelar')+'<button type="submit" class="primary">'+(select?'Salvar registro':'Confirmar simulação')+'</button></div></form>'
}
let audit=null
function detail(){
 let p=audit||P(),side=$('aside')
 if(activeOp!==p?.id){editor='';historyMode=0;activeOp=p?.id;side.scrollTop=0}
 side.classList.toggle('show',opened)
 document.body.classList.toggle('deep',wide&&!!p)
 if(!p){side.innerHTML='<div class="empty">Selecione um atendimento.<br>'+B('opArchive','Cancelados','history','text')+'<div id="archiveList"></div></div>';return}
 setupOp(p)
 let [,k,count,title,help,cta,target]=cases[p.op],steps=flow(p),last=p.events[0],read=p.cancelled
 let hint=risk(p)?(late(p)?'Horário ultrapassado há '+(mins(now)-mins(p.time))+' min':'Consulta em '+(mins(p.time)-mins(now))+' min'):''
 let mainAction=target?'opAction':cta==='Registrar contato'?'opContact':cta==='Ver jornada'?'opJourney':p.op==='accepted'?'opCheck':'opHistory'
 let warnings=clashes(p).length&&!read?'Possível sobreposição de horários':''
 side.innerHTML=`<div class="op-head"><div class="between"><span class="eyebrow">${short(p.day)} · ${p.time} · ${p.len} min</span><div class="row">${B('opExpand',wide?'Recolher':'Expandir',wide?'chevron-right':'chevron-left','text')}${B('opClose','','x',audit?'tiny':'mobile tiny','Voltar à lista')}</div></div>
 <div class="row profile">${avatar(p)}<div class="grow"><h2>${p.name}</h2><p>${p.phone} · ${p.channel}</p></div>${read?'':B('opFlag','','flag',p.pri?'priority tiny':'tiny',p.pri?'Remover prioridade':'Marcar prioridade')}</div></div>
 <div class="op-main"><div class="op-top"><div><div class="between">${badge(p)}<span class="urg">${hint}</span></div>
 <div class="info">${I('building-2')}${clinics[p.c]}</div><div class="info">${I('user-round')}${docs[p.d]}</div>
 ${read?'':'<div class="manage">'+B('editBooking','Editar / reagendar','pencil','text')+B('cancelBooking','Cancelar','','bad')+'</div>'}
 ${warnings?'<small class="bad">'+warnings+'</small>':''}</div>
 <div class="box ${[3,5,12,13].includes(k)?'error':!k?'good':[14,17,18].includes(k)?'neutral':''}"><h3 class="row">${I(k?'circle-alert':'circle-check')}${title}</h3><p>${help}</p></div></div>
 <div class="quick">${B(mainAction,cta,target?'arrow-right':mainAction==='opContact'?'phone':'history','primary')+(!read&&mainAction!=='opContact'?B('opContact','','phone','outline','Registrar contato'):'')+(!read?B('opNote','','pencil','outline','Observação administrativa'):'')}</div>
 <div class="between">${p.op==='waiting'?(p.reminder?'<small>Lembrete preparado · sem envio</small>':B('opReminder','Preparar lembrete','clock-3','text')):''}${['ready','waiting'].includes(p.op)?B('opLink','Copiar link fictício','link','text'):''}</div>
 ${opForm(p)}
 <div class="op-strip" aria-hidden="true">${steps.map(s=>'<i class="'+s.state+'"></i>').join('')}</div>
 <div class="op-facts">${[['send','Envio',read?'Encerrado':count>=3?'Aceito':k===12?'Incerto':k===5?'Falhou':'Não enviado'],['message-circle','Entrega',count>=4?'Confirmada':count===3||k===12?'Não confirmada':'Sem registro'],['shield-check','Consentimento',k===13?'Recusado':count>4?'Aceito':count===4?'Aguardando':'Sem registro'],['file-text','Documentos',p.file]].map(x=>'<div><small>'+I(x[0])+x[1]+'</small>'+x[2]+'</div>').join('')}</div>
 <div class="last"><div class="between"><span class="eyebrow">Última interação</span><small>${last[4]||short(today)} · ${last[0]}</small></div><p>${esc(last[1])}</p><small>${last[2]||'Juliana Mota'}${last[5]!==false?' · Simulação':''}</small></div>
 ${wide?`<details open id="journey"><summary>Jornada operacional</summary><div class="op-flow">${steps.map(s=>'<div class="stage '+s.state+'">'+I(({done:'circle-check',wait:'clock-3',fail:'circle-alert',skip:'x',future:'circle-dashed'})[s.state])+s.m+'<span>'+s.label+'</span></div>').join('')}</div></details>
 <details open id="historyOp"><summary>Histórico de relacionamento <span class="count">${p.events.length}</span></summary><div id="feed">${timeline(p)}</div></details>
 <details><summary>Observações administrativas</summary><div>${p.events.filter(e=>e[3]==='Notas').map(e=>'<p class="info">'+esc(e[1])+' · '+e[2]+' · '+e[4]+' '+e[0]+'</p>').join('')||'<p class="sub">Nenhuma observação registrada.</p>'}${read?'':B('opNote','Adicionar observação','plus','text')}</div></details>`:B('opExpand','Jornada e histórico','history','op-more')}
 <div class="between group"><small>Dados fictícios · sem envio real</small>${B('opArchive',audit?'Voltar à seleção':'Cancelados','history','text')}</div><div id="archiveList"></div></div>`
 side.querySelector('[data-a=opExpand]').setAttribute('aria-expanded',wide)
}
function reveal(sel){
 let el=$(sel);if(!el)return
 el.tabIndex=-1;el.focus({preventScroll:true});el.scrollIntoView({block:'nearest'})
}
function opClick(a,n){
 let p=audit||P()
 if(a==='opClose'){opened=false;audit=null;detail();$('.entry.active,.appt.sel')?.scrollIntoView({block:'nearest'});return}
 if(a==='opArchive'){
 if(audit){audit=null;detail();return}
 let arr=people.filter(x=>x.cancelled&&(f.c===''||x.c==f.c)&&(f.d===''||x.d==f.d))
 $('#archiveList').innerHTML=arr.map(x=>B('opPast'+x.id,x.name+' · '+short(x.day)+' · '+x.time,'calendar-days','menu')).join('')||'<small>Nenhum cancelamento neste filtro.</small>';return reveal('#archiveList')
 }
 if(a.startsWith('opPast')){audit=people[n];wide=true;return detail()}
 if(a.startsWith('opTab')){historyMode=n;$('#feed').innerHTML=timeline(p);return reveal('[data-a='+a+']')}
 if(a==='opExpand'){wide=!wide;document.body.classList.toggle('deep',wide);$('.op-head [data-a=opExpand]').innerHTML=I(wide?'chevron-right':'chevron-left')+(wide?'Recolher':'Expandir');let saved=$('#opForm')?.cloneNode(true),choice=$('#opForm select')?.value;detail();if(saved&&$('#opForm')){$('#opForm').replaceWith(saved);if(choice!==undefined)saved.querySelector('select').value=choice}$('aside').scrollTop=0;return reveal('.op-head [data-a=opExpand]')}
 if(a==='opHistory'||a==='opJourney'){wide=true;historyMode=0;detail();return reveal(a==='opHistory'?'#historyOp summary':'#journey summary')}
 if(!p||p.cancelled)return
 if(a==='opLink'){navigator.clipboard.writeText('https://lume.example/convite/demo-'+(p.id+1)).then(()=>toast('Link fictício copiado')).catch(()=>toast('Cópia indisponível'));return}
 if(a==='opFlag'){p.pri=!p.pri;journal(p,p.pri?'Prioridade marcada':'Prioridade removida');list();return}
 if(a==='opCheck'){journal(p,'Entrega consultada · sem confirmação','Envios','Provedor');list();return toast('Entrega ainda não confirmada')}
 if(a==='opDismiss'){editor='';detail();return reveal('.quick button')}
 editor=({opReminder:'reminder',opContact:'contact',opAction:'action',opNote:'note'})[a]||''
 detail();reveal('#opForm select,#opForm button[type=submit]')
}
$('aside').addEventListener('change',e=>{
 if(e.target.name==='kind')$('#returnTime').innerHTML=editor==='contact'&&e.target.value==='4'?'<label>Horário de retorno<input type="time" name="time" required></label>':''
})
$('aside').addEventListener('submit',e=>{
 e.preventDefault()
 let p=P(),data=new FormData(e.target)
 if(!p||audit||activeOp!==p.id||!editor)return
 if(editor==='cancel'){
 p.cancelled=true;p.op='cancelled';p.s=8;p.k=18;journal(p,'Atendimento cancelado');indexDays();editor='';opened=false;list();toast('Atendimento cancelado');return
 }
 if(editor==='reminder'){p.reminder=true;journal(p,'Lembrete preparado · sem envio','Envios')}else if(editor==='action'){
 let target=cases[p.op][6],msg=cases[p.op][5],before=p.op
 if(!target)return
 if(target==='accepted'&&before!=='uncertain'){
 if(p.channel==='WhatsApp'&&!channelUp)return toast('WhatsApp indisponível. Convite preservado.')
 journal(p,'Envio solicitado','Envios')
 }
 if(target==='running')p.processed=true
 assignOp(p,target)
 journal(p,({accepted:'Envio aceito · entrega ainda não confirmada',ready:'Convite preparado',checked:'Telefone conferido',processing:'Recebimento registrado · processamento iniciado',running:'Processamento concluído',replacement:'Solicitação de nova cópia preparada'})[target]||msg,['accepted','ready','checked'].includes(target)?'Envios':'Jornada',target==='accepted'?'Provedor':target==='running'?'Sistema':'Juliana Mota')
 }else{
 let note=editor==='note',msg=(note?notes:contacts)[Number(data.get('kind'))]
 if(!msg)return
 journal(p,msg+(data.get('time')?' · '+data.get('time'):''),note?'Notas':'Contatos')
 }
 editor='';historyMode=0;list();toast('Histórico atualizado · simulação')
})
