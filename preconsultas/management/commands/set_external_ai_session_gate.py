"""Enable or revoke external conversational AI for one authorized demo session."""
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management.base import BaseCommand, CommandError

from preconsultas.ai_session_gate import AISessionGateError, set_external_ai_session_gate


class Command(BaseCommand):
    help = "Registra a habilitação ou revogação auditável da IA externa para uma sessão fictícia allowlisted."

    def add_arguments(self, parser):
        parser.add_argument("session_id", type=int)
        parser.add_argument("--action", choices=("enable", "disable"), required=True)
        parser.add_argument("--actor", required=True)
        parser.add_argument("--reason", required=True)
        parser.add_argument("--confirm-fictitious-data", action="store_true")

    def handle(self, *args, **options):
        actor = get_user_model().objects.filter(username=options["actor"], is_active=True).first()
        if actor is None or not (actor.is_staff or actor.is_superuser):
            raise CommandError("Operador administrativo ativo não encontrado.")
        enabled = options["action"] == "enable"
        try:
            event = set_external_ai_session_gate(
                options["session_id"], actor=actor, enabled=enabled,
                reason=options["reason"],
                fictitious_data_confirmed=options["confirm_fictitious_data"],
            )
        except PermissionDenied:
            raise CommandError("Operação não autorizada; nenhum registro foi alterado.") from None
        except AISessionGateError as error:
            raise CommandError(f"Operação recusada: {error.code}; nenhum registro foi alterado.") from None
        except ValidationError:
            raise CommandError("Motivo ou confirmação inválida; nenhum registro foi alterado.") from None
        self.stdout.write(
            f"Gate externo {'habilitado' if event.enabled else 'desabilitado'} para sessão {event.session_id}; "
            f"evento de auditoria {event.pk}; operador {event.operator.get_username()}."
        )
