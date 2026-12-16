from pathlib import Path
import tarfile,base64,json

def publish(name, html):
    css=Path('aurora-select.css').read_text(encoding='utf8')
    html=html.replace('</style>', '\n'+css+'</style>',1)
    Path('site',name+'.html').write_text(html,encoding='utf8')

def render(name,s):
    for ext in ('js','css'):
        tag='AGENDA_'+ext.upper()
        if tag in s:
            s=s.replace(tag,Path('agenda.'+ext).read_text(encoding='utf8'))
    with tarfile.open('0.tgz') as t:
     icons={n:t.extractfile('package/icons/'+n+'.svg').read().decode().split('<svg',1)[1].split('>',1)[1].split('</svg>')[0] for n in s.split('<!--icons:')[1].split('-->')[0].split()}
     s=s.replace('ICONS',json.dumps(icons))
     s+='<!--'+t.extractfile('package/LICENSE').read().decode().replace('--','- -')+'-->'
    for file,font in [('1','inter'),('news','newsreader')]:
     with tarfile.open(file+'.tgz') as t:
      s=s.replace('FONT'+font,base64.b64encode(t.extractfile('package/files/'+font+'-latin-wght-normal.woff2').read()).decode())
      s+='<!--'+t.extractfile('package/LICENSE').read().decode().replace('--','- -')+'-->'
    publish(name,s)

if __name__=='__main__':
    import creative
    for template in Path('.').glob('*.template'):
        render('recepcao-anterior' if template.stem=='recepcao' else template.stem,template.read_text(encoding='utf8'))
