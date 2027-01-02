from django.urls import path

from . import views


app_name = "preconsultas"

urlpatterns = [
    path("piloto/sessoes/<int:session_id>/publicacao/", views.pilot_publication, name="pilot_publication"),
    path("piloto/sessoes/<int:session_id>/publicacao/<slug:action>/",
         views.pilot_publication_action, name="pilot_publication_action"),
    path("pre-consultas/<slug:slug>/publicar/", views.publish, name="publish"),
    path("painel/", views.dashboard, name="dashboard"),
    path("atendimentos/<slug:slug>/", views.medical_workspace, name="medical_workspace"),
    path("atendimentos/<slug:slug>/estado/", views.medical_workspace_status, name="medical_workspace_status"),
    path("entrevistas/interpretacao/<int:work_id>/retomar/", views.semantic_work_recover,
         name="semantic_work_recover"),
    path("entrevistas/<int:session_id>/documentos/<int:document_id>/", views.medical_document,
         name="medical_document"),
    path("entrevistas/<int:session_id>/midias/<int:media_id>/original/",
         views.medical_conversation_media, name="medical_conversation_media"),
    path("pre-consultas/demo/", views.demo, name="demo"),
    path("pre-consultas/demo/apontamentos/", views.add_note, name="add_note"),
    path("pre-consultas/demo/correcoes/", views.correct_item, name="correct_item"),
    path("pre-consultas/demo/feedback/", views.add_feedback, name="add_feedback"),
    path(
        "pre-consultas/demo/anexos/<slug:source_key>/status/",
        views.attachment_status,
        name="attachment_status",
    ),
    path(
        "pre-consultas/demo/anexos/<slug:source_key>/conteudo/",
        views.attachment_content,
        name="attachment_content",
    ),
    path("pre-consultas/<slug:slug>/", views.demo, name="detail"),
    path("pre-consultas/<slug:slug>/apontamentos/", views.add_note, name="detail_note"),
    path("pre-consultas/<slug:slug>/correcoes/", views.correct_item, name="detail_correction"),
    path("pre-consultas/<slug:slug>/feedback/", views.add_feedback, name="detail_feedback"),
]
