from django.urls import path

from . import demo_views


app_name = "aurora_demo"

urlpatterns = [
    path("", demo_views.demo_home, name="home"),
    path("prototipo/<slug:page>/", demo_views.demo_prototype, name="prototype"),
]
