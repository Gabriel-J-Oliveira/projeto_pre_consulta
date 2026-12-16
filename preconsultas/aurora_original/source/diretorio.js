const directory=document.createElement('section')
directory.id='directory'
$('footer').before(directory)
const emptyDir=()=>({q:'',clinic:'',filter:0,pid:0,tab:0,scroll:0,read:false,contact:false})
let ds=emptyDir(),inDir=false
const navPatient=()=>B('dirHome','Pacientes','user-round',inDir?'chosen':'')
const visits=i=>people.filter(a=>a.pid===i&&receptionUnits.has(a.c)).sort((a,b)=>(a.day+a.time).localeCompare(b.day+b.time))
const pending=a=>!a.cancelled&&(a.day>today||a.day===today&&a.time>=now)
const stamp=a=>short(a.day)+' Â· '+a.time
function similar(i){
 const p=patients[i]
 return patients.flatMap((q,j)=>i!==j&&visiblePatient(j)&&canon(q.name)===canon(p.name)&&phoneKey(q.phone)===phoneKey(p.phone)?[j]:[])
}
function contactLog(i){
 const log=[...(patients[i].log||[])]
 for(const a of visits(i))for(const e of a.events)if(e[3]==='Contatos'||e[3]==='Notas')log.push({date:e[4],time:e[0],author:e[2],text:e[1],origin:clinics[a.c]})
 const sortKey=x=>x.date.split('/').reverse().join('')+x.time
 return log.sort((a,b)=>sortKey(b).localeCompare(sortKey(a)))
}
function dirHead(){
 document.title='Lume SaÃºde Â· Pacientes'
 $('.switch').innerHTML=B('queueView','Central','clipboard-list')+B('planView','Agenda','calendar-days')+navPatient()
}
function dirOpen(i){
 if(i!==undefined&&visiblePatient(i)){ds.pid=i;ds.read=true;ds.contact=false;ds.tab=0}
 inDir=true;document.body.classList.add('directory');dirHead()
 directory.innerHTML=`<div class="dir-hero between">${land}<div><h1>Pacientes</h1><p>Cadastro e relacionamento</p></div>${B('dirNew','Novo paciente','plus','primary')}</div><div class="dir-layout"><div class="card dir-directory"><div class="dir-search"><div class="between"><h2>DiretÃ³rio</h2><label class="pick">${I('building-2')}<span id="dirClinic"></span>${I('chevron-down')}<select aria-label="Filtrar diretÃ³rio por clÃ­nica" id="unit">${opts(clinics.map((c,k)=>receptionUnits.has(k)?c:''),ds.clinic,'Todas as clÃ­nicas')}</select></label></div><label class="field">${I('search')}<input type="search" aria-label="Pesquisar pacientes" id="dirQ" placeholder="Nome ou telefone" value="${esc(ds.q)}"></label><div class="tabs" id="dirTabs"></div></div><div class="dir-list"></div></div><div class="dir-panel"></div></div>`
 dirList(i!==undefined)
 window.scrollTo(0,0)
}
function dirList(pin=false){
 const list=$('.dir-list'),q=canon(ds.q)
 $('#dirClinic').textContent=clinics[ds.clinic]||'Todas as clÃ­nicas'
 $('#dirTabs').innerHTML=['Todos','Sem consultas','Duplicidades'].map((t,i)=>B('dirFilter'+i,t,'',i===ds.filter?'on':'')).join('')
 let rows=patients.flatMap((p,i)=>{
 if(!visiblePatient(i))return []
 let all=visits(i),near=all.find(pending),dup=similar(i).length
 if(ds.clinic!==''&&!all.some(a=>a.c==ds.clinic)||ds.filter===1&&all.length||ds.filter===2&&!dup||!canon(p.name).includes(q)&&!(digits(q)&&digits(p.phone).includes(digits(q))))return []
 return [{p,i,all,near,dup}]
 }).sort((a,b)=>a.p.name.localeCompare(b.p.name,'pt-BR'))
 if(!pin&&!rows.some(x=>x.i===ds.pid)){ds.pid=rows[0]?.i;ds.contact=false;ds.tab=0}
 list.innerHTML='<div class="between" style="padding:2px 10px 10px"><small aria-live="polite">'+rows.length+' '+(rows.length===1?'cadastro':'cadastros')+'</small>'+((ds.filter||ds.q||ds.clinic!=='')?B('dirClear','Limpar filtros','','text'):'')+'</div>'+rows.map(({p,i,all,near,dup})=>B('dirPick'+i,avatar({...p,id:i})+'<span class="grow"><b>'+esc(p.name)+'</b><small>'+p.phone+'</small></span><span class="stamp '+(dup?'bad':'')+'">'+(dup?'Conferir cadastro':near?near.day===today?'Hoje Â· '+near.time:short(near.day):all.length?'Sem retorno':'Sem consultas')+'<small>'+all.length+' '+(all.length===1?'consulta':'consultas')+'</small></span>','',i===ds.pid?'current':'')).join('')+(!rows.length?'<div class="empty"><p>Nenhum resultado.</p>'+B('dirNew','Cadastrar paciente','plus','outline')+'</div>':'')
 list.scrollTop=ds.scroll
 const cur=list.querySelector('.current')
 if(cur&&list.clientHeight&&!matchMedia('(max-width:900px)').matches&&(pin||!ds.scroll)){
 const y=cur.getBoundingClientRect().top-list.getBoundingClientRect().top
 if(y<0||y+cur.offsetHeight>list.clientHeight)list.scrollTop+=y-list.clientHeight/2+cur.offsetHeight/2
 ds.scroll=list.scrollTop
 }
 list.onscroll=()=>ds.scroll=list.scrollTop
 dirProfile()
}
function dirProfile(){
 let i=ds.pid,p=patients[i],panel=$('.dir-panel')
 $('.dir-layout').classList.toggle('read',ds.read&&!!p)
 if(!p||!visiblePatient(i)){panel.innerHTML='<div class="card empty">Selecione um cadastro para ver o perfil.</div>';return}
 let all=visits(i),future=all.filter(pending),past=all.filter(a=>!pending(a)&&!a.cancelled).reverse(),cancel=all.filter(a=>a.cancelled),next=future[0],log=contactLog(i),last=log[0],duplicates=similar(i)
 function group(label,items){return !items.length?'':'<div class="eyebrow">'+label+' Â· '+items.length+'</div>'+items.map(a=>B('dirVisit'+a.id,'<span class="dir-date"><b>'+a.day.slice(-2)+'</b>'+fmt(a.day,{month:'short'}).replace('.','')+'</span><span><strong>'+docs[a.d]+'</strong><small>'+clinics[a.c]+' Â· '+a.time+' Â· '+a.day.slice(0,4)+'</small></span><span class="badge" '+tint(a.s)+'>'+cases[a.op][3]+'</span>'+I('chevron-right'),'','dir-visit')).join('')}
 panel.innerHTML=`${B('dirBack','DiretÃ³rio','arrow-right','text dir-back')}<div class="card dir-card">
 <div class="dir-id">${avatar({...p,id:i})}<div class="grow"><h2>${esc(p.name)}</h2><small>${I('phone')} ${p.phone}</small></div>${B('dirEdit','Editar cadastro','pencil','text')}</div>
 ${duplicates.length?'<div class="box"><h3>'+I('circle-alert')+' PossÃ­vel duplicidade</h3><p>Mesmo nome e telefone. Confira o histÃ³rico antes de agendar.</p><div class="dir-matches">'+duplicates.map(j=>B('dirPick'+j,'Abrir outro cadastro Â· '+visits(j).length+' consultas','arrow-up-right','text')).join('')+'</div></div>':''}
 <div class="dir-actions">${B('dirContact','Registrar contato','phone','outline')+B('dirCopy','Copiar telefone','clipboard-list','outline')+B('dirBook','Novo agendamento','plus','primary')}</div>
 ${ds.contact?'<form id="dirForm" class="editor"><h3>Contato administrativo</h3><label>Resultado<select name="kind" required>'+opts(contacts,'','Escolha o resultado')+'</select></label><div id="dirTime"></div><label>ObservaÃ§Ã£o administrativa (opcional)<select name="note">'+opts(notes,'','Sem observaÃ§Ã£o')+'</select></label><div class="between">'+B('dirContact','Cancelar')+'<button class="primary">Salvar contato</button></div></form>':''}
 <div class="dir-summary"><div><div class="eyebrow">${I('calendar-days')} PrÃ³xima consulta</div><strong>${next?stamp(next):'Sem agendamento'}</strong><small>${next?docs[next.d]+' Â· '+clinics[next.c]:'Nenhum horÃ¡rio futuro'}</small></div><div><div class="eyebrow">${I('phone')} Ãšltimo contato</div><strong>${last?esc(last.text):'Sem registro'}</strong><small>${last?last.date+' Â· '+last.time+' Â· '+last.author:'Contatos administrativos'}</small></div></div></div>
 <div class="card dir-records"><div class="between"><h2>HistÃ³rico</h2><div class="tabs">${['Consultas','Contatos'].map((t,j)=>B('dirTab'+j,t+' Â· '+[all.length,log.length][j],'',j===ds.tab?'on':'')).join('')}</div></div>
 ${ds.tab?log.map(x=>'<div class="eventline">'+esc(x.text)+'<small>'+x.date+' Â· '+x.time+' Â· '+x.author+' Â· '+x.origin+'</small></div>').join('')||'<div class="empty">Nenhum contato registrado.</div>':group('PrÃ³ximas',future)+group('Anteriores',past)+group('Canceladas',cancel)||'<div class="empty">'+I('calendar-days')+'<p>Este paciente ainda nÃ£o tem consultas.</p>'+B('dirBook','Agendar primeira consulta','plus','text')+'</div>'}</div>`
}
function exitDir(){
 if(!inDir)return
 inDir=false;if($('.dir-list').clientHeight)ds.scroll=$('.dir-list').scrollTop;ds.contact=false
 document.body.classList.remove('directory');directory.replaceChildren()
 toolbar();list()
}
function dirAction(a){
 let i=ds.pid,p=patients[i],n=Number(a.match(/\d+$/)?.[0])
 if(a==='dirHome')return dirOpen()
 if(a.startsWith('dirFrom')&&visiblePatient(n))return dirOpen(n)
 if(a==='dirBack'){ds.read=false;$('.dir-layout').classList.remove('read');dirList();$('.dir-list .current')?.focus({preventScroll:true});return}
 if(a==='dirNew'){registerPatient();return}
 if(a==='dirClear'||a.startsWith('dirFilter')){
 if(a==='dirClear'){ds=emptyDir();return dirOpen()}
 ds.filter=n;ds.scroll=0;return dirList()
 }
 if(a.startsWith('dirPick')&&visiblePatient(n)){
 ds.pid=n;ds.read=true;ds.contact=false;ds.tab=0;dirList(true)
 if(matchMedia('(max-width:900px)').matches)window.scrollTo(0,0)
 else $('.dir-list .current')?.focus({preventScroll:true})
 return
 }
 if(!visiblePatient(i))return
 if(a==='dirEdit')return registerPatient(false,i)
 if(a==='dirCopy')return navigator.clipboard.writeText(p.phone).then(()=>toast('Telefone copiado')).catch(()=>toast('CÃ³pia indisponÃ­vel'))
 if(a==='dirContact'){ds.contact=!ds.contact;dirProfile();$('#dirForm select')?.focus();return}
 if(a.startsWith('dirTab')){ds.tab=n;dirProfile();return}
 if(a==='dirBook'){
 beginVisit()
 if(ds.clinic!==''){
 let el=N('[name=c]');el.value=ds.clinic;el.dispatchEvent(new Event('input',{bubbles:true}))
 }
 nvAction('nvPick'+i,i);return
 }
 if(a.startsWith('dirVisit')){
 let visit=visits(i).find(x=>x.id===n);if(!visit)return
 exitDir();reset();query='';planning=true;day=visit.day;id=n;month=false;opened=true;toolbar();list()
 if(visit.cancelled)opClick('opPast',n)
 else {opened=true;detail();$('.appt.sel')?.scrollIntoView({block:'nearest'})}
 if(matchMedia('(max-width:920px)').matches)reveal('.op-head')
 }
}
directory.addEventListener('input',e=>{
 if(e.target.id==='dirQ'){ds.q=e.target.value;ds.scroll=0;ds.contact=false;dirList()}
})
directory.addEventListener('change',e=>{
 if(e.target.id==='unit'){ds.clinic=e.target.value;ds.scroll=0;ds.contact=false;dirList()}
 if(e.target.name==='kind')$('#dirTime').innerHTML=e.target.value==='4'?'<label>Data e hora de retorno<input name="due" type="datetime-local" min="'+today+'T'+now+'" required></label>':''
})
directory.addEventListener('submit',e=>{
 e.preventDefault()
 const data=new FormData(e.target),p=patients[ds.pid],due=data.get('due'),note=data.get('note')
 if(!visiblePatient(ds.pid))return
 const text=contacts[+data.get('kind')]+(due?' Â· '+short(due.split('T')[0])+' Ã s '+due.slice(11):'')+(note?' Â· '+notes[+note]:'')
 ;(p.log??=[]).unshift({date:short(today),time:now,author:'Juliana Mota',text,origin:'Cadastro'})
 ds.contact=false;ds.tab=1;dirProfile();toast('Contato registrado')
})
function savedEdit(v,name,phone){
 const i=v.edit,p=patients[i]
 if(!visiblePatient(i))return
 p.name=name;p.phone='('+phone.slice(0,2)+') '+phone.slice(2,-4)+'-'+phone.slice(-4)
 visits(i).forEach(a=>Object.assign(a,{name:p.name,phone:p.phone}))
 reg.close();dirList(true);toast('Cadastro atualizado')
}
function dirSeed(){
 patients.push({name:'CecÃ­lia Torres',phone:'(11) 90000-0241',registeredHere:true,channel:'WhatsApp'},{name:'Enzo Ramos',phone:'(11) 90000-0242',registeredHere:true,channel:'WhatsApp'},{...patients[1],registeredHere:true})
}
dirSeed()
