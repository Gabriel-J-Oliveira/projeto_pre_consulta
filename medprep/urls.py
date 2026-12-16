from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from accounts.views import InternalLoginView
from preconsultas.whatsapp_views import (pilot_whatsapp_webhook,
                                         start_whatsapp_identity_proof,
                                         complete_whatsapp_identity_proof,
                                         review_whatsapp_identity_proof,
                                         whatsapp_identity_proof_review_details)


urlpatterns = [
    path("pilot/whatsapp/webhook/", pilot_whatsapp_webhook, name="pilot_whatsapp_webhook"),
    path("pilot/whatsapp/identity-proof/", start_whatsapp_identity_proof,
         name="pilot_whatsapp_identity_proof_start"),
    path("pilot/whatsapp/identity-proof/<int:proof_id>/complete/",
         complete_whatsapp_identity_proof, name="pilot_whatsapp_identity_proof_complete"),
    path("pilot/whatsapp/identity-proof/<int:proof_id>/review/",
         review_whatsapp_identity_proof, name="pilot_whatsapp_identity_proof_review"),
    path("pilot/whatsapp/identity-proof/<int:proof_id>/",
         whatsapp_identity_proof_review_details,
         name="pilot_whatsapp_identity_proof_review_details"),
    path("favicon.ico", RedirectView.as_view(url="/static/preconsultas/favicon.svg", permanent=False)),
    path("accounts/", include("accounts.urls")),
    path("demo/", include("preconsultas.demo_urls")),
    path("admin/login/", InternalLoginView.as_view(), name="admin-login"),
    path("admin/", admin.site.urls),
    path("medico/", include("preconsultas.urls")),
    path("recepcao/", include("preconsultas.reception_urls")),
    path("", RedirectView.as_view(pattern_name="preconsultas:demo", permanent=False)),
]
