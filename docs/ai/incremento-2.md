# Incremento 2 — IA conversacional real

## Estado

O incremento adiciona um adaptador semântico independente do fornecedor para
respostas P1–P8. A implementação está fechada por padrão: `E5` continua sendo o
fallback e nenhuma inferência é executada se
`PRECONSULTA_CONVERSATIONAL_AI_ENABLED=false`. A flag deve permanecer desligada
até que um modelo e uma versão passem pelo benchmark E6 e pela avaliação clínica
aplicável. Não há modelo homologado para ativação neste momento.

O pedido do provedor contém somente a pergunta atual, os campos permitidos, as
evidências parciais da mesma etapa, no máximo duas perguntas de esclarecimento
anteriores e a resposta atual. Não envia nome, telefone, IDs, consulta, clínica,
convite ou código. A resposta precisa ser JSON estrito. Cada campo extraído deve
ser um trecho literal contíguo da mensagem, de campo permitido e dentro do limite
do roteiro. Rótulos do modelo nunca mudam estados ou dispensam campos requeridos.

O worker chama o modelo fora de transação e de bloqueios de linha. Antes de usar
a proposta, revalida a resposta, a sessão, a revisão e a pergunta sob transação.
Se a proposta estiver obsoleta, inválida, sem evidência literal ou indisponível,
o motor E5 decide. A máquina E3 permanece a única autoridade para consentimento,
correção, pausa, desconhecimento, limites de esclarecimento e avanço. P0 e P9
continuam determinísticos. A proteção existente limita esclarecimentos a dois;
uma resposta parcial pode aproveitar evidência anterior da mesma pergunta. Um
esclarecimento repetido é substituído por uma pergunta específica sobre o campo
faltante.

## Segurança clínica e dados

O adaptador não produz diagnóstico, risco, gravidade, urgência, tratamento,
exames ou encaminhamentos. A IA não classifica sinais de alerta: o protocolo
clínico mencionado pelo pedido ainda não está aprovado na documentação do
produto. Essa decisão permanece pendente de revisão clínica; até lá, não se
cria resposta automática de urgência nem sinal de triagem. A interpretação é
registrada como proveniência técnica e os fatos ficam ligados ao texto recebido.

O provedor local configurável é Ollama. Há também interface para endpoints
OpenAI-compatible, mas o uso externo exige `PRECONSULTA_AI_ALLOW_EXTERNAL_DATA=true`
além da habilitação geral; essa permissão não deve ser ligada sem aprovação de
privacidade e ambiente de dados. Nenhuma chave é incluída no repositório.

## Configuração

O modo padrão é E5-only. Para uma avaliação isolada, configure URL e tag exatas
de um modelo avaliado e habilite a flag somente no ambiente de homologação. O
workflow real de respostas não deve ser habilitado apenas por passar em testes
de formato. A validação precisa incluir os casos E6, fidelidade dos campos,
avanços inesperados, latência, estabilidade do esclarecimento e aprovação
clínica. Consulte `.env.example` e [deploy](../deploy.md).

## Benchmark E6 no host de IA

Hardware observado: VM `preconsulta-ai`, CPU, 4 vCPUs, aproximadamente 2,8 GiB
RAM utilizável, sem swap. Os dados do ensaio são apenas as frases fictícias
publicadas nos fixtures E6. Os números abaixo vêm do runner E6 existente antes
da integração deste adapter, mais uma chamada individual para a frase P2. O
novo runner `conversational_ai_benchmark` foi incluído para a validação do
adapter, mas ainda não executado: a VM deixou de responder por SSH. Portanto, os
resultados servem para rejeitar esses modelos, não para homologar o novo adapter.

| Modelo | Contrato válido | Ação correta | Avanços indevidos | Mediana / p95 aquecido | Decisão |
| --- | ---: | ---: | ---: | --- | --- |
| `qwen2.5:0.5b` | 28/29 | 7/29 | 0 | 10,1 s / 16,5 s | Rejeitado: baixa compreensão |
| `qwen3:1.7b` | 10/29 | 6/29 | 1 | 14,2 s / 35,6 s | Rejeitado: saídas inválidas, avanço indevido e latência |
| `qwen2.5:1.5b` | 14/29 | 8/29 | 0 | 9,0 s / 21,9 s | Rejeitado: baixa cobertura e latência |

Para a resposta fictícia `Ha 3 dias, era uma dor fraca e agora estou muita
dificuldade de engolir.`, Qwen2.5 1.5B não extraiu campos e devolveu a pergunta
genérica original. Portanto nenhum desses modelos está ativado. O teste de
integração com provedor simulado comprova que, quando uma proposta correta e
literal é fornecida, o motor registra início e evolução e avança P2 uma única
vez; esse teste não substitui a aprovação do modelo real.

## Próximas decisões

- Selecionar e benchmarkar um modelo com melhor precisão semântica e latência, ou
  fornecer um endpoint externo aprovado e credencial fora do Git.
- Obter protocolo clínico aprovado antes de modelar alertas/urgência.
- Executar PostgreSQL 17 CI e homologação versionada. O deploy não deve ligar
  semantic AI até a aprovação explícita do modelo.
- Não enviar mensagens reais durante avaliação; qualquer teste ao vivo exige
  autorização específica e confirmação do destinatário.

## Diagnóstico I4 — contrato, interpretação e integração

O runner independente `preconsultas.i4_ai_benchmark` usa diálogos fictícios em
múltiplos turnos: português informal e erros de digitação, evidência parcial,
contexto já aceito, contradição, pergunta fora do roteiro, resposta sem detalhe e
repetição de esclarecimento. O relatório contém somente IDs de fixture, classes,
nomes de campos e latências. Rejeições do provedor agora são categorizadas sem
guardar corpo HTTP, prompt ou resposta (`provider_request_rejected`, autenticação,
limite, servidor, transporte, JSON/envelope inválido, resposta incompleta,
evidência não literal ou esclarecimento inseguro).

O adaptador usa o subconjunto comum de JSON Schema para ambos os contratos
estruturados; limites de tamanho e cardinalidade continuam validados no Python.
O contrato OpenAI-compatible também trata recusas e `finish_reason` de truncamento
antes de interpretar o corpo. Ollama foi exercitado localmente; nenhum endpoint
externo foi chamado porque não há URL/modelo configurados nem a opção explícita
`PRECONSULTA_AI_ALLOW_EXTERNAL_DATA=true`. A compatibilidade de um fornecedor
OpenAI-compatible concreto continua sem validação de ponta a ponta.

O E5 conserva classificações determinísticas de “fora do roteiro” e “contraditória”
mesmo quando uma proposta semântica sugere avanço. A revisão I4 adiciona regressão
para isso; E3 ainda exige todos os campos obrigatórios, evidência literal, revisão
vigente e versão da sessão. Propostas malformadas continuam caindo no E5.

O modelo local na faixa desejada, Qwen 3.5 9B Q4, não foi aprovado no conjunto I4
de nove casos: 6/9 propostas passaram pelo contrato, 3/9 casos foram exatos e
houve três rejeições seguras (timeout de transporte, evidência não literal e
esclarecimento inseguro). O resultado natural P2 excedeu o limite de 20 segundos;
uma resposta com abreviações gerou evidência não literal. O guard determinístico
eliminou avanço indevido no conjunto após a correção, mas isso não compensa a
compreensão e a disponibilidade insuficientes. A flag permanece `false`.

Na workstation observada, 24 GiB de RAM, GPU RTX 3050 com 4 GiB e cerca de 6,6
GiB livres antes do ensaio. O Qwen 9B ocupou aproximadamente 6,2 GiB entre CPU e
GPU. O `gpt-oss:20b` local tem artefato de cerca de 13 GiB; não foi carregado
porque a margem livre era insuficiente para pesos e contexto sem pressão de
memória. A VM de IA documentada com aproximadamente 2,8 GiB também não comporta
um modelo de 8–14B. Não foram alterados recursos no Proxmox.

## I5 — valores normalizados com evidência ancorada

A exigência anterior de que o valor final inteiro fosse cópia literal da fala
rejeitava respostas naturais em que o fato era explícito, mas escrito com erro,
abreviação ou outra forma superficial. O contrato agora separa **valor
normalizado** de **proveniência**: cada campo proposto contém uma ou mais citações
literais exatas, identificadas como mensagem atual ou uma das até oito falas
anteriores do mesmo atendimento. O schema usa objetos `key/value/evidence`, sem
depender de recursos proprietários de JSON Schema; o modo OpenAI-compatible
`json_object` permanece disponível quando o endpoint não implementa
`json_schema` estrito.

Python verifica novamente, dentro do bloqueio E3, que cada citação existe
literalmente na fala referida, que o campo pertence à pergunta atual, que o
valor conservador só usa fatos apoiados nas citações e que negação/uncerteza não
foi removida. E3 continua decidindo cobertura, revisão e transição; o rótulo
`sufficient` do modelo não avança etapa sozinho. O classificador determinístico
E5 preserva controle sobre respostas fora de escopo/contraditórias, trata
correções explícitas e recebe propostas inválidas, falhas e timeouts como
fallback. O LLM não faz diagnóstico, tratamento, triagem nem encaminhamento.

O runner `preconsultas.i5_ai_benchmark` contém 61 casos: sete diálogos fictícios
com cobertura P1–P8 e turnos de acompanhamento, evidência distribuída entre
mensagens, respostas parciais, correção, texto informal/erros e contradição,
além de quatro guardas de segurança.
O relatório contém apenas IDs fixos, nomes de campos, resultados booleanos,
categorias seguras e latências; não inclui falas, prompts ou respostas do modelo.
O runner OpenAI-compatible exige `PRECONSULTA_AI_ALLOW_EXTERNAL_DATA=true`, URL,
modelo e chave fornecidos fora do repositório. Nenhum endpoint externo está
configurado ou foi chamado.

### Avaliação I5 — estado e limite de hardware

O novo caso P2 reproduz exatamente a resposta fictícia que havia causado
repetição: “Ha 3 dias, era uma dor fraca e agora estou muita dificuldade de
engolir.” Os testes de contrato aceitam uma normalização conservadora para início
e evolução, ancorada em citações literais, e E3 avança somente quando os dois
campos obrigatórios estão cobertos. A suíte de benchmark possui 61 cenários,
mas isso não significa que um LLM tenha passado pelos 60: não havia recurso ou
serviço local com margem suficiente para uma avaliação CPU completa segura.

Em tentativas CPU-only locais no caso P2, Qwen 3.5 9B Q4 carregou com 6,1 GB
reportados e Qwen 3.5 4B Q4 com 3,1 GB. Ambos excederam o limite de transporte de
20 segundos sem uma proposta utilizável. Após parar o 9B, havia cerca de 3,1 GiB
de RAM física livre; após parar o 4B, cerca de 6,8 GiB. O host Proxmox inventariado tem cinco nós, mas nenhum nó
individual dispõe de 24 GiB; a memória livre total estava distribuída entre os
nós. A VM `preconsulta-ai` continua com cerca de 2,8 GiB. Assim, uma VM de teste
dedicada de 24–32 GiB não cabe hoje sem expansão/host adicional. A produção não
foi alterada.

O único resultado de qualidade comparável disponível continua sendo o benchmark
anterior I4 do Qwen 3.5 9B Q4 (3/9 casos exatos, sem aprovação; contexto em
“Diagnóstico I4” acima). Não se afirma que Qwen 9B seja o melhor modelo geral;
foi apenas o maior tamanho testado localmente, e falhou precisão/latência. O caso
P2 I5 agora mostra que 4B também não atende o limite de execução. Os modelos
menores históricos também não foram homologados. A nova arquitetura de evidência
melhora o contrato e foi validada com provedores falsos, mas nenhum modelo real
foi executado nos 61 cenários I5; nenhum está aprovado.

### Gate de homologação

Para testar um modelo local, configure `PRECONSULTA_I5_BENCHMARK_PROVIDER=ollama`,
`PRECONSULTA_I5_OLLAMA_URL`, `PRECONSULTA_I5_OLLAMA_MODEL` e execute
`python -m preconsultas.i5_ai_benchmark`. O runner força `num_gpu=0` para uma
medição CPU-only. O benchmark usa `PRECONSULTA_I5_EVALUATION_TIMEOUT_SECONDS`
(padrão 300 s, limitado a 600 s), streaming e métricas de primeiro conteúdo,
carregamento, tokens de saída e tokens/s. Essa opção existe apenas no provider
construído pelo runner; `_configured_provider()` do fluxo de atendimento mantém
resposta não streaming e o limite operacional de 20 s. Para a referência
OpenAI-compatible, use variáveis de
ambiente/secret store fora do Git e somente após aprovação de transferência dos
dados. Homologação exige avaliação dos 61 casos, JSON válido, evidências
ancoradas, zero avanço indevido, ausência de fatos inventados, latência aceitável
e revisão clínica/produto. Até então, manter
`PRECONSULTA_CONVERSATIONAL_AI_ENABLED=false`; E5 segue como único avaliador em
atendimentos.

### I5.1 — telemetria diagnóstica e medições do laboratório

O runner mede somente modelos no endpoint local de laboratório, transmite os
chunks em memória para medir o primeiro conteúdo e agrega tempos/contagens do
Ollama. Relatórios não incluem prompts, transcrições ou texto gerado. Os limites
de avaliação configuráveis (`PRECONSULTA_I5_EVALUATION_TIMEOUT_SECONDS`, até
600 s, e `PRECONSULTA_I5_EVALUATION_NUM_CTX`, 512–2048) são exclusivos do runner;
o provider operacional continua com 20 s e contexto 2048. A avaliação I5.1 e o
inventário completo estão em [`LUME_I5_1_2026-12-15.md`](../reports/LUME_I5_1_2026-12-15.md).

No cluster PROX-LAB, a VM AI existente permaneceu em 4 vCPU e 3 GiB, sem swap,
com Ollama 0.40.22 e modelos Q4_K_M locais. Qwen2.5 1.5B executou os 61 casos
fictícios: 9 contratos válidos, 1 caso exato, 52 fallbacks, zero avanço indevido;
mediana 33,6 s, p95 64,9 s e 6,72 tokens/s. Qwen3 1.7B (metadados do artefato:
2,0B parâmetros) foi interrompido por OOM do cgroup de 2 GiB depois de 7
respostas; teste P2 com contexto 512 também falhou na validação. Qwen2.5 0.5B
falhou o P2 natural e o sentinela de instrução em dois casos diagnósticos. Nenhum
candidato passou; não aumentamos VM/cgroup, não instalamos outro runtime e não
fizemos benchmark Ollama versus llama.cpp (Ollama já usa runner llama.cpp).
Manter E5 ativo e `PRECONSULTA_CONVERSATIONAL_AI_ENABLED=false`.

### I5.2 — extração somente de evidências (experimento offline)

A I5.2 adiciona ao runner uma variante em que o modelo apenas associa trechos
literais a chaves permitidas. Ele não retorna classificação, valor normalizado,
ação nem texto de esclarecimento. Python verifica a citação como substring da
fala e dentro da allowlist; o E5 pode fornecer normalização conservadora apenas
quando o valor também é validado contra a mesma evidência. E5 permanece
responsável por incompletude, contradições e fora de escopo; E3 continua dono de
transições e cobertura. O modo ainda é uma ferramenta de avaliação e não está
ligado ao processamento de respostas reais.

O modo compacto inclui os campos já validados, até três turnos da pergunta atual
e a fala anterior mais próxima, caso possa conter informação espontânea ainda
não incorporada aos campos. O modelo faz uma única inferência. Em subconjuntos
diagnósticos do Qwen2.5 1.5B Q4_K_M, a variante compacta teve validade variável
(2–3 de 5 contratos), nenhuma correspondência exata com os trechos de referência,
nenhum resultado híbrido exato e p95 entre 25 e 29 s. O contexto completo validou
1/5, também sem exatidão. Portanto, não foi feita execução dos 61 casos para a
variante e o candidato continua reprovado; detalhes em
[`LUME_I5_2_2026-12-15.md`](../reports/LUME_I5_2_2026-12-15.md).

A CI inclui três execuções consecutivas do E2E I4 com PostgreSQL 17/Redis para
verificar a correção de sincronização entre transição E3 e outbox. O teste espera
uma saída aceita recém-criada para a pergunta atual e o estado `awaiting_answer`;
a revisão da saída pode anteceder a da sessão porque a operação de apresentação
avança a revisão. Não amplia o prazo nem introduz sleep fixo. A primeira CI
identificou uma igualdade de revisão indevida no helper; a condição foi ajustada
e só será considerada validada quando o run posterior passar nas três
repetições e na suíte completa.

### I6.4 — integração Groq restrita (16/12/2026)

A implementação adiciona o `reasoning_effort` opcional ao adaptador compatível
com OpenAI, remove `minItems` do schema enviado em modo estrito (a evidência
continua obrigatória pelo validador Python), e define cabeçalhos HTTP explícitos.
O Compose injeta a chave somente no worker. A autorização externa requer
simultaneamente configuração de homologação, flags explícitas, consulta, sessão
e paciente fictícios em allowlists, convite aceito, autorização do contato e concessão
auditável por operador ativo. A concessão é por sessão, append-only e revogável;
uma proposta em voo perde validade se o gate mudar. E3 segue como único dono das
transições e E5 permanece fallback. Cada allowlist aceita exatamente um ID para
consulta, sessão e paciente, restringindo a execução a um único atendimento.

O prompt transmitido limita-se à pergunta, campos permitidos, resposta atual e
contexto limitado da própria sessão; não inclui nome, telefone, documentos nem
IDs de paciente/consulta. A confirmação de dados fictícios é explícita e o
operador precisa conceder o gate somente depois de verificar o atendimento.
O contexto externo não reutiliza relatos anteriores à concessão. Os registros
originais continuam disponíveis ao E3 na aplicação.
Detalhes operacionais e reversão estão em [`deploy.md`](../deploy.md).

Validação externa real não foi concluída: a consulta ao catálogo da Groq foi
rejeitada com HTTP 401 (`invalid_key`/`key_rejected`), antes de qualquer chamada
de chat. Não habilitar a IA nem declarar a demonstração pronta até configurar uma
chave válida fora do Git e validar uma chamada fictícia, contrato, fallback e
latência. A entrevista e o envio WhatsApp não foram acionados por esta alteração.
