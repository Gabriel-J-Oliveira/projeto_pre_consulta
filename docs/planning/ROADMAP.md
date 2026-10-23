# Roadmap de execução Pré-IA

Referência oficial de planejamento, resultados e próximo passo. Atualização:
22/10/2026 (histórico original em 14–17/10/2026). Base auditada originalmente: `main`, SHA
`1e199b4577d8a6c64b30c3744d4bea4adfd308bf`, confirmado igual ao remoto.
Árvore inicial limpa; origem: `Gabriel-J-Oliveira/projeto_pre_consulta`.

PR 01: exceção de fluxo empilhado autorizada em 14/10/2026. Base real
`origin/chore/prepare-pre-ai`, SHA `47092e62196ae3705ece7246be3199c0d1b0a6de`,
árvore limpa e PR GitHub #8 aberta. Implementação/publicação autorizadas sem
aguardar merge de #8; main e #8 não serão alteradas. Nenhum merge autorizado.

PR 02: implementação/publicação empilhada autorizada sobre
`origin/feature/pre-ai-domain-consent`, SHA `fae081e3796a780a0d5878338393585c86b4e6f3`,
árvore limpa; ancestralidade com #8 confirmada, #8/#9 abertas. Nenhum merge,
alteração de main/PRs anteriores ou implementação da PR 03 autorizados.

PR 03: aprovação expressa de D06 e início/publicação em 14/10/2026, após prompt
condicional e confirmação do solicitante. Base `origin/feature/pre-ai-event-ingestion`,
SHA `76818a0acd49f72bda518ca65ea6e43beb306bc5`, árvore limpa e cadeia #8→#9→#10
aberta/confirmada. Aprovação apenas técnica fictícia; nenhum merge ou PR 04.

PR 04: prompt específico aprovou D07 técnica fictícia e implementação/publicação
em 14/10/2026. Base `origin/feature/pre-ai-traceability`, SHA
`6f91164ba8cb66c97c4a6daff159d6bf6fbffdb3`; árvore inicial limpa, PR #11 publicada,
cadeia #8→#9→#10→#11 confirmada/aberta. Nenhum merge, alteração das anteriores
ou início de PR 05 autorizado. Contrato/handoff aguardam revisão/aprovação humana.

PR 05: complemento técnico D04 aprovado pelo solicitante em 14/10/2026 no prompt
específico: médico ativo atribuído/clínica publica completed→ready somente com
build_summary fake bem-sucedido/válido/atual e aceite simulado. Base
`origin/feature/pre-ai-orchestration`, SHA `c3d8c2f58c6449727fd9289f43d9b99997dc546f`,
árvore inicial limpa; cadeia #8→#9→#10→#11→#12 aberta e ancestralidade confirmada.
Implementação/publicação empilhadas autorizadas, sem merge ou início de PR 06.

PR 06: execução em 17/10/2026 conforme prompt que atribui a 14/10/2026 aprovação
do recorte D08 de testes/documentação/handoff. Base PR #13, SHA
`640e0350aed3878fe4171f30bdc6e9ad4658f59e`, árvore inicial limpa, cadeia
#8→#9→#10→#11→#12→#13 aberta e ancestralidade confirmada. Criada
`chore/pre-ai-handoff` da referência remota, sem rebase/merge/alteração das anteriores.
D08 produtiva e aprovação humana do handoff NÃO concedidas.

Referências: [conceito e auditoria](README.md), [operação/deploy](../deploy.md),
[estados atuais](../state-engine.md), [histórico da migração](../repository-migration.md),
[política documental](../../CONTRIBUTING.md).

## 1. Identificação, estados e evidências

PR 00–06 são **identificadores lógicos do plano**, não os números das PRs do
GitHub. Não confundir PR 01 deste plano com a integração histórica GitHub #1.
Preencher o número/link real somente quando uma PR for autorizada e criada.

Estados: pendente (não iniciada), em execução (trabalho local), em revisão
(aguardando avaliação, inclusive revisão local explicitamente identificada),
concluído (escopo implementado, validado, revisado/integrado conforme gates),
bloqueado (impedimento concreto registrado). Uma base demonstrativa não conclui
o incremento produtivo correspondente. Não inventar aprovação ou resultado de CI.

| Entrega | Estado | Dependência | Branch proposta/real | PR e commit da entrega |
| --- | --- | --- | --- | --- |
| PR 00 — Preparação/documentação | Em revisão; PR aberta, sem merge | Base auditada | `chore/prepare-pre-ai` (real) | [GitHub #8](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/8); implementação documental `d4e0d11922e3b1b629dc810819a3936ed8081e1d`; registro de publicação em commit subsequente |
| PR 01 — Domínio/consentimento | Em revisão; PR aberta, sem merge | PR 00/#8 como base empilhada; D01–D04 técnicas aprovadas | `feature/pre-ai-domain-consent` (real) | [GitHub #9](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/9); implementação `3dd3e2cba0d7aa1ab97038ddf487072b821927a9`; registro de publicação em commit subsequente |
| PR 02 — Entrada unificada | Em revisão; PR aberta, sem merge | PR #9 como base empilhada; D05 restrita ao simulador | `feature/pre-ai-event-ingestion` (real) | [GitHub #10](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/10); implementação `fcd6ac8874988b55e64a9fd1987c605588f3eaf6`; registro de publicação em commit subsequente |
| PR 03 — Persistência/rastreabilidade | Em revisão; PR aberta, sem merge | PR #10 como base empilhada; D06 técnica aprovada | `feature/pre-ai-traceability` (real) | [GitHub #11](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/11); implementação `45b485e982247c9f05ddce28777fb081363863a3`; registro de publicação em commit subsequente |
| PR 04 — Orquestrador/contrato IA | Em revisão; PR aberta, sem merge | PR #11 como base empilhada; D07 técnica aprovada | `feature/pre-ai-orchestration` (real) | [GitHub #12](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/12); implementação `1a4183f39523b7142641d1b3421ded07bd4d3840`; registro de publicação em commit subsequente |
| PR 05 — Revisão médica | Em revisão; PR aberta, sem merge | PR #12 empilhada; complemento D04 técnico aprovado | `feature/pre-ai-medical-review` (real) | [GitHub #13](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/13); implementação `d7314b5d7dfbc59151deea8a312100baf80e36f1`; registro de publicação em commit subsequente |
| PR 06 — Testes/handoff | Em revisão; PR aberta, sem merge | PR #13 empilhada; D08 somente testes/documentação/handoff | `chore/pre-ai-handoff` (real) | [GitHub #14](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/14); implementação `a8a5156b31023bc6e0fbd4808ac722123eb73884`; registro de publicação em commit subsequente |

Sequência preservada: 00 → 01 → 02 → 03 → 04 → 05 → 06. Contratos podem ser
discutidos cedo entre os dois desenvolvedores, sem implementar entregas futuras.
Se um incremento exigir subdivisão (ex.: esquema de persistência e armazenamento
privado), registrar novas unidades/gates aqui ANTES de implementá-las e pedir
aprovação; não mudar ordem ou escopo silenciosamente. Não há subdivisão aprovada
nesta PR 00: a ordem solicitada atende às dependências identificadas.

## 2. Gates comuns a todos os incrementos

- Escopo autorizado, decisões necessárias aprovadas e base real confirmada.
- Reutilização de apps/modelos/rotas existentes; migrações aditivas/revisadas
  quando necessárias, sem reset de histórico ou transferência automática de banco.
- Isolamento por médico/consulta e clínica; recepção sem conteúdo clínico;
  administração técnica sem privilégios clínicos implícitos.
- Dados fictícios, nenhuma credencial padrão, nenhum segredo/banco/log publicado.
- Check, drift de migrações, testes e validações específicas executados; CI real
  do SHA publicado quando houver publicação. Falhas/limitações são registradas.
- Atualização documental obrigatória e revisão do outro desenvolvedor antes da
  integração planejada. Hoje a proteção de main não é imposta remotamente.
- Push/abertura de PR/merge só após autorização explícita. Não avançar
  automaticamente para o próximo incremento.

## 3. PR 00 — Preparação e documentação

Objetivo: auditar a base, estabelecer referências oficiais e preparar execução
incremental, sem alterar o runtime.

Escopo: auditoria de arquitetura, domínio, estados, migrações, permissões,
views/URLs, testes, CI, documentação e governança; conceito atualizado; deploy
honesto; roadmap e política contínua em CONTRIBUTING/AGENTS/checklist de PR.

Aceite:

- Base e ausência de mudanças locais iniciais confirmadas; diagnóstico ancorado
  no código, distinguindo implementado, parcial, demonstrativo e ausente.
- Documentos oficiais conectados, sem instruções operacionais concorrentes.
- Decisões não aprovadas listadas, responsabilidades e dependências explícitas.
- Aplicação, esquema, workflow e configurações remotas intactos.
- Validação antes/depois comparada, links locais verificados e diff revisado.
- Revisão documental local favorável; commit/push/PR autorizados pelo solicitante.
  Manter PR aberta para análise, sem merge e sem iniciar PR 01.

Fora do escopo: qualquer implementação 01–06, integração real IA/WhatsApp,
novos modelos/apps/endpoints/telas, proteção remota, bancos ou usuários locais.

## 4. PR 01 — Domínio e consentimento

Reaproveitar `Consultation.status`, grafo/serviço `state_engine`, eventos e scopes.
Não adicionar um segundo estado de pré-consulta. Preservar `ready` legado sem
confundi-lo com `completed` e sem liberar automaticamente os casos incompletos.

Implementação na branch PR 01, ainda sem revisão formal/integração:

- `ConsentEvidence`: consulta, referência de versão, manifestação, origem/momento,
  simulação, operador interno e evento exclusivo. Serviço `consent.py` acrescenta
  uma manifestação por consulta/versão apenas aguardando consentimento; duplicata
  rejeitada. Aceite não inicia coleta; recusa encerra atomicamente. Não é prova real.
- Pré-condições explícitas de transições, atores autorizados e regras de recusa,
  cancelamento/incompletude; não criar retomada/reabertura por suposição.
- Atualização atômica com evento/auditoria; compatibilidade dos registros legados.
- Separação de conclusão operacional e autorização de publicação clínica.
- Migração aditiva `0006_simulated_consent_evidence`, sem backfill nem alterações
  dos estados legados; referência de versão não é catálogo de termos jurídicos.
- Matriz `TRANSITION_POLICY`: somente `local_simulation`, médico atribuído/clínica
  e recepção/clínica. Coleta exige última evidência de aceite e versão explícita;
  administração sem vínculo e demais origens negadas. Publicação permanece PR 05.

Aceite/testes: consentimento ausente/incorreto/versionado e duplicado; transições
válidas/inválidas; escopo dos atores; rejeição de clínica/consulta forjada; rollback
do evento; migração de registros legados sem autoria/consentimento inventados.
Fixtures simuladas não devem produzir evidência apresentada como consentimento real.

Gates: D01–D04 aprovadas. Não criar login web de pacientes ou WhatsApp nesta etapa.

## 5. PR 02 — Entrada unificada

Criar interface INTERNA de eventos/mensagens, com envelope/identidade/origem
documentados e validação de contexto. Não abrir webhook externo por conveniência.
Reutilizar dados e políticas do domínio, sem tratar `OperationalEvent.event_key`
como mecanismo completo de deduplicação de entrada.

Implementado na branch PR 02: `InboundMessage`, contrato `sim.v1` e serviço
`ingestion.ingest_message`; entradas privadas duráveis, sem criar fontes clínicas.
Somente coleta com aceite simulado e escopo da PR 01. Retornos metadata-only,
conflito explícito sem sobrescrita, simulador determinístico em testes isolados.
Migração aditiva 0007; nenhum backfill, estado novo ou mudança automática de estado.
Detalhes do contrato/limites: [conceito](README.md#16-contrato-de-ingestão-pr-02--d05-restrita-à-simulação).

Escopo: mensagens e metadados de mídia, origem/correlação, chave de
idempotência com namespace de origem, deduplicação, simulador determinístico.
Entrada inválida, reentrega e falha parcial não criam fontes/eventos duplicados.
Receber metadado não significa baixar, armazenar, transcrever ou analisar mídia.

Aceite/testes: reentrega da mesma mensagem, mensagens distintas com conteúdo igual,
chaves em origens distintas, payload inválido, autorização por consulta/clínica,
consentimento aplicável, ordem e falha/reexecução. Definir respostas/erros da
interface com D05; não antecipar o envelope final de WhatsApp Cloud API.

Dependência: PR 01; nenhum serviço externo, credencial ou convite real.

## 6. PR 03 — Persistência e rastreabilidade

Reutilizar `SourceItem`, `SummaryItem`, vínculo item–fonte e relações de consulta.
Fonte original deve continuar disponível e não ser sobrescrita pelo resultado
estruturado. O campo `original_value` e correções atuais não bastam como esquema
completo de versões de resultados e entradas.

Implementação PR 03: vínculo opcional SourceItem→InboundMessage com unicidade,
materialização idempotente/transacional, imagem como referência e ator simulação.
SummaryRevision/Source preservam snapshots da estrutura ATUAL e vínculos de fontes,
sem definir schema de IA/D07; captura explícita, não automática nas views.
Leituras clínicas e histórico só ready/médico atribuído/clínica; recepção/admin
sem acesso. Escrita de materialização retorna só ID e não publica conteúdo.
Migração 0008 sem backfill, legados/seed mantidos. [Detalhes](README.md#17-proveniência-e-revisões-pr-03--d06-técnica-aprovada).

Escopo: preservação/versionamento, associação a fontes, metadados de
proveniência e histórico longitudinal básico restrito. Armazenamento privado
produtivo e retenção permanecem pendentes de D08, sem adapter implementado aqui.
Não adicionar DOB/prontuário/CRUD de pacientes por arrasto.
Não escolher S3, armazenamento externo ou novo provedor sem decisão D06/D08.

Aceite/testes: múltiplas versões preservadas, referências a fontes da própria
consulta, rejeição de IDs externos, acesso autorizado a mídia e histórico,
recepção/administrador técnico sem conteúdo clínico, coexistência das fixtures
com dados novos. Histórico por paciente não deve liberar consultas de outros
médicos/clínicas; D06 define o recorte antes da implementação.

Dependência: PR 02. Estrutura genérica de versões nesta etapa; schema final de
resultado de IA é acordado em PR 04, evitando contratos concorrentes.

## 7. PR 04 — Orquestrador e contrato da IA

Responsabilidade do backend: interface desacoplada do provedor, contratos
versionados, seleção explícita de provedor fictício, validação técnica dos
resultados e persistência/rastreabilidade. Não assumir que resposta válida
de um modelo autoriza acesso clínico.

Escopo implementado na branch PR 04: `FakeAIProvider` determinístico, processamento, erros, tentativas,
idempotência/correlação e consumo de resultados via serviço. Estado técnico de
processamento deve ter propósito próprio documentado; não duplicar o estado
operacional da consulta nem mover regras para views.

Aceite/testes: mesmo input versionado → saída fictícia previsível; contrato
inválido/versão incompatível/fonte externa rejeitados; erro, retry, duplicata e
resultado obsoleto sem corrupção ou publicação; nenhuma chamada de rede real;
persistência de origem e versões. Forma concreta, limites, sincronismo/filas e
política de tentativas foram definidos no recorte D07 simulado — Celery/Redis
não são escolhas aprovadas. [Contrato normativo ai.v1](../ai/README.md).

Interface do outro desenvolvedor: implementação da IA/prompts, entrevista
adaptativa, extração, síntese/pontos de atenção e validação semântica dos resultados,
respeitando o contrato backend. Port/DTOs ai.v1 existem para revisão na PR 04,
sem adaptador real ou aprovação automática do handoff.

Aceite explícito do contrato da PR 04:

- Contrato de integração versionado, com política de compatibilidade acordada.
- Exemplos fictícios de payloads de entrada e saída.
- Erros e comportamentos esperados documentados, incluindo rejeição, retry,
  duplicação e resultado obsoleto.
- `FakeAIProvider` funcional, determinístico e sem chamadas externas.
- Testes de conformidade reutilizáveis pelo futuro provedor real.
- Fronteiras e responsabilidades de cada desenvolvedor documentadas: backend
  controla autorização, consentimento, domínio, persistência e publicação; IA
  implementa o provedor, prompts e validação semântica dentro do contrato.

Após a aprovação do contrato da PR 04 e entrega desses artefatos, o desenvolvedor
da IA pode iniciar trabalho independente contra os exemplos e testes de
conformidade, SEM aguardar a PR 06. O backend segue PR 05–06 usando o provedor
fictício. Mudanças no contrato exigem coordenação e versionamento; esse início
independente não autoriza integração real no backend, deploy ou acesso clínico.
PR 06 consolida testes/handoff final, não é pré-requisito desse início da IA.

Dependência: PR 03; não integrar modelo real nesta trilha de preparação.

## 8. PR 05 — Consumo e revisão médica

Reaproveitar telas, vínculo resumo–fontes, notas, correções e feedback existentes.
Não reescrever a UI nem liberar acesso só porque um processamento terminou.

Escopo implementado na branch PR 05: consumir resultados versionados/validados, publicar explicitamente
com gate D04, permitir revisão preservando fonte original e autoria/trilha de
correções/feedback. Compatibilizar o conteúdo novo com o caso demonstrativo pronto.

Aceite/testes: médico atribuído e clínica vinculada; sem perfil/recepção/administrador
técnico bloqueados; consulta concluída sem publicação bloqueada; resultados/fontes
corretos; autoria e encadeamento de correções auditáveis; ausência de diagnóstico
automático apresentado como decisão clínica. Smokes desktop/mobile proporcionais.

Complemento D04 aprovado: médico ativo atribuído/clínica, completed, build_summary
fake bem-sucedido/ai.v1 atual, aceite e fontes/proveniência válidos. Revalida resultado
internamente antes de ready; não enfraquece leitura. Publicação, apresentação,
snapshots e auditoria sem payload são atômicos. Referências: [conceito](README.md#19-publicação-e-revisão-pr-05--complemento-d04-aprovado),
[validação segura](../deploy.md). Dependência: PR #12; produção não autorizada.

Aceite conservador: >=1 item de síntese; vazio/attention-only bloqueados. Repetição
da MESMA publicação válida é idempotente; publicar outra execução em ready negado.
Obsolescência registra marcador monotônico de nova validação e execution obsolete,
mantém conteúdo/auditoria/status operacional; nenhum reaproveitamento automático
mesmo após restauração do contexto. Republicação/revalidação ready PENDENTES: não
inventadas para contornar bloqueio. Legado exige fixture explícita, não apenas ready.

## 9. PR 06 — Testes integrados e handoff

Recorte aprovado: consolidação sem ampliar funcionalidades, serviços reais ou
infraestrutura. [Matriz de prontidão](READINESS.md) e [matriz de evidências](PRE_AI_VALIDATION.md)
distinguem demonstração, automação, inspeção humana e pendências produtivas.
16 testes novos atravessam os serviços/HTTP, mantendo todos os 219 anteriores.
Dois novos concorrentes ensaiam estado/materialização durante provider pausado,
além dos dez existentes. Seis scripts visuais reutilizados, oito invocações
isoladas incluindo stale; seletor compartilhado de browser com oito testes Node.
Sem migração nova, mudança do contrato/grafo ou dependência Python adicional.

Integrar a trilha fictícia: cadastro → consentimento simulado identificado →
entrada unificada → persistência/versionamento → fake processing → gate de
publicação → revisão médica. Verificar falhas sem executar IA/WhatsApp real.

Aceite/testes: duplicatas, retry, inconsistência de versão, rollback, isolamento
entre clínicas/médicos, conteúdo vedado à recepção, arquivos inacessíveis,
consentimento/estado inválido e regressões. Validar concorrência real no PostgreSQL
quando o desenho aprovado exigir, além dos testes atuais de atualização condicional.

Handoff: contrato versionado, exemplos/fixtures fictícios, FakeAIProvider,
procedimento de execução, expectativas/erros, estratégia de versionamento,
evidências de testes/CI e limites do backend entregues ao outro desenvolvedor.
Infra/homologação seguem gates de [deploy](../deploy.md), sem declarar ambientes
provisionados. WhatsApp Cloud API, webhooks reais e recebimento de mídia entram
na sprint posterior, não nesta PR.

## 10. Aprovações técnicas e decisões humanas remanescentes

| ID | Decisão pendente | Gate |
| --- | --- | --- |
| D01 | Aprovada versão/evidência exclusivamente simulada; texto jurídico, evidência real e representação pendentes | PR 01 técnica; produção não autorizada |
| D02 | Aprovada matriz simulada com negação por padrão e local_simulation; atores/origens de produção pendentes | PR 01 técnica; produção não autorizada |
| D03 | Aprovados estados finais sem reabertura/timeout automático; critérios de encerramento produtivo pendentes | PR 01 preserva grafo; nenhuma automação |
| D04 | Complemento técnico aprovado 14/10/2026: médico atribuído/clínica, completed e build_summary fake validado/atual/aceite; ready para revisão, sem aprovação clínica; republicação/produção pendentes | PR 05 simulada; sem merge ou liberação real |
| D05 | Proposta técnica do simulador implementada por autorização da PR 02; contrato/namespace/autenticação/ordem de canais reais continuam pendentes | PR 02 simulado; canais reais não autorizados |
| D06 | Aprovada técnica fictícia: materialização/proveniência, snapshots da estrutura existente e histórico ready restrito; contrato IA separado na PR 04/D07, retenção/storage produtivos/D08 pendentes | PR 03; produção não autorizada |
| D07 | Aprovada técnica fictícia em 14/10/2026: ai.v1/port/fake, limites, execução síncrona, retry explícito e obsolescência; contrato/handoff aguardam revisão, IA real não autorizada | PR 04; acordo/handoff do desenvolvedor de IA pendente |
| D08 | Parcialmente aprovada no prompt PR 06 para testes/documentação/handoff; hosting/homologação, armazenamento privado, backup/restore, segurança e produção continuam pendentes | PR 06 fictícia; nenhum deploy/uso real autorizado |
| G01 | Autorizar configuração da proteção main e conceder acesso ao segundo desenvolvedor | Governança; não aplicado em PR 00 |

O solicitante aprovou D01–D04 em 14/10/2026 no prompt de PR 01 empilhada, somente
para implementação técnica pré-IA com dados fictícios. Não é aprovação jurídica,
clínica ou de uso real. As pendências de produção acima não foram decididas.
Não houve
consulta ao Notion nesta execução; requisitos adicionais precisam de evidência
autorizada ou validação humana, não de suposição.

### D01 — Consentimento versionado, inicialmente simulado

Aprovada tecnicamente em 14/10/2026, somente para simulação. Alternativas avaliadas: apenas status/evento;
evidência versionada inicialmente simulada; coleta real integrada desde o início.
Recomendação: evidência versionada vinculada à consulta, identificando versão,
origem, momento e simulação, sem inventar consentimento para registros legados.
Riscos: status isolado não comprova consentimento; simulação confundida com prova;
integração real prematura exige identidade e requisitos ainda não aprovados.
Consequências: migração aditiva e testes de evidência/versão na PR 01; texto do
termo, representação e evidência juridicamente aceitável continuam pendentes.

### D02 — Matriz explícita de transições por ator e origem

Aprovada tecnicamente em 14/10/2026, somente para simulação. Alternativas avaliadas: reutilizar permissões genéricas
do simulador; matriz explícita por transição/ator/origem; liberar por staff/admin.
Recomendação: matriz centralizada no domínio, com negação por padrão e escopo de
consulta/clínica, distinguindo simulação de origens futuras autenticadas.
Riscos: matriz incompleta pode bloquear operações; permissões genéricas ou flags
técnicas podem ampliar acesso; origem declarada não comprova identidade.
Consequências: matriz simulada preserva perfis/vínculos existentes e origem local;
combinações de produção exigem aprovação futura. Testar negações e auditoria;
a matriz não concede acesso clínico.

### D03 — Estados finais sem reabertura ou timeout automático

Aprovada tecnicamente em 14/10/2026 para o primeiro incremento simulado. Alternativas:
estados finais sem saída; reabertura manual auditada; retomada/timeout automáticos.
Recomendação: manter estados finais sem reabertura e sem timeout automático,
preservando o grafo conservador e o `ready` legado; transições sempre explícitas.
Riscos: operações interrompidas não poderão ser retomadas pelo motor; automações
prematuras podem encerrar ou reabrir casos sem critérios clínicos/operacionais.
Consequências: motivos e critérios de incompletude/cancelamento precisam de
aprovação; eventual retomada e relógios exigem incremento posterior aprovado,
sem inferir uma regra nova nesta preparação.

### D04 — Publicação por serviço autorizado

Aprovada tecnicamente em 14/10/2026 somente a fronteira, sem publicar neste incremento.
Alternativas: promoção automática de
`completed` para `ready`; escrita direta pelas views/ORM; serviço autorizado
com validações e auditoria explícitas de publicação.
Recomendação: serviço autorizado, sem promoção automática de `completed` para
`ready`, validando consentimento aplicável, versão/proveniência dos resultados e
escopo. Ator e critérios finais devem ser aprovados; não são definidos aqui.
Riscos: publicação automática expõe material não validado; escrita dispersa
contorna gates; serviço incompleto pode bloquear liberação legítima.
Consequências: PR 01 preserva a fronteira; PR 05 implementa a publicação após
aprovação. `ready` significa disponível para revisão, não aprovação clínica;
casos incompletos seguem bloqueados até decisão explícita da equipe.

Complemento D04 autorizado expressamente pelo prompt PR 05 em 14/10/2026,
exclusivamente fictício: quem publica é médico ativo atribuído/clínica, somente
completed com build_summary fake válido/atual e aceite simulado consistente.
Publicação registra execução/contexto/fontes/responsável/tempo/simulação e muda
para ready explicitamente, sem alterar o grafo comum. Não aprova laudo, assinatura,
consentimento jurídico, prontuário, resultados reais ou critérios produtivos.
Escolhas técnicas conservadoras: não publicar síntese vazia/attention-only, não
sobrescrever itens prévios, não republicar ready; bloquear/auditar obsolescência
sem apagar dados ou mudar estados. Evolução de revalidação/republicação depende
de decisão da equipe, sem reabertura silenciosa pela restauração de contexto.

Estas quatro aprovações limitam-se à simulação técnica; não constituem decisões
jurídicas, clínicas ou funcionais definitivas para produção. A aprovação veio do
prompt específico da PR 01, não da simples autorização de publicação da PR 00.

### D05 — Proposta técnica restrita ao simulador

Implementação técnica autorizada em 14/10/2026 pelo prompt da PR 02; D05 não é
aprovação definitiva para canais reais. Contrato estrito `sim.v1`, origem local,
operador interno separado do payload/paciente e namespace origem/consulta/ID.
Equivalência canônica: mesmo ID/conteúdo reentrega; diferente conflito; IDs
distintos válidos. Horário declarado fora de ordem preservado sem alterar estado.
Retorno sem conteúdo; nenhum payload clínico em auditoria operacional.
Alternativas avaliadas: deduplicar por conteúdo (descarta mensagens legítimas),
ID global (colide entre consultas), sobrescrever reentrega (perde evidência).
Recomendação técnica do simulador: chave única composta, comparação estável e
lock de consulta PostgreSQL com gate de estado/consentimento em cada tentativa.
Limites técnicos v1 estão no conceito e não são regras de mídia/ordem aprovadas
de WhatsApp. Namespace por conta/integrador, autenticação de canal, prova de
identidade, limites reais, ordenação/encerramento e retenção exigem aprovação.

### D06 — Proveniência, snapshots e histórico restrito

Aprovada expressamente pelo solicitante em 14/10/2026 (“A D06 está aprovada
conforme planejamos”), sobre o prompt da PR 03: técnica simulada, sem IA,
prontuário, storage externo, publicação ou retenção produtiva. Modelo mínimo
independente de D07: vínculo OneToOne opcional na fonte e snapshot específico
do SummaryItem atual, preservando entradas/revisões/referências anteriores.
Alternativas descartadas: sobrescrever entrada, inventar origem de legados,
imutabilidade global que quebra seed, histórico por patient_id sem escopo,
payload genérico de IA antes do contrato. Riscos: escritores ORM privilegiados,
fontes legadas atualizáveis e ações antigas ainda sem snapshot/autor integrados.
Consequências: migração aditiva, leitura clínica só ready, testes de escopo,
rollback/concorrência e upgrade. D07 deverá definir provedor/DTO/processamento;
D08 define retenção/storage produtivos. Nada disso é antecipado pela PR 03.

### D07 — Contrato e orquestração técnica simulada

Aprovada pelo solicitante em 14/10/2026 no prompt PR 04, somente para execução
com dados fictícios e publicação empilhada. DTO ai.v1 simples e estrito, operações
next_question/extract_structured/build_summary, Protocol e fake offline. Tabelas
técnicas separadas de SummaryRevision; versões de fonte por conteúdo/metadados,
contexto canônico e identity por contexto/provedor/versão. Síncrono com duas
transações ao redor do provider; retry explícito transitório, máximo 3 tentativas.

Alternativas descartadas neste recorte: guardar output em SummaryRevision,
aceitar campos/versões silenciosamente, chave só por IDs, chamar provider sob lock
longo, retry automático/filas e publicar completed→ready. Resultado/citações/
referências validados no backend; read somente ready e current_result revalida
atualidade. Contexto mudou: obsolete, não usar versão antiga como atual.
Riscos: qualidade semântica não certificada, SQL/ORM privilegiados, escritores
legados e running após crash sem recuperação automática. Consequências: migração
aditiva 0009, testes PG/upgrade/rollback e revisão explícita do contrato/handoff;
retentativa produtiva/timeout, retenção D08 e IA real exigem outra aprovação.

### D08 — Consolidação aprovada, produção pendente

Prompt PR 06 recebido nesta execução de 17/10/2026 atribui a 14/10/2026 aprovação
somente de testes integrados, portabilidade dos smokes, documentação e handoff
para revisão. Não aprova o handoff em nome do segundo desenvolvedor. Alternativa
adotada: comprovar o fluxo fictício com runner isolado e CI PostgreSQL existentes,
sem provisionar infraestrutura ou integrar serviços reais. Hosting/homologação,
storage, backup/restore, retenção, SLA/custos, segurança jurídica/clínica e
recuperação produtiva exigem decisões próprias. Matriz atual em [READINESS](READINESS.md).

## 11. Governança Git observada e recomendada

Consulta somente leitura em 14/10/2026: API de proteção de main retornou
`Branch not protected`; rulesets aplicáveis retornaram lista vazia. Nenhuma
configuração remota foi alterada. CI existe, mas não é gate imposto de merge.

Recomendação para duas pessoas, dependente de autorização G01: exigir PR,
aprovação do OUTRO desenvolvedor, invalidar revisões obsoletas/aprovar o último
push, check `Django checks and tests` obrigatório e base atualizada; exigir
resolução de conversas, bloquear force push/exclusão e aplicar também a admins,
sem bypass. Usar branches curtas por tarefa, não por pessoa. Não adicionar checks
inexistentes que bloqueiem PRs. Configuração administrativa somente com pedido
explícito; este plano não a habilita.

## 12. Histórico e validações de execução

Histórico anterior: [mapa de migração](../repository-migration.md).
GitHub #1 integrou o código; GitHub #7 integrou histórico/documentação; #2–#6
são registros fechados sem merge. Não são entregas concluídas do plano Pré-IA.

| Data/etapa | Branch/PR/commit | Resultado e evidência |
| --- | --- | --- |
| 11/10/2026 — base histórica integrada | `main`, GitHub #7, `1e199b4` | [CI 38150293707](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/38150293707) aprovada com PostgreSQL 17.11, 86 testes, migrações/demo duas vezes |
| 14/10/2026 — auditoria antes de editar | `main`, mesmo SHA | Check sem problemas; drift sem alterações; 86 testes SQLite aprovados, banco de testes temporário |
| 14/10/2026 — PR 00 preparação, entregue para revisão local | `chore/prepare-pre-ai`, base/HEAD `1e199b4`; sem commit/PR da entrega | Check sem problemas; drift sem alterações; 86 testes SQLite aprovados novamente (antes: 86; depois: 86), sem regressão. 46 links Markdown locais e 12 referências externas GitHub válidas; diff sem whitespace errors |
| 14/10/2026 — finalização autorizada da PR 00 | `chore/prepare-pre-ai`, base `1e199b4`; publicação em andamento | Check sem problemas; drift sem alterações; 86 testes SQLite aprovados em 25,419 s. Revisão dos nove documentos, incluindo três novos; 50 links locais válidos; nenhum código/configuração funcional alterado. CI da entrega ainda não executada neste registro |
| 14/10/2026 — publicação da PR 00 | [GitHub #8](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/8), base `main`, commit documental `d4e0d11` | Nove documentos publicados; PR aberta sem merge. Este registro subsequente não muda runtime; CI do HEAD final deve ser conferida nos checks da PR, sem tratar a execução histórica da base como aprovação |
| 14/10/2026 — CI da PR 00 conferida antes da PR 01 | GitHub #8, HEAD `47092e6` | [CI 38589941140](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/38589941140) aprovada, PostgreSQL 17.11 e 86 testes; PR aberta sem revisão formal nem merge |
| 14/10/2026 — PR 01 local, após aprovação técnica D01–D04 | `feature/pre-ai-domain-consent`, base `47092e6` | Check sem problemas; drift sem alterações; migrate --plan revisado. Suíte: 108 testes, 106 aprovados e 2 concorrentes ignorados no SQLite, 27,623 s; upgrade 0005→0006 validado em banco temporário, sem backfill. PostgreSQL local não disponível; CI da entrega ainda não executada |
| 14/10/2026 — PR 01 publicada e CI da implementação | [GitHub #9](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/9), base `chore/prepare-pre-ai`, commit `3dd3e2c` | [CI 38596880729](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/38596880729) aprovada no PostgreSQL 17.11, 108 testes sem skips, incluindo concorrência e upgrade. Check, drift, migrate e load_demo duas vezes aprovados. Sem revisão formal/merge; o commit documental seguinte exige nova CI do HEAD final |
| 14/10/2026 — CI final da base PR 01 | GitHub #9, HEAD `fae081e` | [CI 38597110215](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/38597110215) aprovada, PostgreSQL 17.11 e 108 testes sem skips. #8/#9 ainda abertas, sem merge |
| 14/10/2026 — PR 02 local | `feature/pre-ai-event-ingestion`, base `fae081e` | Check sem problemas, drift sem alterações, migrate --plan revisado. 135 testes em SQLite temporário: 131 aprovados, 4 concorrentes ignorados, 29,121 s. Upgrade 0006→0007 preserva evidência/fontes/resumos/estados; nenhuma entrada inventada. CI da entrega ainda não executada |
| 14/10/2026 — PR 02 publicada e CI da implementação | [GitHub #10](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/10), base `feature/pre-ai-domain-consent`, commit `fcd6ac8` | [CI 38599542994](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/38599542994) aprovada em PostgreSQL 17.11: 135 testes sem skips, incluindo quatro concorrentes e upgrade incremental. Check, drift, migrate e demo duas vezes aprovados. Sem revisão formal/merge; o commit documental subsequente exige nova CI do HEAD final |
| 14/10/2026 — CI final da base PR 02 | GitHub #10, HEAD `76818a0` | [CI 38599762925](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/38599762925) aprovada, PostgreSQL 17.11 e 135 testes sem skips; #8/#9/#10 abertas, bases e SHAs preservados |
| 14/10/2026 — PR 03 local, D06 aprovada | `feature/pre-ai-traceability`, base `76818a0` | Check/drift aprovados, migrate --plan revisado; 157 testes SQLite temporário, 151 aprovados e 6 concorrentes ignorados, 31,417 s. Upgrade 0007→0008 e seed/reset em banco de testes preservam legado/entradas/snapshots sem origem inventada. CI da entrega ainda não executada |
| 14/10/2026 — PR 03 publicada e CI da implementação | [GitHub #11](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/11), base `feature/pre-ai-event-ingestion`, commit `45b485e` | [CI 38606894698](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/38606894698) aprovada em PostgreSQL 17.11: 157 testes sem skips, seis concorrentes e upgrade incremental. Check/drift/migrate/demo duas vezes aprovados. Sem revisão formal/merge; commit documental subsequente exige nova CI do HEAD final |
| 14/10/2026 — CI final da base PR 03 | GitHub #11, HEAD `6f91164` | [CI 38607102409](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/38607102409) aprovada, PostgreSQL 17.11, 157 testes sem skips; #8–#11 abertas/intactas |
| 14/10/2026 — PR 04 publicada e CI da implementação | [GitHub #12](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/12), base `feature/pre-ai-traceability`, commit `1a4183f` | [CI 38654636895](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/38654636895) aprovada, PostgreSQL 17.11, 199 testes sem skips (oito concorrentes e upgrade), 26,518 s. Check/drift/migrate/demo duas vezes aprovados. Contrato/handoff em revisão, sem aprovação/merge. Commit documental seguinte exige nova CI do HEAD final |
| 14/10/2026 — CI final da base PR 04 | GitHub #12, HEAD `c3d8c2f` | [CI 38654856975](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/38654856975) aprovada: PostgreSQL 17.11, 199 testes sem skips, 26,962 s. #8–#12 abertas/intactas |
| 14/10/2026 — PR 05 publicada e CI da implementação | [GitHub #13](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/13), base `feature/pre-ai-orchestration`, commit `d7314b5` | [CI 38659435529](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/38659435529) aprovada em PostgreSQL 17.11: 219 testes sem skips (dez concorrentes e upgrade), 19,653 s. Check/drift/migrate/demo duas vezes aprovados. Sem revisão formal/merge; commit documental seguinte exige nova CI do HEAD final |
| 17/10/2026 — auditoria da base PR 05 para PR 06 | GitHub #13, HEAD `640e035` | [CI final 38659586285](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/38659586285) confirmada aprovada, PostgreSQL 17.11, 219 testes sem skips, 31,880 s. Base limpa e cadeia #8–#13 aberta/intacta |
| 17/10/2026 — regressão inicial PR 06 | `chore/pre-ai-handoff`, base `640e035` | Check/drift aprovados; migrate --plan 0001–0010 revisado, sem aplicação em DB preservado. 219 testes SQLite, 209 aprovados/10 concorrentes ignorados, 44,387 s |
| 17/10/2026 — PR 06 publicada e CI da implementação | [GitHub #14](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/14), base `feature/pre-ai-medical-review`, commit `a8a5156` | [CI 39039513356](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/39039513356) aprovada: PostgreSQL 17.11, 235 testes sem skips, 42,880 s, incluindo doze concorrentes e upgrades. Check/drift/migrate/demo duas vezes aprovados. Sem merge ou aprovação humana do handoff; commit documental seguinte exige nova CI do HEAD final |

Registro PR 06 publicada para revisão: 16 novos testes integrados, sem mudar runtime/models/
migrations/contrato/grafo. Dois ensaios novos PG; suite alvo SQLite passou com
14 aprovados/2 ignorados em 3,481 s. Oito testes Node de seleção de navegador
aprovados. Harness/ai_examples executados com python -S, sem Django/site-packages,
banco ou credenciais. Smokes ampliados para operação/admin/reutilização e stale;
primeira rodada executou os oito scripts/invocações, mas uma asserção final do
harness usou notes em vez de doctor_notes: corrigida e repetida com sucesso.
Inspeção da captura da recepção mostrou screenshot durante fechamento da gaveta:
smoke agora aguarda a posição final da animação, sem alterar a UI. Saídas do
subprocesso também suprimem eventual eco da credencial efêmera em diagnósticos.
Validação local final: check/drift aprovados; migrate --plan 0001–0010 revisado;
235 testes, 223 aprovados/12 concorrentes ignorados SQLite, 51,668 s. Suíte visual
opt-in: 3 testes/8 invocações aprovados em 57,819 s, desktop/mobile, Windows/Edge
local detectado, Node 24.19.0/Playwright 1.62.1; nenhum browser baixado. Oito testes
Node aprovados. Dois exemplos Python do handoff executados offline com -S.
97 links locais conferidos; capturas de publicação/stale/recepção inspecionadas.
Nenhum defeito funcional identificado, nenhum teste antigo removido.
Conceito/deploy/ROADMAP/docs/ai e README atualizados; matriz READINESS e relatório
PRE_AI_VALIDATION novos. AGENTS/CONTRIBUTING revisados sem ajuste: política já
exige atualização contínua, autorização e revisão. State-engine revisado, sem
alteração necessária de regras/grafo. CI mantém PG17 em toda base; não provisiona
browser, portanto visuais são opt-in locais, sem novo gate ou instalação automática.
Sem PostgreSQL local disponível no PATH; validação concorrente aprovada pela CI real.
Três bancos com hashes preservados, nenhum servidor reiniciado/DB migrado/seed
executado fora de banco temporário. Capturas UUID ignoradas, sem credenciais ou
dados reais no diff. Publicação/CI da implementação aprovadas conforme tabela;
HEAD documental final deve ser conferido novamente nos checks da PR #14.

Registro PR 05 publicada para revisão: ClinicalPublication, validação interna reutilizada
da PR 04, publicação explícita, gate clínico comum, autoria/revisões transacionais,
legado explícito, POST/CSRF no painel e marcação de simulação. Migração 0010 aditiva,
sem mudar histórico 0001–0009; marca somente fixture-base reconhecida, não todo ready.
Guarda necessidade de validação/momento/ator, conserva publicação e status; sem
republicação automática. Repetição da última correção idêntica pelo mesmo ator
não duplica snapshots. Contrato/port/fake, dependências e grafo não mudaram.
Conceito/ROADMAP/deploy/state-engine/docs/ai atualizados; README ganhou precisão
da cadeia. AGENTS/CONTRIBUTING/CI revisados, sem ajuste necessário: políticas e
PG17 para qualquer base já atendem. Testes antigos preservados com fixtures explícitas
e setup de migração separado do esquema histórico; nenhuma asserção removida.
Primeira regressão encontrou fixture ready sem marcador e uso de modelo atual
em esquema histórico; corrigidos. Rodada intermediária: 218 testes, 208 aprovados,
10 concorrentes ignorados SQLite, 43,434 s. Novo teste de bloqueio persistente
também passou. Validação local: check/drift/migrate --plan aprovados; 219 testes,
209 aprovados e 10 concorrentes ignorados no SQLite, 63,568 s na repetição final.
Todos os 199 testes anteriores preservados e 20 novos. Rodada conjunta final de testes de publicação
e visuais: 22 testes, 20 aprovados e 2 PostgreSQL ignorados, 29,459 s.
Smokes desktop/mobile dashboard_smoke/browser_smoke/publication_smoke aprovados
no banco temporário, incluindo publicação, apontamento, correção e feedback.
Novo publication_smoke passou após ajuste de seletor do PRÓPRIO smoke.
67 links locais válidos antes do registro de publicação; CI da implementação
aprovada conforme tabela, HEAD documental final exige nova execução. Capturas inspecionadas; campos sem
idade agora não exibem None anos, sem ampliar cadastro. Suíte visual é opt-in,
não novo gate CI. Sem PostgreSQL local; concorrência validada pela CI real. Bancos/portas
preservados, nenhum seed/reset/migrate neles, capturas ignoradas fora do commit.

Registro PR 04 publicada para revisão: ai.v1/AIProvider/FakeAIProvider, orquestrador,
AIExecution/AIAttempt/AIExecutionSource e migração aditiva 0009. Reserva e aceitação
transacionais, proveniência/versões/retentativa/atualidade. Fixtures/harness offline,
exemplos e contrato/handoff em docs/ai. Sem endpoints/UI ou código de serviços
anteriores modificado, sem escrita em estados/resumos/correções/eventos operacionais.
Check/drift/migrate --plan aprovados; suíte final 199 testes, 191 aprovados e
8 concorrentes ignorados em SQLite, 52,416 s, preservando os 157 anteriores.
Upgrade 0008→0009 preserva origem/consentimento/fontes/snapshots sem processamento
inventado. Duas colisões de fixtures novas corrigidas na primeira execução;
rodadas intermediárias aprovadas. 61 links locais válidos, diff/staged revisados:
15 arquivos, sem segredos/bancos/dados reais. Três bancos com hashes preservados.
CI da implementação aprovada no PostgreSQL conforme tabela acima; SQLite não
valida concorrência. Conferir novamente CI do HEAD após este registro documental.
Conceito/ROADMAP/deploy atualizados; README principal ganha navegação IA e precisão
da base histórica versus cadeia atual. AGENTS/CONTRIBUTING/state-engine revisados,
sem ajuste: políticas/grafo preservados; workflow e dependências também intactos.
Sem PostgreSQL local no PATH; CI real necessária para concorrência. Nenhum seed/
reset/migrate sobre bancos preservados; servidores não reiniciados. Smokes browser
não executados (sem UI alterada); regressões Django permanecem obrigatórias.

Registro PR 03: SourceItem com vínculo opcional de origem e imagem/simulação,
SummaryRevision/Source, traceability.py, migração 0008 e testes. Template recebeu
somente apresentação de mídia materializada como referência não processada,
sem duração/transcrição inventadas; ramo legado preservado e testado.
Conceito/ROADMAP/deploy atualizados. AGENTS/CONTRIBUTING, README principal,
state-engine, ingestion e workflow revisados, sem alterações necessárias.
Nenhum endpoint, dependência, variável/credencial ou serviço externo novo.
Dados/configurações locais preservados; nenhum seed/reset/flush/migrate no banco
de validação, nem reinício dos servidores. Testes usam banco temporário.
PostgreSQL local não disponível (docker/psql fora do PATH); concorrência real
exige CI. Smokes browser não executados: instâncias preservadas não receberam
este código; testes Django cobrem renderização legada/nova e permissões/CSRF.
Snapshots explícitos não integram automaticamente as ações antigas; isso fica
para PR 05. Validações de aplicação não impedem SQL/QuerySet privilegiado.

Registro PR 02: InboundMessage, ingest_message, contrato sim.v1, simulador e
migração 0007. Ajuste mínimo do teste de migração da PR 01 para restaurar as
folhas atuais após ensaio, preservando os 108 testes anteriores. Conceito,
ROADMAP, deploy e interface com motor atualizados; AGENTS/CONTRIBUTING, README
principal e workflow revisados, sem mudança necessária. Não há endpoint, UI,
dependência, credencial ou serviço novo. Nenhum conteúdo de entrada é gravado em
OperationalEvent. Execução do simulador somente no banco temporário dos testes,
sem seed/reset/flush sobre bancos preservados ou reinício dos servidores.
PostgreSQL local não disponível (docker/psql não encontrados no PATH); concorrência
real exige CI. Smokes browser não executados, pois não há alteração de telas;
regressões de autenticação/CSRF/permissões/rotas cobertas pela suíte existente.

Registro PR 01: modelo/evidência, serviço de consentimento, matriz/pré-condições do
motor, evento de manifestação e relógio de auditoria sem deslocamento de fixture.
Docs de conceito, motor, roadmap e deploy atualizados (migração/validação/rollback).
README principal, CONTRIBUTING, AGENTS e workflow revisados, sem alteração
necessária; exceção empilhada autorizada está descrita aqui e no conceito.
Não há nova dependência/configuração, endpoint, template, serviço externo ou
publicação clínica. Onze arquivos relacionados à entrega; bancos/configurações
preservados por comparação de hashes. Servidores anteriores não reiniciados.
Smokes browser não executados: nenhum fluxo de UI modificado; regressões das telas,
autenticação/CSRF, anexos e escopos cobertas pela suíte Django existente.
O `load_demo` executado pelos testes permaneceu somente no banco temporário.

Dados/configurações locais existentes foram comparados por hash antes/depois e
permaneceram iguais nos três bancos SQLite encontrados; nenhum `.env` existia
na cópia nova. Código, modelos, migrações, UI, dependências e workflow não mudaram.
Documentos de conceito/deploy foram atualizados, README consolidou navegação e
procedimentos, política foi registrada em CONTRIBUTING/AGENTS/template de PR.
Histórico de migração foi revisado e recebeu referência explícita à PR #7 integrada.
Documento do motor esclareceu que passar actor no shell não é autenticação do
paciente/sessão; somente a redação foi corrigida, sem mudança no serviço/grafo.

Ambiente local desta auditoria: Python da `.venv` já existente no worktree anterior,
executando `manage.py` do NOVO repositório; backend SQLite explícito e variáveis
efêmeras no processo. Não copiadas credenciais/banco; não instalado ambiente novo.
Não encontrados `docker`/`psql` no PATH, portanto sem validação PostgreSQL local.

Smokes browser não executados nesta preparação: nenhuma UI/runtime alterada e
sem manipular conta/banco de validação. Testes Django existentes continuam obrigatórios.
Publicação foi autorizada após revisão favorável e a PR GitHub #8 está aberta.
O resultado da CI do HEAD final deve ser conferido nos checks dessa PR e no
relatório de entrega; este registro de publicação não antecipa sua aprovação.
A CI histórica
da base não é uma execução de `chore/prepare-pre-ai`.
Nenhuma migração, seed, reset/flush, criação de usuário ou reinício de servidor
foi executado no banco/instância de validação. Seeds executados pelos testes
ficaram somente no banco temporário. Check --deploy não foi executado com ambiente
real de homologação/produção inexistente; é gate futuro, não resultado aprovado.

## 13. Problemas conhecidos e próximo passo

Consentimento real, catálogo jurídico de termos, ingestão por canais reais,
processamento de IA real e pipeline de publicação clínica não existem. Contrato
ai.v1/fake/processamento técnico existem na branch PR 04 para revisão; PR 05 liga
publicação/revisão SIMULADAS. Interações novas registram usuário e correções com
snapshots; autoria legada continua desconhecida/nula. Rastreabilidade produtiva
e revalidação/republicação ready permanecem pendentes;
o grafo atual é simulador e `load_demo` sobrescreve fixtures. Arquivos de mídia
são locais, não upload/armazenamento privado de produção. Hardening e deploy
ainda faltam; ver [auditoria conceitual](README.md) e [pendências operacionais](../deploy.md).

Próximo passo registrado na execução original PR 06: conferir CI PostgreSQL do HEAD documental final
da PR #14, empilhada sobre #13. Depois PARAR para
revisão do outro desenvolvedor, incluindo aprovação explícita do contrato/handoff
em SHA acordado. #8–#13 e main intactas, nenhum merge autorizado. Trabalho IA
independente pode começar após essa aprovação, sem depender de merges 05/06.
Infraestrutura/IA/WhatsApp reais, G01 e D08 produtiva exigem autorização específica.
Não iniciar outro incremento, integrar PRs ou declarar produção pronta.

## 14. Registro obrigatório em cada entrega

Atualizar estado e histórico com data, branch, SHA de base e da entrega quando
existirem, número/link real de PR, escopo executado, testes/backend/resultados,
CI real, decisões aprovadas (quem/quando/referência), falhas, riscos, documentos
revisados e próximo passo. Campos inexistentes devem permanecer explicitamente
“não criado/não executado”; nenhuma funcionalidade concluída sem evidência.
Política permanente: [CONTRIBUTING](../../CONTRIBUTING.md); instruções do agente:
[AGENTS](../../AGENTS.md).

## 15. Revisão do contrato e correção de controles — 22/10/2026

Estado: correção implementada e validada localmente, aguardando revisão humana.
O solicitante autorizou neste chat seguir a recomendação de conferir a CI,
corrigir a divergência dos controles com testes e apresentar o contrato para
aprovação. Isso não registra aprovação do contrato em nome do outro desenvolvedor.

Base imutável: `5cc1f8b47b31583b9c9480c4f6004edabc9fc0f9`, branch original
`chore/pre-ai-handoff`. Branch local da correção: `fix/ai-v1-control-characters`.
Commit de implementação: `6dea139b244411995eae13ce2c0ebc5db5b688e7`.
Este registro documental é posterior à implementação; a revisão deve identificar
o SHA final que contenha ambos. Nenhuma PR da correção foi criada, nenhum push
ou merge foi feito, e a CI da correção ainda não foi executada.

### CI da base conferida

Consulta à API pública do GitHub em 22/10/2026 confirmou que a PR #14 permanece
aberta, sem merge, empilhada sobre `feature/pre-ai-medical-review`, com HEAD igual
à base imutável acima. Check `Django checks and tests` concluído com `success`
nesse SHA: [run 39039657943](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/39039657943),
[job 117416360490](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/39039657943/job/117416360490).
As etapas de configuração, drift, migrações, carga fictícia e testes constam com
sucesso. O workflow desse SHA utiliza Python 3.14 e PostgreSQL 17 descartável.
O acesso público ao log detalhado retornou HTTP 403; contagem de testes e versão
patch do PostgreSQL desse run não foram verificadas nesta consulta. Essa evidência
valida a base e não a correção local. O conector integrado pediu conexão GitHub;
a confirmação foi obtida por leitura pública, sem credenciais.

### Escopo e compatibilidade

A política normativa já proibia controles, mas o validador aceitava DEL/C1.
A correção rejeita `U+007F`–`U+009F` no validador compartilhado de texto, cobrindo
entradas, perguntas, itens, pontos de atenção e nomes de arquivo. Os controles C0
continuam proibidos, com tab/LF/CR permitidos em texto e proibidos em filename.
Surrogates continuam rejeitados. Não há limpeza/normalização automática.

O literal `ai.v1`, DTOs, port, limites e algoritmo de hash são preservados: trata-se
de aplicar a proibição existente, sem ampliar a semântica. Snapshots com controles
indevidos passam a falhar na revalidação; conteúdo persistido não é reescrito.
A errata e os intervalos exatos estão no contrato normativo, e o handoff identifica
a correção que deverá compor o SHA aprovado.

### Validação local e preservação

- Regressão reproduzida antes da correção: filename de áudio com DEL passou no
  validador e fez o novo teste falhar como esperado.
- Quatro novos métodos de teste cobrem todos os codepoints C0/DEL/C1, exceções
  de whitespace, três tipos de mídia, três operações, perguntas/itens/atenção,
  preservação de Unicode permitido e ausência de mutação da entrada.
- Contrato: 13 testes aprovados em 0,069 s.
- Ambiente: Python 3.14.4, Django 6.1.1 e SQLite temporário do runner.
- Check aprovado; drift de migrações sem mudanças; harness fake offline com `-S`
  aprovado nas três operações e quatro tipos de fonte.
- Suíte completa: 239 encontrados, 227 aprovados e 12 concorrentes ignorados no
  SQLite, em 39,952 s. PostgreSQL da correção não foi executado localmente.
- Testes usam TMP/TEMP em diretório de trabalho e cookies padrão somente no
  processo de teste, pois a configuração da instância usa nomes próprios.
- `.env`, arquivo de acesso e banco demonstrativo preservados por comparação de
  hashes. Nenhuma migração, seed, reset ou flush foi executado nessa instância;
  os seeds da suíte ficaram somente no banco temporário do runner.
- Servidor existente preservado, login respondendo HTTP 200. Como usa `--noreload`,
  não foi reiniciado para aplicar a correção ao processo já aberto.
- Diff sem erros de whitespace. Smokes visuais não executados: nenhuma UI mudou.

Conceito/arquitetura e deploy foram revisados e não exigiram alterações: não há
mudança de domínio, dependências, configuração, migrações ou operação. README da
raiz não exige atualização de navegação. Contrato normativo, handoff e este
ROADMAP foram atualizados; nenhum workflow foi alterado.

Próximo passo: revisar a correção e registrar aprovação humana do contrato/handoff
com revisor, data, SHA final e branch acordados. Aprovação continua **PENDENTE**;
revisor/data/SHA aprovados não informados. Após esse gate, o adaptador poderá ser
desenvolvido isoladamente com transporte stubado e avaliações fictícias. A correção
não autoriza integração real, publicação remota, merge ou produção.
