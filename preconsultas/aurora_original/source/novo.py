from pathlib import Path
from aurora_theme import render
def read(f):return Path(f).read_text(encoding='utf8')
s=read('recepcao.template').replace('AGENDA_JS',read('agenda.js')).replace('AGENDA_CSS',read('agenda.css')+read('novo.css'))
s=s.replace('class="queue-nav"', 'class="queue-nav"').replace('<div class="row queue-nav">','<div class="row queue-nav"><button type="button" class="primary" data-a="create">+ Novo agendamento</button>').replace('<div id="list">','<div class="created"></div><div id="list">')
s=s.replace("B('create','Agendar',","B('create','Novo agendamento',").replace("booking(null,+a.split","beginVisit(+a.split").replace("a==='create')booking()","a==='create')beginVisit()")
s=s.replace("if(scheduleAction(a,n,p))", "if(a.startsWith('nv'))return nvAction(a,n)\nif(scheduleAction(a,n,p))")
s=s.replace("let base=(byDay","recentVisits()\nlet base=(byDay")
s=s.replace("Object.assign(p,{day:today,len:30})","Object.assign(p,{day:today,len:30,pid:p.id})").replace("return {...patients[pid],id:","return {...patients[pid],pid,id:")
s=s.replace("issues[p.k]||states[p.s]","p.prepared&&p.k===7?'Convite preparado':issues[p.k]||states[p.s]").replace("issues[p.k]||'Sem pendências'","p.prepared&&p.k===7?'Convite preparado':issues[p.k]||'Sem pendências'")
s=s.replace("if(a==='act'){","""if(a==='act'){
if(p.createdHere&&p.k===7&&!p.prepared){p.prepared=true;return record('Convite preparado · sem envio')}
if(p.createdHere&&p.k===7&&!channelUp)return show('WhatsApp indisponível','<p>O convite continua preparado. Nenhuma mensagem foi enviada.</p>'+B('nvReconnect','Simular reconexão','','outline'))""")
s=s.replace("const action=p=>[","const action=p=>p.createdHere&&p.k===7&&!p.prepared?'Preparar convite':[")
s=s.replace("if(a.startsWith('nv'))","if(a==='nvReconnect'){channelUp=true;modal.close();return toast('Conexão simulada restaurada')}\nif(a.startsWith('nv'))")
s=s.replace("if(e.key==='Escape'&&!modal.open)","if(e.key==='Escape'&&!modal.open&&!nv.open)")
s=s.replace("$('.profile').insertAdjacentHTML('afterend',","$('.profile').insertAdjacentHTML('afterend',(p.createdHere?'<small>'+types[p.type]+' · '+(p.k===7?(p.prepared?'Convite preparado':'Agendado sem convite'):p.s===3?'Pré-consulta iniciada':p.k===2?'Paciente respondeu':'Convite enviado · simulação')+'</small>':'')+")
s=s.replace('</script>',read('novo.js')+'\n</script>').replace('Lume Saúde · Central da recepção','Lume Saúde · Agendamentos')
render('agendamentos',s)
