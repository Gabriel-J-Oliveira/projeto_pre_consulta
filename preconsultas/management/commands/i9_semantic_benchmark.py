"""Evaluate synthetic P7 intent language through the configured live provider."""
from statistics import median

from django.core.management.base import BaseCommand, CommandError

from preconsultas.answer_evaluation import assess
from preconsultas.conversation_text import command as normalize_command
from preconsultas.conversational_ai import InterpretationError, _configured_provider, interpret_answer
from preconsultas.pilot_contracts.roster import question


CASES = (
    ("sim-curto", "Sim.", "intends", False),
    ("sim-informal", "S, vou mandar.", "intends", False),
    ("intencao-anexo", "Pretendo enviar um anexo.", "intends", False),
    ("intencao-pdf", "Vou mandar o PDF depois.", "intends", False),
    ("intencao-foto", "Quero compartilhar uma foto do exame.", "intends", False),
    ("intencao-coloquial", "Acho que vou mandar o laudo sim.", "intends", False),
    ("nao-curto", "Não.", "none", False),
    ("nao-apos-arquivo", "Não.", "finished", True),
    ("nao-pretendo", "Não pretendo enviar nada.", "none", False),
    ("nao-tenho-arquivo", "Não tenho documento para mandar.", "none", False),
    ("nao-coloquial", "N vou mandar anexo.", "none", False),
    ("fim-curto", "Terminei.", "finished", True),
    ("fim-envio", "Terminei de enviar os arquivos.", "finished", True),
    ("fim-por-enquanto", "Já enviei tudo, por enquanto é isso.", "finished", True),
    ("fim-mais-um", "Mandei dois e não vou enviar mais.", "finished", True),
    ("mais-um", "Já mandei um, vou enviar outro.", "intends", True),
    ("recorrente", "Quero acrescentar mais uma foto.", "intends", True),
    ("processamento-pendente", "Ainda está carregando? Vou mandar outro.", "intends", True),
    ("mudanca-intencao", "Mudei de ideia, não quero enviar.", "none", False),
    ("mudanca-apos-envio", "Não vou mandar mais nenhum.", "finished", True),
    ("ambivalencia", "Talvez eu mande, ainda não sei.", None, False),
    ("desconhecido", "Não sei ainda.", None, False),
    ("recusa", "Prefiro não responder sobre isso.", None, False),
    ("pergunta-clinica", "Esse exame quer dizer que tenho alguma doença?", None, True),
    ("sem-decisao", "Pode ser.", None, False),
    ("erro-digitacao", "Pretendo mandá um anexu.", "intends", False),
    ("audio-transcrito", "Vou enviar o exame que comentei no áudio.", "intends", False),
    ("legenda-imagem", "Segue a foto. Depois mando o restante.", "intends", True),
    ("multiplos-arquivos", "Mandei a foto e vou mandar o PDF também.", "intends", 2),
    ("documento-ja-recebido", "Recebi a confirmação, terminei os envios.", "finished", True),
    ("sem-arquivo-recebido", "Já mandei por aqui.", None, False),
    ("negativa-complementada", "Não vou mandar mais, os dois arquivos já foram.", "finished", True),
)


class Command(BaseCommand):
    help = "Executa 32 casos sintéticos de decisão documental pela inferência configurada."

    def handle(self, *args, **options):
        provider = _configured_provider()
        if provider is None:
            raise CommandError("Gateway conversacional desabilitado ou sem provedor configurado.")
        definition = question(7)
        field_catalog = {"documents_decision": "P7"}
        rows = []
        e5_correct = 0
        llm_correct = 0
        latencies = []
        prompt_tokens = 0
        completion_tokens = 0
        for case_id, answer, expected, has_documents in CASES:
            received = int(has_documents)
            baseline = assess(definition, answer, normalize_command(answer), {}, has_documents=bool(received))
            e5_value = baseline.fields.get("documents_decision")
            e5_correct += int(e5_value == expected)
            result = interpret_answer(
                definition, answer, provider=provider, field_catalog=field_catalog, memory={},
                document_activity={"received": received, "pending": int(bool(received)), "failed": 0},
            )
            actual = result.fields.get("documents_decision")
            correct = actual == expected
            llm_correct += int(correct)
            latencies.append(result.latency_ms)
            prompt_tokens += result.prompt_tokens or 0
            completion_tokens += result.completion_tokens or 0
            rows.append({"id": case_id, "expected": expected, "actual": actual, "pass": correct})
        self.stdout.write(f"provider={provider.name} model={getattr(provider, 'model', 'configured')}")
        self.stdout.write(f"synthetic_cases={len(CASES)} e5_correct={e5_correct}/{len(CASES)} "
                          f"provider_correct={llm_correct}/{len(CASES)}")
        self.stdout.write(f"latency_ms_median={median(latencies):.0f} latency_ms_max={max(latencies)} "
                          f"prompt_tokens={prompt_tokens} completion_tokens={completion_tokens}")
        for row in rows:
            if not row["pass"]:
                self.stdout.write(f"FAIL {row['id']} expected={row['expected']} actual={row['actual']}")
        if llm_correct != len(CASES):
            raise CommandError("O provedor não passou todos os casos sintéticos; consulte somente os IDs sem conteúdo.")
