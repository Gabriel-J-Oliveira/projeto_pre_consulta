from django.urls import path
from . import whatsapp_views
from . import aurora_views


app_name = "recepcao"

urlpatterns = [
    path("", aurora_views.aurora_reception, name="aurora"),
    path("api/politica-groq/", aurora_views.api_ai_demo_contact_policy,
         name="aurora_ai_demo_contact_policy"),
    path("api/politica-groq/salvar/", aurora_views.api_ai_demo_contact_policy_save,
         name="aurora_ai_demo_contact_policy_save"),
    # Keep the old page URL as a compatibility redirect to the official Astra UI.
    path("pre-consultas/", aurora_views.legacy_reception_compat, name="preconsultations"),
    path("api/referencia/", aurora_views.api_reference, name="aurora_reference"),
    path("api/consultas/", aurora_views.api_appointments, name="aurora_appointments"),
    path("api/pacientes/", aurora_views.api_patients, name="aurora_patients"),
    path("api/pacientes/duplicidades/", aurora_views.api_duplicates, name="aurora_duplicates"),
    path("api/pacientes/<int:patient_id>/", aurora_views.api_patient_detail, name="aurora_patient_detail"),
    path("api/pacientes/salvar/", aurora_views.api_patient_save, name="aurora_patient_save"),
    path("api/pacientes/<int:patient_id>/contatos/", aurora_views.api_contact_record, name="aurora_contact"),
    path("api/consultas/salvar/", aurora_views.api_appointment_save, name="aurora_appointment_save"),
    path("api/consultas/<int:appointment_id>/cancelar/", aurora_views.api_appointment_cancel,
         name="aurora_appointment_cancel"),
    path("api/consultas/<int:appointment_id>/prioridade/", aurora_views.api_appointment_priority,
         name="aurora_appointment_priority"),
    path("api/consultas/<int:appointment_id>/lembrete/", aurora_views.api_appointment_reminder,
         name="aurora_appointment_reminder"),
    path("consultas/<int:consultation_id>/pre-consulta/whatsapp/",
         whatsapp_views.start_whatsapp_for_consultation, name="whatsapp_start"),
    path("consultas/<int:consultation_id>/pre-consulta/whatsapp/recuperar/",
         whatsapp_views.recover_whatsapp_invite, name="whatsapp_recover"),
    path("consultas/<int:consultation_id>/pre-consulta/operacao/",
         whatsapp_views.whatsapp_operational_status, name="whatsapp_status"),
    path("api/whatsapp/verificacoes-identidade/", whatsapp_views.whatsapp_identity_operations,
         name="whatsapp_identity_operations"),
    path("api/whatsapp/vinculos-identidade-teste/",
         whatsapp_views.whatsapp_test_identity_operations,
         name="whatsapp_test_identity_operations"),
    path("api/whatsapp/vinculos-identidade-teste/salvar/",
         whatsapp_views.link_test_whatsapp_identity,
         name="whatsapp_test_identity_link"),
    path("api/whatsapp/aceites-homologacao/",
         whatsapp_views.whatsapp_homologation_acceptance_operations,
         name="whatsapp_homologation_acceptance_operations"),
    path("api/whatsapp/aceites-homologacao/continuar/",
         whatsapp_views.continue_homologation_acceptance,
         name="whatsapp_homologation_acceptance_continue"),
]
