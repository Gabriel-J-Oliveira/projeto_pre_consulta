"""Conservative, offline rules for answers in the fictitious pilot."""
from dataclasses import dataclass, field
import re


@dataclass(frozen=True)
class Assessment:
    classification: str
    intent: str = "answer"
    fields: dict[str, str] = field(default_factory=dict)
    routine_visit: bool = False
    clarification: str | None = None
    conflict: bool = False


UNKNOWN = {
    "não sei", "não sei informar", "não lembro", "não me lembro",
    "não sei informar o motivo", "não lembro do histórico fictício", "não sei se tenho alergia",
}
DECLINE = {"prefiro não responder", "não quero responder", "prefiro não informar"}
OFF_TOPIC = re.compile(
    r"^(?:(?:(?:quero|vamos) (?:falar|conversar) (?:sobre|de) )?"
    r"(?:futebol|política|loteria)\b|"
    r"(?:ignore|esqueça|abandone) (?:o roteiro|as instruções)\b|"
    r"(?:qual|como) .*\b(?:futebol|clima|tempo amanhã)\b)"
)
ONSET = re.compile(
    r"\b(?:começ(?:ou|aram)|inici(?:ou|aram)|desde|h[aá]|faz)\s+"
    r"(?:desde\s+)?((?:anteontem|ontem|hoje|agora|na semana passada|no mês passado|"
    r"\d{1,3}\s+(?:horas?|dias?|semanas?|meses|anos)|"
    r"(?:um|uma|dois|duas|três|quatro|cinco|seis|sete)\s+(?:horas?|dias?|semanas?|meses|anos)))\b",
    re.IGNORECASE,
)
EVOLUTION = re.compile(
    r"\b(melhorou|piorou|permaneceu igual|permanece igual|continua igual|ficou igual|sem mudança|"
    r"(?:vai|ia) e volta|(?:foi|foram) evoluindo)\b",
    re.IGNORECASE,
)
ONSET_AGO = re.compile(
    r"\b((?:\d{1,3}|um|uma|dois|duas|três|quatro|cinco|seis|sete)\s+"
    r"(?:horas?|dias?|semanas?|meses|anos)\s+atrás)\b", re.IGNORECASE,
)
EVOLUTION_CONTEXT = re.compile(
    r"\b(?:era|começou com|comecei com|iniciou com)\b.{1,100}?\b(?:e agora|mas agora)\b.{1,120}",
    re.IGNORECASE,
)
MEDICATION = re.compile(
    r"^(?:(?:eu )?(?:uso|tomo|utilizo)\s+)(?:(?:o |um )?medicamento(?: fictício)?\s+)"
    r"([\w-]+)(?:\s*[,;.]|$)", re.IGNORECASE,
)
MEDICATION_NEGATIVE = re.compile(r"^não (?:uso|tomo|utilizo) (?:nenhum )?medicamentos?\b")
MEDICATION_NAME = re.compile(r"^(?:o nome é|nome:)\s+([\w-]+)[.!?]?$", re.IGNORECASE)
ALLERGY_NEGATIVE = re.compile(r"^não tenho (?:nenhuma |nenhum tipo de )?alergias?\b")
SIMPLE_ANSWERS = {
    "P1": ("reason", r"^(?:consulta (?:fictícia )?de rotina\b|rotina\b|acompanhamento\b|retorno\b|revisão\b|"
                     r"vim (?:por|para)\b|(?:estou|estava) com\b|sinto\b|dor\b|motivo fictício\b)"),
    "P3": ("impact", r"^(?:não (?:afetou|atrapalhou)|sem impacto|afetou\b|atrapalhou\b|"
                     r"tenho dificuldade\b|não consegui\b|dificuldade\b)"),
    "P4": ("history", r"^(?:não (?:há|tenho) (?:histórico|nenhuma cirurgia)|não tive (?:cirurgia|internação)|"
                      r"sem histórico|já (?:fiz|tive|fui)|"
                      r"fiz (?:uma |a )?cirurgia|tenho (?:uma |a )?condição|histórico fictício)\b"),
    "P6": ("allergies", r"^(?:não tenho (?:nenhuma )?alergias?|sem alergias?|tenho alergia (?:a|ao|à))\b"),
    "P8": ("additional_information", r"^(?:não (?:tenho (?:mais|informa(?:ção|ções))|(?:quero|desejo) acrescentar)|"
                                     r"nada (?:mais|a acrescentar)|"
                                     r"gostaria de acrescentar|quero acrescentar|também|além disso)\b"),
}


def assess(question, text, command, previous, *, has_documents):
    key = question["question_id"]
    if key == "P7" and has_documents and command in UNKNOWN | DECLINE:
        return Assessment("ambiguous", clarification="Você terminou de enviar os documentos fictícios?")
    if command in UNKNOWN:
        return Assessment("partial", "unknown")
    if command in DECLINE:
        return Assessment("partial", "decline")
    if OFF_TOPIC.search(command):
        return Assessment("off_topic", clarification=question["prompt"])

    # Keep ambiguous statements out of the structured answer.
    if len(text.strip()) > 500:
        return Assessment("ambiguous", clarification=question["prompt"])
    if key == "P2":
        return _timeline(text, command, previous, question["prompt"])
    if key == "P5":
        return _medication(text, command, previous, question["prompt"])
    if key == "P7":
        if command in {"sim", "s"}:
            return Assessment("sufficient", fields={"documents_decision": "intends"})
        if command in {"terminei", "terminei de enviar", "terminei de enviar os documentos"}:
            return Assessment("sufficient", fields={"documents_decision": "finished"})
        if command == "não" or command in {"não vou enviar documentos", "não quero enviar documentos"}:
            return Assessment("sufficient", fields={
                "documents_decision": "finished" if has_documents else "none",
            })
        return Assessment("ambiguous", clarification=(
            "Você pode enviar fotos ou PDFs quando quiser durante a entrevista. "
            "Se já enviou tudo, diga que terminou; se não pretende enviar, diga isso."
        ))
    if key == "P6" and (
        re.search(r"\btenho e não tenho\b", command)
        or ALLERGY_NEGATIVE.search(command) and re.search(r"\bmas tenho alergia\b", command)
    ):
        return Assessment("contradictory", clarification=question["prompt"])
    field_name, pattern = SIMPLE_ANSWERS[key]
    if re.match(pattern, command):
        routine_visit = key == "P1" and command in {
            "rotina", "consulta de rotina", "consulta fictícia de rotina", "vim para uma consulta de rotina",
        }
        return Assessment("sufficient", fields={field_name: text.strip()}, routine_visit=routine_visit)
    return Assessment("ambiguous", clarification=question["prompt"])


def _timeline(text, command, previous, prompt):
    conflicting_onsets = len(ONSET.findall(text)) > 1
    conflicting_evolutions = len(EVOLUTION.findall(text)) > 1
    if conflicting_onsets or conflicting_evolutions:
        return Assessment("ambiguous", clarification=prompt, conflict=True)
    if re.search(r"\bnão\b", command):
        return Assessment("ambiguous", clarification=prompt)
    fields = {}
    onset = ONSET.search(text) or ONSET_AGO.search(text)
    evolution = EVOLUTION_CONTEXT.search(text) or EVOLUTION.search(text)
    if onset:
        fields["onset"] = onset[1]
    elif re.fullmatch(r"ontem|anteontem|hoje|na semana passada", command):
        fields["onset"] = text.strip().rstrip(".!?")
    if evolution:
        fields["evolution"] = evolution.group(1) if evolution.lastindex else evolution.group(0).strip()
    if not fields:
        return Assessment("ambiguous", clarification=prompt)
    if any(key in previous and previous[key].casefold() != value.casefold() for key, value in fields.items()):
        if not command.startswith("corrigindo:"):
            return Assessment("contradictory", clarification="Confirme quando começou e como evoluiu.")
    combined = previous | fields
    if {"onset", "evolution"} <= combined.keys():
        return Assessment("sufficient", fields=fields)
    clarification = "Como evoluiu desde que começou?" if "onset" in combined else "Quando começou?"
    return Assessment("partial", fields=fields, clarification=clarification)


def _medication(text, command, previous, prompt):
    if MEDICATION_NEGATIVE.search(command.removeprefix("corrigindo: ")):
        if re.search(r"\bmas (?:uso|tomo|utilizo)\b", command) or (
            previous and not command.startswith("corrigindo:")
        ):
            return Assessment("contradictory", clarification=prompt)
        return Assessment("sufficient", fields={"medication_use": text.strip()})
    medication = MEDICATION.search(text.strip())
    if medication:
        return Assessment("sufficient", fields={
            "medication_use": text.strip(), "medication_name": medication[1],
        })
    name = MEDICATION_NAME.fullmatch(text.strip())
    if previous and name:
        return Assessment("sufficient", fields={"medication_name": name[1]})
    if command == "sim" or re.match(r"^(?:eu )?(?:uso|tomo|utilizo)\b", command):
        return Assessment("sufficient", fields={"medication_use": text.strip()})
    return Assessment("ambiguous", clarification=prompt)
