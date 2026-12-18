"""Operate the dedicated, fictitious WhatsApp pilot from the Docker terminal."""
import base64
import binascii
import getpass
import sys

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from preconsultas.interview import create_session
from preconsultas.models import Clinic, Consultation, Doctor, InterviewSession, Patient, PilotWhatsAppInvite
from preconsultas.whatsapp import ChannelError, normalize_recipient, queue_invite
from preconsultas.whatsapp_evolution import EvolutionClient, EvolutionConfig, TransportError

DEMO_SLUG = "piloto-ficticio-wa-e4"


class Command(BaseCommand):
    help = "Configura e testa somente a instância de WhatsApp do piloto Docker."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=("configure", "pair", "status", "invite", "result"))

    def handle(self, *args, **options):
        database = settings.DATABASES["default"]
        if (database["ENGINE"], database.get("HOST"), database["NAME"]) != (
            "django.db.backends.postgresql", "app-db", "preconsulta_e2",
        ):
            raise CommandError("Execute somente no PostgreSQL isolado do piloto.")
        try:
            config = EvolutionConfig.load()
            if config is None:
                raise CommandError("Ative o perfil de WhatsApp do piloto.")
            client = EvolutionClient(config)
            action = options["action"]
            if action == "configure":
                client.configure()
                self.stdout.write("Instância dedicada e webhook interno configurados.")
            elif action == "pair":
                self._pair(client)
            elif action == "status":
                self.stdout.write(f"Conexão WhatsApp: {client.state()}")
            elif action == "invite":
                self._invite(client)
            elif action == "result":
                self._result()
        except TransportError as error:
            status = f" (HTTP {error.status})" if error.status else ""
            raise CommandError(f"EvolutionAPI: {error.code}{status}.") from None
        except ChannelError:
            raise CommandError("Destinatário inválido ou convite incompatível com a sessão.") from None

    def _pair(self, client):
        if client.state() == "open":
            self.stdout.write("connected")
            return
        response = client.start_pairing()
        raw = response.get("base64") if isinstance(response, dict) else None
        if not isinstance(raw, str) or not raw.startswith("data:image/png;base64,"):
            raise CommandError("QR ainda indisponível. Tente novamente em alguns segundos.")
        encoded = raw.partition(",")[2]
        try:
            png = base64.b64decode(encoded, validate=True)
        except binascii.Error:
            raise CommandError("QR inválido.") from None
        if not png.startswith(b"\x89PNG\r\n\x1a\n") or len(png) > 256 * 1024:
            raise CommandError("QR inválido.")
        self.stdout.write(encoded)

    def _invite(self, client):
        if not sys.stdin.isatty():
            raise CommandError("Abra um terminal interativo para informar pessoalmente o destinatário.")
        if client.state() != "open":
            raise CommandError("Pareie o número dedicado antes de enfileirar o convite.")
        if PilotWhatsAppInvite.objects.filter(session__consultation__slug=DEMO_SLUG).exists():
            raise CommandError("O convite de teste já existe. Consulte result antes de outra ação.")
        recipient = normalize_recipient(getpass.getpass("Número autorizado em formato internacional: "))
        confirmation = input("Apenas teste fictício. Digite ENVIAR para autorizar um convite: ").strip()
        if confirmation != "ENVIAR":
            raise CommandError("Convite não autorizado.")
        invite_id = _queue_demo(client.config, recipient)
        self.stdout.write(f"Convite {invite_id} na fila. Consulte result para ver o envio e a resposta.")

    def _result(self):
        records = PilotWhatsAppInvite.objects.filter(session__consultation__slug=DEMO_SLUG)
        invite = records.select_related("session").first()
        if invite is None:
            self.stdout.write("Nenhum convite fictício enfileirado.")
            return
        applied = invite.replies.filter(state="applied").first()
        decision = "pendente"
        if applied:
            content = applied.normalized["data"]["content"]["text"]
            decision = "aceite" if content.strip().casefold() == "confirmo" else "recusa"
        self.stdout.write(
            f"Convite {invite.pk}: {invite.state}; tentativas: {invite.attempts}; "
            f"resposta: {decision}; sessão: {invite.session.state}; "
            f"pergunta: {invite.session.current_question or '-'}."
        )
        if invite.failure_code:
            self.stdout.write(f"Código técnico: {invite.failure_code}.")


@transaction.atomic
def _queue_demo(config, recipient):
    # The stable unique slug also prevents concurrent invocations from creating two invitations.
    if Consultation.objects.filter(slug=DEMO_SLUG).exists():
        raise ChannelError("demo_already_exists")
    operator = get_user_model().objects.create_user(username="piloto-ficticio-whatsapp-e4")
    clinic = Clinic.objects.create(name="Clínica fictícia do piloto WhatsApp")
    doctor = Doctor.objects.create(name="Médica fictícia do piloto", display_registration="PILOTO-E4", user=operator)
    doctor.clinics.add(clinic)
    patient = Patient.objects.create(name="Participante fictício do piloto")
    consultation = Consultation.objects.create(
        slug=DEMO_SLUG, clinic=clinic, doctor=doctor, patient=patient,
        scheduled_for=timezone.now(), status=Consultation.STATUS_NOT_STARTED,
    )
    session = create_session(consultation.pk, actor=operator)
    return queue_invite(session.session_id, actor=operator, expected_revision=session.revision,
                        recipient=recipient, config=config)
