const nv=document.createElement('dialog')
nv.id='newVisit';nv.setAttribute('aria-labelledby','nvTitle');document.body.append(nv)
const N=s=>nv.querySelector(s),digits=s=>s.replace(/\D/g,''),canon=s=>norm(s.trim().replace(/\s+/g,' ')),phoneKey=s=>digits(s).replace(/^55(?=\d{10,11}$)/,'')
const types=['Primeira consulta','Retorno','Acompanhamento']
let draftV,lastCreated,channelUp=true
function beginVisit(d,t){
let doctor=d??(f.d!==''?+f.d:0),c=f.c!==''?+f.c:linked[doctor][0]
if(!linked[doctor].includes(c))doctor=linked.findIndex(a=>a.includes(c))
draftV={d:doctor,c,day:planning?day:today,time:t||'11:30',len:30,type:0,mode:'find',pid:null,name:'',phone:'',q:'',prepare:true}
drawVisit()
}
function fieldSelect(label,key,arr,v){return '<label>'+label+'<select name="'+key+'">'+arr.map((x,i)=>x?'<option value="'+i+'" '+(i===v?'selected':'')+'>'+x+'</option>':'').join('')+'</select></label>'}
function drawVisit(){
let v=draftV
nv.innerHTML=`<div class="nv-head between"><div><div class="eyebrow">Lume Saúde &nbsp; / &nbsp; Recepção</div><h2 id="nvTitle">Novo agendamento</h2></div>${B('nvClose','','x','outline','Fechar')}</div>
<form class="nv-grid"><div class="nv-body"><div id="identity"></div>
<div class="nv-section"><h3><span class="step">2</span> Atendimento</h3>
<div class="nv-pair">${fieldSelect('Clínica','c',clinics,v.c)}<div id="docPick"></div></div>
<div class="nv-pair"><label>Data<input name="day" type="date" value="${v.day}" required></label>${fieldSelect('Tipo de atendimento','type',types,v.type)}</div>
<div class="nv-days"></div>
<div class="nv-pair"><label>Início<input name="time" type="time" value="${v.time}" required></label><label>Duração<select name="len">${[15,30,45,60,90].map(x=>'<option value="'+x+'">'+x+' minutos</option>').join('')}</select></label></div>
<div id="busy"></div><div id="overlap" aria-live="polite"></div></div></div>
<div class="nv-side"><div class="eyebrow">Resumo do atendimento</div><div id="receipt"></div>
<div><h3><span class="step">3</span> Pré-consulta</h3>
<div class="between" style="margin-top:12px"><span class="row">${I('message-circle')} WhatsApp</span><button type="button" data-a="nvChannel" title="Alternar conexão simulada"></button></div>
<div class="choices"><label><input type="radio" name="invite" value="yes" checked>Preparar convite</label><label><input type="radio" name="invite" value="no">Deixar para depois</label></div><p id="invHint"></p></div>
<div class="nv-banner"><div role="alert" class="nv-error"></div><button class="primary" type="submit">Confirmar agendamento ${I('arrow-right')}</button><small>Simulação · Nenhuma mensagem será enviada</small></div></div></form>`
N('[name=len]').value=v.len
identity();docPick();refreshVisit()
N('form').onsubmit=commitVisit
if(!nv.open)nv.showModal()
N('#nvSearch').focus({preventScroll:true});nv.scrollTop=0
}
function docPick(){let v=draftV;N('#docPick').innerHTML=fieldSelect('Profissional','d',docs.map((x,i)=>linked[i].includes(v.c)?x:null),v.d)}
function identity(){
let v=draftV,p=patients[v.pid],add=v.mode==='add'
N('#identity').innerHTML=`<div class="between"><h3><span class="step">1</span> Paciente</h3>${B(add?'nvFind':'nvAdd',add?'Buscar cadastro':'Novo paciente',add?'search':'plus','text')}</div>`+(p?`<div class="nv-selected row"><span class="avatar">${p.name[0]}</span><div class="grow"><b>${p.name}</b><small>${p.phone}</small></div>${B('nvFind','Trocar','','text')}</div>`:add?`<div class="nv-pair"><label>Nome completo<input name="name" required maxlength="100" autocomplete="off" placeholder="Nome e sobrenome" value="${esc(v.name)}"></label><label>Telefone com DDD<input name="phone" type="tel" required maxlength="20" placeholder="(11) 90000-0000" value="${esc(v.phone)}"></label></div><div id="duplicates" aria-live="polite"></div>`:`<label class="field">${I('search')}<input id="nvSearch" aria-label="Encontrar paciente" autocomplete="off" placeholder="Buscar por nome ou telefone" value="${esc(v.q)}"></label><div class="nv-results"></div>`)
if(!p)add?duplicates():suggest()
}
function suggest(){
let q=draftV.q.trim(),r=patients.map((p,i)=>canon(p.name).includes(canon(q))||(digits(q)&&digits(p.phone).includes(digits(q)))?B('nvPick'+i,'<span class="avatar">'+p.name[0]+'</span><span>'+p.name+'<small>'+p.phone+'</small></span>'+I('chevron-right'),'','nv-result'):'').filter(Boolean)
N('.nv-results').innerHTML=(q?r:r.slice(0,3)).join('')||B('nvAdd','Nenhum resultado · Cadastrar paciente','plus','text')
}
function matchesV(){let v=draftV;return patients.map((p,i)=>canon(v.name)===canon(p.name)&&phoneKey(v.phone)===phoneKey(p.phone)?i:-1).filter(i=>i>=0)}
function duplicates(){
let ids=matchesV()
N('#duplicates').innerHTML=ids.length?'<div class="nv-alert">Já existe cadastro com este nome e telefone.'+ids.map(i=>B('nvPick'+i,'Usar '+patients[i].name+' · '+patients[i].phone,'user-round','nv-result')).join('')+'<label><input type="checkbox" id="newAnyway" required>Criar outro cadastro mesmo assim</label></div>':''
}
function ticket(v){
let p=patients[v.pid]||v
return `<div class="ticket"><div class="ticket-top">${land}<div class="eyebrow">${v.day?fmt(v.day,{weekday:'long',day:'numeric',month:'short',year:'numeric'}):'Selecione a data'}</div><h2>${v.time||'—'} <span style="font:500 13px Inter;letter-spacing:0">· ${v.len} min</span></h2></div><div class="ticket-info"><strong>${esc(p.name||'Paciente a selecionar')}</strong><div class="info">${I('phone')} ${esc(p.phone||'Telefone do paciente')}</div><div class="info">${I('user-round')} ${docs[v.d]}</div><div class="info">${I('building-2')} ${clinics[v.c]}</div><div class="info">${I('clipboard-list')} ${types[v.type]}</div></div></div>`
}
function conflictsV(){
let v=draftV
return (byDay.get(v.day)||[]).filter(p=>(p.d===v.d||(v.pid!==null&&p.pid===v.pid))&&mins(p.time)<mins(v.time)+v.len&&mins(v.time)<mins(p.time)+p.len)
}
function receipt(){
let v=draftV
N('#receipt').innerHTML=ticket(v)
let b=N('[data-a=nvChannel]')
b.textContent=channelUp?'Conectado · simulação':'Indisponível · simulação';b.className=channelUp?'badge ok':'badge bad';b.style.background=channelUp?'#dfefe4':'#fae6de'
N('#invHint').textContent=(channelUp?'':'Sem conexão. Você pode salvar o atendimento. ')+(v.prepare?'O convite ficará pronto para envio manual.':'Prepare o convite depois, pela Central.')
}
function refreshVisit(){
let v=draftV;receipt()
N('.nv-days').innerHTML=v.day?Array.from({length:7},(_,i)=>{let dt=shift(monday(v.day),i);return B('nvDate'+dt,fmt(dt,{weekday:'short'}).replace('.','')+'<b>'+dateOf(dt).getDate()+'</b>','',dt===v.day?'on':'',short(dt))}).join(''):''
let a=(byDay.get(v.day)||[]).filter(p=>p.d===v.d),hits=conflictsV()
N('#busy').innerHTML='<p>Agenda de '+docs[v.d]+' · '+a.length+' atendimentos no dia</p><div class="nv-occupied">'+a.map(p=>B('nvAfter'+p.id,p.time,'',hits.includes(p)?'hit':'','Sugerir início após '+p.name+' · '+p.len+' min')).join('')+'</div><p>'+(a.length?'Toque em um horário para começar após a consulta. ':'')+'Disponibilidade não verificada.</p>'
N('#overlap').innerHTML=hits.length?'<div class="nv-alert"><b>Possível sobreposição</b><br>'+hits.map(p=>p.time+' · '+p.name+' · '+docs[p.d]).join('<br>')+'<label><input type="checkbox" required id="keepTime">Manter o horário nesta simulação</label></div>':''
}
nv.addEventListener('input',e=>{
let v=draftV,x=e.target,k=x.name
if(!N('.nv-grid'))return
N('.nv-error').textContent=''
if(x.id==='nvSearch'){v.q=x.value;suggest();return}
if(!k)return
if(k==='invite'){v.prepare=x.value==='yes';receipt();return}
v[k]=['c','d','type','len'].includes(k)?+x.value:x.value
if(k==='name'||k==='phone'){x.setCustomValidity('');duplicates();receipt();return}
if(k==='c'){if(!linked[v.d].includes(v.c))v.d=linked.findIndex(a=>a.includes(v.c));docPick()}
if(k==='type')receipt();else refreshVisit()
})
function nvAction(a,n){
if(a==='nvReply'){P().k=2;P().requested=false;return record('Paciente respondeu · simulação')}
if(a==='nvStart'){P().k=0;P().s=3;P().requested=false;return record('Consentimento confirmado e pré-consulta iniciada · simulação')}
let v=draftV
if(a==='nvClose'){if(!v?.saving)nv.close();return}
if(a==='nvChannel'){channelUp=!channelUp;receipt();return}
if(a==='nvAdd'||a==='nvFind'||a.startsWith('nvPick')){
v.pid=a.startsWith('nvPick')?n:null;v.mode=a==='nvAdd'?'add':'find'
if(a==='nvAdd'&&v.q&&!v.name&&!v.phone){if(digits(v.q))v.phone=v.q;else v.name=v.q}
identity();refreshVisit();N('.nv-error').textContent=''
N('#nvSearch,[name=name],[name=c]')?.focus({preventScroll:true});return
}
if(a.startsWith('nvDate')){v.day=a.slice(6);N('[name=day]').value=v.day;refreshVisit();N('.nv-days .on').focus({preventScroll:true});return}
if(a.startsWith('nvAfter')){let p=people[n],m=mins(p.time)+p.len;if(m>=1440)return;v.time=clock(m);N('[name=time]').value=v.time;refreshVisit();return}
if(a==='nvAnother'){let d=v.d;day=v.day;planning=true;reset();f.c=String(v.c);query='';month=false;toolbar();list();beginVisit(d);return}
if(a==='nvCentral'||a==='nvAgenda'||a==='nvRecord'||a.startsWith('nvGoto')){
let p=a.startsWith('nvGoto')?people[n]:lastCreated
nv.close();reset();query='';id=p.id;opened=false;month=false
planning=a==='nvAgenda'||a.startsWith('nvGoto')||(a==='nvRecord'&&p.day!==today)
day=planning?p.day:today;toolbar();list();opened=a==='nvRecord';detail()
requestAnimationFrame(()=>{let el=$(planning?'.appt.sel':p.day===today?'.entry.active':'.created');el?.scrollIntoView({block:'nearest'});if(!matchMedia('(prefers-reduced-motion:reduce)').matches)el?.animate([{background:'#b7e7c9'},{background:getComputedStyle(el).backgroundColor}],{duration:850})})
}}
nv.addEventListener('cancel',e=>{if(draftV.saving)e.preventDefault()})
function commitVisit(e){
e.preventDefault()
let v=draftV
if(v.saving)return
function error(s,sel){N('.nv-error').textContent=s;N(sel)?.focus()}
if(v.pid===null){
if(v.mode==='find')return error('Selecione um paciente ou crie um cadastro.','#nvSearch')
v.name=v.name.trim().replace(/\s+/g,' ')
if(!/^[\p{L}\p{M}.'’ -]+$/u.test(v.name)||v.name.split(' ').filter(x=>/\p{L}/u.test(x)).length<2)return error('Informe nome e sobrenome.','[name=name]')
if(!/^[+() 0-9.-]+$/.test(v.phone)||!/^([1-9]\d)\d{8,9}$/.test(phoneKey(v.phone)))return error('Informe o telefone com DDD e 10 ou 11 dígitos.','[name=phone]')
if(matchesV().length&&!N('#newAnyway')?.checked)return error('Confirme a escolha do cadastro.','#newAnyway')
}
if(!linked[v.d]?.includes(v.c))return error('Escolha um profissional desta unidade.','[name=d]')
if(mins(v.time)+v.len>1440)return error('Escolha um atendimento que termine no mesmo dia.','[name=time]')
if(conflictsV().length&&!N('#keepTime')?.checked)return error('Confira a sobreposição.','#keepTime')
v.saving=true;N('form').inert=true;N('[type=submit]').textContent='Salvando…'
setTimeout(()=>{
if(v.pid===null){v.pid=patients.length;patients.push({name:v.name,phone:v.phone,channel:'WhatsApp'})}
let item=fresh(v.pid,v.d,v.c,v.day,v.time,v.len)
Object.assign(item,{pid:v.pid,channel:'WhatsApp',type:v.type,prepared:v.prepare,createdHere:true})
if(v.prepare)item.events.unshift([now,'Convite preparado · sem envio'])
people.push(item);lastCreated=item;indexDays();reset();query='';id=item.id;opened=false;month=false;day=planning?v.day:today;toolbar();list()
v.saving=false
nv.innerHTML='<div class="nv-done"><div class="ico">'+I('circle-check')+'</div><h2 id="nvTitle" tabindex="-1">Agendamento confirmado</h2><p>'+(v.prepare?'Convite preparado':'Convite para preparar depois')+' · Nenhuma mensagem enviada</p>'+ticket(v)+'<div class="row">'+B('nvRecord','Abrir registro','arrow-up-right','primary')+B('nvAgenda','Ver na Agenda','calendar-days','outline')+'</div><div class="row" style="margin-top:14px">'+B('nvCentral','Voltar à Central','','text')+B('nvAnother','Novo agendamento','plus','text')+'</div></div>'
N('h2').focus();nv.scrollTop=0
},360)
}
function recentVisits(){
let a=people.filter(p=>p.createdHere&&!p.cancelled&&p.day!==today&&(!f.c||p.c==f.c)&&(!f.d||p.d==f.d)).reverse()
$('.created').innerHTML=a.length?'<b>Outras datas</b>'+a.map(p=>B('nvGoto'+p.id,p.name+' · '+short(p.day)+' às '+p.time,'calendar-days','text')).join(''):''
}
nv.addEventListener('keydown',e=>{
if(e.target.id==='nvSearch'&&['Enter','ArrowDown'].includes(e.key)){
e.preventDefault()
const choice=N('.nv-results button')
if(e.key==='Enter')choice?.click()
else choice?.focus()
}
})
if(location.hash==='#novo')beginVisit()


const detailBase=detail
detail=function(){
detailBase()
let p=P()
if(p?.createdHere&&p.s===2)$('#detail').insertAdjacentHTML('beforeend','<div class="group"><small>Cenário fictício</small>'+B(p.k===2?'nvStart':'nvReply',p.k===2?'Simular aceite e início':'Simular resposta do paciente','arrow-right','text')+'</div>')
}
