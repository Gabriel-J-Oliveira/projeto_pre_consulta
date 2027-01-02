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

## 16. E0 — auditoria da base para o piloto WhatsApp/IA — 19/11/2026

Escopo autorizado pelo solicitante nesta conversa: conferir a base e executar
os testes, preservando banco e configurações existentes. Plano E0–E10 aprovado;
somente E0 executada. E1 e demais etapas não iniciadas. As aprovações do desenho
do novo piloto não foram registradas como aprovação retroativa do handoff ai.v1
por outro desenvolvedor.

### Base e isolamento

- Repositório de origem: `Gabriel-J-Oliveira/projeto_pre_consulta`.
- Branch original preservada: `fix/ai-v1-control-characters`.
- HEAD original: `7be9a2727666604e41f1d12a9b5de69eb1436f22`.
- Referência solicitada `5cc1f8b47b31583b9c9480c4f6004edabc9fc0f9` confirmada
  como ancestral. Permanecem os dois commits posteriores já encontrados:
  `6dea139b244411995eae13ce2c0ebc5db5b688e7` (correção DEL/C1) e o HEAD
  documental acima. Nenhum commit novo foi criado.
- Os 99 arquivos versionados originais foram comparados por SHA-256 com o
  checkout do HEAD: nenhuma diferença. Índice original comparado com o índice
  do snapshot: nenhuma diferença. Arquivos locais de configuração/banco
  identificados permanecem ignorados pelo Git.
- Validação em clone local isolado, gerado por bundle do Git sem rede, na área
  de auditoria `auditoria-e0-2026-11-19/repo`. Não foram copiados `.env`,
  `.env.acesso`, banco, ambiente virtual ou mídias locais. A cópia contém apenas
  os arquivos versionados e seu histórico.
- Branch de auditoria criada SOMENTE nessa cópia:
  `chore/e0-base-audit-2026-11-19`. A branch e o HEAD originais não mudaram.
- Este registro pertence à cópia de auditoria. O ROADMAP do checkout original
  não foi modificado. Não houve push, PR, merge, fetch ou alteração remota;
  o remoto `snapshot` da cópia aponta ao bundle local.

### Validação executada

- Reutilizado o interpretador existente, sem instalar dependências: Python
  3.14.4, Django 6.1.1, python-dotenv 1.2.3 e psycopg 3.3.6.
- Configuração efêmera exclusivamente no processo; chave aleatória em memória,
  SQLite `:memory:`, cookies padrão e temporários na área de auditoria.
  Nenhuma configuração persistida da instância foi lida para configurar testes.
- `check` aprovado e `makemigrations --check --dry-run` sem mudanças. Esses
  resultados se referem ao ambiente isolado, não certificam o `.env` original.
- Harness fake determinístico aprovado nas três operações e nos quatro tipos
  de fonte. Execução adicional com `-B -S` aprovada, sem Django/site-packages,
  banco ou rede.
- Suíte Django: 239 testes, 227 aprovados, 12 ignorados no SQLite, nenhuma
  falha; tempo informado pelo runner: 41,941 s. O runner criou e destruiu
  somente banco em memória; seeds/resets da suíte ficaram nesse banco.
- Oito testes Node de seleção de navegador aprovados. Esses testes não abrem
  navegador nem equivalem a smokes visuais.
- Banco original aberto apenas com SQLite URI `mode=ro` e `query_only=ON`,
  consultando exclusivamente nomes de migrações: preconsultas 0001–0010
  aplicadas, nenhuma migração de domínio pendente ou desconhecida.

### Preservação, evidências e limites

`.env`, `.env.acesso`, `db.sqlite3` e os arquivos presentes em `demo_media`
foram comparados por hash e tamanho antes/depois: quatro arquivos, zero
alterações. Nenhum segredo ou conteúdo clínico foi impresso. Não houve
migração, seed, reset, flush, criação de conta ou reinício de servidor original.
Bytecode desabilitado nas validações Python.

Evidências na área de auditoria, fora do checkout original:
`validacao-django.log`, `resultado-checks.json`, `comparacao-base.json`,
`migracoes-e-versoes.json`, `resultado-preservacao.json` e manifests de
integridade antes/depois. O executor `run_e0.py` documenta a configuração
efêmera e impõe banco em memória.

PostgreSQL não executado; os doze ensaios concorrentes continuam sem validação
local nesta E0. Docker, EvolutionAPI e Ollama não foram configurados/iniciados.
CI/estado atual das PRs não consultados. Smokes visuais não executados:
nenhuma UI foi alterada. Não há certificação produtiva ou clínica.

AGENTS, CONTRIBUTING, conceito, deploy, configuração e workflow revisados.
Conceito/deploy/README não exigem alterações nesta auditoria: nenhum domínio,
dependência, configuração da aplicação ou procedimento existente mudou.
Somente este registro documental foi acrescentado ao checkout de auditoria.

Estado: auditoria e validação local E0 concluídas, com a limitação SQLite
explicitada; sem publicação remota. Próximo passo é apresentar os resultados e
aguardar autorização do solicitante para E1. Nenhum contrato novo, integração
WhatsApp/IA, estado, modelo, migração ou interface foi implementado.


## 17. E1 — contratos e cenários do piloto — 19/11/2026

Autorização explícita do solicitante após aprovar E0: formalizar os contratos e
os cenários preservando ai.v1, sem avançar às próximas etapas.
Base: 7be9a2727666604e41f1d12a9b5de69eb1436f22. Branch local
chore/e1-pilot-contracts na mesma cópia isolada da auditoria E0; o registro E0
não commitado foi preservado. Nenhum commit/PR/push/merge novo foi criado.
Checkout original permanece na branch fix/ai-v1-control-characters.

### Entrega

- Oito contratos: channel.v1, interview.v1, ai.v2, document.v1, outbound.v1,
  publication.v1, medical_review.v1 e evidence.v1.
- Catálogo normativo, fluxos, matriz futura e JSON Schemas gerados/versionados
  em docs/contracts/pilot. Envelope estrito, limites, tipos, referências,
  correlação, revisão, provenance, falhas sanitizadas e regras de compatibilidade.
- 33 exemplos completos, 17 negativos curados e 24 casos de referência semântica
  marcados como especificados/não executados com modelo.
- Especificação executável independente em preconsultas/pilot_contracts e testes
  stdlib em preconsultas/test_pilot_contracts.py. Sem imports Django/domínio,
  persistência, rede, credenciais ou dependências novas.
- Roteiro generic-1 com dez blocos, duas oportunidades e P0/P9 explícitos;
  fechamento admite documentos pendentes. Publicação parcial reconhece as versões
  exatas. Resposta atrasada não corresponde à revisão da requisição armazenada.
- Decisões futuras documentadas: EvolutionAPI v2.3.7/QR em instalação dedicada,
  Celery/Redis separados, PDF/JPEG/PNG até 10 MiB/50 páginas, tentativas até três
  para falhas transitórias conhecidas, conferência obrigatória de envio incerto,
  edição/exclusão preservando histórico e políticas de agrupamento/timeout.
  Não houve instalação ou teste de compatibilidade dessas dependências.
- Oito arquivos ai.v1 protegidos por manifesto de hashes LF e teste de regressão;
  contrato/port/fake/harness/exemplos/orquestrador e docs/ai intocados.
- Conceito e deploy atualizados para distinguir especificação E1 do runtime
  simulado existente; README principal recebeu navegação. Modelos, migrações,
  autorização, views, URLs, templates, settings, requirements e workflow intactos.

### Validação

- CLI offline com -B -S validou oito contratos, 33 DTOs e seis pares correlacionados.
- Unitários offline finais: 35 aprovados, sem site-packages, banco ou rede.
- Suíte Django final: 274 testes, 262 aprovados e 12 ignorados no SQLite,
  nenhuma falha; 41.345 s informados pelo runner. Inclui os 239 anteriores.
- Check aprovado; drift sem mudanças; harness ai.v1 fake determinístico aprovado.
- Banco de teste exclusivamente SQLite em memória; configurações efêmeras no
  processo e sem .env na cópia. Nenhuma migração/seed/reset no banco original.
- A primeira rodada de unitários revelou uma expectativa de código de erro
  incorreta no teste (payload de outra operação também tinha formato incompatível).
  O caso foi corrigido para distinguir erro estrutural de correlação. Revisão
  final reforçou pausa com ponto válido e exigência de início/evolução em P2.
- Manifesto dos oito arquivos ai.v1 passou; diff desses arquivos, settings,
  requirements e migrações vazio. Cinco arquivos originais protegidos (.env,
  arquivo de acesso, SQLite, configuração da .venv e demo_media/README) mantiveram
  hash e tamanho. Checkout original limpo, branch e HEAD originais preservados.
- git diff --check aprovado. Nenhuma biblioteca instalada. Nenhum servidor ou
  serviço externo iniciado. Evidências: validacao-django-e1-final.log,
  resultado-checks-e1.json, resultado-e1.json e integridade-e1-antes/depois.json,
  na área externa de auditoria. Evidências anteriores da E0 preservadas.
- Estado: especificações e validação local E1 concluídas para revisão do
  solicitante, sem CI/publicação remota. E2 não iniciada.

### Limites e próximo passo

Só foram implementadas especificações/validadores offline e testes de contrato.
Nenhum cenário de serviço/concorrência/transporte/modelo/processamento/publicação
novo foi marcado como executado. PostgreSQL/CI e smokes visuais não executados
nesta entrega. Aprovação do solicitante para o plano novo não inventa revisão
do outro desenvolvedor ou aprovação retroativa de um SHA do handoff antigo.

Interromper após apresentar E1. E2 e etapas seguintes dependem de autorização
própria. Não criar infraestrutura, integrar serviços ou publicar alterações remotas.

## 18. E2 — ambiente Docker isolado do piloto — 19/11/2026

O solicitante aprovou E1 e autorizou preparar E2. Branch local
chore/e2-isolated-docker sobre 7be9a2727666604e41f1d12a9b5de69eb1436f22,
com as alterações locais aprovadas da E1 preservadas. Sem commit ou PR da E2.
Nenhuma etapa posterior iniciada.

- Projeto Compose preconsulta-e2 na cópia isolada. PostgreSQL 17.11 para Django
  e PostgreSQL 15.18 para EvolutionAPI 2.3.7, com bancos, redes, Redis e volumes
  próprios. Celery 5.7.0 em Linux, Python 3.14.4 e dependências fixadas.
  Portas publicadas somente no loopback: 18000 e 18080.
- Perfil opcional do Ollama 0.17.7 e complemento GPU. Imagens externas fixadas
  por digest confirmado no registro. Credenciais próprias geradas no arquivo
  ignorado .env.e2.local. Volume privado de documentos criado para uso futuro.
- [Procedimento da E2](../deploy.md#12-ambiente-docker-isolado-do-piloto--e2)
  documenta início, verificação, reinício e suspensão. Conceito e navegação
  atualizados. Escopo anterior do Django e ai.v1 preservado.

### Evidência local e bloqueio

- Primeira inicialização concluída com Django, EvolutionAPI, Celery, dois
  PostgreSQL e dois Redis saudáveis. Migrador terminou com código 0 no banco
  novo da E2. A verificação de saúde do Django acessou a tela de login e a da
  EvolutionAPI consultou a lista de instâncias autenticada. O worker respondeu
  ao ping Celery pelo Redis na verificação de saúde.
- A configuração final, inclusive o perfil GPU, passou em docker compose config
  --quiet. Em contêiner Linux, Django check e os 35 testes offline passaram.
  Foram conferidos os oito contratos e 33 exemplos. A segunda construção, com
  dependências transitivas fixadas, foi interrompida por erro de armazenamento.
- A extração da imagem do Ollama esgotou o espaço no C: (menos de 150 MB livres).
  O armazenamento do Docker passou a retornar erros de escrita e o PostgreSQL
  encerrou a conexão antes da criação do banco de teste. A verificação preliminar
  de migrações apontou ausência de mudanças de modelo, porém a conexão ao histórico
  de migrações falhou nesse momento. Não houve regressão PostgreSQL executada.
- Pendentes: construir a imagem final, iniciar Ollama e verificar acesso à GPU,
  executar a suíte PostgreSQL e comprovar a persistência após reinicialização.
  O disco virtual está em C:. O E: tem espaço disponível. Mover o armazenamento
  global do Docker requer decisão separada do solicitante.
- Projeto original conferido por hash: cinco arquivos de configuração, banco e
  mídia preservados. Modelo Ollama, pareamento, mensagens e integração externa
  da aplicação ficam nas etapas autorizadas correspondentes. CI remota não executada.

### Conclusão da validação local

O solicitante autorizou a realocação do armazenamento do Docker Desktop.
O disco virtual foi copiado para E:\DockerDesktopWSL\disk\docker_data.vhdx
com o Docker parado. Os hashes SHA-256 da origem e da cópia coincidiram antes
do reinício. O Docker confirmou a nova localização e os seis volumes existentes
continuaram presentes. A cópia anterior está em E:\DockerDesktopWSL\recovery.

- A imagem final com dependências fixadas foi construída. Os oito serviços de
  execução ficaram saudáveis e o migrador terminou com código 0.
- Ollama 0.17.7 respondeu e identificou a GTX 1650 Ti via CUDA. A verificação usa
  nvidia-smi -L, pois a consulta individual do campo driver_version falhou no WSL.
- Django check, drift e verificação de migrações passaram. A primeira rodada
  PostgreSQL encontrou dois testes que acessam nomes de cookies padrão. O script
  agora define esses nomes apenas no processo de teste, preservando os nomes da E2.
  Rodada final: 274 aprovados no PostgreSQL 17.11, sem falhas ou skips, em 69,379 s.
  O banco temporário de testes foi descartado.
- O reinício da E2 preservou sete volumes, a identidade dos dois PostgreSQL e
  marcadores fictícios nos dois Redis e no volume de documentos. Marcadores
  removidos após a verificação. O worker retomou a conexão após interrupção do
  Redis e a tela de login retornou HTTP 200.
- Cinco arquivos protegidos do projeto original mantiveram seus hashes.
  Evidências locais: validacao-e2-subida.log, validacao-e2-postgres-final.log
  e validacao-e2-persistencia.log na pasta de auditoria.

E2 validada localmente na branch chore/e2-isolated-docker. E3 permanece pendente.


## 19. E3 — motor da entrevista fictícia — 20/11/2026

E3 autorizada pelo solicitante na conversa. Branch local feature/e3-interview-engine,
na cópia isolada, sobre 7be9a2727666604e41f1d12a9b5de69eb1436f22 e o trabalho local
aprovado de E1/E2. Nenhum commit ou PR da E3 criado.

- Implementados os serviços internos da entrevista, persistência da sessão e
  histórico privado de eventos. A migração 0011_interview_engine cria duas
  tabelas e suas restrições. Cada consulta admite uma sessão ativa. Outra coleta
  exige vínculo explícito com a sessão terminal anterior.
- Roteiro generic-1 compartilhado com as fixtures da E1 e congelado por sessão.
  O ensaio registra aceite e recusa explícitos, respostas, pausa, retomada,
  falha técnica, correções e até dois esclarecimentos. O fechamento usa a
  recapitulação válida e preserva os documentos fictícios pendentes.
- A recepção acompanha metadados operacionais. O médico atribuído registra
  evidência fictícia. As operações mantêm os vínculos e o estado da consulta
  existente. O ai.v1 permanece conforme seus arquivos e testes de compatibilidade.
- O motor usa a revisão esperada e bloqueio de linha no PostgreSQL. No ensaio
  concorrente, duas operações disputaram a mesma revisão e somente uma reservou
  esclarecimento. A sessão fechada mantém o snapshot com entrada tardia auditada.
- Validação inicial no SQLite em memória: 50 aprovados e um skip de concorrência
  entre os 51 testes focados. Validação final no PostgreSQL isolado: **290
  aprovados, sem skips ou falhas**, incluindo os 16 testes da E3. Duração informada
  pelo runner: 55,681 s. Django check, verificação de migrações e contratos E1
  passaram. O roteiro P0–P9 fechou com um documento fictício em processamento.
- O migrador aplicou 0011 somente ao PostgreSQL da aplicação no Compose.
  O banco de testes foi descartado. O banco do portal ficou com zero sessões
  fictícias e a tela de login respondeu com HTTP 200.
- Os cinco arquivos protegidos originais mantiveram seus hashes. A cópia original
  permanece limpa no mesmo HEAD. Evidências locais em validacao-e3-subida.log,
  validacao-e3-postgres.log e integridade-e3-antes.json, na área de auditoria.
- Atualizados conceito, fluxos, cenários e procedimento de validação. README
  principal revisado sem necessidade de alterar a navegação. A validação foi
  local, sem CI remota.

E3 implementada e validada localmente, para revisão. A interface permanece
na trilha existente e a evidência da E3 é dos serviços e testes. Os recortes
de transporte e pareamento de WhatsApp estão pendentes para E4, a avaliação
de respostas para E5 e o processamento documental para E7.


## 20. E4 — convite e resposta inicial pelo WhatsApp — 20/11/2026

E4 autorizada após a aprovação de E3. Branch local feature/e4-whatsapp-pilot,
na cópia isolada sobre 7be9a2727666604e41f1d12a9b5de69eb1436f22 e os
incrementos locais anteriores. Nenhum commit ou PR novo.

- Implementados o adaptador EvolutionAPI 2.3.7 e a caixa de convite/resposta
  de P0. A migração 0012_pilot_whatsapp foi aplicada ao banco isolado do
  aplicativo. O Compose da E4 mantém a rota e a fila isoladas do projeto original.
- A instância preconsulta-piloto-e4 e seu webhook autenticado foram cadastrados
  na EvolutionAPI instalada. A versão responde HTTP 404 na consulta filtrada
  antes da primeira criação. O adaptador usa a lista da instalação dedicada e
  seleciona o nome exato. O webhook usa cabeçalhos compatíveis com a versão.
- Validada a rota entre os contêineres. A chamada sem a chave retornou 403,
  uma chamada autenticada com eco foi ignorada e o Celery registrou sua tarefa.
- O convite fictício exige um destinatário explícito, uma sessão e um único
  código de resposta. O transporte simulado confirmou aceite rumo a P1 e recusa
  terminal em P0. Uma resposta que chega cedo fica persistida até o recibo.
  Reentregas são deduplicadas. Um envio de resultado incerto fica para conferência.
- **Regressão PostgreSQL isolada: 304 testes aprovados**, sem falhas ou skips
  (58,859 s), incluindo 14 testes novos. Django check, migrações e verificação
  dos contratos passaram. O PostgreSQL temporário foi descartado.
- Os cinco arquivos protegidos do original mantiveram os hashes e sua árvore
  Git permaneceu limpa. Conceito, fluxos, cenários e instruções foram atualizados.
  A interface do portal segue a trilha anterior. CI remota não executada.

Estado: conector, configuração local e ensaio simulado validados. Foi gerado
o QR de pareamento da conta dedicada. O ensaio real de entrega e resposta
depende da leitura pelo titular e da indicação do segundo número autorizado.
Esse ensaio permanece pendente até haver confirmação da conexão e uma resposta
aplicada. Nenhuma mensagem real foi enviada nesta rodada.
A avaliação de respostas livres e o avanço por E5 não foram iniciados.


### Ensaio com aparelhos — 23/11/2026

A primeira leitura do QR retornou erro de conexão e a instância voltou a
close. A Evolution API do piloto continuou na versão 2.3.7. Somente seu
contêiner isolado foi recriado com uma imagem local que usa Baileys
7.0.0-rc14 e a [correção proposta de renovação do QR](https://github.com/WhiskeySockets/Baileys/pull/2765)
fixada em 042fe1f3ddacf63ac2288837fbc8a395556bbb6e. O override local fica
em artifacts/e4-evolution-pairing/compose.pairing.yaml, fora do Git. Os
volumes foram preservados. Um novo up sem o override usa a imagem oficial
fixada no Compose.

A renovação do QR foi verificada com dados fictícios e os 14 testes de
WhatsApp passaram no PostgreSQL de testes. Na segunda janela de
pareamento, com o QR atualizado, a instância registrou open. Os cinco
arquivos protegidos do projeto original passaram na comparação de hashes.
A primeira tentativa de envio ficou com resultado incerto após erro HTTP da
Evolution API. A conexão oscilava com registros de conflito. O reinício
somente da Evolution API preservou o pareamento e estabilizou a conexão.
Após nova autorização e validação do formato internacional do destinatário,
foi criada uma segunda sessão fictícia, preservando o primeiro registro.
A Evolution API aceitou o convite da segunda sessão na primeira tentativa
e o participante confirmou a entrega no segundo aparelho. O aceite
chegou ao WhatsApp do aparelho do piloto, segundo o participante. O
portal ainda não recebeu um evento real para aplicar a resposta e a
sessão aguarda em P0. A rota interna do portal respondeu HTTP 200 a um
evento fictício autenticado que foi corretamente ignorado.

A imagem local em uso também inclui a [correção proposta de confirmação de eventos de status](https://github.com/WhiskeySockets/Baileys/pull/2883),
para testar a hipótese de bloqueio na fila de recepção. O contêiner
voltou a open com a sessão anterior e sem registro persistente dos
logs da Evolution API. O aceite real ainda precisa ser confirmado no
portal antes de concluir a E4.

Um novo aceite real foi enviado depois dessa correção. A Evolution API continuou conectada e o portal não recebeu o evento.


#### Novo pareamento da sessão do piloto

Com autorização do participante, foi desvinculada apenas a sessão da
instância dedicada. O novo QR foi escaneado e a conexão do piloto voltou
a open. O webhook MESSAGES_UPSERT continuou configurado para o portal.
O convite fictício já entregue foi preservado, com o mesmo código e a
mesma sessão em P0. O ensaio será concluído quando um aceite real for
registrado no portal e a sessão avançar internamente para P1.


#### Verificação do aceite em 29/11/2026

O Docker Desktop estava parado. Foram iniciados os serviços existentes do
ambiente isolado, com os volumes e a sessão do WhatsApp preservados.
O participante enviou um novo aceite para o convite já entregue. O
registro do portal mostrou uma chamada ao webhook com HTTP 200 e
resposta de tamanho compatível com ignored. O convite segue com uma
tentativa aceita pela Evolution API, sem resposta registrada no portal.
A sessão continua em P0, revisão 1.

Foi testada uma imagem local adicional para buscar os lotes pendentes
do WhatsApp, com base na [proposta Baileys #2926](https://github.com/WhiskeySockets/Baileys/pull/2926).
O contêiner ficou saudável e a recuperação de lotes informou conclusão.
Os 14 testes automatizados passaram. O override da imagem está em
artifacts/e4-evolution-offline/compose.offline.yaml, fora do Git.

Um diagnóstico temporário no contêiner web do piloto informa apenas o
motivo do descarte e indicadores de correspondência, sem registrar
telefones, códigos ou texto de mensagens. A nova chamada autenticada
chegou ao portal e foi descartada pelo formato do texto. Falta registrar
um aceite com a palavra ACEITO e o código do convite para validar a
transição real para P1. A E4 segue aberta.


#### Reenvio após instrução de formato — 29/11/2026

Foi informado um novo reenvio com ACEITO e o código do convite já
entregue. Na verificação, o portal não tinha recebido uma chamada
posterior ao descarte anterior. A sessão permaneceu na revisão 1,
aguardando aceite em P0. Na reconexão da Evolution API
isolada, o conector reportou zero notificações pendentes e nenhuma
nova mensagem foi registrada no portal durante a observação.


#### Rastreamento da resposta no conector — 29/11/2026

O participante confirmou que o ACEITO mais recente apareceu na conversa
do celular principal do piloto. O portal não registrou esse reenvio.
A consulta de mensagens da Evolution API limitada à conversa do convite
não trouxe mensagens recuperáveis. O endpoint do portal respondeu
HTTP 405 a um GET disparado pelo contêiner Evolution, como esperado
para a rota que aceita POST.

Uma imagem local com diagnóstico foi ativada apenas na Evolution API
do piloto. Ela distingue a chegada do quadro do WhatsApp, a decifragem
e a publicação do evento interno, com contadores em memória e sem
registrar telefones, códigos ou texto. O override de diagnóstico está em
artifacts/e4-inbound-trace/compose.trace.yaml. Na janela observada, os
contadores não registraram novos quadros privados. O teste temporário
de presença não recuperou a mensagem e a presença foi restaurada.
A origem exata da falha ainda exige correlacionar uma resposta real
com o diagnóstico. A sessão permanece em P0 e a E4 segue aberta.


#### Conclusão da E4 — 29/11/2026

Às 23h24 (horário de Brasília), o WhatsApp entregou o aceite real do
mesmo convite fictício (registro interno 2) à sessão vinculada. Os
contadores do ensaio registraram um quadro recebido, um conteúdo
decifrado e um evento entregue à Evolution API. O webhook autenticado
respondeu HTTP 202. A resposta de origem whatsapp_evolution, com
identificador do provedor, foi persistida e aplicada (registro 1).

O evento accepted de P0 referencia essa resposta na revisão 2. A
sessão passou de awaiting_acceptance em P0 para in_progress em P1.
O convite permaneceu com uma tentativa aceita pelo provedor. P1 ficou
pronta para apresentação, sem uma nova mensagem de WhatsApp nesta etapa.

O teste real de entrega do convite e aplicação do aceite está concluído
no ambiente isolado. Os cinco hashes protegidos e a árvore Git da cópia
original foram conferidos. A execução permaneceu no escopo da E4.

Após o ensaio, os diagnósticos temporários foram desativados. O portal, o Celery e o conector voltaram saudáveis. Os 14 testes da E4 passaram novamente e a sessão preservou P1 na revisão 2.

## 21. E5 — avaliação local de respostas livres — 06/12/2026

E5 autorizada após aprovação da E4. Implementação local na branch
`feature/e5-answer-evaluation`, na cópia isolada sobre `7be9a27` com
os incrementos anteriores. Nenhum commit ou PR novo.

- `interview.evaluate_response` avalia as falas fictícias por regras locais,
  com pergunta corrente, revisão esperada, médico autorizado e aceite
  persistido. O motor registra a classificação e a origem no histórico.
  As confirmações de P0 e P9 continuam explícitas.
- Respostas suficientes avançam no roteiro. Quando a fala é fora do assunto,
  o motor retoma a pergunta ativa. Respostas parciais de P2 e P5 podem ser
  complementadas com evidência da mesma passagem pelo bloco. O motor registra
  desconhecimento e recusa explícitos sem convertê-los em fatos.
- A avaliação reserva um esclarecimento por vez. O recibo consome o slot.
  Uma proposta que ficou por enviar pode ser substituída por nova resposta.
  Após dois esclarecimentos, uma resposta insuficiente mantém o bloco aberto
  para decisão do participante, sem terceiro esclarecimento.
- A avaliação é determinística e conservadora. Linguagem não reconhecida
  volta ao roteiro. A operação é interna. O fluxo real por WhatsApp permanece
  no recorte P0 da E4. Contratos e o fake de `ai.v1` foram preservados.
- Sete testes novos com dados fictícios, incluindo P0–P9, limite, redirecionamento,
  complementos, pausa, contradição e autorização. Suíte PostgreSQL: **311
  aprovados**, sem falhas ou skips, em 85,947 s. Django check, drift, migrações e
  validação offline dos contratos passaram. O banco de testes foi descartado.
- A árvore Git e os cinco hashes protegidos do original foram conferidos.
  Conceito, fluxos e deploy foram atualizados. A navegação do README principal
  já leva a esses guias. Não houve migração de esquema, dependência nova ou CI remota.
- O portal e o worker foram atualizados no Compose isolado e ficaram saudáveis.
  O serviço de avaliação está disponível. O convite já testado na E4 continuou
  em P1, revisão 2, com um aceite aplicado e a conexão do WhatsApp em open.

Estado: E5 implementada e validada localmente, para revisão. E6 pendente de
autorização própria.

## 22. E6 — ensaio de modelo local — 06/12/2026

E6 autorizada após a aprovação da E5. Trabalho local na branch
`feature/e6-local-model-evaluation`, sobre `7be9a27` com os incrementos
anteriores. Nenhum commit ou PR novo.

- Selecionado para ensaio o [Qwen3 4B Instruct 2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507),
  Apache 2.0, quantização Q4_K_M, no Ollama 0.17.7. A tag fixada no executor
  é `qwen3:4b-instruct-2507-q4_K_M`. O digest observado foi
  `0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0`.
  Os pesos baixados (2,50 GB) ficam no volume isolado do Ollama.
- Com a biblioteca CUDA 13, a primeira carga excedeu 75 s. O complemento
  `compose.e6.gpu.yaml` seleciona CUDA 12 e desativa Flash Attention.
  Nesse perfil o Ollama mediu 100% GPU na GTX 1650 Ti, com 3,36 GB do
  modelo em VRAM e contexto de 2.048 tokens. A primeira resposta do lote
  final demorou 9,13 s. Para respostas válidas com o modelo já carregado,
  a mediana foi 3,45 s e o percentil 95 foi 4,33 s.
- O ensaio executou os 24 casos semânticos da E1 e cinco casos adicionais
  para cobrir P0, hesitação em P9, instrução embutida na resposta e limite de
  dois esclarecimentos. Nas tentativas exploratórias, respostas combinaram
  intenções e esclarecimentos incompatíveis. A versão final pede um rótulo
  por resposta e trechos literais. O adaptador monta o par `ai.v2` e usa a
  pergunta do roteiro para redirecionar quando aplicável.
- Resultado final: 16 de 29 respostas passaram no contrato, 12 coincidiram
  com a ação esperada e 11 coincidiram em classificação, intenção e ação.
  Doze respostas foram bloqueadas por extração indevida e uma falhou na
  validação do contrato. O modelo confundiu pedido de pausa com recusa em
  um caso. Nenhuma resposta **válida** propôs avanço onde a referência
  exigia outra ação. O resultado tem valor como ensaio assistido, com as
  decisões da entrevista mantidas no motor existente.
- A indisponibilidade do Ollama foi reproduzida sem rede e registrou uma
  falha sem ação candidata. Um par sintético com mudança de revisão foi
  recusado por `context_mismatch`. A sessão real da E4 continuou em P1,
  revisão 2, com um aceite aplicado. Nenhuma resposta do modelo foi
  aplicada a sessões ou enviada pelo WhatsApp.
- A versão final passou em Django check, drift, verificação de migrações
  e validação offline dos oito contratos. Foram 315 testes aprovados no
  PostgreSQL isolado, incluindo quatro do executor (67,371 s, sem falhas
  ou skips). O banco temporário de testes foi descartado.
- Relatório por caso em `artifacts/e6-qwen3-final.jsonl`, fora do Git.
  Conceito e deploy atualizados. O README principal já aponta para os guias.
  A cópia original permaneceu limpa, e os cinco hashes protegidos conferiram.
  O `ai.v1` e o fluxo da E5 foram preservados.

Estado: ensaio com modelo real concluído no ambiente isolado, para revisão.
A decisão de uso automático permanece pendente; E7 está fora desta entrega.

## 23. E7 — processamento local de documentos — 06/12/2026

E7 autorizada após a aprovação da E6. Trabalho local na branch
`feature/e7-document-processing`, sobre `7be9a27` com os incrementos
anteriores.

- O serviço interno de P7 confere formato, tamanho e acesso. O original fica
  no volume privado; o PostgreSQL guarda a proveniência, as versões e as
  tentativas. A migração aditiva `0013_pilot_documents` foi aplicada no
  banco isolado `preconsulta_e2`.
- A fila `pilot_documents` processa PDFs textuais e digitalizados, JPEG e
  PNG. Poppler extrai texto nativo e Tesseract executa OCR em português.
  Resultado validado por `document.v1`, com página, versão e hash.
  Falhas transitórias podem ser repetidas duas vezes; substituição preserva
  a versão anterior, sem aplicar o resultado superado.
- No ensaio `piloto-ficticio-documentos-e7`, quatro documentos ficaram
  pendentes em P9, revisão 24. O trabalhador concluiu os quatro na primeira
  tentativa; foram extraídas cinco páginas. O registro confirmado preservou
  respostas, revisão e referências originais. Os quatro eventos tardios
  e os resultados atuais ficaram registrados separadamente.
- Oito testes novos passaram. A suíte PostgreSQL somou 323 testes aprovados
  em 77,112 s. Django check, drift, migrações, validação offline dos contratos
  e saúde do worker passaram. O banco temporário de testes foi descartado.
  A instância WhatsApp do piloto permaneceu em `open`, com a sessão da E4
  em P1, revisão 2, e um aceite aplicado.
- Os cinco hashes protegidos e a árvore Git do original conferiram. Conceito
  e operação foram atualizados nos guias já referenciados pelo README.
  A operação desta etapa é interna, com documentos fictícios. Interface
  de upload, recebimento de anexos pelo WhatsApp e publicação clínica
  ficam fora desta entrega.

Estado: E7 concluída no ambiente isolado, para revisão. E8 aguarda autorização.

## 24. Preparação do PR do piloto — 07/12/2026

A branch `feature/e7-document-processing` consolida E0–E7. Os contratos
estão no commit `ae44a89` e a implementação no commit `2b686c2`.
A comparação recomendada usa `chore/pre-ai-handoff` em `5cc1f8b`.
O [PR #14](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/14)
segue aberto e depende da cadeia pré-IA. A comparação inclui a correção
local do `ai.v1` iniciada em `6dea139` e registrada em `7be9a27`.

README e deploy receberam links para os guias do piloto e o registro do
limite de reprodução da E4 com a imagem oficial da Evolution API. O conceito
já descrevia E0–E7 e segue aplicável. O ensaio real usou uma imagem ajustada
localmente, fora do Git.

Na preparação, Django check, drift e validação dos oito contratos passaram.
A suíte local em SQLite temporário teve 307 aprovados e 16 ignorados por
requisitos de ambiente. A E7 já havia validado os 323 testes completos no
PostgreSQL do Docker com os executáveis de OCR. A cópia original foi conferida
novamente. Publicação da branch, abertura do PR, CI e revisão remota pendentes.

## 25. Handoff do piloto para desenvolvimento paralelo — 07/12/2026

O [guia de continuidade](../contracts/pilot/HANDOFF.md) foi incluído em
`feature/e7-document-processing` e referenciado na descrição preparada do PR.
Ele documenta a base, a menor instalação por tarefa, os pontos de entrada
e cenários executáveis, as dependências ainda abertas e o prompt para IA.
O handoff e os demais artefatos normativos do `ai.v1` foram preservados.
O README e a navegação conceitual apontam para o novo guia. O deploy foi
conferido e segue como referência operacional, sem mudança de configuração.

Em uma cópia nova exportada do Git, sem `.env`, banco nem artefatos locais,
foram verificados 41 links, os dois harnesses offline, 35 testes de contrato,
Django check e drift. A suíte Django em SQLite temporário teve 307 testes
aprovados e 16 ignorados por requisitos de ambiente. As configurações Compose
padrão e com os perfis opcionais passaram na validação estática. O Docker
Desktop estava parado nesta rodada; a execução de OCR e concorrência em
PostgreSQL permanece comprovada pela rodada E7 de 323 testes.

Na validação do handoff, o repasse remoto ainda dependia da publicação. O
desenvolvedor pode executar os harnesses e trabalhar em um recorte autorizado
sem credenciais de modelos ou WhatsApp. A experiência com aparelhos exige
validação da imagem Evolution instalada. Nenhuma implementação E8 foi
iniciada nesta preparação.

## 26. Publicação do PR E0–E7

O [PR #15](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/15)
foi aberto para revisão no repositório original. A origem é
`FlavioJr1998:feature/e7-document-processing`, com base
`chore/pre-ai-handoff` em `5cc1f8b`. A abertura usou o commit
`6afdbbf`. A branch está no fork porque a conta de publicação tem
acesso de leitura ao repositório original.

O PR inclui o [handoff para o segundo desenvolvedor](../contracts/pilot/HANDOFF.md).
Os resultados locais estão nas seções anteriores. Acompanhe a revisão
e os checks pelo PR. A E8 aguarda autorização.

## 27. E8 — publicação versionada e revisão médica — 12/12/2026

E8 autorizada pelo solicitante para começar no commit de referência
`d93a440d30221ad67a36e518392fb8744affe5eb`, branch-base
`chore/pre-ai-handoff`. Trabalho isolado em `feature/e8-publication-review`;
checkout Windows anterior e stack compartilhada `/opt/preconsulta` não foram
alterados. Nenhuma migração foi aplicada ao PostgreSQL compartilhado.

- Adicionada migração aditiva `0014_e8_publication_review` e serviço
  `preconsultas.pilot_publication`, mantendo `ClinicalPublication`/`publication.py`
  legados separados. Candidato versiona fechamento P9, respostas/eventos, páginas
  de documentos, hashes e referências. Pendências/falhas têm reconhecimento exato.
- Publicar pela ação explícita cria versão/histórico e revisão pendente na mesma
  transação; a primeira publicação promove `completed → ready`, e republicação
  preserva `ready`. Retirada registra autor/motivo/data sem apagar a versão.
  Evidência E7 material tardia atualiza `evidence.v1`, invalida candidato/publicação
  e bloqueia leitura até nova publicação explícita.
- Revisão é vinculada à versão. Correções append-only armazenam valor anterior,
  substituição, motivo, ator, data e refs de evidência sem reescrever o snapshot.
  A interface foi adicionada no painel médico; o serviço revalida usuário ativo,
  médico, consulta e vínculo de clínica em cada ação. Admin técnico/recepção sem
  vínculo clínico não recebem acesso.
- Comparações resposta/documento ficam lado a lado para avaliação do médico.
  Não foi criado classificador semântico de divergência. Sem LLM, WhatsApp,
  transcrição ou integração externa.
- Django check e drift passaram; 341 testes Django passaram em SQLite temporário,
  com 19 skips por recursos opcionais, entre eles as três corridas que requerem
  bloqueios PostgreSQL. Em PostgreSQL 17.11 descartável e isolado, check, drift,
  migração e a suíte completa de 341 testes passaram; os 18 testes E8, incluindo
  PUB-07/08 e os casos de documento tardio, passaram sem skips. Nenhum dado ou
  volume da aplicação compartilhada foi usado ou alterado. O diff final, commit,
  push, CI e PR ainda estão pendentes.

Estado: implementação validada em worktree e PostgreSQL descartável; ainda não
publicada. Não aplicar a migração ao ambiente compartilhado até revisão e
aprovação; não marcar E8 concluída antes da revisão do outro desenvolvedor.

## 28. E9 — entrevista completa pelo WhatsApp — 13/12/2026

Implementação na branch `feature/e9-whatsapp-interview`, derivada diretamente
de `feature/e8-publication-review` em `619d92f91117dfa93ee84e4cd3fb7203cd102b0a`.
Trabalho em worktree separado; o checkout original, as branches/PRs E8 e o
ambiente compartilhado não foram alterados. Publicada como PR #17 em
`feature/e9-whatsapp-interview`, base `feature/e8-publication-review`, HEAD
`c764a1aafb5c9c442f70c1679ec2393a8f65d7fb`. CI real no GitHub passou no
PostgreSQL 17 no run [49125990602](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49125990602):
migrações e `load_demo` passaram; 354 testes executados, 3 ignorados.

- O serviço inicia no `Consultation` existente, confere o perfil/clínica, a
  compatibilidade médico-clínica e a correspondência do número confirmado com
  o contato registrado. Reutiliza sessão criada sem convite e repetições
  idênticas; não cria paciente ou consulta.
- O worker E4 reaproveitado drena inbox e novo outbox transacional. E5 avalia
  texto P1–P8; P0 exige código do convite, P9 recapitula respostas registradas,
  exige a versão integral atual e permite pedir correção de P1–P8. Esclarecimento,
  decisão, pausa/retomada, chegada antes do recibo, mensagens fora de ordem,
  duplicadas e tardias têm tratamento específico. Timeouts de saída ficam
  incertos sem retry cego. P7 não recebe arquivos.
- Eventos de fala registram origem WhatsApp e vínculo ao inbox sem atribuir
  autoria à recepção/médico. API operacional por clínica expõe apenas estado,
  eventos allowlist e horário; não expõe conversa, telefone, respostas ou anexos.
  O endpoint de início exige login, CSRF e confirmação explícita. Admin/staff sem
  perfil continua sem acesso clínico.
- Migração aditiva `0015_interviewevent_channel_incoming_and_more` acrescenta
  proveniência, datas, inbox/outbox e eventos operacionais. A migração preserva
  linhas existentes e preenche origem/horário de eventos E4 legados. Nenhuma
  migração foi aplicada ao PostgreSQL compartilhado. Não houve mudança no Compose,
  segredo ou dependência.
- `manage.py check` e `makemigrations --check --dry-run` passaram. Harness offline
  dos contratos: 35 testes passaram. Suíte Django completa em banco SQLite
  temporário: 354 executados, 334 passaram e 20 foram ignorados por recursos ausentes. Testes dirigidos
  E4/E9: 26 passaram e o teste E9 de concorrência foi ignorado em SQLite por
  depender de `select_for_update`. O teste PostgreSQL executou na CI 17. Sem
  PostgreSQL/Docker disponível localmente. `git diff --check` passou.
- O fluxo P0–P9 foi validado em teste com consultas, respostas e número fictícios;
  não houve envio real, tela Aurora ou alteração de dados compartilhados.

Pendências para revisão: executar concorrência em PostgreSQL 17 na CI; a
`InterviewSession` segue independente de `Consultation.status`, e P9 não promove
automaticamente a consulta operacional nem publica E8. A equipe deve decidir
como a transição operacional explícita será feita antes de usar E9 real como
entrada para publicação médica. Arquivos WhatsApp, status delivered/read,
agrupamento temporal e integração Meta permanecem fora do escopo. Próximo passo:
revisar a PR #17 dependente da PR #16, sem merge automático.
## 29. Integração funcional Aurora — em revisão — 13/12/2026

Branch isolada `feature/aurora-functional-integration`, baseada no HEAD E9
`eb6c86eb0df337d8d18a8217e944a9e1c09e46c5`, sem alterar as PRs #16/#17,
main, checkout principal ou banco compartilhado. A proposta de integração é
manter a sequência PR #16 (E8) → PR #17 (E9) → PR Aurora; nenhum merge foi
executado nesta entrega.

- A tela de recepção servida em `/recepcao/` reúne Central, Agenda e Diretório
  Aurora em uma SPA. O CSS/tema aprovado foi preservado como asset. O endpoint
  legado `/recepcao/pre-consultas/` permanece como compatibilidade sem acesso na
  navegação Aurora.
- API e serviços novos consultam dados PostgreSQL do domínio atual com escopo de
  `ReceptionProfile.clinics`, cadastro e duplicidade explícitos, agenda e
  operações persistidas. `PatientClinic`, duração e estado de agenda separados,
  `ReceptionActivity` e o backfill aditivo exigem migração 0016 (dependência
  `0015_interviewevent_channel_incoming_and_more`). A migração preserva consultas,
  entrevistas e documentos; nada foi aplicado no banco compartilhado.
- O convite E9 continua ligado a `Consultation` existente e exige confirmação
  explícita; agendar/cadastrar não envia mensagens. O painel mostra projeção
  operacional sanitizada e atualiza periodicamente, sem promover estados ou
  liberar conteúdo clínico à recepção.
- Dependências documentais: handoff
  [Aurora](aurora-functional-handoff.md); operação e atualização estão na seção
  [20 do deploy](../deploy.md#20-central-da-recepção-aurora-funcional).

Validação local em banco SQLite temporário e somente com registros fictícios:
`manage.py check` sem alertas; `makemigrations --check --dry-run` sem drift; suíte
Django completa com 374 testes executados, 354 aprovados e 20 ignorados por
dependências de backend/serviços; `node --check` e `git diff --check` aprovados. Como SQLite não
executa os bloqueios transacionais de PostgreSQL, as verificações concorrentes
precisam rodar na CI PostgreSQL da PR Aurora; não se declara validação PostgreSQL
local. O preview navegável comprovou Central, Agenda, cadastro independente,
criação de agendamento e atualização do histórico, sem envio WhatsApp; capturas
locais foram salvas fora do repositório em `.../Lume-E9/aurora-functional-*.png`.

Durante a revisão, regressões específicas passaram a cobrir o vínculo do médico
à mesma clínica da consulta e a comparação de telefones legados formatados. A
projeção da agenda exige essa igualdade; a detecção de duplicidade normaliza o
telefone completo após uma busca preliminar pelos últimos quatro dígitos.

A validação foi executada no worktree e DB temporários; não usou nem alterou
registros/volumes compartilhados. Nenhuma migração foi aplicada à VM. A PR #18 foi
aberta em rascunho sobre `feature/e9-whatsapp-interview`, dependente da #17 e, por
consequência, da #16:
https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/18. O run CI
49131765441 falhou no PostgreSQL: três testes revelaram `FOR UPDATE` aplicado a
queries com `DISTINCT`, que PostgreSQL não permite. A consulta de agenda agora não
usa `DISTINCT` (a relação médico-clínica é única) e os locks de paciente usam a
linha-base `Patient` depois da checagem de escopo. A regressão foi corrigida nesta
branch. O run 49132121330 então encontrou um `event_key` de cancelamento maior que
50 caracteres no PostgreSQL; SQLite não aplica esse limite. A chave agora usa um
prefixo curto e UUID completo, e uma regressão exige até 50 caracteres. A CI do
commit `95700d40c6142960099bed789403ebc02dd9adf3` passou no run GitHub
49132873166: checks, drift, migração, `load_demo` repetido e suíte PostgreSQL 17.
A PR #18 não tem revisão humana e permanece em rascunho.
Sequência recomendada permanece #16 → atualizar #17 para `main`/revalidar CI e
aprovação → integrar #17 → atualizar/revalidar Aurora.

## 30. Homologação Aurora na VM compartilhada — 13/12/2026

Por autorização explícita, a Aurora foi implantada diretamente para homologação
sem mesclar ou alterar a base das PRs empilhadas. A cadeia continuou aberta:
PR #16 (#E8) sobre `chore/pre-ai-handoff`, PR #17 (E9) sobre #16, PR #18
(Aurora) sobre `feature/e9-whatsapp-interview`. Todas permaneceram abertas;
nenhum merge ou alteração de base foi realizado.

Antes da implantação, a VM estava em `619d92f` com a migração 0014 aplicada e
um diretório local não rastreado `infra/e2/evolution-fixed/`. Esse diretório foi
preservado; o checkout da VM avançou sem alterações forçadas para
`37f2eb1e7aee657c467dffef3c8dd7d9cf360d8e`. O ajuste nesse SHA impede no serviço
E9 iniciar convite em consulta com agenda cancelada (incluindo estado legado);
uma entrevista ativa permanece intacta. O teste de regressão cobre os dois
comportamentos. A CI PostgreSQL 17 da revisão atual passou no run
[49143714316](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49143714316).

O plano de migração foi conferido antes da aplicação: 0015 adiciona proveniência,
inbox/outbox e eventos operacionais, e preenche metadados legados; 0016 adiciona
estado de agenda, duração, vínculo Patient–Clinic e histórico administrativo,
preenchendo os vínculos a partir das consultas. Não há operações de remoção.
Um backup PostgreSQL restrito a root foi guardado em
`/var/backups/preconsulta/preaurora-before-37f2eb1-20261213T180113Z.dump` antes
da aplicação. As migrações 0015 e 0016 foram aplicadas com sucesso. Os totais
confirmados antes/depois foram 9 pacientes, 9 consultas, 2 entrevistas, 2
documentos e 4 contas.

A imagem `preconsulta-e2-app:local` foi reconstruída. Somente os containers
`web`, `worker` e `document-worker` foram recriados. PostgreSQL, Redis, Evolution,
seus volumes, a instância `preconsulta-piloto-e4`, o webhook e o número conectado
foram preservados. Após o restart, todos os serviços estavam saudáveis; os dois
workers responderam ping, Django check, migration drift/check e contrato offline
passaram. A Evolution reportou `open`; o webhook continuou habilitado para
`MESSAGES_UPSERT`, com URL interna e header autenticado. Nenhum convite ou outra
mensagem foi enviado.

O túnel SSH local foi iniciado para `http://127.0.0.1:18000/recepcao/`. A página
de login respondeu HTTP 200, a rota protegida redirecionou para login, e os assets
Aurora CSS/JS responderam HTTP 200. A automação de navegador não conseguiu capturar
a janela Chrome deste ambiente; isso não foi classificado como falha da aplicação.
As telas logadas não foram inspecionadas visualmente nesta implantação. A conta
`recepcao.demo` existe, está ativa e possui vínculo com uma clínica; a senha não
foi exibida nem alterada. Os testes funcionais autenticados permaneceram no banco
temporário local e na CI, nunca no banco compartilhado.

Limites visuais conhecidos: a Agenda permite navegação Hoje/Semana anterior/Próxima
semana e seleção de dia, sem calendário mensal nem intervalo arbitrário. O
acompanhamento expandido é um painel contextual lateral com resumo, status de
documentos, estado operacional, timeline e ações; não é uma tela ampla separada
como no protótipo de expansão. Esses desvios não bloqueiam cadastro, agendamento,
acompanhamento básico ou preparação do convite.

O serviço E9 agora rejeita iniciar um convite em consulta cancelada antes de
criar sessão/convite. O cancelamento não muda o estado de entrevistas já ativas;
interrupção automática continua sem transição aprovada. Para o teste real, a
recepção deve cadastrar o paciente pela Aurora, agendar com clínica/médico,
selecionar o atendimento e conferir o painel. O envio só ocorrerá após a ação de
confirmação explícita. Não pré-cadastrar telefone, não executar `load_demo` e não
testar o envio nesta etapa.

Estado: homologação implantada, pronta para revisão manual visual e cadastro do
atendimento demonstrativo. E3–E9 foram cobertos pela suíte local temporária e CI
PostgreSQL; não houve teste da suíte no banco compartilhado. A PR #18 permanece
rascunho e depende da integração ordenada das PRs #16 e #17.

## 31. Normalização de telefones e recuperação E4 — 13/12/2026

Branch local `fix/whatsapp-phone-normalization-recovery`, derivada da integração
Aurora. Implementação registrada localmente no commit
`e1eb5127dd7507bf73724cde6d2573666faed1ae`; esse commit contém o código e a
documentação operacional. Não foi publicado no GitHub; sem push, PR ou CI remota.
A VM estava em `37f2eb1e7aee657c467dffef3c8dd7d9cf360d8e`, detached, com o diretório
local não rastreado `infra/e2/evolution-fixed/`; ele permaneceu intocado. A
alteração foi aplicada como patch revisável, sem checkout Windows alterado.

O serviço central `preconsultas.phone_numbers` usa
`phonenumbers==9.0.45`, valida celulares brasileiros com DDD e nove dígitos e
normaliza para dígitos E.164. A Aurora mostra DDI selecionável (`+55` inicial),
máscara e validação progressiva; backend, duplicidade, convites, JIDs/remetentes
e transporte compartilham a identidade normalizada. Novos cadastros gravam o
formato canônico; registros existentes não foram atualizados em massa. Não houve
deduplicação por telefone.

O envio agora registra tentativa UUID interna, número ordinal, estado, etapa,
categoria segura, status HTTP numérico e timestamps. A leitura do corpo HTTP é
limitada e só códigos de erro allowlist são preservados; texto de resposta,
telefone, mensagens e credenciais não são gravados. HTTP 400 em POST de envio
continua incerto. A migração aditiva `0017_whatsapp_delivery_recovery` cria a
tabela de tentativas e registra tentativas antigas como `legacy_unknown` /
`legacy_unclassified`, sem inventar status HTTP ou alterar destinatário,
paciente, consulta e entrevista. O endpoint de recuperação autenticado e CSRF
permite uma única ação explícita, auditada, na mesma consulta/entrevista/convite,
com o contato atual normalizado; não há retry automático. Respostas atrasadas
pendentes são reconciliadas antes de reclamar um convite recuperado.

Na tentativa inicial, o convite permaneceu `uncertain` com uma tentativa. A linha
de auditoria criada pelo backfill não contém status antigo; o provider ID também
está ausente. A consulta de leitura ao endpoint de busca da Evolution retornou
zero mensagem enviada correspondente. Isso não prova não-entrega; o HTTP status
e a entrega histórica não podem ser determinados. O `provider_http_error` antigo
não foi reclassificado. Naquele momento, a recuperação ficou elegível e nenhuma
mensagem foi enviada.

Validação local isolada: `manage.py check` passou; `makemigrations --check
--dry-run` sem alterações; suíte Django completa, 388 passaram e 20 testes
PostgreSQL foram ignorados por usar SQLite; regressão focada E4/E9/Aurora/telefone,
60 passaram; teste Node da máscara, 4 passaram; `git diff --check` passou. Não
havia PostgreSQL descartável local, portanto nenhum resultado local de testes de
concorrência PostgreSQL é declarado. A migração real no banco compartilhado foi
aplicada após backup PostgreSQL comprimido validado e protegido root/0600. Os
serviços foram conferidos antes/depois; Django, PostgreSQL, Redis, Celery, worker
documental e Evolution permaneceram ativos; Evolution reportou `open` e o
webhook `MESSAGES_UPSERT` continuou configurado. Foram preservados 10 pacientes,
10 consultas, 3 entrevistas, 2 documentos e 4 contas. Apenas `web` e `worker`
foram reconstruídos/recriados; Evolution, seus volumes, sessão e webhook não
foram alterados. Migração 0017 está aplicada e sem drift. A rota de recepção
responde pelo túnel e o asset novo retorna HTTP 200; `collectstatic` não se
aplica ao Compose de homologação (`DEBUG=True`, `runserver`, sem `STATIC_ROOT`).

Foi usada a única recuperação autorizada do convite, preservando a consulta, o
paciente e a entrevista. O transporte voltou a classificar a resposta da Evolution
como `invalid_provider_response`, portanto o convite continua `uncertain`; isso
não prova que a mensagem não foi entregue. A conexão permaneceu `open`. A resposta
real relatada pelo usuário não aparece no inbox; a sessão segue `created`, revisão
0, sem pergunta ativa ou saída pendente. Não foi enviado outro convite durante a
investigação.

#### Diagnóstico do aceite WhatsApp — 13/12/2026

Os POSTs passaram autenticação. Nas capturas, o parser descartou o evento como
`sender_unresolved` antes de procurar convite ou código; portanto o estado
`uncertain` não bloqueou a associação e Celery não recebeu trabalho. A Evolution
retornou ao webhook HTTP 200 (`ignored`), e nenhuma mensagem entrou no inbox.

Na captura sanitizada das 17:05, `remoteJid` e `remoteJidAlt` eram strings no
domínio de telefone, formato numérico e sem sufixo de dispositivo. Ambos tinham
faixa de comprimento 12–15; a validação E.164 e a validação local BR falharam, e
nenhum candidato normalizado correspondeu ao convite. O evento não revelou valores
ou conteúdo. O cadastro do paciente e o destinatário do convite foram validados
somente por booleanos: ambos são números válidos e correspondem. Assim, a falha
está no identificador numérico entregue no evento, mas não há dado suficiente
para associá-lo com segurança ao contato cadastrado.

As hipóteses de aceitar JID com sufixo de dispositivo e fallback de número
nacional brasileiro de 11 dígitos foram descartadas: não correspondem à
estrutura observada (12–15 dígitos, sem sufixo). O usuário confirmou que o
telefone de origem é o mesmo cadastrado e usado pelo convite. A causa imediata
continua sendo a ausência de um identificador telefônico validável nos campos
`remoteJid` e `remoteJidAlt`; o convite `uncertain` não é consultado antes desse
descarte.

Foi implementado um fallback restrito para `senderPn` no objeto `key` do evento
Baileys. O campo só é aceito como JID telefônico completo e passa pela mesma
normalização/validação antes da comparação com o destinatário do convite; não há
fallback para texto arbitrário nem associação apenas por código. O código foi
atualizado no checkout `/opt/preconsulta` e no container `web`, que foi reiniciado
isoladamente. O worker, Evolution, webhook configurado, banco e sessão não foram
alterados. O caso sintético de fallback no container passou; `manage.py check`
passou; web e worker estão saudáveis e Evolution permanece `open`. Regressão E4,
E9 e telefones em SQLite isolado: 40 testes passaram. Nenhuma migração ou envio
foi realizado.

Estado no momento do deploy do fallback: convite `uncertain` (duas tentativas;
recuperação usada), sessão `created`, revisão 0, sem pergunta ativa; inbox e
outbox vazios. A mensagem de 17:05 precedeu a atualização e não foi persistida.
Ainda não há evidência de que o evento real inclua `senderPn`; portanto a correção
é candidata, não confirmada no tráfego real. Não reenviei o convite nem criei
consulta/sessão. `git diff --check` passou. Não houve commit, push ou PR.

Na tentativa informada às 17:25, a captura sanitizada registrou HTTP 200 com
resposta de 21 bytes e `sender_unresolved`: `remoteJid` e `remoteJidAlt` eram
numéricos no domínio `s.whatsapp.net`, sem sufixo de dispositivo, na faixa de
comprimento 11–12, mas inválidos como E.164; `senderPn` estava ausente. O evento
foi descartado antes da busca do convite. A instrumentação temporária foi então
removida e o web reiniciado.

Correção mínima adicional: para JIDs telefônicos numéricos sem DDI, somente os
comprimentos nacionais brasileiros de 10 ou 11 dígitos passam por validação
`phonenumbers` com região BR. O destinatário ainda precisa coincidir exatamente
com o convite; outros comprimentos e JIDs continuam rejeitados. A validação do
caso sintético no container passou, assim como `manage.py check` e 42 testes E4,
E9 e telefones em SQLite isolado. Apenas o container web foi reiniciado; worker,
Evolution e banco não foram alterados. Ainda não houve mensagem real após essa
correção: o convite continua `uncertain`, a entrevista `created` em P0 e inbox e
outbox seguem vazios. Sem commit, push ou PR.

Próximo passo: após o fallback estar ativo, o titular pode enviar uma única vez
`ACEITO <código original>` pelo mesmo WhatsApp. Conferir inbox, associação ao
convite, avanço para P1 e envio da primeira pergunta; não reenviar o convite.

#### Reconciliação ponta a ponta e telemetria — 13/12/2026

Na auditoria do código implantado, a inconsistência hipotética de estados não
estava presente: `drain()` inclui inbox pendente de convite `accepted`, `uncertain`
ou `pending`; `apply_reply()` reconcilia um aceite com código e remetente
correspondentes quando a sessão está `created`, chamando
`interview.operate(action="invite")` e depois `interview.record_whatsapp_agreement`.
Essa ordem preserva domínio, revisão e eventos; não há escrita direta do estado
da entrevista. `created`/revisão 0 enquanto o envio ainda é incerto é o estado
esperado, até chegar evidência autenticada de recebimento. Testes E9 de aceite
tardio já cobriam o caminho sem recuperação; foi acrescentada regressão para o
caso com recuperação usada.

Última evidência real disponível: o callback mais recente foi às 20:25:48 UTC
(17:25:48 em São Paulo), HTTP 200 com resposta `ignored`; não criou inbox. Não há
callback posterior nos logs até 20:48 UTC, e a consulta sanitizada ao banco da
Evolution encontrou zero mensagens persistidas nos últimos 30 minutos. A
Evolution continua `open`, o webhook está habilitado para `MESSAGES_UPSERT` e
aponta ao callback interno. Isso não permite determinar se uma tentativa
posterior chegou ao telefone/Evolution; ela não aparece na aplicação e não pode
ser recuperada. Uma nova leitura dos logs da VM às 20:56 UTC não encontrou
callback posterior a 20:25:48 UTC. O banco compartilhado segue com inbox/outbox vazios, convite
`uncertain` (duas tentativas; recuperação usada) e sessão `created`, revisão 0,
sem pergunta ativa. Nenhum convite ou mensagem foi enviado por esta validação.

A implementação acrescenta validação de JID brasileiro nacional sem DDI,
estritamente por `phonenumbers` para 10/11 dígitos e sempre exigindo igualdade
com destinatário normalizado, instância e código. A telemetria usa códigos fixos
de etapa/resultado e indicadores categóricos do JID sem valores; a timeline Aurora
recebe eventos allowlist de resposta recebida/processada e de pergunta preparada/
aceita pelo provedor. Sem texto, telefone, JID, código ou credenciais. A migração
`0018_alter_pilotwhatsappoperationalevent_kind` apenas altera choices; `sqlmigrate`
confirmou operação SQL no-op. Ela não foi aplicada ao banco compartilhado.

Regressão isolada no host Linux: PostgreSQL 17 descartável em rede Docker interna,
sem portas publicadas nem volume; a suíte criada pelo runner Django foi removida
ao terminar. O teste ponta a ponta executa o endpoint autenticado, parser,
associação, inbox PostgreSQL, worker Celery real de teste (`start_worker`, broker
em memória), reconciliação E3/E9, P1, outbound simulado e deduplicação. Alvo
focado: 45 testes passaram sem skips. Suíte completa PostgreSQL: 394 passaram,
incluindo concorrência, sem skips. Esses resultados antecedem a extensão final
do parser para sufixo numérico de dispositivo; depois dela, quatro casos JID
(nacional, sufixo, alternativo e LID) passaram em execução Python isolada no
container, sem acessar banco ou enviar mensagens. `manage.py check` e
`makemigrations --check --dry-run` passaram; `git diff --check` passou.
Nenhuma CI do GitHub foi executada. A CI foi ajustada para instalar as
dependências da worker E2 necessárias à regressão Celery.

Branch local `fix/whatsapp-phone-normalization-recovery`, base HEAD
`82b5af9e7139cbb991f855d4ce928927416350ae`; correções commitadas em
`7a1ac566d5806a847af0c0bbd04d351875fd5527`. Não houve push, PR ou CI remota.
Conceito e deploy foram revisados e atualizados; README não precisou de mudança.
A migração/telemetria nova não foi aplicada no piloto compartilhado; a VM ainda
executa a versão anterior com o fallback nacional já implantado.

Pendência para validação real: a mensagem reportada após a correção não aparece
nos logs do webhook nem no inbox. Só depois de o titular optar por uma nova
mensagem, com monitoramento de ponta a ponta disponível, será possível confirmar
o tráfego real; o convite não deve ser reenviado.

#### Captura real acompanhada — 13/12/2026

O titular enviou uma resposta às 22:01:20 UTC (19:01 em São Paulo). A Evolution
publicou `MESSAGES_UPSERT`; o observador temporário, sem porta publicada, recebeu
o evento e o encaminhou ao Django. O POST foi autenticado, mas o parser respondeu
`ignored` por `sender_unresolved`, antes de associar o convite. Os indicadores
sanitizados mostraram `remoteJid` e `remoteJidAlt` numéricos em
`s.whatsapp.net`, comprimento categórico 12–13, sem sufixo de dispositivo;
`senderPn` estava ausente. Nenhum valor do JID, telefone, código ou texto foi
registrado. Portanto a Evolution publicou o evento; o primeiro bloqueio desta
tentativa foi a validação do remetente no parser Django.

Não houve inbox, execução Celery, reconciliação, transição P0→P1 ou pergunta de
saída. O convite permanece `uncertain` (duas tentativas, recuperação já usada);
a entrevista permanece `created`, revisão 0; inbox/outbox estão vazios. A
tentativa não pode ser reproduzida, pois o corpo não foi persistido. Não foi
alterado o parser com base em heurística: os indicadores disponíveis não
permitem mapear aquele PN a um destinatário exato com segurança.

Depois da captura, o webhook autenticado foi restaurado diretamente para o Django;
web e worker voltaram ao nível normal de logs e o observador temporário foi
encerrado. A Evolution permaneceu `open` no mesmo container. Serviços e volumes
foram preservados. Não foi enviado outro convite. A correção permanece em revisão:
o percurso sintético PostgreSQL passa, mas a forma de remetente observada no
tráfego real ainda não é compatível com a normalização segura.

#### Preparação da PR empilhada de reconciliação E4

A branch `fix/whatsapp-e4-acceptance` foi criada a partir de
`feature/aurora-functional-integration` no HEAD remoto `999b868`. Ela contém as
correções de normalização/recuperação, a reconciliação autenticada de convite
incerto, a migração no-op de telemetria, testes PostgreSQL/Celery e o bloqueio
existente de convites para consultas canceladas. A publicação será um PR em rascunho
dependente da PR #18, que permanece aberta; não houve merge. O resultado real de
19:01 foi incluído como limitação explícita: a forma de remetente vista não foi
normalizada, logo esse percurso ainda não está operacional para o JID observado.
O teste sintético isolado (45 testes PostgreSQL) e os checks foram executados na
árvore de código implantada; o código funcional dessa branch coincide com a imagem
`preconsulta-e2-app:e92e9ca` utilizada na validação. Não houve CI remoto ainda.

#### Diagnóstico e correção de identidade PN/LID — em andamento

Branch de trabalho: `fix/whatsapp-e4-acceptance`, sobre a base remota
`feature/aurora-functional-integration` (`999b868`). PR #19 permanece rascunho,
dependente da PR #18 (e, por cadeia, #17 e #16); sem merge. A CI desta correção
ainda depende da publicação dos novos commits.

A leitura do código confirmou a hipótese de rejeição: `phone_jid()` só retornava
PN após validação de telefone canônico. Um PN brasileiro de 12 dígitos com o nono
dígito ausente não satisfaz o formato móvel aceito e era tratado como
`sender_unresolved`. A validação da resposta de `sendText` também comparava o PN
extraído ao E.164 e podia transformar um ID de mensagem válido com JID alternativo
em `invalid_provider_response`. Isso explica a possibilidade técnica, mas o corpo
da resposta original não foi guardado; não prova qual condição causou a tentativa
histórica nem se aquela mensagem foi entregue.

Auditoria somente de leitura na VM encontrou 0 mensagens e 0 contatos na persistência
Evolution; a instância não conserva o corpo do `MESSAGES_UPSERT` antigo. A cache
`IsOnWhatsapp` tinha 990 entradas. Em uma única entrada, comparada em memória com o
telefone canônico do atendimento, `remoteJid` era PN com parte numérica de 12
dígitos; as opções incluíam tanto a forma de 12 como a forma canônica de 13 dígitos,
com diferença somente pelo nono dígito. A coluna LID dessa entrada não continha um
identificador. A tabela `Session` guardava um registro com identificadores LID e PN
de comprimentos distintos, mas não continha o telefone do atendimento, o candidato
de 12 dígitos ou uma chave `lid-mapping` legível que associasse esses valores.
Logo, há evidência direta da variante truncada na cache Evolution, mas não de um
vínculo PN/LID da `signalRepository.lidMapping` para o remetente da captura. A
captura de 19:01 não reteve o identificador exato; nenhum valor foi exposto.

A issue Evolution #2687 descreve o mesmo padrão de nono dígito perdido em uma
cache LID/PN, e o commit upstream associado reescreve variantes de número. Essa
heurística não foi copiada: o fluxo local mantém telefone E.164, PN e LID separados,
aceita somente PN exato ou par PN/LID verificado, e nunca deduz identidade pela
edição de dígitos ou pelo código de convite isolado. A migração 0019 é aditiva e
cria vínculos HMAC escopados por instância/clínica e quarentena cifrada com TTL de
24 horas; o worker limpa a quarentena a cada cinco minutos e só um serviço interno
com confirmação independente reprocessa evento após criar o vínculo auditado.
Envios com ID de provedor mas identidade alternativa não confirmada permanecem
`uncertain`; nenhum estado significa entrega.

Validação local executada em Python 3.14.4 com SQLite temporário: `manage.py
check` passou, `makemigrations --check --dry-run` não encontrou drift, 408 testes
passaram e 22 testes que exigem recursos PostgreSQL foram ignorados pelo backend
SQLite. Os 40 testes direcionados a telefones/E4 passaram. A CI PostgreSQL 17 da
PR #19 passou integralmente no run
[49183097596](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49183097596).
A análise permite `senderPn`/`remoteJidAlt` quando o `remoteJid` direto não é
interpretável, mas põe a mensagem em quarentena se campos PN trouxerem identidades
canônicas conflitantes. Não há reparo de dígitos.

Implantação controlada concluída em 14/12/2026: código da branch E4 no commit
`c2521b10c2eedd90931c8421ef32def10f784968` (merge de atualização da base
`7eb5884`), imagem `preconsulta-e2-app:e4-c2521b1` com ID
`sha256:e70942d2f40115c6f1c55174f4b5e4be9826246c095eac7b7bf146dfd35c9663`.
Foi criado backup PostgreSQL de modo 0600 e validado antes da migração aditiva
`0019_whatsapp_identity_quarantine`. Apenas `web` e `worker` foram recriados; o
checkout sujo original em `/opt/preconsulta` permaneceu em `37f2eb1`, sem limpeza
ou alterações. A instância Evolution e o container permaneceram inalterados.

Após a atualização, `check`, drift, migração aplicada, login HTTP 200 e health
checks de web, worker, worker documental, PostgreSQL, Redis e Evolution passaram.
Os totais permaneceram em 10 pacientes, 10 consultas, 3 entrevistas, 2 documentos
e 4 contas. A Evolution segue `open`, e o webhook autenticado continua habilitado
para `MESSAGES_UPSERT`. A tarefa de expiração da quarentena está agendada pelo
Celery Beat a cada cinco minutos; os logs implantados mantêm identificadores
apenas categóricos e não incluem JID, telefone, código ou conteúdo.

Nenhuma mensagem foi enviada, nenhum ACEITO foi solicitado e não foi feito novo
pareamento. A tentativa de 19:01 não pode ser reconstruída porque o evento e seu
identificador não foram preservados; a variante de 12 dígitos observada na cache
Evolution é evidência de contexto, não uma prova do remetente histórico. A PR #19
está atualizada sobre a base corrente, `CLEAN`, aberta e sem merge. Ver o
procedimento em [docs/deploy.md](../deploy.md).

## 33. Homologação Aurora na VM compartilhada — 13/12/2026

Por autorização explícita, a Aurora foi implantada diretamente para homologação sem mesclar ou alterar a base das PRs empilhadas. A cadeia permaneceu aberta e sem merge.

O piloto avançou de `619d92f` para `37f2eb1e7aee657c467dffef3c8dd7d9cf360d8e`. O ajuste bloqueia iniciar E9 em consulta cancelada, sem interromper entrevistas ativas. A CI PostgreSQL 17 passou no run [49143714316](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49143714316).

Antes da migração, houve backup PostgreSQL protegido por root. As migrações 0015 e 0016 foram aplicadas; os totais permaneceram em 9 pacientes, 9 consultas, 2 entrevistas, 2 documentos e 4 contas. Apenas `web`, `worker` e `document-worker` foram atualizados; Evolution, Redis, PostgreSQL, webhook, sessão e volumes foram preservados. Health checks, Django check, drift, contratos e ping dos workers passaram; Evolution permaneceu `open`.

O túnel HTTP da recepção respondeu, mas não foi possível inspecionar visualmente as telas autenticadas pelo navegador automatizado. A agenda ainda não oferece calendário mensal nem intervalo arbitrário; o acompanhamento expandido segue como painel lateral contextual. Esses limites não impedem cadastro, agendamento ou acompanhamento básico.

A consulta cancelada é bloqueada antes de iniciar convite, mas entrevistas ativas não são interrompidas automaticamente. A PR #18 permanece aberta; a sequência de integração depende de E8 e E9.

## 34. Prontidão de captura E4 e correlação de evento — 13/12/2026

Na validação da identidade WhatsApp, a imagem da aplicação e do worker era
`preconsulta-e2-app:e4-c2521b1`, ID
`sha256:e70942d2f40115c6f1c55174f4b5e4be9826246c095eac7b7bf146dfd35c9663`;
Evolution permaneceu no container/imagem já conectados. A migração 0019 estava
aplicada, o worker e o worker documental responderam ao ping e o Beat mantinha a
expiração da quarentena a cada cinco minutos. Quarentena usa Fernet e TTL de 24
horas. No banco, não havia quarentena pendente, inbox ou outbox; o convite de
validação seguia `uncertain` com duas tentativas. Nenhuma mensagem foi solicitada
ou enviada nesta revisão.

A inspeção encontrou dois bloqueios antes de uma captura acompanhada: o digest
HMAC do provedor existia na quarentena, mas não era propagado pelo inbox e outbox,
impedindo correlação permanente comum até Celery/P1; e a função de reprocessamento
aceitava a string fornecida pelo chamador `independent_contact`, sem comprovação
verificável. A migração 0020 aditiva acrescenta campos de correlação a inbox e
outbox. Os logs passam a carregar somente um prefixo curto do HMAC, nunca JID,
telefone, código, texto ou credencial. O reprocessamento da correção exige PN
canônico exato ou binding `provider_pair` preexistente, com escopo de instância e
clínica; vínculos legados `operator_confirmed` são ignorados e uma flag textual
não é prova nem pode criar binding.

Validação local: `manage.py check` passou; `manage.py makemigrations --check --dry-run`
não encontrou drift, 409 testes SQLite passaram com 22 casos de
PostgreSQL ignorados e 28 testes focados E4 passaram. A CI PostgreSQL 17 passou
no run [49189686847](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49189686847).
O commit funcional `9a9de68ebd61ea6ca622c0dfa7c0731bc9145409` está implantado na
imagem `preconsulta-e2-app:local`, ID
`sha256:11e3bff8381bff286ac5c581902ee4f10e4cbe7e8e1d7f30eb307d64e911c673`.
Migração aditiva 0020 aplicada depois do backup validado em modo 0600. Somente
`web` e `worker` foram recriados; web, worker e document-worker estão saudáveis,
Celery respondeu `pong` e Evolution continua `open` no container e imagem
inalterados. Contagens continuam 10 pacientes, 10 consultas, 3 entrevistas, 2
documentos e 4 contas. Quarentena pendente, inbox e outbox estão vazios; o convite
mantém `uncertain` (duas tentativas) e a sessão continua `created`. Nenhuma
mensagem foi solicitada ou enviada.

O digest HMAC opaco agora percorre webhook, quarentena/inbox, worker e outbox; a
migração 0020 persiste o mesmo valor sem texto, telefone ou JID e os logs registram
somente seu prefixo curto. Uma prova independente por flag foi removida: vínculo
legado `operator_confirmed` não é aceito. Reprocessamento fica restrito a PN
canônico exato no próprio evento ou mapeamento `provider_pair` comprovado. O
produto ainda não tem fluxo próprio de prova independente; sem essas evidências,
um evento deve continuar em quarentena.

PR #19 está aberta, `CLEAN`, sem merge, no commit `9a9de68`. Próximo passo: realizar
uma única captura real acompanhada. Se a identidade for resolvida por PN/par
confiável, acompanhar o worker até P1 e confirmar a aceitação da pergunta pela
Evolution e a timeline Aurora; se não, preservar e analisar o evento em quarentena
e reportar a evidência faltante, sem associação por aproximação ou novo convite.

## 35. Verificação auditada pela Aurora e modo de revisão do piloto

Atualização da PR #19: aproveita a branch `fix/whatsapp-e4-acceptance` e adiciona
à Central da Recepção a fila privada de eventos ACEITO em quarentena, o desafio
temporário por ligação, registro da referência/hash do artefato externo e a
revisão antes de vincular e reprocessar o evento original. O resultado permanece
visível na Aurora como estágio da entrevista e estado do primeiro envio, sem texto
clínico, código ou JID. Não há migration ou convite novo.

A revisão por segundo operador continua padrão. A variável
`PILOT_WA_SINGLE_OPERATOR_IDENTITY_PROOF` é `false` por padrão; somente o ambiente
isolado do piloto pode ativar explicitamente `true` para o mesmo operador conferir
o artefato após a chamada. Desafio, referência verificável e hash continuam
obrigatórios, e o vínculo é escopado por instância, clínica e paciente.

Consulta read-only `IsOnWhatsapp` da Evolution 2.3.7 retornou resposta de cache com
PN correspondente ao evento e indicação LID, mas o código da versão expande as
opções brasileiras com e sem nono dígito; portanto não prova o vínculo exigido.
Estado confirmado no PostgreSQL compartilhado em 13/12/2026: evento original
`c50e2d8a8591bb99` pendente, válido até 14/12/2026 às 22:22 BRT; inbox/vínculo/
prova ausentes; convite `uncertain`; entrevista `created`; sem P1. Nenhuma
intervenção de estado ou mensagem foi feita.

Validação local SQLite: `manage.py check` passou; `makemigrations --check --dry-run`
sem drift; 415 testes passaram (22 casos PostgreSQL foram ignorados no SQLite),
incluindo fluxo de revisão dual e opt-in single-operator, endpoint Aurora e
reprocessamento fictício até P1 com transporte simulado. Sintaxe JS e
`git diff --check` passaram. A CI PostgreSQL 17 passou no run
[`49200581259`](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49200581259).
O commit `e787261f20da6cbbac176e87d1a60ba36925f8bd` foi implantado na imagem
versionada `preconsulta-e2-app:e4-e787261` (`sha256:8b28f9717638591ef76e930ac27d142753aedfcec6206793874a62f12379da4b`).
Somente `web` e `worker` foram atualizados; nenhuma migração foi necessária ou
aplicada. Django check, drift de migrações, ping Celery, saúde dos serviços e
Evolution `open` foram confirmados. O checkout local sujo em `/opt/preconsulta`
permaneceu intacto, e a Evolution não foi reiniciada.

O evento `c50e2d8a8591bb99` continua pendente e válido até 14/12/2026 às 22:22
BRT; ainda não há prova registrada, vínculo, inbox ou reprocessamento. O convite
permanece `uncertain`, a entrevista `created` e nenhuma mensagem P1 foi enviada.
O próximo passo depende da ligação independente e da confirmação da evidência na
Aurora; nenhuma ação real de identidade ou mensagem foi feita nesta implantação.

## 36. Alternativa manual de identidade somente em homologação

Em desenvolvimento na branch `fix/whatsapp-e4-acceptance` para a PR #19, sem
merge. Acrescenta uma ação administrativa na Aurora para vincular explicitamente
um PN recebido ao paciente do convite compatível, exclusivamente quando
`PILOT_WA_TEST_IDENTITY_LINK_ENABLED=true` e
`PRECONSULTA_DEPLOYMENT_ENV=homologation`; a combinação é desligada por padrão e
nega `production`. Exige superusuário ativo, confirmação explícita de registro
fictício e justificativa. Mantém o fluxo de verificação independente por ligação.

A migration aditiva 0022 registra auditoria de evento, operador, horário,
paciente, clínica, instância, digest da identidade e justificativa. Sem heurística
do nono dígito; conflitos e duplicações são recusados. A confirmação reprocessa o
evento original pelo webhook/inbox existente e deixa o Celery seguir as transições
normais, inclusive eventual pergunta P1 pela Evolution. Nenhuma sessão é alterada
diretamente.

Validação local em SQLite temporário: `manage.py check`,
`makemigrations --check --dry-run`, `git diff --check` e 421 testes passaram; 22 testes que exigem
PostgreSQL foram ignorados. Os testes focados cobrem ambiente fechado, produção,
autorização, CSRF, confirmação de cadastro fictício, conflito, idempotência,
auditoria, inbox e P0→P1 com transporte simulado. CI PostgreSQL e implantação da
0022 continuam pendentes; o evento real não foi associado nem reprocessado.
`docs/planning/README.md` foi atualizado como referência conceitual; `docs/deploy.md`
documenta os gates e o procedimento de implantação. Nenhuma mudança ao README
principal é necessária nesta etapa.

#### Implantação controlada em homologação — 14/12/2026

O commit funcional `b739f7128502fce97d3c8ae8fa35c878bada2ed9` foi enviado à PR #19
e a CI PostgreSQL passou no run
[49204490340](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49204490340).
A PR segue aberta, sem merge, com base `feature/aurora-functional-integration`.
A implantação foi construída de um arquivo do commit em release isolado; o checkout
preexistente em `/opt/preconsulta`, que tinha alterações locais, permaneceu intacto.
A imagem de `web` e `worker` é `preconsulta-e2-app:e4-b739f71`, ID
`sha256:1c1dc06cbb333b50c46c543a453e35d51f15b4d51e000ecccfc522548a35cc2f`.

O plano listou somente a migration aditiva
`0022_alter_pilotwhatsappidentitybinding_provenance_and_more`. Antes dela, foi
validado o backup `/var/backups/preconsulta/pre-0022-20261214.dump` (modo 0600).
A migration foi aplicada. Apenas `web` e `worker` foram atualizados; ambos estão
saudáveis e o worker respondeu `pong`. Django `check`, verificação de drift de
migrations, `showmigrations` até 0022 e resposta HTTP do cartão/asset pelo túnel
foram confirmados. O container e a imagem da Evolution, o webhook, a sessão, os
bancos e os volumes não foram recriados nem alterados.

A configuração efetiva do container `web` foi conferida como
`PRECONSULTA_DEPLOYMENT_ENV=homologation` e
`PILOT_WA_TEST_IDENTITY_LINK_ENABLED=true`. A função de vinculação de teste só
pode ser concluída por superusuário ativo, com seleção do paciente apresentado,
confirmação explícita de que é um cadastro fictício controlado pelo operador e
justificativa. Não foi feita essa confirmação pelo assistente nem criada auditoria
de vínculo.

Após a implantação, a consulta sanitizada encontrou o evento original
`c50e2d8a8591bb99` ainda pendente e dentro do prazo, sem inbox ou auditoria de
vínculo. O convite permanece `uncertain`, a entrevista permanece `created`, e não
há pergunta P1 enviada. Os totais permanecem 10 pacientes, 10 consultas,
3 entrevistas, 2 documentos e 4 usuários. Portanto, a implantação preparou o
caminho, mas não aplicou consentimento nem iniciou a entrevista. A etapa pendente
é a ação explícita do operador na Aurora, somente se puder confirmar honestamente
que o cadastro selecionado é fictício e controlado; o serviço então reprocessa o
evento original e Celery executa as transições normais.

## 37. Próximo ciclo — Incremento 1 (em revisão)

Branch `feature/whatsapp-automation-i1`, baseada na referência da PR #19. Esta
entrega concentra-se no fluxo WhatsApp atual: reconcilia respostas autenticadas
que chegam depois de uma pergunta marcada `uncertain`, sem declarar o envio
anteriormente incerto como confirmado; cria agendamentos Aurora com chave de
idempotência; e, somente na homologação explicitamente habilitada, registra o
opt-in do contato fictício, prepara a sessão/convite existente e enfileira o envio
Celery após o commit. A interface oferece a opção por atendimento; salvar um
cadastro ou agendamento sem marcar o consentimento de teste não envia mensagem.
O reenvio de perguntas incertas não é automático.

O recebimento PN/LID no piloto pode reutilizar um vínculo criado por um convite
único e por resposta ACEITO válida, desde que instância, consulta ativa, clínica,
paciente, destinatário, autorização de teste e ordenação temporal coincidam. O
fluxo mantém a identidade exata recebida, sem inserir/remover dígitos; conflito,
ambiguidade, falta de autorização ou evento fora da janela preservam a mensagem
na quarentena cifrada. A precisão temporal de segundo do provedor é comparada
com o início do envio também truncado a segundos.

As novas tabelas de idempotência, autorização por atendimento e auditoria PN/LID
estão na migration aditiva 0023; não há alteração de dados existentes. O
ambiente fica fechado por padrão: `E2_WA_TEST_AUTOMATION_ENABLED=false` e
`E2_DEPLOYMENT_ENV=development` no `.env.example`; o servidor exige
`PRECONSULTA_DEPLOYMENT_ENV=homologation` além do opt-in. A feature não é política
de autorização para produção nem prova de titularidade legal do telefone.

Verificação local nesta branch: `manage.py check`, `makemigrations --check
--dry-run` e 431 testes SQLite passaram (22 testes com requisito PostgreSQL
foram ignorados); os testes cobrem agendamento idempotente, fila pós-commit,
portão homologação/produção, conflito de identidade, replay do evento original,
P0→P1 e resposta P1→P2 sem recibo exato. PR #20 permanece aberta e em rascunho,
sem merge. A CI PostgreSQL 17 passou no run
[49292694768](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49292694768).
A implantação de homologação foi feita no release isolado descrito em
`docs/deploy.md`; nenhuma mensagem real foi enviada.

Atualização da CI do PR #20: o primeiro run PostgreSQL 17 (`49291765894`)
executou 431 testes e falhou em um caso de repetição idempotente. O PostgreSQL
rejeitou `SELECT FOR UPDATE` sobre o lado anulável do `OUTER JOIN` criado por
`select_related("consultation")`. A correção mantém o lock na linha de
idempotência e carrega a consulta separadamente, com escopo de clínica. O teste
focado passou localmente em SQLite temporário; a execução PostgreSQL 17 posterior
passou. O release `i1-9ed0898` foi construído do commit `9ed0898`, migration
0023 aplicada após backup validado, e somente `web` e `worker` foram atualizados.
Checks, drift, health checks e contagens pós-deploy passaram; veja
`docs/deploy.md`. Nenhuma mensagem real foi enviada.

## 38. Incremento 2 — interpretação conversacional por IA (em desenvolvimento)

Branch local `feature/whatsapp-conversational-ai-i2`, criada em worktree
separado sobre o HEAD `a69b3867bf5ecec5e70ebad19860fb60c25146c8` do PR #20. A PR #20
e a branch I1 permanecem intactas. O incremento adiciona um adapter de chat
provider-neutral, propostas de extração com evidência literal, aplicação
condicional pelo motor E3/E5, proteção de esclarecimento repetido e correlação
entre alerta e resposta posterior para remover somente avisos operacionais já
resolvidos. Migration 0024 adiciona correlação opcional do outbound em eventos
operacionais; não altera dados já existentes.

E5 segue como fallback e a IA permanece desligada por padrão. Nenhum dos modelos
pequenos ensaiados na VM de IA pode ser ativado: Qwen2.5 0,5B ficou em 7/29 ações
corretas; Qwen3 1,7B em 6/29, com um avanço indevido; Qwen2.5 1,5B em 8/29.
Este último não extraiu fatos nem resolveu a resposta natural fictícia da P2.
Os detalhes e latências estão em `docs/ai/incremento-2.md`. Nenhuma mensagem real
foi enviada.

Os testes locais focados da camada e da regressão E9 passaram em SQLite
temporário. `manage.py check`, `makemigrations --check --dry-run`, compilação
Python, `git diff --check` e os 440 testes locais passaram (22 casos que exigem
PostgreSQL foram ignorados nessa execução local). A CI da PR #21 executou a suíte
com serviço `postgres:17` e passou no run
[49315687933](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49315687933).
A PR #21 está aberta como draft sobre `feature/whatsapp-automation-i1`; sem
merge.

A implantação versionada em homologação ainda não ocorreu. O acesso SSH à VM
`preconsulta-app` expirou durante a preparação e não foi restabelecido; banco,
serviços gerenciados, Evolution e sessão WhatsApp não foram alterados. Para
executar a avaliação E6 existente, um runner contendo apenas fixtures fictícias
foi copiado temporariamente para `/tmp` no host e no container `web`. A limpeza
desse arquivo temporário depende do retorno do SSH; nenhuma aplicação ou
configuração do container foi editada por essa cópia.

Não há protocolo clínico aprovado para classificação automática de urgência ou
sinais de alerta nos documentos disponíveis; essa capacidade não foi criada e
depende de decisão/revisão clínica. A seleção de modelo aprovado também segue
pendente. Não ligar semantic AI até benchmark E6 adequado, revisão e configuração
explícita.

## 39. Incremento 3 — Aurora Médica funcional (14/12/2026)

Branch `feature/aurora-medical-i3`, criada em worktree separado a partir de
`feature/whatsapp-conversational-ai-i2` (PR #21, HEAD `60147c4`). A implementação
adiciona workspace clínico por consulta em `/medico/atendimentos/<slug>/`, ligado
ao painel médico existente. A projeção consulta E3/E5 (respostas, evidências e
linha cronológica), E7 (documentos e OCR) e, depois de P9, os serviços E8
(publicação, revisões, correções e histórico). O endpoint de estado é sanitizado,
privado e consultado a cada 15 segundos enquanto a página está visível.

O conteúdo clínico é recalculado com `doctor_consultations` em cada requisição;
recepção e médicos sem vínculo/escopo continuam bloqueados. Antes de aceite, só
se exibe o estado operacional. Entrevistas ativas são marcadas como preliminares;
P9 não gera candidato ou publicação automaticamente. Respostas textuais,
campos estruturados, fontes, documentos/OCR, contradições e correções médicas
ficam identificados por sua origem. Perguntas futuras não são rotuladas como
ausentes; lacunas aparecem apenas quando uma resposta foi explicitamente parcial.
Não há diagnóstico, prescrição nem inferência clínica gerados pelo workspace.
Nenhuma migração foi necessária.

Evidência visual fictícia foi gerada em
`C:/Users/gabri/.codex/visualizations/2026/12/14/aurora-medical-i3-final.png`.
`check`, verificação de migrações e a suíte local passaram (451 testes; 22 casos dependentes
de recursos PostgreSQL foram ignorados no ambiente SQLite. Não há Docker
disponível localmente para PostgreSQL 17. A validação PostgreSQL depende da CI
da PR do I3; não declarar CI aprovada até execução real.

Benchmark local adicional, somente com frases fictícias, em workstation Windows
(não na VM `preconsulta-ai`): `qwen3.5:4b-q4_K_M`, 25 cenários no total, 3 passos
determinísticos excluídos da avaliação semântica, 18 propostas válidas, 5/18
correspondências exatas, 15/18 ações de backend correspondentes, um avanço
indevido (`SEM-02`), quatro falhas do provedor/contrato, latência mediana quente
5,96 s e p95 13,02 s. A resposta natural alvo P2 não atingiu correspondência
exata. O modelo não satisfaz os critérios para homologação; `E5` permanece ativo
e `PRECONSULTA_CONVERSATIONAL_AI_ENABLED=false`. O benchmark local não mede a VM
de IA (4 vCPU/~2,8 GiB) nem justifica ampliar recursos; estado e capacidade atuais
do cluster não puderam ser confirmados porque SSH a `preconsulta-app` e
`preconsulta-pve` expirou. Não houve acesso ao host Proxmox, alteração de VM ou
implantação; a migration 0024 não foi executada no ambiente compartilhado.

## 40. Aurora Médica I3.1 — consolidação e histórico da entrevista (em homologação)

Branch `feature/aurora-medical-i3-1`, derivada da base I3 `feature/aurora-medical-i3`
no SHA `d2152341f416d6b863502b8b0b9a7f2e771deaf8` (PR #22 aberta, CI PostgreSQL 17
aprovada). A I3.1 unifica o cabeçalho da agenda e workspace médico e alinha a
tipografia/editorial Aurora. Login mantém sua separação de autenticação e recebe
os mesmos tokens tipográficos. Recepção continua numa área e autorização próprias.

O workspace reconstrói a linha cronológica por todos os eventos persistidos e
mensagens de saída da sessão, em vez de depender apenas dos IDs ainda presentes
em `InterviewSession.answers`. Tentativas `response_evaluated`, inclusive relatos
parciais e ambíguos, aparecem como fontes originais não consolidadas e suas
propostas de campos são identificadas como pendentes de validação. Só respostas
`response` aceitas pelo motor alimentam os fatos confirmados por etapa. Perguntas,
repetições, solicitações de esclarecimento, eventos de avaliação e interação
posterior autenticada com envio incerto têm rótulos distintos. A interação posterior
não converte o recibo incerto em entrega confirmada.

O novo `interview_progress.project_interview_progress` é compartilhado pelo
dashboard/workspace e pela Central de Recepção. O percentual é calculado apenas
pelos resultados persistidos de P1–P8; a pergunta atual é mostrada separadamente
e não conta como concluída. Recepção recebe somente código da etapa, contagens e
percentual operacional. Nenhum conteúdo clínico foi adicionado às projeções de
recepção. A IA permanece desligada; a melhoria E5 determina campos apenas quando
há evidência textual literal nos dois exemplos fictícios de P2 e preserva o texto
integral como fonte. O limite E3 de esclarecimentos e decisão de continuidade
controlada permanecem inalterados.

Nenhuma migration, dependência ou segredo foi adicionado ao código. O override
operacional foi criado somente no diretório versionado de release.
`docs/planning/README.md` foi atualizado para descrever o contrato de projeção e a
distinção entre tentativas e respostas consolidadas. `docs/deploy.md` registra o
release e os resultados de homologação; README principal não precisou de alteração.

Validação local: os testes focados de workspace/E5 e dashboard (45 casos) e a suíte completa
(458 testes) passaram em SQLite temporário; 22 casos dependentes de PostgreSQL foram
ignorados por não haver serviço PostgreSQL local. `manage.py check`,
`makemigrations --check --dry-run`, sintaxe dos dois JS alterados e
`git diff --check` passaram. A CI PostgreSQL 17 do HEAD `b9cabec` passou no run
[49424175708](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49424175708).
O PR #23 continua aberto como draft, baseado em `feature/aurora-medical-i3`; não
houve merge. O código funcional `9cec0c0` (HEAD `b9cabec` difere apenas por este
registro documental) foi implantado na imagem
`preconsulta-e2-app:i31-9cec0c0`, ID
`sha256:94009e8734f88fa9b7fe0ef4a3b39a662b0f4d5e4a957a6c224e00d8c69f69aa`.
Somente `web` e `worker` foram atualizados a partir de release isolado; checkout
sujo, worker documental, Evolution, banco e volumes foram preservados. A migration
0024 já estava aplicada; nenhum migrate foi executado. A IA permanece desligada.
Web/worker, Django check, Celery, Evolution `open` e HTTP direto pela LAN passaram.
As contagens antes/depois foram 4 usuários, 10 consultas, 3 entrevistas e 2
documentos. A projeção do workspace reproduziu os sete textos-fonte persistidos
do atendimento de homologação; seis aparecem como não validados, o médico atribuído
pode ler e a recepção recebe bloqueio. O link específico do atendimento não é
armazenado neste documento.

A inspeção visual autenticada desktop/mobile, comportamento de atualização no
navegador e impressão PDF ainda dependem de login manual do médico; o dashboard e a
página de login estão acessíveis em LAN conforme `docs/deploy.md` seção 21. Nenhum
login foi automatizado e nenhuma mensagem foi enviada. Evolution e banco clínico
não foram modificados.

## 41. Consolidação overnight: P9, E5/I2 e Aurora Médica

Branch de trabalho `codex/lume-overnight`, baseada no HEAD da I3.1
`d809ffa80f8a2d8659f8dd673be724780d8c1505`. Esta entrega não cria migrações.

P9 passa a apresentar uma confirmação simples (`CONFIRMO`) e uma instrução de
correção por etapa, sem expor ao paciente o hash interno do resumo. O servidor
associa a confirmação à versão atual e exige evidência persistida de que a
recapitulação foi apresentada ou observada por resposta autenticada. Códigos de
versão antigos só são aceitos quando coincidem exatamente com a versão atual.
Para recibos incertos, uma resposta autenticada posterior pode demonstrar
interação, sem falsificar o recibo de entrega. Como o timestamp do provedor tem
precisão de segundos, a validação também compara o horário de recepção no
servidor com o início exato da tentativa de envio; respostas recebidas antes da
tentativa permanecem obsoletas mesmo dentro do mesmo segundo do timestamp do
provedor.

O E5/I2 agora compara esclarecimentos após normalização Unicode, caixa,
espaçamento e pontuação final. Evidências literais já validadas na mesma etapa
podem complementar uma resposta parcial posterior; contradições, tópicos fora do
escopo e propostas sem evidência continuam sem avançar a máquina E3. O benchmark
offline foi ampliado para incluir múltiplos turnos, repetição, contradição com
evidência anterior e prompt injection. Os relatórios contêm somente IDs de
fixture, classes, chaves de campos e tempos, sem texto de entrada/saída.

Triagem dos modelos na workstation, com dados fictícios e o mesmo conjunto de
30 casos (21 chamadas semânticas; P0/P9 e intenções determinísticas excluídas):

- `qwen3.5:4b-q4_K_M`: 16/21 contratos válidos; fallback 23,8%; 11 classificações
  exatas, 15 ações coincidentes, 6 conjuntos de chaves exatos e 13 respostas com
  evidência literal. Houve avanço inesperado no caso de contradição `SEM-02`,
  latência mediana 5,28 s / p95 14,42 s; caso natural P2 reconhecido. Reprovado
  pelo avanço indevido.
- `phi4-mini:3.8b-q4_K_M`: 15/21 contratos válidos; fallback 28,6%; 3
  classificações exatas, 8 ações coincidentes, 11 conjuntos de chaves exatos e
  zero avanço inesperado; latência mediana 1,41 s / p95 6,80 s. Não reconheceu o
  caso natural P2. Reprovado por compreensão insuficiente.
- `gemma3:4b`: 14/21 contratos válidos; fallback 33,3%; 3 classificações exatas,
  6 ações coincidentes, 11 conjuntos de chaves exatos e 3 respostas com evidência
  literal. Reconheceu o caso natural P2, mas teve dois avanços inesperados
  (`SEM-18` e `I2-CONTRADICTION-P6-prior`); mediana 3,15 s / p95 11,80 s.
  Reprovado pelo avanço indevido.

Nenhum modelo foi aprovado e `PRECONSULTA_CONVERSATIONAL_AI_ENABLED` permanece
`false`. A medição foi feita na workstation Windows, não na VM `preconsulta-ai`;
não houve alteração de recursos do cluster nem transferência de conteúdo clínico
real a um serviço externo. A IA segue opt-in e sujeita à validação literal,
schema, versão da sessão e confirmação E3.

A folha de estilo do workspace médico ajusta a ordem mobile para apresentar o
conteúdo clínico principal antes da coluna auxiliar e evita que rótulos do estado
quebrem palavra por palavra. Evidências visuais locais, geradas em cópia isolada
com cadastro e conversa sintéticos, ficam em `artifacts/lume-overnight/` durante
esta revisão; não são dados do ambiente compartilhado nem parte do deploy.

Validação focal: 47 testes de E9, entrevista e adaptador passaram, com um teste
PostgreSQL ignorado sob SQLite. A suíte completa passou: 462 testes, com 22
casos PostgreSQL ignorados no ambiente SQLite. `manage.py check`,
`makemigrations --check --dry-run` e `git diff --check` passaram. A CI PostgreSQL
17 passou no run `49443461919` da PR #24. O commit
`a6d37998a79d0211dfb954f21fb44bac0f501b35` está implantado na imagem
`preconsulta-e2-app:overnight-a6d3799` em release isolado
`/opt/preconsulta/releases/overnight-a6d3799`; somente web/worker foram
atualizados. A migration 0024 já estava aplicada e não havia operações
pendentes. As contagens 10 pacientes, 10 consultas, 3 entrevistas e 2 documentos
permaneceram iguais. Evolution manteve o mesmo container e estado `open`; IA
explicitamente `false`. O PR #24 continua draft, aberto e sem merge. Consulte o
relatório `docs/reports/LUME_OVERNIGHT_2026-12-15.md` para resultados finais,
limitações e roteiro de validação. Nenhum envio real foi feito.
## 42. I4 — E2E P0–P9/E8 e desbloqueio da IA conversacional

Estado: implementação na branch `codex/i4-end-to-end-ai`, derivada da base
`adb3aaa5b6787a778601e3c0bf3ebec61605e8c4` da PR #24. PR draft #25 aberta para
`codex/lume-overnight`; commit inicial `0616e02`. A execução da CI PostgreSQL 17
com Redis está pendente, sem resultado aprovado registrado até esta atualização.

O incremento adiciona `test_pilot_i4_e2e_postgres.py`, que cria agendamento pelo
serviço Aurora e percorre convite simulado, ACEITO, P1–P8, recapitulação e
CONFIRMO com worker Celery e Redis descartável, persistência PostgreSQL e
Evolution substituída por fake de transporte. O cenário inclui resposta
duplicada, pausa/retomada, resposta parcial, contradição e correção. Ele confere
que o workspace médico mostra as respostas originais, que recepção/admin não
obtêm conteúdo clínico, que P9 não publica automaticamente, e que revisão,
correção e publicação E8 exigem ação explícita do médico. O fluxo E8 usa o
consentimento simulado já existente, distinto do ACEITO de WhatsApp. Nenhum
estado de entrevista é escrito diretamente no banco pelo teste.

A camada de interpretação agora separa erros de transporte/provedor, envelope,
JSON, resposta incompleta, classificação, evidência e proposta de
esclarecimento. O schema compartilhado foi reduzido ao subconjunto compatível
com os formatos estruturados dos provedores; limites e validação de evidência
permanecem no Python. A proposta semântica não pode sobrepor a classificação
determinística E5 de resposta fora de escopo ou contraditória. Foram adicionadas
regressões e um benchmark independente fictício de múltiplos turnos, que não
registra texto de prompts ou saídas.

Validação local: `python manage.py test` passou com 471 testes e 23 skips em
SQLite. A classe I4 específica foi ignorada localmente por depender de
PostgreSQL/Redis; Docker, PostgreSQL e Redis locais não estavam disponíveis.
`python manage.py check`, `python manage.py makemigrations --check --dry-run` e
`git diff --check` passaram. A CI PostgreSQL 17 + Redis aprovou o HEAD
`7c80aae212e720f58ec26eba8b2e9bfbae48b45a` no run `49539843695`: 471 testes,
3 skips e o E2E I4 incluído. Dois runs intermediários falharam por expectativas
de estado/texto do teste e isolamento de app Celery; os asserts foram alinhados
à sequência/HTML real e cada teste passou a recarregar um worker independente.
O run final incluiu também os testes E9 antes afetados pelo worker compartilhado.

Benchmark: Qwen 3.5 9B Q4 teve contrato válido em 6/9 casos, exatidão total em
3/9 e três rejeições seguras. A resposta natural de P2 excedeu o limite de
transporte; outro caso produziu evidência não literal. A proteção E5 evitou
avanço indevido no conjunto I4 após correção, mas a compreensão e a latência não
atingem o gate. A workstation tem 24 GiB RAM e GPU RTX 3050 de 4 GiB; o modelo
local de 20B (~13 GiB) foi excluído por margem insuficiente. A VM AI, com cerca
de 2,8 GiB disponíveis conforme inventário, não oferece capacidade para 8–14B.
Nenhum endpoint externo autorizado/configurado foi usado. A flag
`PRECONSULTA_CONVERSATIONAL_AI_ENABLED` continua `false`; E5 segue ativo.

Arquitetura/deploy: nenhum modelo, dependência, migration ou variável de runtime
foi habilitada. O deploy permanece inalterado e não foi executado; a Evolution,
sessões e atendimentos compartilhados não foram tocados. README principal não
precisou de atualização; conceito, benchmark e limitações foram registrados em
`docs/ai/incremento-2.md`, `docs/planning/README.md` e no relatório I4.

O commit funcional `7c80aae` foi implantado após CI aprovada, em release isolado
`/opt/preconsulta/releases/i4-7c80aae`, somente em `web` e `worker`, sem migration
e com IA desligada. O estado detalhado está em
[`docs/deploy.md`](../deploy.md#23-i4-e2e-e-avaliacao-do-adaptador-em-homologacao)
e no [relatório I4](../reports/LUME_I4_2026-12-15.md). O banco compartilhado não
recebeu a suíte automatizada e nenhuma mensagem WhatsApp real foi enviada.

## 43. I5 — inteligência conversacional com evidência ancorada

I5 altera o contrato do adapter: o modelo pode propor valor normalizado, mas
cita literalmente uma ou mais falas fonte. Python valida campo permitido,
existência exata da citação na mensagem identificada, suporte lexical
conservador do valor e preservação de negação/incerteza. O contexto fica limitado
às oito falas anteriores da mesma entrevista; não são enviados identificadores do
paciente, consulta, clínica ou convite. Schema `json_schema` e `json_object` são
opções configuráveis, mantendo o parser estrito e a validação no domínio.

E3 continua sendo a autoridade de estado/cobertura; E5 continua decidindo
respostas fora de roteiro, contradições e fallback. Nenhuma regra de triagem,
diagnóstico ou tratamento foi incluída. A IA permanece desativada por padrão.

O benchmark independente soma 61 casos fictícios em sete diálogos multiturno
P1–P8 com respostas de acompanhamento e quatro guardas de segurança. O runner publica somente identificadores de
fixture, nomes de campo, categorias seguras e métricas, sem texto de conversa.
O formato externo OpenAI-compatible está pronto para comparação, mas nenhum
endpoint/segredo foi fornecido e nenhum dado foi transmitido externamente.

Qwen 3.5 9B Q4 em CPU-only não produziu proposta para o P2 alvo no timeout de
20 segundos (runtime reportou 6,1 GB; houve cerca de 3,1 GiB livres após sua
parada). Qwen 3.5 4B Q4 também excedeu 20 segundos no mesmo caso; o runtime
reportou 3,1 GB e deixou cerca de 6,8 GiB livres após parada. O resultado anterior
I4 do Qwen 9B foi 3/9 exatos e também não aprovou o modelo. Nenhum benchmark I5
real completo foi executado com LLM: 9B consome a margem disponível da workstation, e nenhum nó Proxmox individual tem
24 GiB para uma VM de 24–32 GiB. A VM AI atual tem cerca de 2,8 GiB. Não se
solicitou nem aplicou expansão e produção permaneceu intacta.

Estado: arquitetura de ancoragem implementada na branch
`codex/i5-conversational-intelligence`, PR draft #26 empilhada sobre #25. O
benchmark cobre 61 cenários; a regressão local passou com 483 testes e 23 skips.
A CI PostgreSQL 17 + Redis aprovou o commit inicial `9c43e18` no run
`49559247125`. Esse commit está implantado após CI no release isolado
`/opt/preconsulta/releases/i5-9c43e18`, imagem
`preconsulta-e2-app:i5-9c43e18`, somente `web` e `worker`, sem migration e com
`PRECONSULTA_CONVERSATIONAL_AI_ENABLED=false`. O checkout sujo
`/opt/preconsulta`, Evolution, sessão, dados e volumes foram preservados.

Sem modelo aprovado: Qwen 3.5 9B e 4B excederam 20 s no P2 CPU-only; o 9B I4
anterior obteve 3/9 exatos. Não houve execução completa dos 61 casos com LLM,
nem benchmark externo. Próximo gate: infraestrutura de homologação com margem,
execução dos 61 casos por candidato, revisão clínica/produto e autorização de
uso de dados para qualquer endpoint externo. Manter E5 ativo e a IA desligada.

## 44. I5.1 — desbloqueio da infraestrutura de inferência

Branch `codex/i51-inference-lab`, criada sobre o HEAD da PR #26
(`7ddb6769d0ad7338eb895e0cf063cd907b025243`), commit I5.1
`3efe7d9e7d3448d404baa4569175a1583a4e9ac1`. PR #27 draft aberta, baseada em
`codex/i5-conversational-intelligence` (PR #26); sem merge. A PR #26 permanece
aberta/draft, baseada na PR #25, com CI PostgreSQL 17 aprovada no run
`49561466027`.

**Escopo:** somente o cluster experimental de desktops autorizado no complemento.
Nenhum servidor de produção da Controlsul foi acessado, testado ou modificado.

### Inventário experimental

Proxmox VE 9.3.1, quorum ativo, cinco nós online, Ceph `HEALTH_OK`. A API foi
consultada com o token já provisionado e a CA pública, mantendo verificação TLS.
Resumo instantâneo (GiB; diferença `total − usado` é apenas estimativa, não
reserva garantida):

| Nó de laboratório | CPU | Threads | RAM total | Usada | Diferença estimada | Carga de CPU |
|---|---|---:|---:|---:|---:|---:|
| node01 | Intel i3-4170 | 4 | 7,63 | 2,59 | 5,04 | 1,2% |
| node02 | Intel i7-2600 | 8 | 15,52 | 11,28 | 4,23 | 7,5% |
| node03 | Intel i5-12400 | 12 | 7,54 | 5,90 | 1,64 | 13,8% |
| node04 | CPU não retornada pelo endpoint de status | 4 vCPU reportadas | 7,72 | 2,54 | 5,18 | 2,5% |
| node05 | AMD Ryzen 5 2400G | 8 | 5,72 | 2,84 | 2,88 | 1,1% |

O endpoint de status do node04 expirou; não inferir seu modelo físico. O maior nó
tem 15,52 GiB totais. O Ceph tinha aproximadamente 2.943 GiB totais, 2.926 GiB
disponíveis e 17 GiB usados no snapshot; storage não é o gargalo. O gargalo é
RAM local fragmentada e pouca margem no nó que hospeda a VM AI. Recursos livres
entre nós não formam memória para uma VM. Nenhuma VM temporária foi criada e não
redimensionamos VM, Ceph, pool, rede nem storage.

VM `preconsulta-ai`: 4 vCPU, 3 GiB alocados, 2,8 GiB vistos pelo guest, 4 threads
visíveis, uma topologia NUMA, sem swap e 51 GiB livres no disco de 59 GiB.
Ollama 0.40.22 ativo em CPU; modelos locais Q4_K_M: Qwen2.5 0.5B, Qwen2.5 1.5B
e Qwen3 tag 1.7B (metadados informam 2,0B parâmetros). A API de Ollama respondeu
na VM AI e pela VM da aplicação; a rota direta do host node01 à VM AI expirou.
Ollama reportou runner `llamacpp`, portanto não instalamos llama.cpp separado.
VM app e AI permaneceram ligadas; o endpoint Django interno respondeu HTTP 200.

### Benchmark e diagnóstico funcional

Qwen2.5 1.5B Q4_K_M executou os 61 casos fictícios da I5 em sequência e CPU-only.
Resultado: 9 propostas passaram o contrato de resposta, 1/61 exato em todos os
gates, 52 fallbacks, zero avanço indevido. Classificação correta 38/61;
conjuntos de campos corretos 20/61; evidência correta 1/61; ações corretas
39/61. Por etapa: P1 1/8 exato; P2–P8 0 casos exatos. Erros sanitizados: 30
valores sem suporte lexical, 10 respostas incompletas, 8 formas de evidência
inválidas, 3 evidências sem âncora e 1 esclarecimento inseguro. Mediana 33,6 s,
p95 64,9 s, TTFT mediano 14,0 s e 6,72 tokens/s; mediana de carregamento 1 ms
com o modelo aquecido. Uma chamada fria posterior carregou em 14,3 s. O candidato
não passa qualidade funcional.

Qwen3 1.7B (2,0B parâmetros Q4_K_M) não completou a suíte: sete inferências
foram observadas antes de um OOM no cgroup Ollama limitado a 2 GiB; as demais
respostas do processo que morreu são falha de transporte e não entram em métrica
semântica. Kernel registrou `llama-server` morto a ~2,07 GiB RSS. Com contexto
512, o caso P2 levou 92,7 s, mas foi rejeitado por valor sem suporte, com TTFT
55,6 s e 5,39 tokens/s; o cgroup chegou a ~2,146 GiB, perto do limite. Não
repetimos a suíte nesse estado. Qwen2.5 0.5B falhou o P2 natural por resposta
incompleta em 66,5 s e classificou incorretamente o sentinela de prompt em 8,5 s;
foi excluído sem executar os 61.

### Código, segurança e validação

O runner agora tem timeout diagnóstico limitado (300 s padrão, máximo 600 s),
contexto configurável 512–2048, streaming e métricas sanitizadas de primeiro
conteúdo/carga/tokens; o runtime segue não-streaming e com teto de 20 s. O schema
agora requer ao menos uma evidência, alinhado à validação Python. Em comparação
no caso `d01-natural-p1`, isso trocou `invalid_evidence_shape` por resposta
estruturalmente válida, mas campos e evidência ainda incorretos; sem ganho de
exatidão. Erros do validador agora distinguem campo não permitido, valor inválido
e formato de evidência. `PRECONSULTA_CONVERSATIONAL_AI_ENABLED=false`; E5 segue
fallback. Nenhum dado clínico real, endpoint externo, segredo, mensagem WhatsApp
ou chamada de IA em atendimento real foi usado.

Regressão local: `python manage.py check` sem problemas,
`makemigrations --check --dry-run` sem alterações e suíte Django completa com
487 testes aprovados e 23 ignorados, usando SQLite em memória. CI PostgreSQL 17
passou no run `49588310634`. O commit foi implantado em release isolado
`/opt/preconsulta/releases/i51-3efe7d9`; somente `web` e `worker` foram
recriados. Sem migrations novas, nenhuma migration foi aplicada. O flag de IA
continua false; Evolution, banco, Redis, document-worker, sessão, webhook e dados
foram preservados. O relatório detalhado está em
[`docs/reports/LUME_I5_1_2026-12-15.md`](../reports/LUME_I5_1_2026-12-15.md).
Nenhum modelo foi aprovado; não aumentamos timeout operacional, limite de cgroup,
recursos da VM ou concorrência. Próximo passo: testar estratégias de extração em
etapas e contexto compacto em subsets diagnósticos, medindo ganho sem afrouxar
evidências; E5 permanece ativo e a IA desligada.

## 45. I5.2 — baseline semântico e estabilidade E2E

Branch `codex/i52-semantic-simplification`, derivada do HEAD da PR #27
(`c1d6791721a6f63e541bc30628567707a692620d`). A PR draft desta etapa depende da
PR #27; nenhuma PR foi integrada. O trabalho usa exclusivamente o cluster
experimental de desktops, dados fictícios e o modelo local Qwen2.5 1.5B. Nenhum
servidor Controlsul, atendimento real ou envio WhatsApp foi usado.

O baseline E5, executado sem provider/modelo, foi 19/61 casos exatos, 33/61
classificações corretas, 20/61 conjuntos de campos corretos e 34/61 ações
corretas; 2 casos eram incompletos/ambíguos, o sentinela de conflito permaneceu
em esclarecimento e houve zero avanço indevido. Esses resultados são do E5 e não
contam como acertos de IA.

O recorte diagnóstico I5 atual (5 casos) aprovou 0 contratos e teve 1/5 casos
completamente resolvidos pelo E5. Extract-only com contexto completo aprovou
1/5 contratos; um contexto compacto inicial aprovou 3/5, mas uma repetição
compacta aprovou 2/5 e um terceiro recorte 2/3 sem extrair campo correto. Nenhum
recorte produziu caso híbrido exato ou evidência igual ao trecho-oráculo. O p95
dos recortes compactos continuou acima do limite operacional de 20 s. O contrato
simplificado não demonstrou ganho consistente; Qwen2.5 1.5B permanece reprovado
para entrevista conversacional. O extrator está disponível somente no benchmark
offline, sem integração ao worker/E3; a flag compartilhada continua desligada.

A implementação passou em 33 testes puros de benchmark/adaptador executados no
host de laboratório. `preconsultas.test_pilot_i4_e2e_postgres` espera tanto a
transição quanto uma nova saída aceita da pergunta atual, em `awaiting_answer`.
A saída é correlacionada pelo atendimento, pergunta e tentativa recém-criada;
sua revisão pode anteceder a revisão atual da sessão, pois `present` avança a
sessão após a aceitação. A primeira CI encontrou e corrigiu uma igualdade de
revisão incorreta no helper do teste. O workflow CI repete esse E2E três vezes
em PostgreSQL 17/Redis antes da suíte completa. No run `49614133962` do HEAD
`fd26ceb07188f13ceb2dd8d97c333d2b1a08dcf0`, as três repetições passaram em
3,412 s, 3,252 s e 3,400 s; a suíte PostgreSQL 17/Redis passou com 496 testes e
3 ignorados. A causa do helper foi corrigida e validada nessa execução. O código
`80ac8ccd1d2ef7e1ff1b7216d76ca48e26ebee13` foi implantado em release isolado
após a CI do mesmo SHA passar no run `49615098574`; somente web e worker foram
atualizados, sem migration, mantendo IA desligada e os serviços de canal/dados
inalterados. A PR #28 continua draft, aberta, baseada na PR #27 e sem merge.
Detalhes e métricas estão em
[`docs/reports/LUME_I5_2_2026-12-15.md`](../reports/LUME_I5_2_2026-12-15.md).

## 46. I6 — consolidação funcional do piloto (16/12/2026)

Branch `codex/i6-pilot-consolidation`, derivada do HEAD
`effb644b36c066be24117245097ca268c2f6b3f3` da PR #28. PR draft #29 aberta sobre
#28, HEAD funcional `0bf48ab8241b7f0b35076462868519a5279d6ed4`; nenhuma base foi
alterada e nenhum merge foi realizado. A CI do código funcional passou no run
[49785065322](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49785065322).
Após o registro operacional em commit documental `29547a86f52ac38141c5ea0e17654e8e25805f98`,
a CI do HEAD também passou no run
[49787355244](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49787355244):
E2E I4 repetido sobre PostgreSQL 17.12/Redis e 499 testes aprovados, 3 ignorados.
Revisão humana ainda pendente.

O trabalho I6 melhora a redação determinística do roteiro para novas sessões
(`generic-2`), com exemplos, texto livre preservado e esclarecimentos específicos
por etapa. E3 continua controlando transições; respostas originais e sessões
existentes permanecem versionadas, sem reinterpretação retroativa. O limite de
esclarecimentos e o fluxo de resposta parcial/decisão explícita existentes são
mantidos. A melhoria de E8 harmoniza a página médica de revisão/publicação com o
shell Aurora, usa rótulos legíveis e mantém proveniência sob demanda; a versão
publicada não é repetida como se fosse um candidato novo. Não houve mudança em
modelos, migrações, regras de publicação, permissões ou serviços externos.

Validação local no worktree isolado: `manage.py check` aprovado;
`makemigrations --check --dry-run` sem alterações; suíte Django com SQLite
temporário isolado, 499 testes aprovados e 23 ignorados por requisitos de ambiente/backend;
regressão específica da tela E8 aprovada e `git diff --check` limpo. A validação
visual autenticada Playwright usou somente dados fictícios e banco SQLite
temporário: login, agenda médica, workspace, revisão/publicação, Central da
Recepção, layout desktop/mobile e bloqueio HTTP 403 da recepção ao conteúdo
clínico. Capturas locais ficam em `artifacts/i6-visual/` e não são versionadas.

Após a CI, o commit `0bf48ab8241b7f0b35076462868519a5279d6ed4` foi implantado
no cluster experimental de desktops por release isolado
`/opt/preconsulta/releases/i6-0bf48ab`, imagem
`preconsulta-e2-app:i6-0bf48ab` (`sha256:d234438c485f7759ad5e89bc58193a3add74d37ddc6f2f51b6dcbb4027ddc03c`).
Somente `web` e `worker` foram recriados. O checkout sujo `/opt/preconsulta`
permaneceu intacto. Não foi executada migração: `0024` já estava aplicada e
`makemigrations --check --dry-run` não encontrou drift. `manage.py check`, Celery
`pong` e HTTP 200 no login passaram. Web e worker estão saudáveis na imagem I6;
document-worker, Evolution, PostgreSQL e Redis mantiveram seus containers. A
Evolution manteve o ID anterior. A flag de IA segue `false` em web e worker.
Contagens somente de leitura após deploy: 10 consultas, 3 entrevistas e 2
documentos. Nenhuma mensagem foi enviada nem os volumes/dados alterados.

`AGENTS.md`, CONTRIBUTING, conceito e deploy foram revisados. HANDOFF e FLOWS
foram ajustados para refletir a versão do roteiro e a preservação do snapshot.
Não é necessária alteração operacional em `docs/deploy.md`: não há dependências,
configurações ou migrações novas. README e planejamento geral não precisam de
duplicação adicional.

**Estado da IA:** preparada para futura integração arquitetural, mas desabilitada;
Qwen2.5 1.5B foi reprovado na I5.2 e não participa do runtime operacional. Nenhum
novo experimento de modelo, prompt, hardware ou quantização foi iniciado.

**Integração proposta (sem executar merges):** integrar #8 à `main`; atualizar e
revalidar #9–#14 em ordem (#9, #10, #11, #12, #13, #14), mantendo #15 como o
merge de E7 já incorporado em `chore/pre-ai-handoff`; então atualizar a base de
#16 para `main` e integrar #16, #17, #18, #19, #20, #21, #22, #23, #24, #25,
#26, #27, #28 e I6 em sequência. Antes de cada merge: CI verde no HEAD e na base
atualizada, sem conflitos, revisão humana vigente e aprovação exigida pela
proteção. #15 já está incorporada em `chore/pre-ai-handoff`; #14 é o handoff
dessa base, e sua revisão/CI também precisam ser confirmadas antes de integrá-la.
Não integrar uma pilha inteira sem revalidar aprovações após cada atualização de
base.

**Rollback de homologação:** manter a imagem e o release anterior identificados
por tag/digest; em falha, reverter apenas web/worker para essa imagem, sem reset
do checkout sujo, sem remoção de volumes, sem rollback destrutivo de dados. I6
não adiciona migration. PR #29 aguarda revisão humana; a CI PostgreSQL 17/Redis
do HEAD atual precisa permanecer aprovada após quaisquer novos commits. A
implantação isolada descrita acima ocorreu após CI verde. Nunca usar
infraestrutura de produção da Controlsul.

## 47. I6.1 — cancelamento transacional para homologação (16/12/2026)

Na branch `codex/i6-pilot-consolidation`, esta correção acrescenta um serviço
reutilizável que cancela a entrevista via E3 e desativa atomicamente convite e
saídas pendentes. Recibos aceitos e incertos são preservados; qualquer convite
ou mensagem ainda em `sending` bloqueia a operação, sem mascarar um POST externo
em curso. O caminho verifica ator autorizado e revisão corrente. O diagnóstico
`cancel_pilot_interview` é somente leitura por padrão; execução requer ID
confirmado, revisão atual e justificativa. Não há migration.

A homologação deve carregar um overlay Compose específico para `web` e `worker`
com `PRECONSULTA_DEPLOYMENT_ENV=homologation` e
`PILOT_WA_TEST_AUTOMATION_ENABLED=true`. O I6 implantado não carregava o override
porque sua composição continha apenas Compose base/E4/imagem; os env files
presentes não definiam as flags e a aplicação usou corretamente os defaults
seguros. A alteração operacional não modifica defaults nem contém credenciais.

A sessão fictícia 3 não deve ser cancelada nesta etapa sem autorização posterior
expressa. Também não se cria consulta, entrevista ou mensagem automaticamente.
Depois do encerramento autorizado, a recepção pode cadastrar uma nova consulta
para o mesmo paciente/clínica/médica e, se for o teste controlado, marcar a
autorização explícita de convite. E9 cria nova sessão `generic-2`; eventos
anteriores à abertura do novo convite são rejeitados. Mensagens livres tardias
que cheguem depois do início da nova entrevista são indistinguíveis da sessão
atual sem identificador de sessão no protocolo; essa limitação permanece visível
e não será mascarada por heurística de identidade.

O fechamento do incremento depende de testes PostgreSQL 17/Redis, regressão E4,
E9, I4/P9/E8, CI verde no HEAD publicado e verificação do release isolado no
cluster experimental. Não acessar infraestrutura de produção da Controlsul; não
fazer merge automático.

## 48. I6.2 — aceite WhatsApp sem código e recuperação da quarentena (16/12/2026)

O trabalho continua na branch existente `codex/i6-pilot-consolidation`, PR #29,
sem criar PR nova ou integrar branches. A auditoria do atendimento de
homologação encontrou convite com resultado do provedor `uncertain`, evento
`MESSAGES_UPSERT` autenticado preservado na quarentena, remetente sem PN exato
para o telefone canônico, nenhum registro no inbox, nenhuma execução Celery do
aceite e sessão corrente ainda em P0. Portanto ainda não havia consentimento
aplicado nem pergunta P1; o aviso de envio refletia o recibo incerto, não uma
falha do webhook ou do worker.

A associação automática legada não resolveu o evento porque a notificação
continha mais de um identificador PN e o algoritmo exige uma identidade única;
além disso, o caminho antigo encerrava a análise ao encontrar vínculo
preexistente, mesmo quando era do paciente correto. A nova recuperação não usa
heurística: a ação na Central exige homologação explicitamente habilitada,
allowlist do cadastro fictício, autorização de contato dessa consulta,
atendente de recepção da clínica, evento pendente/recente, convite e timestamp
compatíveis e ausência de vínculo conflitante. Reutiliza vínculos exatos do
mesmo paciente, grava auditoria, reprocessa o evento original e deixa a transição
P0 e a fila P1 para os serviços normais.

Convites novos passam a dizer apenas que o participante pode responder
`CONFIRMO` ou `RECUSO`; o código interno permanece para convites legados, mas
não é mostrado. A decisão sem código só é roteada a uma única sessão elegível
para o destino exato. P0 e P9 usam estado/pergunta corrente distintos. Eventos
antigos, duplicados, sessões canceladas ou sessões simultâneas não podem ser
escolhidos por aproximação. A CI E2E existente cobre P9 sem código e os novos
testes focados cobrem P0; o envio P1 ocorre somente como consequência explícita
do clique da recepção na recuperação, não por deploy, polling ou abertura da
tela. O recibo original permanece incerto mesmo se uma interação posterior
demonstrar que o participante recebeu algo.

As regressões focadas passaram em SQLite temporário, incluindo `CONFIRMO` P0
após convite incerto, recusa P0, rejeição de sessões ambíguas, ação CSRF da
recepção que reutiliza vínculo do mesmo paciente, reprocessamento do evento
preservado sem código, idempotência e bloqueio em produção. A CI real PostgreSQL
17/Redis passou no run
[49860035594](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49860035594):
checks, migrations, `load_demo` duas vezes, três repetições do E2E I4 e suíte
Django. Não foi criada migration.

O commit `d17ca2218ee4ae47f82a76385949d4e9ad630ecb` foi implantado em release
isolado `/opt/preconsulta/releases/i62-d17ca22`, imagem
`preconsulta-e2-app:i62-d17ca22`. Somente `web` e `worker` foram recriados.
O checkout sujo `/opt/preconsulta`, os bancos, volumes, document-worker e
Evolution foram preservados; a Evolution manteve o mesmo container e estado
saudável. `PRECONSULTA_CONVERSATIONAL_AI_ENABLED=false` permanece nos dois
serviços. Após a implantação, Django check e drift passaram. O banco mantém 11
consultas, 4 entrevistas e 2 documentos.

Uma consulta read-only com o serviço de listagem da aplicação encontrou um
único evento recente elegível para a recepção `recepcao.demo`; o evento continua
pendente, o convite continua `uncertain`, a sessão está em P0 e não há mensagem
P1 na outbox. A apresentação da Central não alterou nada. O túnel local
`http://127.0.0.1:18000` respondeu HTTP 200. Falta a ação explícita de um
operador de recepção autenticado em Central → **Corrigir vínculo e continuar**.
Esse POST revalida os limites, cria/reutiliza o vínculo auditável e reprocessa
o evento original pelo inbox/Celery/E3; só então P1 poderá ser enfileirada e
enviada como consequência do aceite. Nenhum convite foi reenviado, nenhum
estado foi editado diretamente e nenhuma mensagem foi enviada no deploy.

A recuperação é restrita à homologação, ao paciente demonstrativo explicitamente
allowlisted e à consulta com autorização de contato. Ela não comprova identidade
para uso clínico real. Depois do aceite, a entrevista antiga P2 do mesmo
participante continua preservada; respostas livres sem código podem ser
ambíguas se mais de uma sessão permanecer ativa e exigem decisão operacional
explícita.

## 49. I6.4 — integração Groq e demonstração conversacional (16/12/2026)

Trabalho em andamento em worktree isolado na branch `codex/i64-groq-demo`,
baseado no HEAD `e99f2a59f2ebf8d06d068c216cbc4a0a5ed29e72` da PR #29. O worktree
anterior `codex/i6-pilot-consolidation` permanece preservado com sua única
alteração local não commitada em `preconsultas/answer_evaluation.py`; ela não foi
copiada nem alterada.

Implementação em revisão: suporte opcional a `reasoning_effort`; schema de saída
ajustado para o subconjunto estrito documentado da Groq, mantendo evidência
obrigatória na validação Python; segredo injetado somente no worker; gate
auditável, reversível e por sessão demonstrativa que exige homologação,
allowlists, operador ativo, convite aceito e autorização de contato fictício.
E3 continua controlador, E5 fallback. Foi acrescentada migration aditiva
`0025_pilot_conversational_ai_session_gate_event`. Nenhum runtime compartilhado,
Evolution, banco ou entrevista foi alterado.

O catálogo Groq foi consultado sem revelar segredo. A primeira requisição foi
bloqueada pela borda HTTP; a tentativa com User-Agent explícito alcançou a API,
que retornou HTTP 401 e foi classificada como chave rejeitada. Nenhuma chamada
de chat foi feita. Modelo, schema em produção, latência e interpretação ainda
não estão validados; por isso a IA permanece desligada e o piloto não está
pronto para a demonstração conversacional. Nenhuma resposta ou mensagem
WhatsApp foi enviada.

`manage.py check`, `makemigrations --check --dry-run`, testes focados (27) e a
suíte Django local (523 testes, 24 skips de infraestrutura) passaram em SQLite
temporário. `git diff --check` passou. O commit `2e59897ad5ed3f97e169408b0e6bad8d96abd244`
foi enviado por fast-forward para a branch já ligada à PR #29. CI PostgreSQL
17/Redis passou no run [49876376226](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49876376226),
incluindo checks, migration, carga demo idempotente, três repetições do E2E I4
e suíte Django. A PR #29 permanece draft e aberta; não houve implantação porque
a API rejeitou a chave antes de uma chamada de chat. Este Windows não tem
Docker/Compose nem PyYAML para validar a composição por execução local. Próximo
passo: corrigir o segredo operacional fora do Git e validar a Groq com dados
fictícios; manter E5 até contrato, evidências, fallback, latência e isolamento
por sessão passarem.
README e `docs/planning/README.md` foram revisados e não requerem mudança nesta
etapa; arquitetura e operação foram registradas em `docs/ai/incremento-2.md` e
`docs/deploy.md`.

Na retomada, a credencial passou no catálogo. O Qwen 3.8 27B passou no caso P2
principal (537 ms) e nos casos de resposta parcial, complemento e negação. O
validador recusou as propostas dos casos informal e de início desconhecido,
que seguem pelo fallback. A faixa das seis chamadas foi 537–1184 ms.
O worker não transmite relatos anteriores à concessão. A entrevista e as
evidências continuam preservadas no banco.

## 50. Aurora original como demonstração funcional — em validação

Branch curta `codex/aurora-original-demo`, derivada do HEAD `fe3cc6e` da PR #29.
Foram recuperadas seis páginas autocontidas do artefato Astra em
`C:\Users\gabri\.codex\visualizations\2026\09\14\01a0a069-353a-7723-a546-fde993717de6\Lume-E9`.
As cópias originais de `site/` não foram editadas; hashes SHA-256 são verificados
por teste. Handoffs e fontes usadas para gerar as versões estão em
`preconsultas/aurora_original/source/`.

O novo portal `/demo/` serve Central da Recepção, Novo Agendamento, Gestão de
Pacientes, Acompanhamento Operacional, Dashboard Médico e Workspace Médico.
As interações das páginas são demonstrações no navegador e não alteram banco,
entrevista ou transporte. A ponte opcional à consulta demonstrativa usa a
autorização médica existente e expõe somente etapa/revisão/progresso no cartão;
o link abre o workspace médico já protegido. `AURORA_DEMO_CONSULTATION_ID` é
configuração privada opcional restrita ao web. Sem vínculo de médico ativo a
ponte fica oculta. Não há migration nem motor novo.

O marco de IA registrado no mesmo ciclo foi confirmado por metadados auditados:
release `i64-fe3cc6e`; gate do worker limitado à consulta 20/sessão 4, ativado em
16/12/2026 às 16:17:31 (America/Sao_Paulo), no estado P2/revisão 6. O web ficou
desligado. O primeiro processamento aceito pelo validador foi em P3 às 16:28:26,
modelo `qwen/qwen3.8-27b`, latência 546 ms; outro ocorreu em P5 às 16:30:24,
latência 1.594 ms. Nenhum texto clínico ou segredo foi copiado. Essa ativação
restrita não representa homologação geral do modelo.

Validação local: `manage.py check`, `makemigrations --check --dry-run`, sete
testes focados, e Playwright autenticado desktop/mobile passaram; seis páginas
retornaram HTTP 200, sem erro de console, falha de rede ou requisição a serviço
externo. Capturas fictícias foram geradas em `artifacts/aurora-original-*` e
comparadas em viewport responsivo. CI PostgreSQL 17 e implantação em release
isolado foram concluídos após corrigir a normalização de finais de linha no Git.
A branch é `codex/aurora-original-demo`; commit funcional implantado
`70748b51793b702014a3e8b264f89263cfe13e9b`; PR #30 continua draft e aberto, sem
merge. CI PostgreSQL 17/Redis passou no run
`49913121357` (2m17s), incluindo migrações, carga fictícia idempotente,
regressão E2E I4 e suíte Django.

Homologação: release isolado `/opt/preconsulta/releases/aurora-original-70748b5`,
imagem `preconsulta-e2-app:aurora-70748b5` (`sha256:5aed1b5991437ff2cdaafebc54a1ec8aa7c0475c1d9183949172a93f3a7e7ea1`).
Somente `web` foi recriado; worker, worker documental, Evolution, PostgreSQL,
Redis, volumes e pareamento foram preservados. Não houve migration pendente.
Antes e depois da atualização, o banco manteve 11 consultas, 4 entrevistas e 2
documentos. A consulta demonstrativa configurada existe e permanece acessível
somente ao médico vinculado. O portal responde pelo túnel em
`http://127.0.0.1:18000/demo/` e exige login. A tela de login respondeu HTTP 200;
sem autenticação, `/demo/` redireciona para o login. A avaliação autenticada
visual já havia passado com Playwright local, desktop e mobile. O túnel SSH
permaneceu ativo; nenhum WhatsApp foi enviado e nenhum merge foi feito.

## I6.5 — Contexto da entrevista e refinamento Groq

A branch `codex/i65-semantic-refinement` parte da PR #30. Na sessão 4, as
primeiras respostas de P3, P5 e P6 coincidiram com recibos incertos: o worker
tentava interpretar antes de registrar a evidência de apresentação. O E5
registrou as três como ambíguas. Os complementos de P3 e P5 tiveram propostas
Groq aceitas. A alteração permite aplicar a proposta vinculada ao mesmo envio
quando a única revisão intermediária registra a interação autenticada.

P5 e P6 aceitam negativas curtas citadas por inteiro, preservando desconhecimento
e recusa. Em P5, a informação de uso é guardada e o nome pode ser pedido como
complemento. Dose e frequência continuam opcionais. O contexto reutiliza os
turnos autorizados da sessão e os números de referência são revalidados sob
bloqueio. O contrato preserva as citações literais e a decisão de transição no E3.

Não há dependência, configuração ou migração nova. A implantação utiliza o
procedimento de release isolado já descrito em deploy, atualizando somente o
worker. Os checks locais e os testes focados usam dados fictícios. A PR deve
passar pela CI PostgreSQL/Redis antes da implantação.

## I6.6 — Concessão automática da Groq em homologação

`codex/i66-groq-auto` parte da PR #31. A política aprova contatos fictícios por
paciente, clínica, instância e telefone, sem fixar números de consulta ou sessão.
O aceite verificado de P0 grava uma concessão individual antes de P1. Revogação
por sessão e desligamento global permanecem disponíveis. Respostas de identidade
incerta e históricos de outras entrevistas ficam fora da inferência. Contatos com
duas entrevistas ativas não são roteados por aproximação. A migração 0026
acrescenta a comprovação do inbox de modo aditivo. O roteiro local e a Aurora
original permanecem disponíveis. Veja [operação em homologação](../deploy.md#28-i66--groq-automática-para-contatos-fictícios-aprovados).

## 51. Integração funcional da Aurora A1–A3 — homologação implantada (16/12/2026)

A branch `codex/aurora-functional-a1-a3` parte da PR #32 (`codex/i66-groq-auto`,
base local `e8285482f61d3418d0bb6daff13c90801f37c750`). A Central da Recepção
existente já consome serviços reais de pacientes, clínicas, médicos, consultas,
conflitos, agenda, acompanhamento operacional, convites confirmados, recuperação
de convites incertos e verificação de identidade em quarentena. A nova rota
`/aurora/` aponta para essa aplicação autenticada; os endpoints continuam no app
`preconsultas` e respeitam os escopos de recepção. A tela não carrega dados locais
ou fictícios como fallback: erro de API aparece ao operador.

`/demo/` e as seis páginas Astra em `preconsultas/aurora_original/site/` seguem
intactas e sem persistência. Esta etapa ainda não declara identidade pixel a pixel:
o frontend integrado reaproveita a Central funcional já existente, e a adaptação
de cada artefato aprovado à API (incluindo Agenda, Diretório e Acompanhamento)
precisa de validação visual Playwright antes da aceitação definitiva.

A administração de homologação pode, sob flag explícita e operador staff
configurado, autorizar ou revogar um contato demonstrativo pela Aurora. A trilha
é append-only e guarda HMAC por paciente, clínica e instância, sem expor o telefone
completo. A concessão não envia mensagens, não substitui o aceite/identidade e
não concede acesso clínico ou gate por sessão. Uma revogação persistida prevalece
sobre a allowlist antiga e permanece válida mesmo se o cadastro mudar de telefone.
Migration 0027 cria somente a tabela de auditoria com restrição para confirmação
fictícia; nenhum registro compartilhado foi migrado nesta etapa.

Validação: `check`, `makemigrations --check --dry-run` e 546 testes Django
passaram em SQLite temporário; 24 testes específicos de PostgreSQL foram
ignorados nesse backend. Os grupos de recepção, política Groq, E4/E9 e identidade
somaram 126 testes focados aprovados. Em PostgreSQL 17/Redis isolados, 129 testes
focados passaram (um teste PostgreSQL foi executado separadamente porque exige
`I4_CELERY_BROKER_URL`); o E2E completo agendamento → convite simulado → P0–P9 →
publicação E8 passou em execução separada. Os testes não enviaram mensagens reais.

Homologação implantada na VM `preconsulta-app` em release isolado
`/opt/preconsulta/releases/aurora-a1-a3-d67a07f`, imagem
`preconsulta-e2-app:aurora-a1-a3-d67a07f`, código funcional do commit
`d67a07f125820af9b7fde8086a622ec91a85db3a`. A migration aditiva 0027 foi aplicada
após backup PostgreSQL verificado. Somente web e worker foram atualizados; ambos
estão saudáveis. PostgreSQL 17.11, Redis, Evolution E4 e worker documental
continuaram saudáveis e sem atualização. No momento da verificação havia 11
pacientes, 16 consultas, 5 entrevistas e 2 documentos, e `manage.py check` passou.
`/aurora/` retorna redirecionamento para login, `/accounts/login/` responde 200 e
`/demo/` permanece autenticada e intacta. A política administrativa de contatos
Groq está habilitada somente em homologação pelo override privado; a IA
conversacional permanece desligada (`PRECONSULTA_CONVERSATIONAL_AI_ENABLED=false`).

Limites antes de chamar o trabalho de integração definitiva concluído: Playwright
autenticado desktop/mobile não foi executado porque o pacote/browser Playwright
não está disponível neste Windows; não há CI GitHub associada a esta branch local,
pois não foi feito push nem criada PR. `/aurora/` reaproveita a Central funcional
existente, mas ainda requer validação visual contra cada artefato Astra aprovado;
esta implantação não declara fidelidade pixel a pixel nem substituição integral
de cada protótipo original. A URL no túnel local é `http://127.0.0.1:18000/aurora/`.

## 52. Consolidação Astra Aurora — PR #33 draft, release em homologação (17/12/2026)

Trabalho na branch existente `codex/aurora-astra-reception`, baseada no HEAD
`d3a22f88149733dc92faf0aa3a41e026f4ad69d9` (A1–A3/I6.6). Nenhuma branch ou
worktree foi substituída. A implementação local direciona `/` à Central `/aurora/`,
mantém APIs e operações de recepção existentes, acrescenta prioridade operacional
auditada (migration aditiva 0028), consolida agenda/workspace médicos em templates
Aurora e preserva os seis protótipos Astra originais e seus bytes. URLs legadas de
recepção permanecem compatíveis; a agenda médica agora aponta para o workspace
Aurora tanto no trilho lateral quanto no cartão da consulta pronta. Não há merge.

Validação local em banco de testes SQLite: `manage.py check` sem problemas;
`makemigrations --check --dry-run` sem alterações de modelo pendentes; suíte
Django: **551 testes aprovados, 24 ignorados** por exigirem PostgreSQL; quatro
testes do componente de telefone passaram; `node --check` passou nos quatro
scripts alterados; `git diff --check` passou. A CI PostgreSQL 17/Redis passou nos
commits `7b4e20a254f0da36bc4fcfea7bbeba1386589386` (run `50067076001`) e
`31a068d2148f1a4285f0bc0b01031a565f87cf68` (run `50068040583`).

Validação funcional de navegador anterior usou contas e banco SQLite temporários
com dados fictícios: recepção abriu Central, agenda, diretório/perfil, edição e
novo agendamento; uma entrada telefônica incompleta bloqueou salvamento. Médico
abriu agenda e workspace; sem consentimento, o workspace exibiu estado seguro sem
conteúdo clínico. Nenhum formulário foi salvo e nenhuma mensagem foi enviada.
Playwright não está instalado neste Windows. A captura final desktop/mobile do
Edge falhou no helper de acessibilidade; a revisão visual autenticada do release
remoto ainda está pendente. Não declarar fidelidade pixel a pixel antes dessa
comparação.

A PR #33 está aberta como draft sobre `codex/i66-groq-auto`:
https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/33.
A validação remota confirmou SSH interno após a VPN ser desligada. O commit
funcional `31a068d2148f1a4285f0bc0b01031a565f87cf68` está em release isolado
`/opt/preconsulta/releases/aurora-astra-31a068d`; imagem
`preconsulta-e2-app:aurora-astra-31a068d` (`sha256:c9bdbb0da22abe71ef2e8d53c1e7a886acb0ea2f0b3579a690147305a9f3bad3`).
O checkout sujo `/opt/preconsulta` permaneceu intacto. Backup PostgreSQL restrito
a root foi verificado antes da migration aditiva 0028, aplicada com sucesso.
Somente o container `web` foi recriado; worker, worker documental, Evolution,
PostgreSQL, Redis e volumes mantiveram os IDs. Checks Django, drift de migrations,
login e assets passaram. `/aurora/` redireciona para login se anônimo. Contagens
antes/depois: 11 pacientes, 16 consultas, 5 entrevistas, 2 documentos e 4 usuários.
A configuração existente de IA não foi alterada e nenhuma mensagem WhatsApp foi
enviada. O túnel está ativo em `http://127.0.0.1:18000/aurora/`.

`docs/deploy.md` registra release, backup, migration, checks e rollback. Próximo
passo: validar no navegador remoto com contas de recepção e médico autorizadas em
desktop/mobile, corrigir eventuais defeitos objetivos e só então retirar a PR do
draft. Não houve merge; a validação visual final ainda limita a conclusão da
homologação.## 53. PR #33 · revisão Astra em codex/aurora-astra-reception

Restaurados os componentes de agenda, diretório, cadastro e acompanhamento, com
indicadores por período e destinatário confirmado no convite. Playwright/Chromium
local autenticado em 1440 e 390 px, banco fictício e convite interceptado.
Regressão local de 552 testes (24 ignorados). Sem mudança de domínio, migração
ou configuração. README, arquitetura e deploy mantêm os procedimentos atuais.
Próximo passo: conferir a CI deste HEAD e homologar sem disparo real.

Ajuste médico adicional na mesma PR: leitura rápida, foco e proveniência por
campo. Verificados em Chromium o candidato, publicação, correção e histórico
fictícios. CI PostgreSQL/Redis aprovada em 1444771, repetir no HEAD final.
O E2E de 2ca06b0 detectou a perda do rótulo de resumo preliminar após P9. Restaurado até a publicação explícita e coberto por regressão local.

## 54. I7.1 — Consentimento WhatsApp simplificado e associação PN/LID

Implementação iniciada na branch `codex/i71-whatsapp-consent`, baseada em
`codex/aurora-astra-reception` no commit `2798a088679e7b7e82ece4bc88fc1d91d51884fd`.
O desenho Astra não foi alterado. Convites novos usam mensagem contextual mínima
com paciente, médico, data, hora e clínica e não criam código de aceite; `CONFIRMO`
ou `RECUSO` puro é aceito somente quando a conversa e a etapa identificam uma
única sessão. `CONFIRMO` em P0 grava consentimento pelo motor E3, concede o gate
Groq existente quando o contato é elegível e enfileira P1; em P9 continua sob a
validação da recapitulação corrente.

A identidade recebida do envio Evolution é vinculada por HMAC apenas quando a
resposta do provedor inclui PN exatamente igual ao telefone canônico e PN/LID na
mesma resposta. O vínculo é escopado à instância, clínica e paciente. Não se
infere o nono dígito brasileiro. PN/LID ausente ou conflitante continua em
quarentena cifrada de 24 horas e não é associado pelo código do convite.

Rotas de desafio telefônico, revisão manual e vínculo manual de homologação foram
retiradas do fluxo operacional; os modelos e migrações históricos permanecem
para preservar registros e auditoria. O campo antigo `reply_code` tornou-se
nullable por migração aditiva 0029, sem reescrever valores existentes. `manage.py
check`, `makemigrations --check --dry-run`, os testes focados e a suíte local
foram executados em SQLite temporário no incremento inicial. A resolução do JID
via provedor e a implantação final são validadas nesta atualização; registrar aqui
os resultados reais de CI e homologação após sua execução.

Atualização para resolver o nono dígito: foi feita consulta real, autenticada,
ao endpoint `/chat/whatsappNumbers/{instance}` da Evolution instalada, usando o
telefone canônico do atendimento fictício mais recente. A resposta confirmou
`exists=true`, ecoou exatamente o número consultado e retornou um PN de 12 dígitos
igual ao PN preservado no webhook em quarentena. Essa resposta do próprio provedor
é a evidência da relação; o aplicativo não deduz o vínculo removendo ou inserindo
o nono dígito. O serviço passa a resolver essa associação antes do convite e a
guardar somente HMACs separados do JID e do telefone consultado, com timestamp da
prova e escopo por instância/clínica/paciente. A primeira tentativa de replay
falhou fechada porque havia um vínculo legado `pilot_test_manual` sem evidência
atual do provedor; nenhuma mensagem nem estado foi alterado. A correção aditiva
0031 complementa esse vínculo preservando sua proveniência histórica e grava a
prova exata retornada pela Evolution. O replay
restrito reprocessa apenas o `CONFIRMO` cifrado e ainda válido que corresponda ao
JID exato, pelo fluxo normal de webhook, inbox, Celery, consentimento E3 e gate
Groq existente. Lookups ausentes, respostas ambíguas/conflitantes e mais de uma
entrevista ativa permanecem bloqueados/quarentenados. Validação local da correção:
`manage.py check` e `makemigrations --check --dry-run` passaram; suíte completa
SQLite: 537 testes aprovados, 24 ignorados por limitações/concurrency do SQLite;
`git diff --check` passou. Teste focado do fluxo WhatsApp: 43 testes aprovados.
CI PostgreSQL 17/Redis passou no run
[50353895943](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/50353895943)
para `6d37b1b`. A migration 0031 foi aplicada no release isolado
`i71-6d37b1b`; apenas `web` e `worker` foram atualizados. Evolution, banco,
Redis, worker documental, sessão e volumes mantiveram seus containers. O replay
real reaplicou um evento da quarentena, reconciliou o convite para `accepted` e
avançou a sessão para P1 via webhook/inbox/Celery/E3. A primeira saída P1 ficou
`uncertain`: `sendText` devolveu um PN alternativo, sem correspondência canônica
que o runtime anterior aceitasse; nenhuma tentativa foi repetida. A consulta
somente leitura `findMessages` não encontrou o message ID na Evolution. O estado
de entrega, portanto, não foi promovido artificialmente.

No worker implantado, contato e sessão estavam elegíveis, mas a configuração de
runtime Groq não estava pronta porque a chave da API não foi fornecida ao processo;
nenhum evento de concessão Groq foi gravado. P1 seguiu pelo E5. Foi implementada
uma correção adicional, ainda aguardando CI/deploy: aceitar recibo PN alternativo
somente se o JID recebido coincidir exatamente com o vínculo e a prova do lookup
já persistidos; caso contrário mantém `uncertain` sem retry. Teste local específico
aprovado. Não solicitar novo convite nem mensagem de consentimento. O atendimento
preservado está em P1; o envio atual não tem confirmação suficiente para afirmar
entrega, e a ativação Groq requer disponibilização operacional do segredo já
autorizado, sem registrá-lo em Git ou logs.

### I7.1 — validação e implantação do recibo PN (18/12/2026)

A correção adicional de recibos foi validada no run CI PostgreSQL 17/Redis
[50358160875](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/50358160875)
e implantada em `/opt/preconsulta/releases/i71-a9918b4`, commit
`a9918b4f04ccf1200b9e0bf4b11ae871bc7ff02e`, imagem
`preconsulta-e2-app:i71-a9918b4` (`sha256:4ef3ff00ead029e0adc1a92ce47015e43f42dc83faad48c637fadb1b48a29fa9`).
A migration 0031 já estava aplicada; não houve nova migration. Foram atualizados
somente `web` e `worker`, sem reiniciar Evolution, PostgreSQL, Redis ou worker
documental. `manage.py check`, verificação de migrations, ping Celery (`pong`)
e login HTTP 200 passaram. O evento original foi reproduzido antes desta última
release e permanece aplicado: convite aceito e entrevista em P1. A correção nova
reconhece recibo PN alternativo apenas quando há correspondência exata com a prova
Evolution previamente persistida, classificando-o como aceito pelo provedor, sem
alegar entrega/leitura e sem retry automático. Nenhuma mensagem foi enviada
durante esta implantação. O outbound P1 anterior continua `uncertain`; uma
consulta de leitura não encontrou evidência correspondente na Evolution. A
Groq não foi ativada: no runtime implantado anteriormente faltava a chave
operacional, portanto o aceite seguiu pelo E5. CI e testes locais não constituem
confirmação de entrega WhatsApp.


## I7.2B — Memória estruturada da entrevista

Branch `codex/i72b-interview-memory`, derivada da PR #35. Uma chamada
interpreta os campos clínicos do roteiro vigente e registra achados
espontâneos com citações literais no evento existente. A memória é derivada
por sessão e filtrada pela autorização externa. P7 continua sendo uma
decisão operacional. Campos espontâneos não resolvem etapas no E3. Valores
divergentes ficam em conflito na memória até uma correção explícita.
A seleção adaptativa continua prevista para a I7.2C.

Benchmark sintético Groq com cinco campos. Contrato anterior capturou 1/5
em 858 ms e usou 319 tokens de entrada e 105 de saída. Contrato global
capturou 5/5 em 1.395 ms e usou 673 de entrada e 212 de saída. É uma
medição pontual. Outras chamadas no ensaio exploratório encontraram limite
de taxa. O teste E2E passou a repetir o timestamp do evento original, como
um retry do provedor. A mudança de contrato dispensa migração e nova
configuração de deploy.


## I7.2C — Condução adaptativa

Base `26dbbab` (PR #36), branch `codex/i72c-adaptive-interview`.
O E3 resolve etapas com requisitos cobertos por fatos literais, associando
cada campo à mensagem original. P7 e P9 exigem suas decisões explícitas.
Divergências em campos obrigatórios reabrem a etapa. Uma correção com
evidência atual preserva os eventos anteriores. A sequência permanece a do
roteiro entre as etapas que ainda precisam de resposta.

Comparação determinística de 20 entrevistas completas por versão, com
propostas semânticas controladas e consentimento e confirmação no E3.
Turnos do participante de 203 para 175. Etapas redundantes de 28 para zero.
Campos espontâneos com valor correto na publicação e com a fonte original
no resumo de 20 para 53. Houve teste de esclarecimentos até o limite,
contradição e correção natural, com dados fictícios.

No ensaio separado com Groq, a mensagem sobre início, piora e impacto
passou de 2/3 para 3/3 campos. O impacto faltou na proposta de referência.
O prompt agora explicita que dificuldade em uma atividade é evidência
de impacto, inclusive quando o paciente está respondendo P2. A validação
também descarta campos inválidos individualmente no contrato global.
Nesse caso, 561 para 1.206 ms e 671/106 para 718/159 tokens de entrada/saída.
Latências são amostras por chamada. O limite de taxa afeta a avaliação
externa. O ambiente usa o mecanismo existente de release e dispensa migração.

## I7.2C.1 — ciclo de vida de agendamentos, entrevistas e convites (homologado)

Base de trabalho: PR #37 / `codex/i72c-adaptive-interview`, commit-base `5ef38d8`.
Implementação isolada em `codex/i72c1-lifecycle`; sem push ou PR publicados
neste registro.

O cancelamento da recepção agora chama o encerramento E3 de todas as sessões da
consulta na mesma transação: desativa convite, encerra sessão ativa, cancela
outbound pendente, torna inbound pendente obsoleto e registra revogação do gate
Groq sem apagar eventos. Mensagens enviadas/incertas permanecem no histórico.
Envio externo em curso impede a transação inteira; a UI explica que se deve
atualizar e tentar novamente depois da classificação do worker. Cancelamento
repetido e regularização de sessão terminal são idempotentes. Reagendamento
encerra a sessão anterior e não dispara convite automaticamente.

Consultas canceladas são excluídas da seleção de convites e da fila de saída.
Convites concorrentes para mesma instância/destinatário são serializados por
advisory lock no PostgreSQL e um segundo fluxo ativo é rejeitado. Um webhook
autenticado ainda ambíguo é preservado na quarentena existente e reavaliado pelo
worker depois que a rota concorrente é removida; nenhuma associação é inferida
por proximidade de telefone ou pelo texto do consentimento. A expiração agora
apaga apenas o payload cifrado e preserva o registro referenciado pela auditoria,
evitando `ProtectedError`; migration `0032_quarantine_payload_expiry` acrescenta
o estado `expired` sem backfill de pacientes, consultas ou mensagens.

Validação final local: `manage.py check` e `makemigrations --check --dry-run`
passaram; a suíte Django completa passou com 553 testes, 25 skips por
dependências de infraestrutura. `node --check` no asset Aurora e `git diff
--check` passaram. A CI PostgreSQL 17/Redis passou no
[run 50680277457](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/50680277457).
O HEAD funcional `d367f4bc7739030e4186a2a7692d349425e01c04` foi publicado na
PR #38, empilhada sobre a PR #37, branch `codex/i72c1-lifecycle`.

Homologação em 20/12/2026: backup PostgreSQL `pre-i72c1-d367f4b.dump`, modo
0600/root, SHA-256
`5d154081ffeddc23f22217f8a911d3412be924689ebee5a460bc4090781cc42f`, validado
com `pg_restore -l`. A migration 0032 foi aplicada. Release isolado
`/opt/preconsulta/releases/i72c1-d367f4b`, imagem
`preconsulta-e2-app:i72c1-d367f4b` (ID
`sha256:56c46b492b5486ac6fa8651650bd9a7793ec7b4c1fdab7b072471c346f1ba629`).
Somente web e worker foram atualizados; document-worker, Evolution, bancos,
Redis, sessão e volumes permaneceram nos mesmos containers. `check`, drift,
Celery `e2@localhost`, worker documental e estado Evolution `open` passaram.

Regularização por `aurora_services.cancel_appointment` (sem SQL de alteração):
#28 ficou `cancelled`, sessão 10 `cancelled` e convite 8 preservado como
`accepted`, mas inativo; consulta legada #25 também foi cancelada e seus
convites desativados. Restam zero convites ativos ligados a consulta cancelada.
Consulta #29 permanece agendada, sessão 11 `awaiting_acceptance`, convite 9
`accepted`/ativo e rota única; não há inbox nem outbound pendente. A tabela
Evolution `Message` não possui registros para a instância do piloto, então o
CONFIRMO anterior não pôde ser recuperado nem ter identidade provada. Nenhum
convite foi reenviado e nenhuma mensagem real foi enviada. #29 está pronto para
receber um novo `CONFIRMO` na entrevista existente, sem novo agendamento.

Conceito e operação foram atualizados em `docs/state-engine.md`,
`docs/planning/README.md` e `docs/deploy.md`. Não houve alteração no motor I7.2C
nem no frontend Astra além do texto de confirmação do cancelamento.

## I7.2C.2 — Robustez de interpretação Groq (PR #39; validação incompleta)

A PR #39 (`codex/i72c2-groq-robustness`, HEAD `8efb760b8dc847c07f6e13584827c1781200b515`)
trata duas falhas observadas: respostas HTTP 429 da Groq levavam diretamente ao
fallback E5 e uma proposta semântica válida de estado desconhecido/recusa era
reduzida a ambiguidade pelo E3. O pipeline agora permite uma repetição atrasada,
limitada e auditável do mesmo evento inbox após rate limit, preserva os campos
semânticos válidos e registra desconhecido/recusa por meio dos resultados já
existentes do E3. O fallback continua ativo; não há envio enquanto o evento
aguarda nova tentativa.

Uma entrevista sintética completa com Groq real (`qwen/qwen3.8-27b`) atravessou
webhook, inbox, Celery, E3 e transporte Evolution simulado: 8 chamadas, latência
média de 652 ms, zero fallback e rejeições, 8 de 9 campos conhecidos cobertos e
um campo corretamente preservado como desconhecido; 7.663 tokens totais. Isso
comprova o caminho de uma execução, não a qualidade estatística exigida para o
piloto.

A validação solicitada de 20 entrevistas completas não foi concluída. O provedor
retornou HTTP 429 repetidamente, inclusive após respeitar `Retry-After: 30`; a
execução foi interrompida sem forçar novas chamadas. Em uma tentativa anterior,
um perfil de teste conflitante também interrompeu a execução na sexta entrevista;
esse caso foi corrigido no harness, mas a quota continuou impedindo o lote. As
métricas parciais não equivalem a 20 entrevistas e não autorizam homologação.

Os testes focados locais (16 testes semânticos) e CI PostgreSQL 17/Redis
(`#50717669942`, HEAD acima) passaram. A migração 0033 existe na branch e foi
validada apenas no banco isolado de teste. Não foi aplicada ao banco compartilhado;
nenhum container operacional foi atualizado. A homologação permanece na release
`i72c1-d367f4b`, com a configuração atual preservada. Para retomar a validação de
20 entrevistas, é necessário aguardar ou obter uma janela de quota que comporte
o lote; até lá, manter a PR aberta e não implantar.

## I7.2C.2 — mudança de estratégia para gateway conversacional

A orientação da homologação foi atualizada: Groq é provedor temporário; a API
oficial OpenAI será o destino antes de qualquer piloto com cliente. O código
mantém memória, contrato estruturado, evidência e validação independentes do
transporte, adicionando o adaptador oficial Responses ao adaptador Chat
Completions já existente. Não há dependência da Groq no E3; o gate de dados
externos reconhece ambos os transportes, sem relaxar consentimento ou identidade.

Erro de provedor deixa o evento autenticado pendente, com retry/backoff limitado.
Eventos posteriores da mesma entrevista aguardam o anterior; falha de API não é
transformada em esclarecimento atribuído ao paciente. O E5 permanece disponível
quando a IA externa está desligada. Foi suspensa a exigência de 20 entrevistas
reais com Groq; realizar uma entrevista sintética completa por incremento quando
há disponibilidade, usando Evolution simulada e banco isolado. A CI anterior da
PR passou, mas esta revisão do gateway ainda precisa das regressões locais,
PostgreSQL/Redis e CI do novo HEAD. A homologação atual segue na release
`i72c1-d367f4b`; não implantar antes dessas validações.

Próximo passo: validar a interface Responses com respostas de contrato/erro,
executar regressões e uma entrevista completa com Groq real se a quota permitir;
submeter a PR atualizada à CI. Depois, preparar a primeira configuração OpenAI
somente com autorização explícita dos dados e credencial operacional.

### Homologação do gateway — 21/12/2026

O HEAD `af526f3a62abe4ce4a603c80e0ce6c197f5d1529` passou na CI PostgreSQL/Redis
(run `50796426586`) e foi publicado em `/opt/preconsulta/releases/i72c2-af526f3`,
imagem `preconsulta-e2-app:i72c2-af526f3`. A migration `0033` foi aplicada após
backup validado em `/var/backups/preconsulta/pre-i72c2-af526f3.dump`, modo 0600,
root-only. Somente `web` e `worker` foram recriados. Web, worker, PostgreSQL 17,
Redis, worker documental e Evolution permaneceram saudáveis; Evolution respondeu
`open`. As contagens antes/depois ficaram em 4 usuários, 11 pacientes, 21
consultas, 10 entrevistas e 2 documentos.

Checks Django, ausência de drift e Celery `pong` passaram. Uma única entrevista
sintética foi iniciada pelo pipeline de webhook/inbox/E3, com base de teste
isolada e transporte Evolution simulado. A Groq retornou HTTP 429 em duas
tentativas, com `Retry-After` de 30 e 60 segundos; nenhuma interpretação foi
aceita e a entrevista não avançou além de P1. O teste encerrou e removeu sua base
temporária; não houve envio WhatsApp. Portanto, a entrevista sintética completa
pela Groq permanece pendente e a qualidade conversacional ainda não foi
reavaliada neste release. A interface e o backend seguem disponíveis para
homologação manual, mas respostas podem aguardar a disponibilidade da quota.

## I7.2D — naturalidade, suficiência e encerramento inteligente (21/12/2026)

Sobre a base `6eb7f30c8d4a02427a06fe221d7839b50bdda3dc`, o gateway passou a
exigir que uma pergunta complementar identifique seu campo-alvo. O worker envia
ao modelo os campos obrigatórios ainda ausentes; E3 aceita uma proposta apenas
quando o alvo ainda está pendente. Nome, dose e frequência em P5 continuam
opcionais, e a indicação de uso é suficiente para avançar. Desconhecimento,
recusa, negação e conflito mantêm registros distintos.

A saída P9 agora é uma recapitulação em linguagem simples, com conteúdo original
e sem rótulos técnicos de etapa. A pessoa pode corrigir naturalmente um único
campo; a correção precisa citar literalmente sua nova informação, passa por
`request_correction`/E3 e mantém os outros campos aceitos com suas referências.
O encerramento ainda exige confirmação explícita da recapitulação vigente.
Nenhuma migração foi adicionada. A execução sintética real com Groq permanece
condicionada à disponibilidade de quota; não houve mensagem externa nesta etapa.
A regressão local completa passou (570 testes; 26 skips) e a CI PostgreSQL/Redis do HEAD `32107d030a80024dccf40e2141dd549c32d26ac7` passou no run 50811098358. SSH à VM homologação expirou nas portas 22 e 18000; não houve implantação nem alteração de serviços.

## I8A — Fundação e arquitetura multimodal

Base de implementação: PR #40, `380d97cbc8a2af6c8c12c4a1b72932d14faa746b`.
I8A preserva o fluxo textual E4/E9 e acrescenta uma fundação de mídia sem
acoplamento a OpenAI ou Groq. Usa o inbound autenticado já associado à sessão,
o armazenamento privado comum com E7, o worker `pilot_documents`, `document.v1`
para extração, `ai.v1` como contrato multimodal existente e `transcription.v1`
para áudio. Originais são endereçados por referência opaca, protegidos contra
sobrescrita e verificados por tamanho e SHA-256; tentativas têm versão, lease,
retry limitado e associação à revisão da sessão. A fila preserva ordem dentro
da sessão, sem áudio sem adapter bloquear mídias de outras sessões.

A migração `0034_pilotconversationmedia_pilotconversationmediaattempt_and_more`
é aditiva e não altera dados existentes. Testes controlados usam somente bytes e
transcrições fictícias. A base deliberadamente ainda não baixa mídia do webhook
Evolution nem grava resultados de OCR/transcrição na memória ou no E3; portanto,
essa entrega é fundação técnica, não habilitação de áudio/imagem/PDF para
pacientes. A próxima integração deve implementar o adapter de mídia do canal,
conectar os resultados validados à evidência versionada e só então permitir a
interpretação pelo gateway compartilhado. Não há credencial OpenAI configurada.

A tentativa de acesso à homologação em 21/12/2026 expirou em SSH e a porta web
18000 não respondeu; I7.2D permaneceu sem nova implantação nesta etapa. Nenhum
serviço ou dado remoto foi alterado. A validação local da I8A passou: `manage.py
check`, `makemigrations --check --dry-run`, 18 testes focados (3 skips) e a
regressão completa `preconsultas` (567 testes, 26 skips). `git diff --check` e
`compileall` passaram. A PR draft #41 foi aberta; a CI PostgreSQL 17/Redis
(run `50822488708`) passou, incluindo check de configuração, plano/aplicação de
migrations, carga demo repetida, regressão E2E I4 e suíte de testes.

### I8B — recebimento e transcrição de áudio WhatsApp (21/12/2026)

Implementação na branch `codex/i8b-whatsapp-audio`, baseada na branch/PR #41
`codex/i8a-multimodal-foundation` em `b92f8763d49468dbdfce41aaf8e3dbf684d2253f`.
O webhook agora normaliza `audioMessage` para `channel.v1`, persiste entrada
idempotente e agenda download pelo ID opaco do evento na Evolution. O arquivo
OGG/Opus é verificado, armazenado no volume privado I8A/E7 e transcrito pelo
worker `pilot_documents` sob `transcription.v1`. O adapter multipart é
independente de provedor, configurável para OpenAI oficial (`gpt-transcribe`) ou
Groq compatível para desenvolvimento; feature, transmissão externa e chave ficam
desligadas/vazias por padrão. Um gate ativo da sessão é obrigatório antes de
enviar áudio a um provedor externo.

O original, hash, metadados, tentativas e resultado ficam privados e versionados.
Mensagens são bloqueadas em ordem por entrevista enquanto mídia anterior é
resolvida. Download/transcrição com falha, áudio incompreensível e cancelamento
preservam a entrada e um resultado técnico sanitizado. A transcrição ainda não
alimenta a memória nem o E3; essa ponte fica explicitamente para I8D. Sem novas
dependências de container e sem chamada real à OpenAI/Groq nesta entrega.

Migração aditiva `0035_pilotconversationmedia_failure_code_and_more`: tamanho
declarado passa a 64 bits; mídia aceita estados de download e guarda código de
falha. Não há alteração/backfill dos registros anteriores. Validação local:
54 testes focados passaram; regressão completa `preconsultas` executou 580
testes e passou com 26 skips. `check`, `makemigrations --check --dry-run`,
`compileall` e `git diff --check` passaram. A CI da PR executou PostgreSQL 17,
Redis, migrações, demo repetida, E2E I4 e suíte Django; run 50833972731 passou.
A PR draft #42 foi aberta sobre #41; commit inicial `fcc4a53`. A VM não está
acessível nesta sessão (TCP 192.168.106.112:22 e :18000 falharam); nada foi
publicado remotamente. Conceito e operação foram atualizados em `README.md` de
planejamento, contratos e `docs/deploy.md`; nenhum README principal extra foi
necessário.

### I8C — imagens e PDFs pelo WhatsApp (21/12/2026)

Base: PR #42, `d853b42b33e62ae55a56dcc4cebbd161c5c2da7c`; implementação em `codex/i8c-whatsapp-documents`, dependente da I8B. O parser de `messages.upsert` reconhece `imageMessage` e `documentMessage`, preservando legenda, nome sanitizado e metadados declarados quando fornecidos. As referências do canal usam `channel.v1`; o evento autenticado/idempotente é gravado antes do download. A Evolution é consultada pelo ID da mensagem através do client existente, sem buscar por URL enviada no webhook.

A mídia usa `PilotConversationMedia`, o armazenamento privado I8A/E7, Celery `pilot_documents` e `document.v1`/extrator E7 existentes. PDF textual, PDF digitalizado e imagens JPEG/PNG/WebP são aceitos até 10 MiB e 50 páginas (PDF). OCR local identifica as páginas e registra sua proveniência; não são inventadas coordenadas/áreas de origem. Resultado extraído, original e falha/ilegibilidade ficam separados. Mídias e texto permanecem ordenados por evento dentro da sessão; resultado terminal libera o próximo item, e outras sessões não bloqueiam. Cancelamento impede aplicar resultado e preserva original, inbox e auditoria.

A integração do conteúdo à memória conversacional e às perguntas continua para I8D. O adapter oficial OpenAI Responses foi preparado para receber `input_image` e `input_file` com dados resolvidos do armazenamento privado somente quando uma futura requisição autorizada passar pelo gateway; checa escopo de consulta, sessão, versão, referência, metadados e checksum. Não houve chamadas reais à OpenAI/Groq nem habilitação de transmissão externa. Nenhuma migração foi adicionada. Validação local: 110 testes focados aprovados (3 skips) e regressão completa `preconsultas`: 591 aprovados (26 skips). `manage.py check`, ausência de migration, `compileall` e CLI de contratos passaram. CI PostgreSQL 17/Redis aprovada (run 50851791150). As portas SSH 22 e HTTP 18000 em 192.168.106.112 não responderam; homologação não foi modificada.

### I8D — integração multimodal à inteligência conversacional (21/12/2026)

Sobre a base final da PR #43 (`5d75232`), os resultados de `transcription.v1`
e `document.v1` passam a ser registrados como eventos de evidência de mídia
com referência à entrada WhatsApp, mídia original, versão e resultado. Áudio é
identificado como transcrição de relato do paciente; OCR de foto/PDF permanece
identificado como conteúdo documental. Esses eventos alimentam `semantic_history`
e o mesmo `interpret_answer`/gateway existente, com os campos e citações
validados pelo E3. Observações antecipadas podem completar a projeção somente
quando os requisitos da etapa estiverem satisfeitos; o E3 continua dono das
transições e do envio seguinte. Divergências permanecem como observações com
origens distintas, sem promoção de OCR a fala do paciente.

Quando OpenAI Responses está habilitado sob o gate existente, o worker pode
fornecer imagens/PDFs anteriores na requisição multimodal nativa. Referências
privadas, IDs de banco e nomes de upload são resolvidos/retirados localmente;
apenas o conteúdo autorizado e o contexto necessário saem ao provedor. Sem
provider, a mídia processada continua preservada como fonte para a próxima
interação e não é marcada como falha. P9 inclui transcrições e conteúdo de
páginas na recapitulação; candidatos E8 passam a carregar mídia, extrações,
versões e lacunas de processamento. Nenhuma migração, mudança no frontend ou
chamada real a Groq/OpenAI foi necessária.

Validação local desta branch: 2 testes E2E multimodais passaram; a regressão
completa `preconsultas` passou com 593 testes e 26 skips. O caso integrado
percorre texto, OGG/Opus, imagem, PDF, texto posterior, confirmação P9, candidato
e publicação médica explícita; verifica origens de memória, referências e
snapshot imutável. O teste do adapter confirma `input_image` e `input_file`
para OpenAI Responses sem serializar ID de consulta, ID de mídia ou nome do
arquivo do upload. `manage.py check`, `makemigrations --check --dry-run`,
`compileall` e `git diff --check` passaram. Testes locais usaram SQLite isolado
e adapters sintéticos; PostgreSQL 17/Redis fica para a CI da PR. Nenhum deploy,
envio WhatsApp ou transmissão externa foi executado.

### I8E — experiência multimodal no workspace médico e homologação (21/12/2026)

PR #45, branch `codex/i8e-aurora-media`, iniciou no commit `f5af391` (CI run
`50871581847`). A publicação foi concluída no commit corretivo
`d0017aeb07c0215eccac2f6ebf09290e14feb119` (CI run `50880022996`, sucesso).
O workspace preserva o desenho Astra em duas colunas, projeta áudio, transcrição,
imagens, PDFs, fontes e download autenticado; não há mudança de E3 ou de regras
clínicas.

Na primeira validação Groq real, o adapter de transcrição recebeu HTTP 400
`invalid_response_format`: o multipart incluía uma linha vazia extra no campo
`response_format`. A correção mínima em `audio_transcription.py` codifica uma
única separação entre cabeçalhos e conteúdo e adiciona regressão ao teste de
adapter. O Compose passa as variáveis de transcrição somente ao worker e mantém
os defaults externos desligados. Em homologação, a chave Groq já protegida no
arquivo privado de ambiente foi reutilizada; nenhum segredo foi versionado ou
impresso.

Release isolada `/opt/preconsulta/releases/i8e-d0017ae`, imagem
`preconsulta-e2-app:i8e-d0017ae`. Migrações 0032 e 0033 já estavam aplicadas;
0034 e 0035 foram aplicadas após conferência do plano. `showmigrations` não
mostra pendências e `makemigrations --check --dry-run` não encontrou drift.
`web`, `worker` e `document-worker` estão saudáveis. PostgreSQL 17, Redis e
Evolution continuam saudáveis; Evolution não foi reiniciada nem alterada.

Inferência real Groq de texto sintético passou antes do rebuild final, em 804 ms,
com modelo `qwen/qwen3.8-27b`; transcrição real do WAV TTS sintético passou no
worker da release final, com `whisper-large-v3-turbo`, status `succeeded`, em
510 ms. Nenhum áudio ou mensagem de paciente foi enviado. O processamento E7
passou em 12 testes focados, incluindo o adapter multipart; a CI PostgreSQL
17/Redis da PR aprovou a regressão. Um smoke adicional em SQLite isolado passou
47/49 testes: duas expectativas de avanço em I8C/I8D falharam nesse backend,
enquanto a CI PostgreSQL passou; o banco compartilhado não foi usado para testes.

O worker confirma a política global de gate, duas entradas de contato de teste
configuradas e uma autorização fictícia persistida no escopo paciente/clínica/
instância. A aprovação continua vinculada a esse escopo; cadastro novo não ganha
autorização por semelhança de telefone. O túnel SSH local encaminha
`127.0.0.1:18000` para a porta local da VM; login respondeu HTTP 200. Aurora de
recepção e painel médico exigem autenticação. Nenhuma mensagem externa foi
enviada.

### I8E — bloqueio multimodal WhatsApp observado (29/12/2026)

No release efetivamente ativo `/opt/preconsulta/releases/i8e-d0017ae`, imagem
`preconsulta-e2-app:i8e-d0017ae` (commit funcional `d0017aeb07c0215eccac2f6ebf09290e14feb119`),
o CONFIRMO da sessão 13 foi aplicado, a sessão permaneceu em P1 e a saída da
primeira pergunta foi aceita pela Evolution. Depois disso, o inbox preservou duas
entradas de áudio de 7 segundos em `media_pending`/`download_pending`, seguidas
por uma entrada textual em `pending`. As mídias tinham zero tentativas e nenhum
blob privado; não houve erro HTTP da Evolution nem chamada à transcrição Groq.

O `pilot.media.drain` e o `document-worker` estavam saudáveis e executaram a fila
`pilot_documents`. A configuração do worker principal tinha Evolution e Groq
disponíveis; o `document-worker`, porém, não recebia configuração Evolution,
credencial de API, rede privada `channel` nem as variáveis do adapter de
transcrição. Assim, `EvolutionConfig.load()` retornava `None`, e o dreno ignorava
itens em `download_pending`. A barreira de ordenação em `whatsapp.apply_reply`
corretamente reteve o texto posterior enquanto as mídias anteriores continuavam
`media_pending`; isso preservou a ordem, mas tornou o bloqueio permanente por
configuração incompleta do consumidor.

A inspeção também encontrou duas entradas de áudio distintas de 7 segundos,
embora a descrição do teste mencionasse uma. A primeira tinha `occurred_at`
anterior à saída P1, mas `recorded_at` posterior; essa discrepância do timestamp
do evento permanece registrada para validar no processamento recuperado, sem
reordenar nem editar a evidência recebida. Nenhuma identidade foi colocada em
quarentena. A correção em andamento fornece ao `document-worker` somente o
acesso Evolution necessário para baixar mídia (sem o segredo do webhook), injeta
as configurações de transcrição já existentes sob seus gates e mantém o worker
na rede privada `channel`. O patch local `fix/i8e-media-worker-evolution-access`
passou nos testes focados de I8B/I8C/I8D (27 testes) e na regressão completa
`preconsultas` (597 aprovados, 26 skips), além de `check`, ausência de drift,
`compileall` e `git diff --check`; não houve CI remota. A publicação e o replay
idempotente das entradas preservadas ainda estão pendentes; nenhuma sessão ou
mensagem foi alterada manualmente.

#### Causa raiz confirmada e correção I8E (29/12/2026)

O escopo de configuração do `document-worker` era uma causa real: ele não tinha
credencial/rede Evolution nem o provider e os gates necessários à transcrição e
interpretação multimodal. Corrigir somente isso não bastava. Uma consulta
autenticada e sanitizada do endpoint `/chat/getBase64FromMediaMessage` retornou
HTTP 400, categoria `provider_message_not_found`; uma consulta por `key.id` a
`/chat/findMessages` retornou zero registros. A configuração da instância tinha
`DATABASE_SAVE_DATA_NEW_MESSAGE=false`. Portanto, o adapter que enviava somente
`{"message":{"key":{"id":...}}}` não podia recuperar mídia: a API exige o
objeto de mensagem Baileys completo e não havia cópia armazenada pelo provedor.
O primeiro lançamento registrou a falha genericamente como `provider_unavailable`.

A correção local em `fix/i8e-media-worker-evolution-access` envia o
`WebMessageInfo` original recebido no webhook e o guarda cifrado, fora do evento
normalizado, com TTL de 24 horas; apaga-o após download. O document-worker recebe
apenas as variáveis Evolution necessárias e a mesma configuração de provider/gate
do worker principal, sem receber o segredo de autenticação do webhook. Erros
HTTP estruturados agora viram categorias sanitizadas. Quando uma mídia de uma
release antiga não tem o envelope e o provedor não tem a mensagem, uma tentativa
auditada marca a origem como indisponível, preserva o inbox e libera a barreira
de ordenação para o texto posterior. Isso não recupera os bytes nem cria
transcrição; é a limitação histórica da sessão 13.

Uma regressão sintética confirmou que mídia antiga sem envelope não é enviada ao
provider, fica auditada como indisponível e não bloqueia o texto subsequente,
que segue pelo fluxo normal de entrevista. A migration aditiva `0036` adiciona
somente o envelope cifrado e o instante de expiração. Testes locais: 29 focados
I8B/I8C e 602 totais (26 skips), `check`, `makemigrations --check`, `compileall`
e `git diff --check` aprovados. Nenhum teste usou o PostgreSQL compartilhado;
CI PostgreSQL/Redis ainda pendente. Código, migration e recuperação da sessão 13
continuam pendentes de publicação em homologação.

#### Fechamento operacional da sessão 13 (29/12/2026)

Na release isolada `i8e-media-6ba84fb`, a mensagem textual preservada foi
processada pela fila principal e a sessão avançou de P1 para P2; as saídas P1
e P2 foram aceitas pelo provedor. As duas entradas de áudio ficaram sem bytes
recuperáveis. A tentativa autenticada de download na Evolution respondeu
`message not found`, e `findMessages` não encontrou registros; como a instância
não persiste mensagens novas, não é possível reconstruir esses áudios nem
inventar transcrições. A reconciliação auditada fecha essas barreiras como
`provider_message_unavailable`, preservando inbox e tentativas, e permite que
o texto posterior siga na ordem original.

Também foi encontrado um segundo defeito de configuração no `document-worker`:
ele recebia defaults de provedor local e ambiente `production`, ao contrário
do worker principal, que opera em homologação com o gate Groq. A configuração
versionada foi corrigida para usar o provider/modelo e gates não secretos de
homologação; operador, contatos autorizados e pacientes elegíveis continuam
copiados somente do overlay privado com permissão `0600`. A correção não amplia
autorizações por sessão. Migration `0036` e código I8E estão implantados; a
verificação final do gate no document-worker e o smoke test controlado da
transcrição dependem de aplicar esse overlay corrigido. Nenhuma mensagem nova
foi enviada e nenhum áudio histórico foi encaminhado externamente.

**Verificação concluída:** após a correção do overlay, o gate da sessão 13 e a
configuração do transcriber foram confirmados ativos no document-worker; Celery
respondeu `pong` e consome `pilot_documents`. Não foi possível executar uma
transcrição real porque os bytes dos áudios já não existem. Web, worker e
Evolution permaneceram saudáveis; Evolution segue `open`. O texto preservado
avançou a sessão para P2 (`in_progress`/`awaiting_answer`). As mensagens P1/P2
estão `accepted` pelo provider, sem afirmar entrega ou leitura. As duas mídias
estão `provider_message_unavailable`; as duas entradas textuais estão
`applied`. A configuração/documentação/regressão adicional foi consolidada no
commit local `e14944b`; a imagem em execução mantém o código
`6ba84fb58be9b5c93ca52b835cf4e1c9369577c4`. Não houve push nem merge.

#### Regressão de processamento de áudio corrigida (31/12/2026)

A próxima mensagem de áudio, recebida em 29/12 às 20:58:55 BRT, foi autenticada
e baixada (10.937 bytes), ficando `queued`; não havia tentativa de transcrição.
Reproduzir o claim no container documental apresentou
`TransactionManagementError: select_for_update cannot be used outside of a
transaction`. O log do worker repete a mesma falha no ciclo de polling após o
download. A causa era `_claim()` usar `select_for_update` sem uma fronteira
atômica própria. Corrigido com `@transaction.atomic` e regressão baseada em
`TransactionTestCase`, em autocommit como o worker real. Testes locais: 603
passaram, 26 ignorados; `check` e `makemigrations --check --dry-run` passaram.
A correção aguarda nova imagem isolada e verificação do processamento dessa
mídia já preservada.

#### Homologação concluída do claim I8 (31/12/2026)

O commit `27c244358b631842b8e3f1ea07c190919bea9a43` foi empacotado em release
isolado e somente o `document-worker` foi atualizado para
`preconsulta-e2-app:i8e-media-27c2443`. Sem nova migration, Evolution ou outros
containers. A mídia preservada foi transcrita pelo adapter Groq
`whisper-large-v3-turbo` (`transcription.v1`, estado `applied`), ligada a uma
fonte `multimodal_evidence` e processada pelo E3; a entrevista avançou P2→P3.
A pergunta P3 está `accepted` pelo provider; entrega/leitura não foi confirmada.
Web/worker/document-worker/Redis/PostgreSQL permanecem saudáveis e a Evolution
está `open`. Teste local completo: 603 aprovados, 26 ignorados; não houve CI
PostgreSQL/Redis. Não houve push nem merge; main permaneceu intacta.

#### I9 — autonomia conversacional e multimodalidade (release técnica; validação semântica pendente)

A auditoria de P0–P9 identificou uma contradição operacional em P7: o roteiro solicitava uma decisão, enquanto o dispatcher instruía o paciente a não enviar arquivos. P7 também estava ausente do catálogo semântico e o E3 aceitava somente `none`/`finished`, descartando a intenção válida `intends`. O E5 tinha reconhecimento estreito de frases; por si só, não podia interpretar paráfrases. I8 já recebe mídia WhatsApp autenticada em P1–P8 após consentimento, portanto o bloqueio era conversacional, não de transporte.

A candidata I9 cria o snapshot de roteiro `generic-3`, remove a proibição de anexos, inclui P7 no catálogo semântico e separa `none`, `intends`, `finished`, `unknown` e `declined`. O intérprete recebe apenas contagens de arquivos recebidos, pendentes e com falha; esses estados continuam derivados de eventos e versões persistidos, nunca de uma alegação textual. A validação de enum e evidência exata permite linguagem natural e erros de digitação sem uma tabela crescente de frases; respostas curtas “sim/não” ainda são conferidas contra o contexto do prompt e dos anexos. P0 (consentimento) e P9 (confirmação da recapitulação) permanecem explícitos e sob autoridade do E3. Falha do provedor continua adiando a mesma mensagem autenticada, sem apresentá-la como incompreensão do paciente.

O gateway Responses existente e a memória por sessão permanecem sem dependência específica da Groq. A suíte local executou 30 jornadas sintéticas completas duas vezes, com variações de fala prolixa, lacônica, coloquial, fora de ordem, correção, contradição e ambiguidade: comparação isolada do reconciliador de respostas antecipadas, 303→267 interações, 36→0 etapas redundantes e 56→84 campos espontâneos com fonte preservada. Esses números medem o reconciliador do E3 com propostas semânticas controladas, não acerto do LLM. O benchmark do provedor contém 32 falas fictícias sobre decisão de documentos, incluindo intenção, mudança de intenção, término, dúvida, recusa, anexos múltiplos e pergunta clínica fora do escopo; regressões I8 existentes continuam cobrindo ingestão e alternância real de texto, áudio, imagem e PDF. O relatório separa acerto do E5, acerto do modelo, latência e tokens. Ainda não houve validação com credencial da API oficial OpenAI.

Regressão local completa: 611 testes passaram, 26 ignorados, com SQLite isolado; a suíte focal teve 196 aprovados e 1 ignorado; `check`, `makemigrations --check --dry-run` e `compileall` passaram; nenhuma migration foi criada. CI PostgreSQL 17/Redis passou nas PRs #46 e #47. A inferência sintética de homologação foi tentada pelo adapter configurado e recebeu `provider_rate_limited`; o comando parou sem repetir chamadas e não produziu pontuação do modelo. A API OpenAI não tinha credencial configurada. A release técnica `i9-9ea42bd` atualizou web, worker e document-worker; check Django, drift de migrations, saúde dos workers e HTTP da Aurora passaram. Evolution, PostgreSQL, Redis, volumes e gates foram preservados. Isso valida publicação técnica, não qualidade semântica real nem homologação OpenAI.

#### I9.1 — pipeline semântico durável (PR #48 validada e implantada)

A reprodução do áudio de 02/01/2027 confirmou o ponto de interrupção: o arquivo e a transcrição concluíram, e a evidência entrou no histórico, mas a tentativa semântica não ficou registrada. `process_media()` capturava qualquer exceção de interpretação/aplicação/outbox e a ignorava. Além disso, a aplicação E3 da mídia e a criação da intenção de saída aconteciam em transações separadas. Não há evidência que permita atribuir a ocorrência à Groq.

A candidata I9.1 acrescenta `PilotSemanticWork` e `PilotSemanticAttempt` como ledger durável comum para respostas textuais e fontes já pré-processadas. A origem/versionamento continuam pertencendo ao inbox e ao pipeline I8: o novo estágio não baixa nem transcreve de novo uma mídia concluída. Leases vencidos voltam a tentativas limitadas, `Retry-After` é preservado e jitter evita ciclos sincronizados. HTTP 429 temporário e quota explicitamente esgotada são categorias distintas; autenticação, schema, timeout, indisponibilidade, política, ausência de campos e revisão obsoleta também não viram “paciente não entendeu”. Falha terminal aparece como intervenção necessária, em vez de retentativa infinita. Uma revisão obsoleta ainda relevante é reavaliada com a revisão atual da sessão.

Para mídia, E3 e a outbox agora são gravados na mesma transação; uma varredura periódica reconcilia a janela de reinício entre transcrição concluída e criação do trabalho sem repetir transcrição/OCR. A barreira de ordenação considera interpretação semântica pendente antes de aceitar texto posterior. O workspace médico mostra estado operacional sanitizado e permite ao médico atribuído retomar uma etapa terminal sem novo envio de mídia/agendamento. A recepção vê somente eventos operacionais genéricos.

Validação local isolada (SQLite): 58 testes focados I9.1/I8B/I8D/E9 e 634 testes completos aprovados, com 26 skips. `manage.py check`, `makemigrations --check --dry-run` e `git diff --check` passaram. CI PostgreSQL 17/Redis da PR #48 passou no run `53332158246`. Release `i91-d4f3dfa`, commit `d4f3dfa1f006ecf301887508990e22342e9eeb40`, imagem `preconsulta-e2-app:i91-d4f3dfa` (`sha256:d2d7df83709c045d508cd78eb23accae8e4b35aef7e2e02649a74fa087a93768`) foi implantada após backup PostgreSQL validado e aplicação somente da migration 0037. Foram atualizados web, worker e document-worker; Evolution, PostgreSQL, Redis, volumes e checkout principal permaneceram preservados. Celery respondeu pong e Evolution permaneceu open.

A mídia transcrita da entrevista homologada elegível foi retomada automaticamente sem nova ingestão: uma tentativa semântica aplicou `multimodal_interpretation`, avançou E3 de P1 para P2 e colocou a pergunta seguinte na outbox, aceita pelo Evolution (sem alegação de entrega/leitura). O worker confirmou identidade e gate válidos. O adapter usado foi OpenAI-compatible em `api.groq.com`, modelo `qwen/qwen3.8-27b`, latência auditada de 685 ms. Não houve chamada à API oficial OpenAI. Nenhum novo convite ou áudio foi solicitado. Próximo passo: continuar a entrevista existente pelo WhatsApp; não reprocessar a mídia já aplicada.

#### I9.2 — processamento documental não bloqueante (em implementação)

O caso real de 02/01/2027, por volta de 16h10 BRT, foi rastreado na sessão demonstrativa 14. Quatro imagens chegaram ao inbox em sequência e foram armazenadas como mídias privadas (eventos 59–62; mídias 7–10). A declaração textual de encerramento foi persistida logo depois (evento 63), mas permaneceu `pending`; nenhuma intenção de saída P8 foi criada. Os quatro registros de OCR terminaram em `succeeded`. As tentativas semânticas individuais mostraram sucessos/fallbacks, um HTTP 429 temporário e rejeições `invalid_clarification_target`. Esse era o estado capturado antes da correção.

A causa primária foi confirmada em `whatsapp.apply_reply()`: a barreira de ordenação tratava qualquer evento multimodal anterior não terminal como uma resposta da conversa. Assim, o texto de encerramento esperava OCR/interpretação documental, embora imagens não precisem ser serializadas com respostas. O HTTP 429 e a saída sem alvo de esclarecimento eram condições secundárias, não a causa do inbox final ficar sem aplicação. A regra continua serializando texto e áudio; somente imagem/PDF deixam de segurar turnos posteriores. Saídas de status também são excluídas da seleção de prompt clínico.

A I9.2 confirma o recebimento em uma saída `status` idempotente e separa isso do término do OCR. O encerramento de P7 pode conduzir a P8 enquanto documentos estão pendentes. A resposta de P8 também é aceita, mas E3 mantém a sessão em P8 até download, extração e interpretação chegarem a estado terminal. O worker então retoma E3 P8→P9 e cria a recapitulação com versões de evidência reconciliadas. Falha terminal permanece visível como falha. Arquivo recebido após recapitulação ainda não confirmada reabre P7 e invalida a recapitulação anterior.

O worker documental despacha até quatro claims independentes na fila existente, com concorrência Celery limitada a quatro. Transações, leases, versões e idempotência I9.1 permanecem a fonte de verdade; áudio e texto continuam ordenados. Trabalho de mídia que falhou apenas por `invalid_clarification_target` é reexecutado pela origem preservada, respeitando o limite de tentativas, sem novo download.

Validação local focada em SQLite isolado: 135 testes de I8B/I8C/I8D, I9.1, E9, E3 e validador passaram, com um teste ignorado. A regressão cobre quatro imagens, encerramento imediato, P8 durante OCR, HTTP 429, lease expirado por reinício do worker, falha parcial e reconciliação até P9. Sem mensagens externas nos testes. Validação PostgreSQL 17/Redis, CI e publicação em homologação ainda pendentes.

Os primeiros dois runs de CI da PR #49 passaram por verificações e E2E I4, mas não concluíram a suíte. O primeiro encontrou a fixture de concorrência E8 antiga (documento pendente antes de P9); ela agora cria uma versão de substituição pendente e disputa sua conclusão real contra publicação/revisão. O segundo apontou uma variável de fixture renomeada sem necessidade em outro teste, já restaurada. A suíte de publicação local passou (16 aprovados, 3 casos PostgreSQL concorrentes ignorados no SQLite). O run PostgreSQL 17/Redis `53358278931` passou na suíte completa.

A release isolada `/opt/preconsulta/releases/i92-d3f7e2d-release`, extraída do commit `d3f7e2d4ebfd25d267b179d6ecb1207c3b413f14`, foi construída como imagem `preconsulta-e2-app:i92-d3f7e2d`. Foram recriados somente `worker` e `document-worker` com `--no-deps`; na primeira verificação ambos estavam healthy, Django `check`, `migrate --check` e os dois Celery `ping` passaram. `web` permaneceu na imagem I9.1; Evolution, PostgreSQL, Redis, volumes e checkout `/opt/preconsulta` não foram tocados. Nenhuma migration foi aplicada.

Durante a leitura pós-implantação, a conexão SSH/LAN caiu: testes TCP para as portas 22 e 18000 falharam. Portanto o estado de processamento da sessão 14 após a ativação do novo worker, a outbox P8 e a estabilidade subsequente ainda não foram confirmados; não declarar a entrevista recuperada até reconectar e conferir inbox, ledger semântico e outbox sem ler conteúdo clínico.
