import hashlib

from django.test import TestCase, override_settings
from django.urls import reverse

from . import demo_views
from .models import InterviewEvent, InterviewSession
from .test_interview import DemoActors


ORIGINAL_PAGE_SHA256 = {
    "acompanhamento.html": "870ca068de4738f13bdf09b9d2f4add9cc806cf7bbccd56eeae054b94082e389",
    "agendamentos.html": "4e8425238012dfd1bd9099f6f78668313dd75200f9ef551d16652b0d4b2ffb76",
    "aurora.html": "8aa95177d6be7de90a653298800f63fe87529f0615f53e4866f9aef77b2c7b4f",
    "index.html": "dc14ff95d08cc22740e40eb59b117448579aacb36b2443bb94435a86247b98d6",
    "pacientes.html": "e86425bb0fd036b590b4910069683a1e01bcaa23ada17b58c508690daa6d0372",
    "recepcao.html": "a5811cdd886cfcb226104b03e7028e3e84c7d4fe3c80b7a7643841fcaf52a43c",
}


class AuroraOriginalDemoTests(DemoActors, TestCase):
    def test_anonymous_user_is_redirected_to_internal_login(self):
        response = self.client.get(reverse("aurora_demo:home"))
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={reverse('aurora_demo:home')}")

    def test_demo_hub_lists_original_pages_and_does_not_mutate_interview(self):
        self.client.force_login(self.doctor_user)
        before = (InterviewSession.objects.count(), InterviewEvent.objects.count())

        response = self.client.get(reverse("aurora_demo:home"))

        self.assertEqual(response.status_code, 200)
        for page in demo_views.PROTOTYPE_PAGES:
            self.assertContains(response, reverse("aurora_demo:prototype", args=[page]))
        self.assertNotContains(response, "Entrevista real · somente leitura")
        self.assertEqual((InterviewSession.objects.count(), InterviewEvent.objects.count()), before)

    def test_each_original_page_is_served_unchanged_and_same_origin_framable(self):
        self.client.force_login(self.doctor_user)
        for key, entry in demo_views.PROTOTYPE_PAGES.items():
            with self.subTest(page=entry["file"]):
                response = self.client.get(reverse("aurora_demo:prototype", args=[key]))
                body = b"".join(response.streaming_content)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response["Content-Type"], "text/html; charset=utf-8")
                self.assertEqual(response["X-Frame-Options"], "SAMEORIGIN")
                self.assertEqual(response["Cache-Control"], "private, no-store")
                self.assertEqual(hashlib.sha256(body).hexdigest(), ORIGINAL_PAGE_SHA256[entry["file"]])

    def test_unknown_prototype_is_not_a_file_path(self):
        self.client.force_login(self.doctor_user)
        response = self.client.get(reverse("aurora_demo:prototype", args=["not-allowlisted"]))
        self.assertEqual(response.status_code, 404)

    def test_only_assigned_doctor_gets_real_interview_projection(self):
        self.start()
        self.client.force_login(self.doctor_user)

        with override_settings(AURORA_DEMO_CONSULTATION_ID=str(self.case.pk)):
            response = self.client.get(reverse("aurora_demo:home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Entrevista real · somente leitura")
        self.assertContains(response, "Etapa P1")
        self.assertContains(response, "0,0%")
        self.assertContains(response, reverse("preconsultas:medical_workspace", args=[self.case.slug]))

        self.client.force_login(self.reception_user)
        with override_settings(AURORA_DEMO_CONSULTATION_ID=str(self.case.pk)):
            reception_response = self.client.get(reverse("aurora_demo:home"))
        self.assertEqual(reception_response.status_code, 200)
        self.assertNotContains(reception_response, "Entrevista real · somente leitura")
        self.assertNotContains(reception_response, self.case.slug)

    def test_staff_admin_does_not_gain_real_interview_access(self):
        self.client.force_login(self.admin_user)
        with override_settings(AURORA_DEMO_CONSULTATION_ID=str(self.case.pk)):
            response = self.client.get(reverse("aurora_demo:home"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Entrevista real · somente leitura")
        self.assertNotContains(response, self.case.slug)

    @override_settings(AURORA_DEMO_CONSULTATION_ID="not-an-id")
    def test_invalid_live_consultation_configuration_fails_closed(self):
        self.client.force_login(self.doctor_user)
        response = self.client.get(reverse("aurora_demo:home"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Entrevista real · somente leitura")
