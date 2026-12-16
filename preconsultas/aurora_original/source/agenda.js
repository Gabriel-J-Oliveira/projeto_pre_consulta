const today='2026-12-14',pad=n=>String(n).padStart(2,'0'),dateOf=s=>new Date(s+'T12:00:00'),key=d=>String(d.getFullYear()).padStart(4,'0')+'-'+pad(d.getMonth()+1)+'-'+pad(d.getDate()),shift=(s,n)=>{let d=dateOf(s);d.setDate(d.getDate()+n);return key(d)},fmt=(s,o)=>dateOf(s).toLocaleDateString('pt-BR',o),short=s=>fmt(s,{day:'2-digit',month:'2-digit',year:'numeric'}),monday=s=>shift(s,-((dateOf(s).getDay()+6)%7)),clock=m=>pad(Math.floor(m/60))+':'+pad(m%60)
let planning=location.hash==='#agenda',day=today,month=false,dense=false,query='',page=0
const patients=people.map(({name,phone,channel})=>({name,phone,channel})),linked=docs.map((_,d)=>[...new Set(people.filter(p=>p.d===d).map(p=>p.c))]),paint=d=>tint([0,3,6][d]),byDay=new Map()
for(let first of ['Alex','Alice','João','Fernanda','Íris','André'])for(let last of ['Pires','Paiva','Matos','Duarte','Silva','Vieira']){
patients.push({name:first+' '+last,phone:'(11) 90000-01'+pad(patients.length),channel:'WhatsApp'})}
function indexDays(){
 byDay.clear()
 for(let p of people){if(p.cancelled)continue
 if(!byDay.has(p.day))byDay.set(p.day,[])
 byDay.get(p.day).push(p)}
 for(let a of byDay.values())a.sort((x,y)=>x.time.localeCompare(y.time)||x.d-y.d)
}
people.forEach(p=>Object.assign(p,{day:today,len:30}))
function fresh(pid,d,c,date,time,len=30){
return {...patients[pid],id:people.length,d,c,time,day:date,len,s:1,k:7,pri:false,file:'Sem solicitação',events:[[now,'Atendimento agendado para '+short(date)+' às '+time]]}}
for(let [dt,total] of [['2026-12-11',9],['2026-12-15',54],['2026-12-17',12],['2026-12-18',8],['2026-12-21',6],['2025-04-08',7],['2027-06-22',11]]){
 for(let i=0;i<total;i++){
 let p=fresh(i,i%3,0,dt,clock(480+Math.floor(i/3)*30))
 if(dt<today)Object.assign(p,{s:4,k:0,file:'Confirmado',events:[['08:00','Pré-consulta concluída']]})
 people.push(p)
 }}
for(let [pid,d,t] of [[19,1,'09:00'],[20,2,'09:00'],[21,1,'09:15']])people.push(fresh(pid,d,0,today,t))
indexDays()
const clashes=p=>(byDay.get(p.day)||[]).filter(q=>q.id!==p.id&&(q.d===p.d||q.name===p.name)&&mins(q.time)<mins(p.time)+p.len&&mins(p.time)<mins(q.time)+q.len)
const fits=p=>(f.d===''||p.d==f.d)&&(f.c===''||p.c==f.c)&&norm(p.name+' '+docs[p.d]).includes(norm(query.trim()))
const onDate=s=>(byDay.get(s)||[]).filter(fits)
function switcher(){
document.body.classList.toggle('planning',planning)
$('.hero h1').textContent=planning?'Agenda clínica':'Central da recepção'
$('.date').innerHTML=planning?I('calendar-days')+' '+fmt(day,{weekday:'long',day:'numeric',month:'long',year:'numeric'})+' · '+onDate(day).length+' atend.':I('calendar-days')+' Segunda-feira, 14 de dezembro <span class="live"></span> 09:10'
$('.switch').innerHTML=B('queueView','Central','clipboard-list',planning?'':'chosen')+B('planView','Agenda','calendar-days',planning?'chosen':'')
}
function calendar(){
let old=$('.board'),same=old?.dataset.date===day,left=same?old.scrollLeft:0,top=same?old.scrollTop:0
switcher()
let el=$('#schedule'),start=monday(day),data=onDate(day)
if(!data.includes(P())){id=data[0]?.id;opened=false}
let first=day.slice(0,-2)+'01',ds=Array.from({length:month?42:7},(_,i)=>shift(month?monday(first):start,i))
if(month&&ds[35].slice(0,-2)!==first.slice(0,-2))ds.length=35
const days=ds.map(dt=>{
let a=onDate(dt),w=fmt(dt,{weekday:'short'}).replace('.',''),num=dateOf(dt).getDate()
return B('date@'+dt,(month?'':'<span>'+w+'</span>')+'<b>'+num+'</b><small>'+(a.length?a.length+(month?'':' atend.'):'—')+'</small>'+(month?[...new Set(a.map(p=>p.d))].map(d=>'<i '+paint(d)+'></i>').join(''):''),'',[(dt===day?'chosen':''),(dt===today?'today':''),(month&&dt.slice(0,-2)!==first.slice(0,-2)?'outside':'')].join(' '),short(dt)+' · '+a.length+' consultas')
}).join('')
el.innerHTML='<div class="calendarbar">'+B('prevDate','','chevron-left','tiny','Anterior')+B('jump','<h2>'+fmt(day,{month:'long',year:'numeric'}).replace(/^./,x=>x.toUpperCase())+'</h2>'+I('chevron-down'),'','title','Ir para data')+B('nextDate','','chevron-right','tiny','Próximo')+B('nowDate','Hoje','','outline')+'<div class="grow"></div><div class="tabs">'+B('dayMode','Dia','',month?'':'on')+B('monthMode','Mês','',month?'on':'')+'</div>'+B('create','Agendar','plus','primary')+'</div>'+(!month?'<div class="week">'+days+'</div>':'')+'<div class="tools"><label class="field">'+I('search')+'<input id="term" type="search" aria-label="Pesquisar no período" placeholder="Paciente ou médico" value="'+esc(query)+'"></label>'+pick('d',docs,'Todos os médicos','')+B('lookup','Buscar em outras datas','history','outline')+(month?'':B('density','','list-filter',dense?'primary':'outline','Alternar modo compacto'))+'</div><div class="board">'+(month?'<div class="month">'+['Seg','Ter','Qua','Qui','Sex','Sáb','Dom'].map(x=>'<small>'+x+'</small>').join('')+days+'</div>':matrix(data))+'</div><div class="demoDays"><small>Explorar</small>'+[['2026-12-15','Dia intenso'],['2026-12-16','Dia vazio'],['2025-04-08','Arquivo'],['2027-06-22','Junho de 2027']].map(([dt,t])=>B('demo@'+dt,t)).join('')+'</div>'
$('.board').dataset.date=day;$('.board').scrollLeft=left;$('.board').scrollTop=top;detail()
}
function matrix(data){
let ds=docs.map((_,d)=>d).filter(d=>(f.d===''||d==f.d)&&(f.c===''||linked[d].includes(+f.c)))
if(!data.length)return '<div class="empty">'+I('calendar-days')+'<p>'+((byDay.get(day)||[]).length?'Nenhum resultado com estes filtros.':'Nenhum agendamento em '+short(day)+'.')+'</p>'+B('unfilter','Limpar filtros','','text')+B('create','Agendar nesta data','plus','outline')+'</div>'
let groups=data.reduce((g,p)=>{(g[p.time+'-'+p.d]??=[]).push(p);return g},{})
let times=[...new Set(data.map(p=>p.time))]
return '<div class="matrix '+(dense?'compact':'')+'" style="--cols:'+ds.length+'"><div class="doctors"><span>'+I('clock-3')+'</span>'+ds.map(d=>'<button data-a="doctor'+d+'"><span class="avatar" '+paint(d)+'>'+docs[d].split(' ').slice(1).map(n=>n[0]).join('')+'</span><span>'+docs[d]+'<small>'+data.filter(p=>p.d===d).length+' atendimentos</small></span></button>').join('')+'</div>'+times.map(t=>'<div class="band"><time>'+t+'</time>'+ds.map(d=>'<div>'+((groups[t+'-'+d]||[]).map(p=>'<button class="appt '+(id===p.id?'sel':'')+'" '+paint(d)+' data-a="open'+p.id+'"><b>'+p.name+'</b>'+(p.pri?' '+I('flag'):'')+'<small>'+clinics[p.c].replace('Unidade ','')+' · '+p.len+' min</small><small><i class="dot" '+tint(p.s)+'></i>'+(p.requested?'Aguardando retorno':issues[p.k]||states[p.s])+'</small>'+(clashes(p).length?'<span class="bad">Sobreposição</span>':'')+'</button>').join('')||B('slot@'+d+'@'+t,'Agendar','plus','ghost','Agendar às '+t+' com '+docs[d]))+'</div>').join('')+'</div>').join('')+'</div><div class="foot"><small>Horários de início · Espaços vazios não garantem disponibilidade.</small></div>'
}
function gotoDate(dt,keep=false){
if(isNaN(dateOf(dt)))return toast('Data inválida')
day=dt;planning=true;opened=false;month=keep;toolbar();list()
}
function lookup(){
show('Localizar atendimento','<input id="find" type="search" autofocus placeholder="Paciente ou médico · todas as datas" aria-label="Busca global"><p class="hint">Respeita os filtros de clínica e médico. Inclui cancelados.</p><div class="matches"></div><div id="pages" class="between"></div>')
$('#find').value=query;page=0;$('#find').oninput=()=>{page=0;results()};results();$('#find').focus()
}
function results(){
let q=norm($('#find').value.trim()),a=people.filter(p=>(f.d===''||p.d==f.d)&&(f.c===''||p.c==f.c)&&norm(p.name+' '+docs[p.d]).includes(q)).sort((a,b)=>a.day.localeCompare(b.day)||a.time.localeCompare(b.time))
$('.matches').innerHTML=a.slice(page*8,page*8+8).map(p=>B('found'+p.id,'<span>'+p.name+'<small>'+docs[p.d]+' · '+clinics[p.c]+'</small></span><span>'+short(p.day)+'<small>'+p.time+(p.cancelled?' · Cancelado':'')+'</small></span>','','result')).join('')||'Nenhum resultado'
$('#pages').innerHTML=(page?B('pageBack','','chevron-left','tiny','Anterior'):'')+'<small>'+a.length+' resultados</small>'+(a.length>(page+1)*8?B('pageNext','','chevron-right','tiny','Próximo'):'')
}
function booking(p,d,t){
let c=p?.c??(f.c!==''?+f.c:linked[d??0][0]),doc=p?.d??d??(f.d!==''?+f.d:0)
show(p?'Editar atendimento':'Novo agendamento','<div class="booking"><label>Paciente'+(p?'<p>'+p.name+'</p>':'<select name="pid" required>'+opts(patients.map(x=>x.name),'','Selecione o paciente')+'</select>')+'</label><label>Clínica<select name="clinic">'+opts(clinics,c,'Escolha a unidade')+'</select></label><label>Profissional<select name="doctor" required></select></label><label>Data<input required name="date" type="date" value="'+(p?.day||day)+'"></label><div class="row"><label>Início<input required name="time" type="time" value="'+(p?.time||t||'09:00')+'"></label><label>Duração<select name="duration">'+[15,30,45,60,90].map(x=>'<option value="'+x+'" '+(x===(p?.len||30)?'selected':'')+'>'+x+' min</option>').join('')+'</select></label></div><div id="warning"></div><p class="hint">Simulação local · disponibilidade não verificada.</p></div>',p?'Salvar alterações':'Confirmar agendamento',()=>{
let item=draft()
if(!item)return
if(clashes(item).length&&!$('#accept')?.checked){warn();$('#accept').reportValidity();return}
if(p){item.events.unshift([now,'Alteração de '+short(p.day)+' '+p.time+' · '+docs[p.d]+' · '+clinics[p.c]+' para '+short(item.day)+' '+item.time+' · '+docs[item.d]+' · '+clinics[item.c]]);Object.assign(p,item)}
else people.push(item)
indexDays();modal.close();id=item.id;query='';reset();gotoDate(item.day);$('.appt.sel')?.scrollIntoView({block:'nearest'});toast(p?'Atendimento atualizado':'Agendamento criado')
})
let form=modal.querySelector('form'),e=form.elements
e.clinic.required=true
function fill(){e.doctor.innerHTML=docs.map((x,i)=>linked[i].includes(Number(e.clinic.value))?'<option value="'+i+'" '+(doc===i?'selected':'')+'>'+x+'</option>':'').join('')}
function draft(){if(!e.date.value||!e.time.value||!e.clinic.value||(!p&&!e.pid.value)||!linked[+e.doctor.value]?.includes(+e.clinic.value))return
let item=p?{...p}:fresh(+e.pid.value,+e.doctor.value,+e.clinic.value,e.date.value,e.time.value)
return Object.assign(item,{day:e.date.value,time:e.time.value,len:+e.duration.value,d:+e.doctor.value,c:+e.clinic.value})}
function warn(){let item=draft(),others=item?clashes(item):[]
$('#warning').innerHTML=others.length?'<div class="box">Possível sobreposição com '+others.map(o=>o.name+' às '+o.time).join(', ')+'<label><input style="width:auto" id="accept" required type="checkbox"> Manter esse horário na simulação</label></div>':''}
fill();warn();form.oninput=ev=>{if(ev.target.id==='accept')return;if(ev.target===e.clinic)fill();warn()}
}
function scheduleAction(a,n,p){
if(a==='queueView'||a==='planView'){
 planning=a==='planView';opened=false;month=false;query='';day=today;f.period=0;f.q='';f.k=f.s=f.pri=''
 toolbar();list()
}else if(a==='jump')show('Ir para data','<label>Dia, mês e ano<input type="date" required name="date" value="'+day+'"></label>','Abrir dia',data=>{modal.close();gotoDate(data.get('date'))})
else if(a==='nowDate')gotoDate(today)
else if(a==='nextDate'||a==='prevDate'){let delta=a==='nextDate'?1:-1;if(month){let d=dateOf(day);d.setDate(1);d.setMonth(d.getMonth()+delta);gotoDate(key(d),true)}else gotoDate(shift(day,delta*7))}
else if(a.startsWith('date@')||a.startsWith('demo@')){if(a.startsWith('demo')){reset();query=''}gotoDate(a.split('@')[1])}
else if(a==='dayMode'||a==='monthMode'){month=a==='monthMode';calendar()}
else if(a==='density'){dense=!dense;calendar()}
else if(a==='unfilter'){reset();query='';toolbar();list()}
else if(a.startsWith('doctor')){f.d=f.d==n&&f.d!==''?'':String(n);calendar()}
else if(a==='lookup')lookup()
else if(a==='pageBack'||a==='pageNext'){page+=a==='pageNext'?1:-1;results()}
else if(a.startsWith('found')){let selected=people[n];if(selected.cancelled)return show('Atendimento cancelado','<p>'+selected.name+' · '+short(selected.day)+' · '+selected.time+'</p><p>'+docs[selected.d]+' · '+clinics[selected.c]+'</p>'+B('lookup','Voltar à busca','chevron-left','menu'))
modal.close();id=n;query='';gotoDate(selected.day);opened=true;detail();$('.appt.sel')?.scrollIntoView({block:'nearest'})}
else if(a.startsWith('slot@'))booking(null,+a.split('@')[1],a.split('@')[2])
else if(a==='create')booking()
else if(a==='editBooking')booking(p)
else if(a==='cancelBooking')show('Cancelar atendimento?','<p>'+p.name+' · '+short(p.day)+' às '+p.time+'</p><p>'+docs[p.d]+' · '+clinics[p.c]+'</p><p>O registro continuará disponível na busca em outras datas.</p>','Confirmar cancelamento',()=>{p.cancelled=true;p.events.unshift([now,'Atendimento cancelado']);indexDays();modal.close();opened=false;list();toast('Atendimento cancelado')})
else return false
return true
}
