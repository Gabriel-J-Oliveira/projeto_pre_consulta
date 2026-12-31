# Fluxos normativos e decisões do piloto

## 1. Estados e ações da sessão

| Estado | Próximas saídas |
| --- | --- |
| created | awaiting_acceptance após envio do convite; cancelled |
| awaiting_acceptance | in_progress após aceite; declined por recusa; paused; cancelled |
| in_progress | awaiting_confirmation após resolver P1–P8; paused; cancelled |
| awaiting_confirmation | completed após confirmar recapitulação atual; in_progress para corrigir; paused; cancelled |
| paused | estado preservado em resume_state, por retomada explícita; cancelled |
| completed / declined / cancelled | Sem saída automática. Nova coleta exige ação e sessão vinculada nova. |

Silêncio não é transição. Falha técnica não encerra a sessão. Não criar aceite
ou resposta para completar um caminho positivo. P0/P9 exigem confirmação explícita
sustentada em fonte; o backend confirma a intenção e a versão atual.
Uma correção em P9 volta à pergunta afetada; depois retorna à conferência com
nova versão, sem repetir blocos já resolvidos.

Pergunta: not_presented → awaiting_answer → evaluating → resolved, ou
awaiting_clarification. Após dois esclarecimentos, awaiting_decision:
oferecer desconhecimento, recusa ou pausa. Não existe terceiro esclarecimento.
skip_rule aplicável produz skipped com motivo; não é resposta do participante.
Resultados: answered/partial/unknown/declined/not_applicable, com origem preservada.

## 2. Regras temporais e de entrega

- Estado e revisão pertencem ao backend, independentes de Consultation.status.
- Toda mudança material incrementa a revisão; resultados atrasados são preservados
  como ultrapassados e não aplicados. Conferir antes de reservar e antes de finalizar.
- Processamento por sessão será serializado em E3/E4 com garantias PostgreSQL.
- Proposta fechada para agrupamento: 2 segundos de silêncio, com teto de 10 segundos
  desde a primeira mensagem. Implementação do relógio/fila fica para E4/E5.
- Nova resposta antes do envio torna obsoleto um esclarecimento pendente, quando
  perder a finalidade. Não cancelar mensagem que já foi efetivamente transmitida.
- Slot de esclarecimento é reservado atomicamente; falha conhecida antes do envio
  libera a reserva. Envio aceito consome o slot. Resultado incerto mantém reserva
  até conferência. Reenvio técnico do mesmo outbound_id não consome outro slot.
- Se o participante responder antes do recibo de envio chegar, reter e correlacionar
  a entrada; não descartar nem inventar confirmação de entrega.
- Pedido de parada prevalece e suspende a aplicação de avaliação pendente.
  Reconhecer comandos completos normalizados, não substrings de relatos como
  'parei um medicamento'. Sem depender só da IA para 'quero parar a entrevista'.
- Parar/pausar preserva o ponto de retomada. Cancelamento definitivo exige
  manifestação explícita ou operador autorizado e motivo, com registro.
- Depois de completed, novas mensagens ficam registradas sem integrar automaticamente
  o snapshot encerrado. Operador pode iniciar nova coleta vinculada.

## 3. Documentos e mudanças posteriores

Estados: received → queued → processing → succeeded/failed/rejected.
Rejeição também pode ocorrer na entrada. Repetição técnica preserva tentativas.
Substituição cria outra versão; não sobrescreve o original.

Fechamento registra respostas, recapitulação e documentos recebidos até o marco.
Documento pendente não impede completed. Resultado posterior não altera a
confirmação do participante nem reabre a sessão.

Antes da publicação: evidência nova torna o candidato anterior ultrapassado.
Após publicação: evidencia nova marca requires_revalidation, bloqueia a leitura
pelo fluxo atual e gera candidato atualizado. Republicação é explícita e atômica.
Atualização apenas operacional, sem conteúdo novo, não invalida síntese por si só.
Falha documental atualiza pendência visível; não é análise concluída com sucesso.

Publicação: not_published → current → requires_revalidation → nova versão current.
withdrawn exige médico autorizado, motivo e histórico preservado.
ready não volta artificialmente para completed durante republicação.

Revisão: pending → in_review → completed, sempre vinculada à publicação exata.
Nova publicação começa pending. Conclusão parcial reconhece pendências exatas.
Correções preservam texto anterior, novo, fonte, ator e versão; não alteram saída
original da IA nem são reaplicadas automaticamente em uma nova publicação.

## 4. Matriz de autoridade planejada, sem implementação em E1

| Ator | Escopo |
| --- | --- |
| Participante previamente vinculado no piloto | Responder, aceitar/recusar, corrigir, pausar e confirmar sua sessão pelo canal. Não acessa painel clínico. |
| Recepção vinculada à clínica | Criar/iniciar operação, acompanhar andamento, pausar/retomar/cancelar com motivo dentro de seu escopo. Sem fontes, conversa, documentos ou síntese. |
| Médico ativo atribuído e vinculado à clínica | Operações de sua consulta, publicar/republicar, revisar/corrigir/retirar publicação. |
| Serviço interno | Processar tarefa autorizada e registrar resultado técnico; não publica ou concede acesso. |
| Staff/superusuário sem vínculo médico | Administração técnica; nenhum acesso clínico implícito. |

Vínculo telefônico/allowlist serve ao piloto, não comprova identidade real.
Os gates serão implementados e testados em E3/E4/E8, preservando User e Doctor.clinics.

## 5. Decisões técnicas para preparar E2, sem instalar/configurar

- Release-alvo da EvolutionAPI: v2.3.7, conexão dedicada WHATSAPP-BAILEYS/QR no piloto.
  O release oficial consultado em 19/11/2026 está marcado como Latest; 2.4.0-rc*
  é pré-release e não foi selecionado. Imagem/digest e compatibilidade serão
  verificados antes da preparação em E2. Não usar latest ou copiar a outra instalação.
- Fila escolhida: Celery com Redis, executada em Linux/Docker. Referência consultada:
  documentação estável Celery 5.7. Pin completo e compatibilidade Python 3.14 serão
  conferidos em E2. Não há alteração em requirements.txt nesta E1.
- Redis da fila separado do Redis da EvolutionAPI; resultados clínicos permanecem
  no banco, não no backend de resultados do broker. Persistência/recuperação de
  tarefas exigem registro de intenção/outbox no PostgreSQL e idempotência.
- PostgreSQL da aplicação segue referência 17; o serviço da EvolutionAPI usa
  banco/usuário próprios e versão compatível com a imagem escolhida.
- IA local candidata: Ollama/Qwen3 4B; escolha final depende de avaliação E6.
  Nenhuma resposta simulada substitui silenciosamente uma falha do modelo.
- Documentos: PDF textual primeiro, depois JPEG/PNG e PDF digitalizado. Máximo
  10 MiB e 50 páginas no piloto. Áudio, vídeo, URLs e arquivos comprimidos fora.
- Novas tarefas técnicas: até 3 tentativas totais para falha transitória conhecida,
  com esperas propostas de 5 e 30 segundos. Formato/proveniência/autorização/revisão
  inválidos não repetem. Envio incerto exige conferência, nunca retry cego.
- Timeouts iniciais planejados: envio 15 s, avaliação 90 s, documento 180 s.
  Medir em E2/E6/E7; alterações de configuração material serão versionadas.
  Não altera o retry explícito já existente no ai.v1.
- Edição de mensagem: nova revisão, preserva original, invalida avaliação/contexto
  afetados. Exclusão: tombstone e revalidação; não apaga auditoria ou inventa
  conteúdo substituto. Regras de retenção real permanecem fora do piloto.

Fontes primárias, consultadas para decisões, sem executar integrações:
- https://github.com/evolution-foundation/evolution-api/releases/tag/2.3.7
- https://github.com/evolution-foundation/evolution-api/releases
- https://docs.celeryq.dev/en/stable/getting-started/backends-and-brokers/redis.html

Nenhuma dessas decisões é evidência de compatibilidade já executada.


## 6. Recorte implementado em E3

A sessão persiste uma definição validada e versionada do roteiro desde a criação.
Novas sessões usam generic-3, com redação mais clara e exemplos; sessões antigas
continuam usando o snapshot original generic-1, sem alteração retroativa.
O serviço cria uma sessão ativa por consulta e exige vínculo explícito para uma
nova coleta após um estado terminal. O estado operacional da consulta permanece
independente. As ações internas de convite e apresentação simulam recibos, e a
recapitulação gerada passa a aceitar confirmação depois da apresentação de P9.

Para o ensaio, o médico atribuído registra a fala fictícia e informa o desfecho
estruturado dos blocos intermediários. P0 e P9 exigem linguagem explícita. P9
aceita `CONFIRMO` simples depois de apresentar a versão vigente; o servidor vincula
a confirmação à recapitulação e ao outbound corrente. A forma legada com hash
permanece validada contra essa versão. Respostas conservam
referências a eventos privados. A recepção opera e consulta apenas metadados.
E3 registra uma reserva de esclarecimento e o resultado simulado da tentativa.
A etapa de avaliação pode ser marcada em curso ou com falha técnica, mantendo
a pergunta atual. Reconhecer livremente a intenção de uma fala é escopo da E5.

Documentos são referências fictícias no estado processing, anexadas em P7. O
conjunto pendente pode acompanhar a entrevista encerrada e será preservado
na recapitulação confirmada. Armazenamento de arquivos, processamento e
resultados posteriores entram na E7. O adaptador, entregas reais, agrupamento
temporal e deduplicação do canal entram na E4.


## 7. Recorte implementado na E4

O ensaio E4 cobre o convite em texto e a decisão do P0. O comando interno
vincula um número internacional autorizado a uma sessão fictícia. Convites
novos informam apenas paciente, médico, data, horário e clínica e solicitam
`CONFIRMO` ou `RECUSO`, sem código de resposta. O telefone fica no vínculo
privado; a representação channel.v1 usa referência opaca.

O webhook aceita messages.upsert da instância dedicada, com o segredo do
callback e conversa privada do participante. Somente comandos simples associados
ao convite e à etapa correta são aplicados. A fila retém respostas adiantadas até o recibo do
convite. Reentregas recebem confirmação sem novo registro e conflitos
preservam o primeiro evento. A decisão aplicada usa o evento original como
origem no histórico do motor. `CONFIRMO` em P0 registra o aceite e inicia P1.

Integração de outras mensagens, status de entrega, edições/exclusões,
agrupamento de respostas e arquivos ficam fora do ensaio P0. A verificação
da conta real e do round-trip com o aparelho está registrada no ROADMAP.

## 8. Recorte implementado na E5

Em uma sessão fictícia com aceite registrado, o avaliador local recebe a
resposta da pergunta corrente. Uma fala fora do assunto reapresenta a mesma
pergunta. Uma fala ambígua pede confirmação. Os complementos de início/evolução
em P2 podem aproveitar uma resposta parcial da mesma passagem pelo bloco, com
referências às falas usadas. Em P5, registrar se há uso de medicamento é
suficiente; nome, dose e frequência são detalhes opcionais e não bloqueiam o
avanço. Em P2, uma informação de tempo conflitante exige confirmação ou correção
explícita.

O segundo recibo consome o último slot da pergunta. Se a resposta ainda for
insuficiente, o motor entra em awaiting_decision e oferece desconhecimento,
recusa ou pausa conforme o bloco. O ensaio confirma os recibos pelo serviço
`interview.clarify`. P7 registra uma decisão logística (`none`, `intends` ou
`finished`); existência, modalidade e estado de processamento dos arquivos vêm
dos eventos multimodais persistidos. Um “sim” responde à intenção e não bloqueia
a entrevista até que o paciente envie um arquivo. P0 e P9 continuam exigindo
confirmação explícita.

## 9. Entrevista pelo WhatsApp — E9

E9 reaproveita `InterviewSession`/`InterviewEvent` de E3, a avaliação determinística
E5 e a caixa de entrada autenticada E4. A operação começa em uma `Consultation`
já existente; não cria `Patient` nem `Consultation`. O serviço exige perfil com
acesso à consulta, compatibilidade médico-clínica e que o número confirmado seja
o mesmo contato cadastrado, após normalização. O envio exige confirmação explícita.

Depois do convite, `CONFIRMO`/`RECUSO` simples resolve P0. Somente após aceite,
mensagens de texto da conversa privada são vinculadas à
única sessão ativa daquela instância e número. Se houver mais de uma sessão
compatível, a mensagem é ignorada como ambígua; não há roteamento por nome,
telefone isolado ou clínica presumida. Reentrega é deduplicada pelo identificador
estável do provedor. Mensagens anteriores ao último prompt, fora de ordem ou
posteriores ao fechamento não alteram a sessão. Silêncio não avança estado.

Cada pergunta, esclarecimento, decisão e recapitulação tem intenção durável de
saída e chave idempotente. A próxima pergunta só é apresentada ao motor após o
recibo de aceitação do provedor. Falha de conexão antes do envio pode aguardar
nova tentativa; timeout depois de possível envio fica `uncertain` e não é repetido
automaticamente. A confirmação P9 pode ser apenas `CONFIRMO`; o servidor vincula-a
ao prompt e à versão corrente apresentados, rejeita respostas anteriores/obsoletas
e não depende de hash digitado pelo participante. `CORRIGIR P1` a
`CORRIGIR P8` reabre apenas o bloco indicado e invalida a recapitulação anterior.
P7 registra a decisão logística. I8C recebe imagens/PDFs como artefatos
privados; I8D inclui transcrições e extração documental na memória semântica
com proveniência. Mensagens de mídia autenticadas podem chegar em qualquer
etapa ativa P1–P8 após o consentimento; sua recepção e processamento não são
inferidos a partir da resposta textual.

Entradas e respostas clínicas permanecem no histórico privado da entrevista,
com origem WhatsApp e vínculo ao evento recebido. O ator de auditoria desses
eventos é o participante (sem conta web), não a recepção nem o médico. A recepção
consulta somente uma lista allowlist de estado operacional e eventos sanitizados;
ela não recebe texto, códigos, número, respostas ou documentos. A leitura clínica
continua sob as permissões existentes do médico atribuído e da clínica. Staff e
superusuário sem vínculo não ganham acesso por flag administrativa.

## 10. Fundação multimodal I8A

Texto continua como evento de conversa E4/E9, com identidade autenticada e
ordenação existente. Após P0 aceito, o adaptador interno pode associar um evento
de mídia já resolvido a um único `PilotWhatsAppIncoming`; o arquivo original é
gravado no mesmo volume privado de E7 e metadados, hash e versão ficam ligados à
sessão pelo convite. Reentrega idêntica é idempotente; bytes diferentes sob o
mesmo evento são conflito. O worker usa a fila `pilot_documents` já existente,
processando por ordem do evento de entrada da mesma sessão.

E7/`document.v1` processa PDF e imagem pelo extrator instalado. Áudio usa o
contrato provider-neutral `transcription.v1`; sem um adapter habilitado, o áudio
permanece na fila e não é apresentado como compreendido. `ai.v1` continua sendo
o port existente para interpretação com referência de mídia. Saídas derivadas
retêm source/version/result_version; somente o médico atribuído pode ler o
original ou o resultado por serviço interno.

Esta fundação ainda não conecta payloads de mídia do webhook Evolution nem
materializa transcrição/extração na memória E3. A recepção operacional de texto
continua inalterada. A próxima integração deve baixar mídia por uma interface de
transporte autenticada, alimentar este serviço e propor resultado ao E3 em ordem;
nenhuma saída do processador altera a etapa por si só.

### I8B — mensagem de voz WhatsApp

Para `audioMessage`, o webhook autenticado persiste primeiro a entrada idempotente
em `PilotWhatsAppIncoming` e cria um `PilotConversationMedia` pendente. O worker
existente busca os bytes na Evolution por `provider_message_id`, verifica MIME,
tamanho e assinatura OGG/Opus e grava o original no mesmo armazenamento privado
de E7. Em seguida, um adapter multipart OpenAI-compatible valida a saída contra
`transcription.v1`; `gpt-transcribe` é a seleção OpenAI padrão, e Groq pode ser
selecionada apenas por configuração de desenvolvimento. Ambas permanecem
desabilitadas por padrão, exigem chave fora do repositório, autorização explícita
para envio externo e gate ativo da sessão.

A sequência de eventos autenticados da sessão atua como barreira: um texto
posterior aguarda áudio anterior até o processamento terminar, e downloads de
áudio não ultrapassam texto anterior ainda pendente. Duplicatas mantêm uma única
origem e tentativas; falha de download/transcrição, áudio sem fala, cancelamento
e resposta inválida permanecem registrados sem virar resposta clínica nem mover
o E3. A transcrição ainda não é aplicada à memória/E3 nesta etapa; isso fica para
I8D. Recepção não recebe acesso a bytes, transcrição ou detalhes clínicos.

### I8C — imagem e PDF pelo WhatsApp

`imageMessage` e `documentMessage` são normalizados após autenticação e associação da identidade à única entrevista compatível. O webhook armazena o evento idempotente e metadados disponíveis (incluindo legenda e dimensões ou contagem declarada de páginas), sem aceitar URL, base64 ou nome de arquivo como identidade. O worker de documentos busca a mídia pelo ID do provedor, valida os bytes e persiste o original privado, hash e versão. PDFs textuais ou digitalizados e fotos JPEG/PNG/WebP usam o extrator E7 já instalado, `document.v1` e a fila `pilot_documents`. Resultados são por página; a origem de página é preservada. O extrator atual não dá coordenadas de regiões, portanto não se registram caixas nem alegações de localização visual.

PDF/imagem ilegível, mídia inválida, falha de download e cancelamento mantêm o evento e estado técnico separados de sucesso extraído. Resultados concluídos ou falhos liberam a próxima mensagem da mesma entrevista; falha transitória com retry conhecido continua como barreira até resultado terminal. Outra entrevista não fica bloqueada. Não se extraem nem se aplicam dados à memória/E3 nesta etapa. O adaptador oficial OpenAI Responses está preparado para futuro uso de `input_file`/`input_image` por referência privada validada, mas nenhuma chamada externa é executada ou autorizada por I8C.
