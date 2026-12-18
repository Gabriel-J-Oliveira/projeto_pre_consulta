# Handoff técnico E9 — entrevista pelo WhatsApp

## Limite e reutilização

E9 usa o `Consultation` existente da recepção, o motor `preconsultas.interview`,
o avaliador determinístico `answer_evaluation` (E5), o adaptador Evolution E4 e
o worker Celery já habilitado pelo Compose E4. Não cria outra máquina de estados,
modelos de paciente/consulta, tela Aurora, fluxo de arquivo, chamada de LLM ou
automação de publicação/revisão E8.

## Serviços e rotas

- `whatsapp.start_from_consultation(consultation_id, actor, recipient, config,
  send_authorized=True)`: autoriza usuário médico ou recepção vinculado, confirma
  compatibilidade médico-clínica e confere o telefone informado com o contato do
  paciente existente. Reutiliza sessão criada se ainda sem convite; não duplica
  Patient ou Consultation. Um retry idêntico é idempotente.
- `POST /recepcao/consultas/<id>/pre-consulta/whatsapp/`: ação autenticada por
  sessão e CSRF; exige `recipient` e `confirm_send: true`. Não devolve telefone,
  convite, código ou conteúdo clínico.
- `GET /recepcao/consultas/<id>/pre-consulta/operacao/`: status e eventos de uma
  allowlist, com nova verificação de clínica/consulta. Staff sem perfil não tem
  acesso implícito. A resposta não contém texto, respostas, anexos, códigos ou
  identificadores do provedor.
- `POST /pilot/whatsapp/webhook/`: callback E4 autenticado, texto de conversa
  privada, idempotência pelo ID do provedor e referência de sessão opaca no
  `channel.v1`. Eventos internos guardam a origem e a referência ao inbox; o ator
  web permanece vazio quando a fala veio do participante.

## Fila, estados e recuperação

`PilotWhatsAppInvite` conserva o convite E4. `PilotWhatsAppIncoming` conserva
somente o evento normalizado privado e horário do provedor. `PilotWhatsAppOutbound`
registra intenção persistente, revisão/pergunta, chave idempotente, recibo e
falha. O worker E4 drena inbox e outbox; usa locking transacional, ordena inbox
por horário/ID e ignora resposta anterior ao último prompt, duplicada, ambígua ou
posterior ao fechamento. Falhas anteriores ao envio podem voltar à fila; após
timeout com resultado desconhecido não ocorre retry cego. A próxima pergunta só
é apresentada no motor depois do aceite do provedor.

Convites novos não incluem código: enviam nome do paciente, médico, data, horário
e clínica, seguidos de `CONFIRMO` ou `RECUSO`. Em P0, somente o comando simples
posterior ao convite e associado a uma conversa única registra consentimento e
inicia P1. P1–P8 usam E5 e as regras de
esclarecimento. `PARAR`/`PAUSAR` suspende; `CONTINUAR`/`RETOMAR` restaura o ponto.
P9 envia recapitulação fiel das respostas registradas e aceita `CONFIRMO` simples
quando o prompt da versão vigente foi apresentado. A versão continua vinculada
no servidor ao outbound e ao evento de confirmação; o participante não precisa
digitar hashes internos. Uma resposta anterior ao prompt vigente é
marcada obsoleta. `CORRIGIR P1`–`CORRIGIR P8` reabre apenas o bloco escolhido. P7
informa que anexos não são recebidos nesta etapa. Os limites
e formas exatas estão também em [FLOWS.md](FLOWS.md#9-entrevista-pelo-whatsapp--e9).

## Implantação futura

Esta branch não migra nem altera a instância compartilhada. Depois da revisão e
do merge, a operação exige backup normal do PostgreSQL antes de aplicar a
migração aditiva `0015_interviewevent_channel_incoming_and_more`, atualizar
somente `web` e `worker` com a extensão `compose.e4.yaml` habilitada, executar
`manage.py check`, `makemigrations --check --dry-run` e smoke de status. Não
execute o POST de início até o titular e o destinatário autorizarem o teste.
Testes E9 usam mock e banco temporário; jamais rode a suíte contra o banco
demonstrativo compartilhado.

## Pendências explícitas

- Não houve envio real por este código nem teste com aparelho.
- Arquivos/documentos recebidos no WhatsApp, mídia, edição/exclusão de mensagens,
  agrupamento temporal, recibos delivered/read e integração Meta permanecem fora.
- Respostas livres dependem das regras E5; não há LLM nem inferência clínica.
- A `InterviewSession` continua independente de `Consultation.status`, como em
  E3. P9 concluído não muda o estado operacional legado nem publica E8; a equipe
  deve definir a transição operacional explícita antes de usar o E9 real como
  entrada para publicação médica.
- Concorrência de banco precisa de validação PostgreSQL 17 isolado pela CI/runner;
  SQLite não comprova `select_for_update`.
