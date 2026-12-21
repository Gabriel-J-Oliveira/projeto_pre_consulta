# Catálogo normativo dos contratos do piloto

## 1. Envelope comum

Todos os objetos são JSON estrito, com exatamente as chaves declaradas.

| Campo | Regra |
| --- | --- |
| contract_version | Um dos oito literais deste catálogo. Sem fallback. |
| operation | Uma operação declarada no esquema correspondente. |
| request_id | Token de correlação/idempotência, 1–120 caracteres. |
| session_id | Inteiro positivo até 2^63−1; null antes do vínculo do canal e na definição do roteiro. |
| expected_revision | Inteiro 0..2^63−1; null no canal e na definição do roteiro. |
| data | Objeto específico da operação. |

O backend atribui a sessão; o fornecedor não escolhe a consulta. No snapshot,
expected_revision registra a revisão observada; em comandos, é a pré-condição
otimista. Em respostas assíncronas, ecoa a revisão da requisição armazenada.
Verificar a revisão ATUAL é responsabilidade do serviço futuro, não do esquema.

Token: primeiro caractere alfanumérico ASCII; demais alfanuméricos ou . _ : -.
Hash: SHA-256 hexadecimal minúsculo de 64 caracteres. Texto deve ter conteúdo
não branco, dentro do limite de caracteres. C0, DEL, C1 e surrogates são proibidos,
exceto tab/LF/CR em texto. Filename também proíbe essas exceções e / ou barra inversa.
Não há coerção, limpeza silenciosa, remoção de campos ou inferência de versão.
Booleano não é inteiro. Timestamps: perfil ISO/RFC3339 com segundos, timezone
obrigatório e até seis dígitos fracionários, sem leap second.
O leitor limita JSON a 8 MiB; as estruturas também têm limites próprios.

Pares correlacionados exigem mesma versão, request_id, session_id e revisão.
Respostas não decidem se uma autorização continua válida.

## 2. channel.v1 — eventos normalizados, não payload bruto do fornecedor

Operações: message_received, message_edited, message_deleted, delivery_updated,
connection_updated e error. Esquema: schemas/channel.v1.schema.json.

Mensagens/entrega: origin=whatsapp_evolution, instance_id, participant_ref,
provider_message_id (texto até 200), event_version, occurred_at e received_at.
Participante é uma referência opaca interna, não telefone nem prova de identidade.

- Recebimento: direction inbound/outbound; content é exatamente texto ou mídia.
- Edição: direction e replacement, até 8000 caracteres.
- Exclusão: direction e identificação; preserva o registro anterior.
- Entrega: status accepted/delivered/read/failed; não é resposta à entrevista.
- Conexão: instância, versão, horários e status connected/disconnected/connecting.

Recebimento é persistido antes do ACK HTTP. A autenticação será verificada no
adaptador E4 antes da normalização; segredos não integram este DTO.
Mapeamento de cabeçalhos/payload bruto será testado contra a release escolhida.
Não presumir assinatura HMAC nativa sem verificar suporte.

Identidade: hash de instância + participante + ID do fornecedor + tipo de evento.
Edições e atualizações de entrega/conexão incluem event_version. received_at
e request_id da tentativa não participam. event_identity fornece apenas esse
cálculo, sem autenticar, persistir ou deduplicar mensagens.
Mesmo ID de recebimento com conteúdo diferente é conflito, nunca sobrescrita.
O fingerprint da versão do evento deve ser calculado pelo adaptador sobre conteúdo
normalizado/material, excluindo received_at; não confiar em hash enviado pelo remetente.

Mídia: referência interna opaca, MIME, filename, size_bytes e sha256.
Piloto: áudio OGG/Opus, PDF, JPEG, PNG e WebP; até 10 MiB por arquivo.
Eventos de imagem/PDF podem preservar legenda, dimensões ou contagem de páginas
declaradas pelo provedor quando presentes; são metadados não verificados e não
substituem a validação dos bytes. Sem URL/path no lugar da referência. Validar
bytes/MIME efetivos, pixels e páginas é obrigação E7.

## 3. interview.v1 — roteiro e snapshot

Operações define, snapshot e error. Esquema: schemas/interview.v1.schema.json.

Define: script_id, version, scope=project_demo e dez perguntas em ordem P0–P9.
Cada pergunta contém prompt (até 1000), allowed_fields, required_fields,
completion_criteria, clarification_limit=2, allow_unknown, allow_decline e skip_rule.
Campos requeridos devem estar entre os permitidos. Até 20 campos por pergunta.
P0/P9 não admitem desconhecimento como substituto de aceite/confirmação.
routine_visit só pode dispensar P2/P3; sua aplicabilidade será confirmada pelo backend.

A fixture generic-1 contém os dez blocos aprovados. P2 requer início e evolução;
P5 exige declarar uso/ausência de uso, mas nome, dose e frequência podem faltar.
A condição de desconhecimento/recusa evita exigir informação que não existe.

Snapshot: script, state, resume_state, current_question, question_state,
clarification_count (0..2), recap_version, documents, answers e closure.

- Estado final não tem pergunta corrente.
- Pausa exige resume_state e preserva o ponto observado.
- Aguardando aceite aponta P0; aguardando confirmação aponta P9 e uma recapitulação.
- awaiting_decision exige dois esclarecimentos utilizados.
- completed exige fechamento, dez blocos registrados e P0/P9 respondidos.
- A confirmação referencia a fonte de P9 e a recapitulação atual.
- Documentos processing/failed podem constar em snapshot concluído.
- Resposta unknown/declined não pode transportar um texto factual negativo.
- Dispensa exige motivo. Não muda o roteiro histórico.

Estados e transições completos: [FLOWS](FLOWS.md). O snapshot não implementa o motor.

## 4. ai.v2 — versão independente de ai.v1

Operações: evaluate_answer, next_question, extract_structured e build_summary,
cada uma com sufixos .request/.response, além de error.
Esquema: schemas/ai.v2.schema.json.

Requisição: context_id, participation, script, question (nullable),
prior_answers e sources. Pergunta obrigatória para avaliação/esclarecimento.
Participation: evidence_id, version, scope=project_demo e accepted=true.
O backend deverá conferir a evidência persistida e atual antes de chamar o provedor.
Uma alegação válida no DTO não substitui esse gate.

Fontes: 1..100, IDs únicos crescentes, mesma sessão. Cada fonte contém ID,
session_id, versão opaca, kind, text até 8000 e provenance.
Kinds: message e document_excerpt. Proveniência exige a combinação:
- message / whatsapp_evolution / channel.v1 / document=null;
- document_excerpt / document_processing / document.v1 / documento+versão+página.

Não há campos próprios de telefone, nome, credencial, URL ou binário na entrada
do modelo. Isso não garante ausência de identificadores no texto livre: o gate
futuro precisa verificar a minimização e o escopo fictício antes de chamar a IA.
Hashes das fontes são opacos ao provedor; backend mantém a origem e os bytes.

Contexto: SHA-256 do envelope inteiro, com data.context_id substituído por string
vazia; JSON com sort_keys, separators=(',', ':'), ensure_ascii=True e allow_nan=False.
Inclui revisão, operação, correlação, roteiro, participação e fontes. Isso DIFERE
do ai.v1 e não altera seu algoritmo. bind_context trabalha sobre cópia.

Resposta: context_id e result. Itens têm key, text até 2000, basis e references.
Até 50 itens por array; basis source_excerpt/derived/simulation; referências 1..100,
IDs únicos, existentes na requisição e com versão idêntica. source_excerpt exige
trecho literal em pelo menos uma fonte referenciada. Sem validar semanticamente
uma derivação só porque passou no esquema.

evaluate_answer.result:
- classification: sufficient/partial/ambiguous/contradictory/off_topic.
- intent: answer/unknown/decline/correct/stop.
- extracted, missing_fields, explanation, clarification nullable e evidence.
- Chaves extraídas/lacunas pertencem à pergunta e não se sobrepõem.
- sufficient exige campos requeridos, sem lacunas/esclarecimento.
- unknown/decline/stop não inventam fatos nem pedem outro esclarecimento.
- unknown/decline respeitam as permissões da pergunta.
- off_topic não extrai fatos para preencher a pergunta.
- Intenção de interrupção prevalece; nenhuma classificação autoriza avanço.

next_question.result mantém question_id IGUAL à pergunta recebida, texto e
referências. É sugestão de esclarecimento; não escolhe a próxima etapa.
Perguntas principais vêm do roteiro. Backend ainda verifica limite e conteúdo
antes de transformar sugestão em envio.

extract_structured retorna items. build_summary retorna items e attention_points.
Arrays vazios são válidos tecnicamente; publicação futura exige síntese não vazia.
A validação não produz envio, publicação ou decisão médica.

## 5. document.v1 — processamento assíncrono

process.request: document_id, version, media, extractor e attempt (1..3).
process.result: mesmo documento/versão/extrator/tentativa, status, pages,
error_code e limitations. Esquema: schemas/document.v1.schema.json.

Status terminal: succeeded/failed/rejected.
Sucesso exige pelo menos uma página e erro null; falha/rejeição não têm páginas
aceitas e exigem código sanitizado. Não expor resultado parcial como sucesso.
Até 50 páginas; números únicos crescentes; texto até 8000 por trecho/página.
Página extensa não pode ser truncada silenciosamente: gerar limitação/falha,
ou evoluir o contrato para segmentação antes de aceitar casos maiores.
Versão do extrator muda se configuração/modelo alterar comportamento material.

Documento original, texto extraído e síntese são registros diferentes.
Hash/versionamento do resultado é calculado pelo backend. Conclusão posterior
à entrevista é permitida. A validade do arquivo/tarefa é conferida pela sua versão:
uma mudança apenas do estado da sessão não descarta uma extração válida.

## 5.1 transcription.v1 — transcrição fiel de áudio

O schema está em `schemas/transcription.v1.schema.json`; o validador
independente de Django está em `preconsultas/transcription_contract.py`.

`transcribe.request` contém um único source de áudio, referência privada opaca,
MIME/filename/tamanho/SHA-256, identidade do evento já normalizada por
`channel.v1`, sessão, revisão observada e referência ao evento P0 aceito. Não
inclui bytes, telefone, JID ou credenciais. `transcribe.result` ecoa request,
contexto, source e versão exatos e contém transcrição/segmentos ou erro
sanitizado, nunca ambos. O contrato não permite resumo, interpretação clínica,
correção gramatical, inferência ou decisão de etapa. O backend valida o par e
persiste a transcrição como resultado derivado ligado à versão original.

Extração documental continua em `document.v1` e E7; interpretação multimodal
continua no port provider-neutral existente `ai.v1`, que já aceita sources
`audio`, `image` e `pdf` por referência. O I8A não cria gateway nem contrato de
interpretação concorrente, e não faz chamada de modelo para esse conteúdo. Um
adapter futuro usa o gateway multiprovedor e devolve candidatos referenciados
para validação E3.

### Recebimento pelo WhatsApp (I8B)

`channel.v1/message_received` aceita `content.kind=audio` com metadados pequenos
(referência opaca, MIME, nome gerado, tamanho opcional, duração opcional e
indicador de voice note); nunca inclui base64 ou chave de mídia no webhook
normalizado. `transcription.v1` é executado depois do download privado pelo
worker. O resultado conserva `source_id`, `source_version`, `context_id`, evento
de consentimento e versão do processador. Nesta entrega o resultado fica como
artefato privado versionado; sua integração à memória e à conversa E3 pertence
à I8D.

### Recebimento de imagens e PDFs pelo WhatsApp (I8C)

`channel.v1/message_received` também aceita `content.kind=image` e
`content.kind=document`, com referência, MIME declarado, filename sanitizado,
tamanho declarado, legenda e metadados dimensionais/páginas quando presentes.
O webhook persiste o evento idempotente antes do download. O worker existente
obtém bytes da Evolution pelo ID da mensagem, valida assinatura/MIME/limites e
grava o original no armazenamento privado I8A/E7. PDF e imagem JPEG/PNG/WebP
passam pelo worker e extrator E7/`document.v1`; PDF digitalizado usa OCR local.
Páginas e versões de extração são preservadas. O extrator não emite regiões ou
caixas; nenhuma localização desse tipo é inventada.

Conteúdo extraído, legenda, original e falha/ilegibilidade permanecem
artefatos distintos. Mídia posterior aguarda a resolução terminal da anterior
na mesma entrevista. A mídia não alimenta memória nem altera E3 até I8D.
O adaptador oficial OpenAI Responses pode futuramente resolver as referências
privadas validadas como `input_image`/`input_file`, com escopo da consulta,
versão, referência, metadados e checksum conferidos. I8C não realiza chamadas
reais à OpenAI/Groq nem habilita envio externo de conteúdo.

## 6. outbound.v1 — intenção de envio e recibo

send: outbound_id, participant_ref, question_id nullable, purpose, text até 4000,
clarification_slot nullable e attempt (1..3).
Purposes: invite/question/clarification/decision/recap/closure.
Convite aponta P0; recapitulação aponta P9. Pergunta/esclarecimento/decisão exigem
pergunta. Apenas clarification usa slot 1 ou 2.

receipt: outbound_id, attempt, status, provider_message_id nullable e error_code.
Estados: pending/sending/accepted/delivered/failed/uncertain/cancelled.
accepted/delivered exigem identificador do canal. failed exige erro.
uncertain exige uncertain_delivery; não é sucesso nem falha segura para reenvio.
Aceito pelo fornecedor não significa entregue ao participante.
Par send/receipt correlaciona também outbound_id e tentativa.

## 7. publication.v1 e medical_review.v1

publish: candidato e versões, contexto, publicação anterior nullable,
expected_evidence_revision, partial e três listas de documentos:
pending_documents, failed_documents, acknowledged_documents.
Pendentes: received/queued/processing. Falhos: failed/rejected.
partial corresponde à existência dessas lacunas. Reconhecimento deve conter
EXATAMENTE os mesmos documentos, versões e estados; sem duplicatas.
Uma versão com falhas reconhecidas continua parcial.

withdraw: publicação, revisão esperada e motivo.
receipt: publicação, revisão, status current/requires_revalidation/withdrawn,
partial, context_id e candidato. Esquema: schemas/publication.v1.schema.json.

medical_review.action: publicação/revisão, revisão de revisão médica esperada,
ação start/correct/complete, item_key, replacement, reason e acknowledged_documents.
Correção exige item, substituição e motivo; demais ações não carregam substituição.
receipt: revisão médica, sua revisão, publicação/revisão e estado
pending/in_review/completed. Esquema: schemas/medical_review.v1.schema.json.

Não há actor_id ou autorização recebidos do DTO. O serviço E8 obtém o médico da
sessão autenticada, confere usuário ativo, consulta atribuída/clínica, revisões,
candidato atual, referências e pendências persistidas. Também confere se o
reconhecimento de uma conclusão coincide com a versão publicada.
Os validadores E1 não fazem essa consulta nem concedem acesso clínico.

## 8. evidence.v1 — mudança material de evidência

Operação changed: documento/versão, result_version, source_ids,
previous_context nullable, current_context e change_type added/replaced/removed.
Contextos anterior/atual devem diferir. Esquema: schemas/evidence.v1.schema.json.
O backend produz o evento após persistir conteúdo novo; remetentes/provedores
não escolhem a publicação afetada ou o novo contexto.
O evento não carrega ordem de publicar ou leitura clínica.

## 9. Erros e evolução

Todos têm operação error com code, retryable e mensagem fixa sanitizada.
Códigos declarados nos esquemas; somente provider_unavailable/transient_failure
são retryable. uncertain_delivery exige conferência explícita.
Erros de formato, versão, referências, revisão e autorização não são retryable.

O port Python offline lança PilotContractError com mensagem genérica; nunca
inclui payload, token, texto clínico ou traceback no DTO de erro.
Não retornar envelope de erro como se fosse resposta de sucesso.

Campos, limites, enums e semântica são versionados. Mudanças materiais requerem
nova versão ou decisão explícita antes de integrar; nunca aceitar campos extras.
Estas novas versões não reclassificam entradas antigas nem migram dados ai.v1.
