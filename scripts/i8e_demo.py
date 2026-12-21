"""Run from repository root with Django, Pillow, Playwright and Chrome installed."""
import io
import math
import os
import sys
import wave
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
os.environ.update(DJANGO_SETTINGS_MODULE="medprep.settings", DJANGO_SECRET_KEY="fixture",
                  DJANGO_DEBUG="false", DJANGO_ALLOWED_HOSTS="localhost", DB_BACKEND="sqlite")
import django
django.setup()
from django.template.loader import render_to_string
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright
from preconsultas.test_pilot_documents import text_pdf

out = Path("artifacts/i8e")
out.mkdir(parents=True, exist_ok=True)
start = datetime.fromisoformat("2026-12-21T12:00:00+00:00")
case = dict(patient=dict(name="Marina Duarte"), clinic=dict(name="Clínica Aurora"),
            doctor=dict(name="Dra. Helena Costa"), scheduled_for=start, appointment_type="Consulta")
events, facts, timeline = [], [], []
for i, (kind, title, name, mime, text) in enumerate([
    ("audio", "Início e evolução", "Relato.wav", "audio/wav", "Começou na segunda-feira e piorou ontem."),
    ("image", "Histórico de saúde", "Exame.jpg", "image/jpeg", "Glicemia de jejum · 88 mg/dL"),
    ("pdf", "Outras informações", "Exames de dezembro.pdf", "application/pdf", "DOCUMENTO FICTICIO PAGINA 1")
], 1):
    at = start + timedelta(minutes=i)
    events.append(dict(kind="multimodal_evidence", recorded_at=at,
                       channel_incoming=dict(private_media=dict(filename=name, original_url="/files/"+kind, received_at=at)),
                       data=dict(media_kind=kind, source_text=text, mime_type=mime)))
    facts.append(dict(label=title, value=text, source_text=text, source_at=at, question_id=f"P{i+1}"))
reason = "Sinto dor no joelho direito quando subo escadas."
facts.insert(0, dict(label="Motivo relatado", question_id="P1", value=reason, source_text=reason, source_at=start))
timeline.extend([dict(direction="patient", text=reason, at=start),
                 dict(direction="assistant", text="Quando você percebeu a dor pela primeira vez?", at=start+timedelta(seconds=20))])
pending = [dict(state=state, recorded_at=start+timedelta(minutes=i), private_media=dict(filename=name))
           for i, (state,name) in enumerate([("media_pending","Foto do exame"),("media_failed","Anexo ilegível")],4)]
html = render_to_string("preconsultas/aurora_medical_workspace.html", dict(
    consultation=case, rail_date=start, session_label="Em andamento", is_preliminary=True,
    session=dict(events=dict(all=events), wa_invite=dict(replies=dict(all=pending))), can_read_clinical=True,
    timeline=timeline, structured_facts=facts, documents=[], progress=dict(completed_count=4,total_stages=8),
    progress_percent=50))
audio = io.BytesIO()
with wave.open(audio,"wb") as wav:
    wav.setparams((1,1,8000,0,"NONE","NONE"))
    wav.writeframes(bytes(int(128+8*math.sin(i/6)) for i in range(64000)))
img = Image.new("RGB",(860,550),"#c5cabe")
sheet = Image.new("RGB",(720,500),"#fffef8")
draw = ImageDraw.Draw(sheet)
for y,line,size in [(55,"LABORATÓRIO    /    DEMONSTRAÇÃO",25),(126,"Análises clínicas",44),
                    (238,"Glicemia de jejum                         88 mg/dL",29),(330,"Amostra fictícia    ·    18 dez 2026",22)]:
    draw.text((48,y),line,font=ImageFont.truetype("arial.ttf",size) if sys.platform == "win32" else ImageFont.load_default(size=size),fill="#18554b")
draw.line((48,205,670,205),fill="#8dad9a",width=2)
img.paste(sheet.rotate(-3,fillcolor="#c5cabe"),(70,32))
photo = io.BytesIO()
img.save(photo,"JPEG")
assets = {"audio":("audio/wav", audio.getvalue()),"image":("image/jpeg",photo.getvalue()),
          "pdf":("application/pdf",text_pdf(2))}
# Offline preview only. Embed the synthetic files and the actual workspace assets.
import re
from base64 import b64encode
def embed(match):
    path = Path("preconsultas/static/preconsultas") / match[1]
    content = path.read_text(encoding="utf8")
    if path.suffix == ".css":
        return "<style>" + content + "</style>"
    return '<script>window.addEventListener("DOMContentLoaded", () => {' + content + '});</script>'

preview = re.sub(r'<(?:link rel="stylesheet" href|script src)="/static/preconsultas/([\w.]+)(?:\?v=i8e)?"(?: defer></script>|>)', embed, html)
payload = {"/files/"+key:"data:"+mime+";base64,"+b64encode(data).decode() for key,(mime,data) in assets.items()}
import json
preview = preview.replace("<body ", """<script>
const synthetic = """ + json.dumps(payload) + """;
const read = window.fetch.bind(window);
window.fetch = url => read(synthetic[url]);
</script><body """).replace("Marina Duarte", "Marina Duarte · Demonstração")
preview = preview.replace('new URL(url, location.href).origin !== location.origin || !/^https?:$/.test(new URL(url, location.href).protocol)','!Object.hasOwn(synthetic, url)')
preview = re.sub(r'<a ([^>]*?)href="/[^"]*"', r'<a \1aria-disabled="true"', preview)
(out/"Aurora-I8E.html").write_text(preview, encoding="utf8")


def serve(route):
    path = route.request.url.split("localhost/")[1].split("?")[0]
    if not path:
        return route.fulfill(content_type="text/html; charset=utf-8",body=html)
    if path.startswith("files/"):
        mime, data = assets[path.split("/")[-1]]
        return route.fulfill(content_type=mime,body=data)
    if path.startswith("static/") and (Path("preconsultas")/path).is_file():
        return route.fulfill(path=Path("preconsultas")/path)
    route.abort()

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    for width,height in [(1536,980),(390,844)]:
        page = browser.new_page(accept_downloads=True,viewport=dict(width=width,height=height))
        errors = []
        page.on("pageerror",lambda e: errors.append(str(e)))
        dev = page.context.new_cdp_session(page)
        dev.send("Performance.enable")
        page.route("http://localhost/**",serve)
        page.goto("http://localhost/")
        if width < 800:
            page.locator(".evidence").scroll_into_view_if_needed()
        page.wait_for_timeout(400)
        def snap(name):
            page.screenshot(path=out/f"{width}-{name}.png")
        snap("chat")
        print(errors,dev.send("Page.getLayoutMetrics")["cssContentSize"])
        assert not errors and dev.send("Page.getLayoutMetrics")["cssContentSize"]["width"] <= width
        page.set_default_timeout(3500)
        page.locator(".listen").click()
        page.locator(".rate").click()
        page.wait_for_selector(".voice.playing")
        page.locator(".listen").click()
        page.locator(".seek").press("End")
        page.locator(".seek").press("Home")
        page.locator(".origin").nth(1).click()
        assert page.locator(".highlight details[open]").count()
        snap("origin")
        page.locator("[data-kind=image]").scroll_into_view_if_needed()
        page.locator(".image.file-open").click()
        page.locator("img.original").evaluate("el => el.decode()")
        page.wait_for_timeout(400)
        snap("photo")
        page.locator("img.original").click()
        assert page.locator("img.zoom").count()
        page.keyboard.press("Escape")
        page.locator("[data-kind=pdf]").scroll_into_view_if_needed()
        page.locator(".pdf.file-open").click()
        page.wait_for_timeout(650)
        snap("pdf")
        assert bytes(page.locator("#media-viewer a").evaluate("async a => Array.from(new Uint8Array(await (await fetch(a.href)).arrayBuffer()))")) == assets["pdf"][1]
        with page.expect_download() as dl:
            page.locator("#media-viewer a").click()
        print(dl.value.suggested_filename,dl.value.failure())
        assert not dl.value.failure()
        assert dl.value.path().read_bytes()==assets["pdf"][1]
        page.keyboard.press("Escape")
        page.locator('[data-view="documents"]').click()
        snap("files")
        page.locator(".file-jump").last.click()
        snap("states")
        assert not errors
        page.close()
    offline = browser.new_page()
    offline.goto((out/"Aurora-I8E.html").resolve().as_uri())
    offline.locator(".listen").click(timeout=3500)
    offline.wait_for_selector(".voice.playing",timeout=3500)
    browser.close()
