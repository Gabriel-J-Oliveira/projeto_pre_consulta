"""Stable generic-1 script shared by the pilot engine and the E1 contract examples."""

SCRIPT = {"script_id": "generic", "version": "generic-1"}
PROMPTS = (
    "Esta é uma demonstração com dados fictícios. Concorda em participar?",
    "Qual é o motivo desta consulta fictícia?",
    "Quando isso começou e como evoluiu?",
    "Isso afetou alguma atividade do dia a dia?",
    "Há alguma condição, cirurgia ou internação anterior que queira informar?",
    "Utiliza algum medicamento? Se souber, informe nome, dose e frequência.",
    "Tem alguma alergia conhecida?",
    "Deseja enviar um exame ou documento fictício?",
    "Há mais alguma informação que deseja acrescentar?",
    "Deseja corrigir alguma informação ou confirmar o encerramento?",
)
FIELDS = (
    ("acceptance",), ("reason",), ("onset", "evolution"), ("impact",), ("history",),
    ("medication_use", "medication_name", "dose", "frequency"), ("allergies",),
    ("documents_decision",), ("additional_information",), ("confirmation",),
)


CRITERIA = (
    "Aceite explícito para a demonstração; silêncio/desconhecimento não equivalem a aceite.",
    "Motivo identificável, incluindo rotina/acompanhamento; não inventar motivo ausente.",
    "Registrar início e evolução; se um faltar, pedir apenas o complemento, ou registrar desconhecimento.",
    "Registrar impacto relatado ou ausência explícita de impacto, sem inferência clínica.",
    "Registrar histórico informado, negativa explícita, desconhecimento ou recusa.",
    "Registrar uso ou ausência explícita; nome, dose e frequência desconhecidos permanecem ausentes.",
    "Distinguir alergia relatada, negativa explícita, desconhecimento e recusa.",
    "Registrar decisão de envio e término explícito; manifesto de arquivos é conferido pelo backend.",
    "Registrar complemento ou indicação explícita de que não deseja acrescentar.",
    "Confirmar a recapitulação atual; correção ou silêncio não encerram a sessão.",
)


def question(index=5):
    return {
        "question_id": f"P{index}", "prompt": PROMPTS[index],
        "allowed_fields": list(FIELDS[index]),
        "required_fields": list(FIELDS[index]) if index == 2 else [FIELDS[index][0]],
        "completion_criteria": [CRITERIA[index]],
        "clarification_limit": 2, "allow_unknown": index not in (0, 9),
        "allow_decline": True, "skip_rule": "routine_visit" if index in (2, 3) else "never",
    }
