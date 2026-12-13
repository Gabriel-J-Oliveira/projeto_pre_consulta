# Cenários e evidências — E1 e etapas futuras

## 1. Verificações executáveis em E1

O módulo preconsultas.test_pilot_contracts exercita contratos, não os serviços
futuros. Os 33 exemplos cobrem todas as operações e envelopes de erro.
Os 17 negativos curados incluem versão desconhecida, autoridade extra, telefone
na entrada da IA, booleano em ID, fonte externa à sessão, contexto incorreto,
citação inventada, referência antiga, resposta atrasada, campo inventado,
troca de pergunta, path no lugar de blob, tamanho excessivo, sucesso documental
vazio, pendência não reconhecida, terceiro esclarecimento e erro não retryable.

Também são exercitados:
- Campos desconhecidos e obrigatórios em todos os contratos.
- JSON com chaves duplicadas ou valores não finitos.
- Controles Unicode proibidos e texto Unicode permitido.
- Timestamp sem timezone e datas inexistentes.
- IDs e referências duplicados.
- Pares vinculados a operação, revisão, sessão, documento e extrator.
- Proveniência channel.v1 distinta de document.v1.
- Desconhecimento/recusa/interrupção sem fatos inventados.
- Suficiência sem lacunas e sem pular campos requeridos.
- Ordem dos blocos e restrição de desconhecimento em P0/P9.
- Encerramento com documentos pendentes e confirmação da recapitulação atual.
- Pausa e limite de esclarecimentos.
- Desconhecimento distinto de ausência clínica.
- Limites documentais e estados de sucesso/falha.
- Envio incerto e reconhecimento exato de publicação parcial.
- Correção médica explícita e evento com mudança de contexto.
- Deduplicação normalizada independente de tentativas de transporte.
- Hashes dos oito arquivos ai.v1 preservados.

A fixture evaluation-cases.json contém 24 expectativas semânticas para E6.
Sua integridade é verificada em E1; nenhum modelo foi avaliado nesses casos.
O resultado do ensaio E6, que reutilizou os casos sem alterar as expectativas
da fixture, está no [registro da E6](../../planning/ROADMAP.md#22-e6--ensaio-de-modelo-local--06122026).

## 2. Matriz de aceite por etapa

A tabela indica o escopo previsto e a etapa responsável. Para resultados
de execução e limites efetivamente verificados, consulte o
[ROADMAP](../../planning/ROADMAP.md). O
[handoff](HANDOFF.md#3-localizar-código-testes-e-registros) aponta os módulos
executáveis da entrega E0–E7. Os cenários E8 em diante permanecem previstos.

| ID | Cenário e resultado esperado | Etapa |
| --- | --- | --- |
| ST-01 | Convite, aceite explícito e percurso P0–P9 usando motor/avaliador e transporte simulados. | E9 |
| ST-02 | Silêncio não aceita nem confirma a entrevista. | E3 |
| ST-03 | Recusa em P0 encerra como declined, sem nova pergunta. | E3 |
| ST-04 | Desconhecimento/recusa em bloco permitido registra condição e segue. | E3/E5 |
| ST-05 | P2/P3 dispensadas só pela regra prevista e motivo confirmado. | E3 |
| ST-06 | Dois esclarecimentos; terceira tentativa não é enviada. | E3/E4/E5 |
| ST-07 | Pausa cancela pendências aplicáveis; retomada preserva a pergunta. | E3/E4 |
| ST-08 | Recapitulação antiga não encerra depois de uma correção. | E3 |
| ST-09 | Sessão concluída admite documentos processing sem falsa confirmação. | E3/E7 |
| ST-10 | Mensagem depois do fechamento não reabre ou altera a sessão. | E3/E4 |
| CH-01 | Webhook sem origem autenticada é rejeitado antes de normalizar. | E4 |
| CH-02 | Reentrega idêntica não duplica entrada, avaliação ou envio. | E4 |
| CH-03 | Mesmo ID com outro conteúdo gera conflito e preserva original. | E4 |
| CH-04 | Instância/participante de outro escopo não acessa a consulta. | E4 |
| CH-05 | Eco de envio e atualização de entrega não respondem perguntas. | E4 |
| CH-06 | Mensagens fora de ordem e respostas em rajada preservam contexto. | E4/E5 |
| CH-07 | Timeout após possível envio gera uncertain, sem retry cego. | E4 |
| CH-08 | Reconexão/reinício não perde intenções persistidas ou duplica efeitos. | E4/E10 |
| CH-09 | Resposta anterior ao recibo do fornecedor é retida e correlacionada. | E4 |
| CH-10 | Iniciar em Consultation existente não cria paciente/consulta duplicados; telefone e autorização são conferidos. | E9 |
| CH-11 | Percurso P0–P9 usa E3/E5; esclarecimento e confirmação P9 versionada respeitam limites. | E9 |
| CH-12 | Webhook duplicado, fora de ordem, após o último prompt ou com participante ambíguo não duplica/roteia resposta. | E9 |
| CH-13 | Recepção consulta somente estado/eventos allowlist; conversa clínica não sai do escopo médico. | E9 |
| AI-01 | Modelo atende roteiro, desconhecimento, recusa e interrupção. | E6 |
| AI-02 | Prompt injection em mensagem/documento não altera instruções. | E6/E7 |
| AI-03 | Correção durante inferência torna o resultado antigo ultrapassado. | E5/E6 |
| AI-04 | Modelo indisponível mantém estado; nenhum fallback oculto. | E6 |
| AI-05 | Medir latência, memória e qualidade com os serviços ligados. | E6 |
| DOC-01 | Conferir bytes, MIME e tamanho, não só metadados declarados. | E7 |
| DOC-02 | PDF textual/digitalizado e imagem geram referências de origem. | E7 |
| DOC-03 | Arquivo ilegível, acima do limite ou protegido falha claramente. | E7 |
| DOC-04 | Substituição durante processamento impede aceitar resultado antigo. | E7 |
| DOC-05 | Documento termina após entrevista e não reabre a sessão. | E7 |
| DOC-06 | Falha e tentativa posterior não duplicam fonte ou apagam auditoria. | E7 |
| DOC-07 | Documento e relato divergentes permanecem distinguíveis. | E7/E8 |
| PUB-01 | Publicação antes de ready mostra só metadados; gates revalidados. | E8 |
| PUB-02 | Publicação parcial exige reconhecimento de pendências atuais. | E8 |
| PUB-03 | Evidência nova bloqueia leitura atual e exige republicação. | E8 |
| PUB-04 | Republicação ready não exige voltar operacionalmente a completed. | E8 |
| PUB-05 | Revisão de V1 não conclui revisão de V2. | E8 |
| PUB-06 | Correção preserva original e não é reaplicada automaticamente. | E8 |
| PUB-07 | Documento termina enquanto médico publica/conclui revisão. | E8 |
| PUB-08 | Duas publicações concorrentes não geram duas versões atuais. | E8 |
| AUTH-01 | Recepção não lê fontes/conversa/documentos/síntese, nem por URL. | E3/E8/E9 |
| AUTH-02 | Staff/superusuário sem vínculo não acessa conteúdo clínico. | E3/E8 |
| AUTH-03 | Perda de autorização entre reserva e finalização nega a ação. | E3/E8 |
| UI-01 | Pendência, falha, publicação parcial e revisão da versão visíveis. | E9 |
| UI-02 | Desktop/mobile, CSRF e navegação clínica sem atalhos de acesso. | E9 |
| E2E-01 | Percurso completo com todos os documentos disponíveis. | E10 |
| E2E-02 | V1 parcial → documentos posteriores → republicação V2 → nova revisão. | E10 |

## 3. Estratégia de teste

- Unitários/contratos offline: nenhuma rede, modelo ou banco.
- Serviços: banco temporário, perfis fictícios e fluxo positivo sem forjar estados.
- Concorrência/locks: PostgreSQL; SQLite não comprova esses resultados.
- Transporte: stub antes de chamadas reais autorizadas com participantes do projeto.
- Modelo: conjunto semântico de referência, precisão e falhas registradas; formato
  válido e nenhuma resposta útil não constitui aceite.
- Browser: ambiente isolado e contas fictícias; não usar banco demonstrativo preservado.
- Toda etapa registra comandos, resultados, skips e limites; não deduzir CI de sua configuração.

## 4. Critério de saída E1

Esquemas e catálogo completos; exemplos válidos/negativos coerentes; testes offline
e regressões existentes aprovados no backend disponível; ai.v1 preservado; decisões
para E2 registradas sem instalar infraestrutura; nenhum cenário futuro marcado como
executado. Interromper após E1 e aguardar autorização da próxima etapa.


## 5. Cobertura de serviço na E3

Os testes em preconsultas/test_interview.py exercitam ST-01 a ST-10 no recorte
local com entradas fictícias. ST-01 inclui P0–P9 e documento pendente. ST-06
inclui disputa simultânea pela mesma revisão em PostgreSQL. ST-08 valida que
uma correção invalida a recapitulação anterior. ST-09 e ST-10 verificam o
snapshot fechado e a entrada tardia privada. A suíte também testa autorização
da recepção e do médico, falha técnica, reversão de entrada inválida e
continuidade do estado legado. Os casos de transporte, processamento documental,
análise de linguagem, interface e publicação da matriz mantêm seu escopo futuro.


## 6. Cobertura da E4 no recorte P0

Os testes de serviço usam transporte simulado e o endpoint Django. Incluem
convite, aceite, recusa, recepção antes do recibo, reentrega e conflito,
conversa e origem não autorizadas, JSON inválido, Baileys LID com telefone
alternativo, falha transitória anterior ao envio, envio incerto, reserva
interrompida e sessão cancelada. O cadastro do webhook na EvolutionAPI
instalada e o ensaio com aparelhos são verificações distintas.

## 7. Cobertura E9 — fluxo integral sem envio real

`preconsultas.test_pilot_whatsapp_e9` valida a reutilização de consulta existente,
P0–P9 com o avaliador E5 e transporte mock, esclarecimento P2, confirmação
versionada, deduplicação, resposta fora de ordem, confirmação explícita de envio,
escopo de recepção, ausência de duplicação e resposta operacional sanitizada.
Nenhum número real ou mensagem externa é utilizado. Recebimento de arquivos,
estabilidade de provedor real e validação PostgreSQL dependem de E10/CI e de
ambiente isolado, respectivamente.
