"""Versioned deterministic interview script shared by the pilot engine and contracts."""

SCRIPT = {"script_id": "generic", "version": "generic-3"}
PROMPTS = (
    "Esta é uma demonstração com dados fictícios. Concorda em participar?",
    "O que motivou esta consulta fictícia? Conte do seu jeito. Ex.: uma consulta de rotina ou algo que queira conversar com o médico.",
    "Quando você percebeu isso pela primeira vez e o que mudou desde então? Ex.: começou há três dias e piorou ontem.",
    "Como isso afetou suas atividades do dia a dia? Ex.: sono, trabalho ou caminhada. Se não afetou, pode dizer isso também.",
    "Há alguma condição de saúde, cirurgia ou internação anterior que queira contar? Se não souber ou preferir não responder, diga isso.",
    "Você usa algum medicamento? Se souber, informe nome, dose e frequência. Ex.: nome e horário em que costuma tomar.",
    "Você tem alguma alergia conhecida? Se não tiver ou não souber, pode dizer isso.",
    "Se quiser, você pode enviar um exame ou documento por aqui, como foto ou PDF, em qualquer momento da entrevista. Se não pretende enviar, diga isso; quando terminar os envios, avise.",
    "Há outra informação que você queira registrar antes do encerramento? Pode responder livremente ou dizer que não deseja acrescentar.",
    "Confira a recapitulação: deseja corrigir alguma resposta ou confirmar o encerramento?",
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
    "Registrar a intenção ou a decisão de não enviar; término é explícito. Arquivos recebidos e processamento são acompanhados pelo sistema, sem depender da resposta textual.",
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
