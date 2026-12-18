from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from accounts.views import InternalLoginView
from preconsultas.aurora_views import aurora_ai_demo_contact_policy, aurora_reception
from preconsultas.whatsapp_views import pilot_whatsapp_webhook


urlpatterns = [
    path("pilot/whatsapp/webhook/", pilot_whatsapp_webhook, name="pilot_whatsapp_webhook"),
    path("favicon.ico", RedirectView.as_view(url="/static/preconsultas/favicon.svg", permanent=False)),
    path("accounts/", include("accounts.urls")),
    path("demo/", include("preconsultas.demo_urls")),
    path("aurora/", aurora_reception, name="aurora-home"),
    path("aurora/politica-groq/", aurora_ai_demo_contact_policy, name="aurora-ai-demo-contact-policy"),
    path("admin/login/", InternalLoginView.as_view(), name="admin-login"),
    path("admin/", admin.site.urls),
    path("medico/", include("preconsultas.urls")),
    path("recepcao/", include("preconsultas.reception_urls")),
    path("", RedirectView.as_view(pattern_name="aurora-home", permanent=False)),
]
