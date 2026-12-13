from django.urls import path

from . import views
from . import whatsapp_views


app_name = "recepcao"

urlpatterns = [
    path("pre-consultas/", views.reception_preconsultations, name="preconsultations"),
    path("consultas/<int:consultation_id>/pre-consulta/whatsapp/",
         whatsapp_views.start_whatsapp_for_consultation, name="whatsapp_start"),
    path("consultas/<int:consultation_id>/pre-consulta/operacao/",
         whatsapp_views.whatsapp_operational_status, name="whatsapp_status"),
]
