from pathlib import Path
def read(s):return Path(s).read_text(encoding='utf8')
s=read('site/recepcao-tela04.html')
def change(a,b):
 global s
 if a not in s:raise ValueError(a)
 s=s.replace(a,b,1)
change('</style>',read('diretorio.css')+'\n</style>')
change("B('planView','Agenda','calendar-days',planning?'chosen':'')","B('planView','Agenda','calendar-days',planning?'chosen':'')+B('dirHome','Pacientes','user-round')")
change('<h2>${p.name}</h2>',"""<h2><button type="button" class="dir-name" data-a="dirFrom${p.pid}" title="Abrir perfil administrativo">${p.name} ${I('arrow-up-right')}</button></h2>""")
change('function run(a){',"""function run(a){
if(a.startsWith('dir'))return dirAction(a)
if(a==='queueView'||a==='planView')exitDir()""")
change("const snapshot=JSON.parse(initialData)","exitDir();ds=emptyDir();const snapshot=JSON.parse(initialData)")
change("...snapshot.patients)","...snapshot.patients);dirSeed()")
change("if(e.target.type==='search'){f.q", "if(e.target.type==='search'&&e.target.id!=='dirQ'){f.q")
change("if(e.key==='Escape'&&!modal.open","if(e.key==='Escape'&&inDir)return;if(e.key==='Escape'&&!modal.open")
change("function registerPatient(context=false)","function registerPatient(context=false,edit=null)")
change("regState={context,q,","regState={edit,context,q,")
change("reg.innerHTML='<div", """if(edit!==null)Object.assign(regState,{name:patients[edit].name,phone:patients[edit].phone})
 if(inDir&&!context)regState.origin='Diretório'
 reg.innerHTML='<div""")
change("regScreen(false)\n reg.showModal()", """regScreen(false)
 if(edit!==null){
 R('#regTitle').textContent='Editar cadastro'
 R('.tabs').remove()
 R('.sub').textContent='O nome e o telefone serão atualizados nos atendimentos deste cadastro.'
 R('[type=submit]').textContent='Salvar alterações'
 }
 reg.showModal()""")
change("visiblePatient(i)&&canon(p.name)===canon(v.name)","i!==v.edit&&visiblePatient(i)&&canon(p.name)===canon(v.name)")
change("Criar um cadastro separado mesmo assim","'+(regState.edit===null?'Criar um cadastro separado mesmo assim':'Manter os cadastros separados')+'")
change("v.saved=true\n let pid=patients.length","v.saved=true\n if(v.edit!==null)return savedEdit(v,name,phone)\n let pid=patients.length")
change("v.pid=pid\n if(v.context)", """v.pid=pid
 if(inDir&&!v.context){
 reg.close();dirOpen(pid);toast(created?'Paciente cadastrado':'Cadastro selecionado');return
 }
 if(v.context)""")
change("if(a==='nvAnother'){","if(a==='nvAnother'){exitDir();")
change("if(lastCreated&&a==='nvCentral'", "exitDir();if(lastCreated&&a==='nvCentral'")
change("if(a==='nvClose'){if(!v?.saving)nv.close();return}","if(a==='nvClose'){if(!v?.saving)nv.close();return}")
change("if(location.hash==='#paciente')",read('diretorio.js')+"""
nv.addEventListener('close',()=>{if(inDir){dirHead();dirList(true)}})
if(location.hash==='#paciente')""")
change("day=planning?v.day:today;toolbar();list()","day=planning?v.day:today;toolbar();list();if(inDir){ds.pid=v.pid;ds.tab=0;dirHead();dirList(true)}")
change("B('nvRecord','Abrir registro'", "(inDir?B('nvClose','Voltar ao perfil','user-round','outline'):'')+B('nvRecord','Abrir registro'")
change("q.name===p.name","q.pid===p.pid")
change("if(location.hash==='#novo')","if(location.hash==='#diretorio')dirOpen()\nif(location.hash==='#novo')")
Path('site/recepcao.html').write_text(s,encoding='utf8')
