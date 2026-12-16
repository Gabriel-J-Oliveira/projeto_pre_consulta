"""Preview or safely cancel one interview and its WhatsApp invitation."""
from django.contrib.auth import get_user_model
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.core.management.base import BaseCommand, CommandError

from preconsultas import whatsapp
from preconsultas.phone_numbers import PhoneNumberError, normalize_phone


def _mask_recipient(value):
    if not value:
        return "não informado"
    try:
        digits = normalize_phone(value)
    except PhoneNumberError:
        return "formato legado não canônico"
    if len(digits) == 13 and digits.startswith("55"):
        return f"+55 ({digits[2:4]}) *****-{digits[-4:]}"
    return f"número cadastrado (final {digits[-4:]})"


class Command(BaseCommand):
    help = "Diagnostica ou cancela uma entrevista E3 e desativa seu convite WhatsApp."

    def add_arguments(self, parser):
        parser.add_argument("session_id", type=int)
        parser.add_argument("--actor", required=True, help="Usuário ativo autorizado para a consulta.")
        parser.add_argument("--execute", action="store_true", help="Executa o cancelamento após confirmação explícita.")
        parser.add_argument("--confirm-session-id", type=int)
        parser.add_argument("--expected-revision", type=int)
        parser.add_argument("--reason")

    def handle(self, *args, **options):
        actor = get_user_model().objects.filter(username=options["actor"], is_active=True).first()
        if actor is None:
            raise CommandError("Operador ativo não encontrado.")
        try:
            snapshot = whatsapp.preview_interview_cancellation(options["session_id"], actor=actor)
        except (PermissionDenied, ObjectDoesNotExist):
            # Do not leak model data or provider details from authorization failures.
            raise CommandError("Sessão inexistente ou operador sem acesso autorizado.") from None

        case = snapshot["consultation"]
        self.stdout.write("Diagnóstico de cancelamento (sem alterações):")
        self.stdout.write(f"Sessão: {snapshot['session_id']} | estado: {snapshot['state']} | revisão: {snapshot['revision']}")
        self.stdout.write(f"Consulta: {case.slug} | paciente: {case.patient.name}")
        self.stdout.write(f"Clínica: {case.clinic.name} | médica(o): {case.doctor.name}")
        self.stdout.write(f"Telefone cadastrado: {_mask_recipient(snapshot['recipient'])}")
        self.stdout.write(
            f"Convite: {snapshot['invite_id'] or 'nenhum'} | estado: {snapshot['invite_state'] or 'nenhum'} | "
            f"ativo: {'sim' if snapshot['invite_active'] else 'não'}"
        )
        self.stdout.write(f"Outbounds por estado: {snapshot['outbound_counts'] or 'nenhum'}")
        self.stdout.write(f"Outras entrevistas ativas do paciente nesta clínica: {snapshot['conflicting_active_sessions']}")

        if not options["execute"]:
            self.stdout.write("Dry-run concluído; nenhum registro foi alterado.")
            return
        if options["confirm_session_id"] != options["session_id"]:
            raise CommandError("Para executar, informe --confirm-session-id igual ao ID da sessão.")
        if options["expected_revision"] is None or not options["reason"]:
            raise CommandError("A execução exige --expected-revision e --reason.")
        try:
            result = whatsapp.cancel_interview_session(
                options["session_id"], actor=actor,
                expected_revision=options["expected_revision"], reason=options["reason"],
            )
        except whatsapp.ChannelError as error:
            if str(error) == "dispatch_in_progress":
                raise CommandError("Há envio em andamento; nenhum estado foi alterado. Tente de novo após o resultado do worker.") from None
            if str(error) == "session_terminal":
                raise CommandError("A sessão já terminou em outro estado e não pode ser cancelada.") from None
            raise CommandError("O cancelamento foi recusado pelo domínio; nenhum histórico foi removido.") from None
        except ValidationError as error:
            if getattr(error, "code", None) == "stale_revision":
                raise CommandError("A revisão mudou; faça outro dry-run antes de decidir.") from None
            raise CommandError("A validação do domínio recusou a operação; nenhum histórico foi removido.") from None
        self.stdout.write(
            f"Resultado: {result['status']} | estado da sessão: {result['progress'].state} | "
            f"convite: {result['invite_state'] or 'nenhum'} | outbounds pendentes cancelados: "
            f"{result['outbounds_cancelled']}"
        )
