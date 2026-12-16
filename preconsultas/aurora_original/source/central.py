from pathlib import Path
src=Path('site/acompanhamento.html').read_text(encoding='utf8')
def change(old,new):
 global src
 if old not in src: raise ValueError(old)
 src=src.replace(old,new,1)
change('function scheduleAction(a,n,p){',"""
const contexts=new Map()
function switchReception(next){
 if(next===planning)return
 const previous=id
 contexts.set(planning,{day,month,query,id,opened,wide,f:{...f},scroll:window.scrollY})
 const target=contexts.get(next)
 const scope={c:f.c,d:f.d}
 planning=next
 if(target){
  day=target.day;month=target.month;query=target.query;id=target.id
  opened=target.opened;wide=target.wide;f={...target.f,...scope}
 }else{
  reset();Object.assign(f,scope);day=today;query='';month=false;opened=false
 }
 if(people[previous]?.day===day&&!people[previous].cancelled)id=previous
 editor='';audit=null;toolbar();list()
 requestAnimationFrame(()=>window.scrollTo(0,target?.scroll||0))
}
function scheduleAction(a,n,p){""")
change(""" planning=a==='planView';opened=false;month=false;query='';day=today;f.period=0;f.q='';f.k=f.s=f.pri=''
 toolbar();list()"""," switchReception(a==='planView')")
change("()=>location.reload()", "restoreReception")
change("wide=location.hash==='#jornada';opened=wide;toolbar();list()", """
const initialData=JSON.stringify({people,patients})
function restoreReception(){
 modal.close()
 const snapshot=JSON.parse(initialData)
 people=snapshot.people
 patients.splice(0,patients.length,...snapshot.patients)
 contexts.clear();indexDays();reset()
 planning=month=dense=wide=opened=false
 query=editor='';activeOp=-1;historyMode=0;id=0;page=0
 day=today;lastCreated=draftV=audit=null;channelUp=true
 $('#schedule').replaceChildren()
 toolbar();list();window.scrollTo(0,0);toast('Demonstração reiniciada')
}
wide=location.hash==='#jornada';opened=wide;toolbar();list()""")
change("if(location.hash==='#novo')beginVisit()", """if(location.hash==='#novo')beginVisit()
if(location.hash==='#contato'){run('open3');run('opContact')}
if(location.hash)history.replaceState(null,'',location.pathname+location.search)""")
change("Lume Saúde · Agendamentos","Lume Saúde · Central da Recepção")
change("function switcher(){","function switcher(){\n document.title='Lume Saúde · '+(planning?'Agenda Clínica':'Central da Recepção')")
change("if(a==='nvCentral'||a==='nvAgenda'||a==='nvRecord'||a.startsWith('nvGoto')){","if(a==='nvCentral'||a==='nvAgenda'||a==='nvRecord'||a.startsWith('nvGoto')){\n if(lastCreated&&a==='nvCentral'&&lastCreated.day!==today)contexts.set(true,{day:lastCreated.day,month:false,query:'',id:lastCreated.id,opened:false,wide,f:{...f},scroll:0})")
Path('site/recepcao-tela04.html').write_text(src,encoding='utf8')
import runpy
runpy.run_path('diretorio.py')
