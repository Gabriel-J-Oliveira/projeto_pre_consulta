# Contexto do projeto de pré-consulta para planejamento com IA

Referência conceitual oficial, auditada em **14/10/2026** sobre a base
`1e199b4577d8a6c64b30c3744d4bea4adfd308bf`, preparada a partir do código e da documentação
do repositório público `Gabriel-J-Oliveira/projeto_pre_consulta`. Este arquivo é
autossuficiente para ser anexado a um chat de planejamento. Descreve o que existe,
o que é demonstrativo e o que ainda depende de decisão. A sequência Pré-IA foi
solicitada pela equipe; suas regras específicas e interfaces ainda exigem aprovação.
Atualização PR 01: base empilhada `47092e62196ae3705ece7246be3199c0d1b0a6de`,
branch `feature/pre-ai-domain-consent`; D01–D04 aprovadas em 14/10/2026 somente
para simulação técnica pré-IA. PR 00/#8 e PR 01 não estão integradas à main.
Atualização PR 02: branch empilhada `feature/pre-ai-event-ingestion`, base PR #9,
SHA `fae081e3796a780a0d5878338393585c86b4e6f3`. Ingestão técnica autorizada;
D05 é proposta restrita ao simulador, não contrato definitivo de canal real.
Atualização PR 03: D06 aprovada expressamente pelo solicitante em 14/10/2026
para o recorte técnico fictício do prompt; branch `feature/pre-ai-traceability`
baseada em PR #10, SHA `76818a0acd49f72bda518ca65ea6e43beb306bc5`. Sem merge.
Não contém credenciais, dados pessoais, banco local ou documentos de pacientes.

Atualização PR 04: D07 aprovada tecnicamente pelo solicitante em 14/10/2026,
exclusivamente fictícia; `feature/pre-ai-orchestration`, base PR #11 no SHA
`6f91164ba8cb66c97c4a6daff159d6bf6fbffdb3`. Contrato e handoff em revisão,
não aprovados só por publicação. Nenhum merge, IA real ou início de PR 05.

Atualização PR 05: complemento D04 aprovado em 14/10/2026 somente pré-IA fictícia;
`feature/pre-ai-medical-review` sobre PR #12, base
`c3d8c2f58c6449727fd9289f43d9b99997dc546f`. Médico atribuído/clínica publica
explicitamente completed→ready após validação build_summary. Sem merge ou PR 06.

Atualização PR 06 (17/10/2026): `chore/pre-ai-handoff`, base PR #13
`640e0350aed3878fe4171f30bdc6e9ad4658f59e`. D08 parcialmente aprovada no prompt
para testes/documentação/handoff, não infraestrutura. Consolidação simulada em
revisão, sem merge, contrato/handoff ainda sujeitos à aprovação do outro dev.

## 1. Produto e estágio atual

O objetivo é apoiar a preparação de consultas médicas: a recepção registra uma
pré-consulta, o paciente participa da coleta e confirmação de informações, e o
médico revisa o material antes do atendimento. A interface demonstra conversa,
fontes, anexos e síntese estruturada, incluindo ajustes e apontamentos médicos.

**Hoje é um protótipo com dados exclusivamente fictícios**, não um sistema em
produção ou pronto para receber dados reais. As telas operacionais e médicas,
autenticação, isolamento e persistência local existem. Coleta real com paciente,
LLM, WhatsApp, transcrição e infraestrutura externa não estão integrados.
Exibir uma “síntese da IA” no protótipo não significa que uma LLM foi executada.

Não há URL pública de produção confirmada. A validação nesta máquina usa a porta
8001 em um worktree separado, com SQLite explícito e banco próprio preservado.
A cópia principal da porta 8000 deve permanecer independente; disponibilidade
de um servidor local não deve ser inferida apenas pela documentação.

## 2. Tecnologias e arquitetura preservadas

- Python 3.14; `Django==6.1.1`.
- `python-dotenv==1.2.3` para configuração local.
- PostgreSQL como backend padrão por ambiente, driver `psycopg[binary]==3.3.6`.
- PostgreSQL 17 no serviço descartável de CI. SQLite somente com seleção explícita.
- Templates Django, CSS e JavaScript existentes; sem reescrita de frontend.
- Usuário padrão de Django, autenticação por sessão e proteção CSRF nativas.

Organização:

```text
medprep/           configuração, composição de URLs e seleção do banco
accounts/          autenticação: views, URLs, testes e template próprios
preconsultas/      domínio: modelos, forms, views, URLs, permissões e estados
                   templates/preconsultas/, migrations/, management/commands/
static/preconsultas/  estilos e comportamento das telas
scripts/           smoke tests Playwright, seleção explícita/Chromium/Edge local
docs/state-engine.md  proposta detalhada e validação do motor de estados
```

`accounts` não tem modelos de domínio. Consulta a função pública de destino
pós-login em `preconsultas.permissions`, sem duplicar as políticas do domínio.
Os modelos continuam em `preconsultas`; não foram movidos entre apps e não foi
reiniciado o histórico de migrações. Não existem apps vazios para agendamento ou
prontuário: serão criados somente quando essas funcionalidades entrarem no escopo.

## 3. Modelo de dados e vínculos

- `Clinic`: cadastro de clínica.
- `Doctor`: cadastro médico, `user` opcional OneToOne com User nativo e
  `clinics` ManyToMany já existente. Não criar uma segunda relação médico–clínica.
- `ReceptionProfile`: User OneToOne e clínicas ManyToMany.
- `Patient`: nome, telefone e campo legado opcional de idade. O fluxo manual
  aprovado usa **somente nome e telefone**, sem acrescentar idade/nascimento.
- `Consultation`: paciente, médico, clínica, slug, data/hora, tipo de atendimento,
  antecedência demonstrativa, estado e deslocamento de data das fixtures.
- `SourceItem`: fontes fictícias de mensagem, áudio e PDF; texto/transcrição
  demonstrativa e metadados locais.
  PR 03 acrescenta tipo imagem e origem de simulação; vínculo OneToOne opcional
  à mensagem recebida, momento/operador da materialização. Legados continuam nulos.
- `SummaryItem`: itens estruturados, atribuição e referências às fontes.
- `DoctorNote`, `Correction`, `Feedback`: interações médicas persistidas.
  PR 05 acrescenta actor opcional para novos registros; antigos continuam nulos.
- `OperationalEvent`: linha do tempo operacional. Eventos do motor guardam
  estado anterior/novo, origem, usuário, data/hora real e marca de simulação.
- `ConsentEvidence` (PR 01): consulta, referência da versão apresentada,
  manifestação simulada, origem, momento, operador interno e evento exclusivo.
  Não representa identidade autenticada do paciente ou prova jurídica.
- `InboundMessage` (PR 02): entrada privada durável, com namespace/versão/tipo,
  texto OU metadados de mídia, horários declarado/real, operador e evidência
  simulada aplicável. Não é `SourceItem` e não é exposta à recepção ou ao Admin.
- `SummaryRevision` e `SummaryRevisionSource` (PR 03): snapshots explícitos do
  item de resumo existente e suas fontes, com revisão, chave lógica, momento e
  operador da captura. Não geram resumo nem definem payload de resultado da IA.
- `AIExecution`, `AIAttempt`, `AIExecutionSource` (PR 04): execução técnica privada,
  tentativas explícitas e referência fonte/versão, independentes de SummaryRevision.
  Request e resultado validado permanecem privados; não aparecem no Admin/UI.
- `ClinicalPublication` (PR 05): publicação inicial simulada única por consulta,
  médico/clínica/usuário, execução/contexto, momento, evento e snapshots de saída/
  referências. Itens apresentados apontam à publicação/chave/kind/basis. Registro
  original preservado; marcador monotônico de necessidade de validação é derivado.

Migrações `0001`–`0003` preservam o protótipo original; `0004` acrescenta vínculos
internos; `0005_operational_state_engine` acrescenta metadados opcionais de eventos
e escolhas de estado. Não há migração de dados que transforme os estados antigos.
`0006_simulated_consent_evidence` acrescenta tabela/constraints de consentimento
e tipo de evento, sem backfill de manifestações ou alteração de estados legados.
`0007_inboundmessage` acrescenta somente tabela e constraints de entrada, sem
converter fontes/resumos existentes ou criar mensagens para registros históricos.
`0008_source_provenance_summary_revisions` acrescenta vínculos opcionais às fontes,
escolhas de imagem/simulação e tabelas de snapshots/referências. Sem backfill.
`0009_ai_orchestration` cria somente as três tabelas técnicas/constraints, sem
backfill de execuções, alteração de domínio ou migração de dados legados.
`0010_clinical_publication` acrescenta publicação/autoria e identificação explícita
de legado. Marca apenas o caso-base conhecido que coincide com fixture/escopo/
fontes/síntese sem ingestão ou execução; não transforma todos ready em legados,
não cria consentimento/publicação/autoria para registros antigos.

## 4. Autenticação e autorização são separadas

Login e logout existem para usuários **internos**, não para pacientes. Login
inválido retorna mensagem genérica; `next` externo é rejeitado; logout exige POST
e CSRF. Rotas internas, anexos e ações médicas são protegidos no servidor.

- Médico acessa somente consultas atribuídas ao seu cadastro e em clínicas
  vinculadas. Outra consulta da mesma clínica não se torna acessível por isso.
- Recepção opera somente nas clínicas de seu perfil e vê nome, telefone
  mascarado, agenda, estado e eventos operacionais. Não vê resumo, conversa,
  respostas, áudio, transcrição, anexos ou ações clínicas, nem por URL direta.
- Administração técnica gerencia contas e cadastros permitidos, sem acesso
  clínico implícito. `is_staff` ou superusuário não substituem vínculos.
- Django Admin mantém usuários/grupos, clínicas, médicos e perfis de recepção;
  pacientes e modelos clínicos não são registrados, inclusive para superusuário.
- Sem perfil/vínculo, acesso é negado. Perfis médico e recepção são independentes.

Um usuário que consegue acessar o Admin, mas recebe 403 nas outras telas, pode
estar corretamente bloqueado por falta de perfil. A solução é conferir vínculos,
não remover a autorização nem conceder acesso clínico global a administradores.

## 5. Telas e funcionalidades implementadas

Rotas principais, relativas à URL da instância:

- `/accounts/login/`: login interno.
- `/medico/painel/`: agenda demonstrativa, filtros e estados operacionais.
- `/medico/pre-consultas/demo/`: caso-base pronto.
- `/medico/pre-consultas/<slug>/`: consulta atribuída e autorizada.
- `/recepcao/pre-consultas/`: lista operacional e formulário lateral de cadastro.
- `/demo/`: portal autenticado de demonstração que serve cópias exatas dos seis
  protótipos originais Astra; interações simuladas ficam no navegador e não
  gravam no banco. O cartão opcional da entrevista é somente leitura e só aparece
  para o médico autorizado pela consulta configurada.
- `/admin/`: gestão técnica restrita.

As telas médicas oferecem visualização de síntese/fontes e registro de notas,
correções e feedback. Anexos são arquivos demonstrativos locais ignorados pelo
Git; arquivos ausentes recebem estado amigável, sem alegar processamento real.
Todas as telas internas mantêm saída por POST. Não há portal do paciente.

## 6. Cadastro manual e reutilização explícita de pacientes

O formulário da recepção valida vínculo médico–clínica no servidor. Procura
candidatos somente quando **nome completo normalizado e telefone normalizado**
coincidem, dentro dos pacientes que já têm consultas em clínicas autorizadas.

Nome: Unicode NFKC, espaços normalizados e casefold, sem remoção de acentos.
Telefone atual: novos cadastros usam identidade internacional E.164 em dígitos,
validada por `phonenumbers` (ex.: celular brasileiro `55` + DDD + nove dígitos).
Leituras e comparações normalizam registros legados sem reescrevê-los.

Havendo correspondências, o formulário exige escolher explicitamente um registro
ou criar novo. Sem correspondência, cria novo. A escolha é validada no servidor e
reconsultada antes de persistir. Não há reutilização por telefone isolado,
telefone único, mesclagem automática nem CRUD separado de pacientes.

Paciente novo, pré-consulta e eventos operacionais são criados em transação.
Reutilizar não altera a identidade do paciente existente. O registro começa em
`not_started`; nenhum convite real é enviado. A antecedência de 24/48/72 horas
continua demonstrativa, sem agendamento real.

## 7. Motor de estados: proposta local, não automação de produção

Reutiliza `Consultation.status`. Não cria um segundo estado. O serviço
`preconsultas.state_engine.transition(id, destino, actor=usuario)` centraliza
as transições, verifica escopo e usuário ativo, rejeita saltos e grava estado e
evento atomicamente. Origem habilitada: apenas `local_simulation`.
O serviço `record_simulated_consent` registra uma manifestação por consulta/versão
somente aguardando consentimento. Aceite deixa o estado aguardando; recusa grava
evidência/eventos e estado terminal atomicamente. Versões anteriores não são
sobrescritas. Início de coleta exige a última evidência de aceite e referência
de versão explícita `consent_version`; versão ausente/divergente é rejeitada.
A matriz simulada preserva médico atribuído/clínica e recepção/clínica, nega
admin sem vínculo, outras origens e atores sem escopo. Detalhes no
[motor](../state-engine.md); a matriz de produção permanece pendente.

| Conceito | Valor persistido |
| --- | --- |
| Registrada, mantendo o rótulo legado “Não iniciada” | `not_started` |
| Aguardando consentimento | `awaiting_consent` |
| Consentimento recusado | `consent_declined` |
| Em coleta, mantendo o rótulo legado “Em andamento” | `in_progress` |
| Aguardando confirmação do paciente | `awaiting_patient` |
| Concluída | `completed` |
| Incompleta | `incomplete` |
| Cancelada | `cancelled` |
| Pronta, estado legado de liberação clínica | `ready` |

Caminho principal: registrada → aguardando consentimento → em coleta → aguardando
confirmação → concluída. Consentimento pode ser recusado enquanto aguardado.
Coleta ou confirmação podem passar a incompleta. Estados não terminais desse
fluxo podem passar a cancelada. Estados finais não têm saídas nesta proposta.

**Concluída não equivale a Pronta.** O motor não produz `ready`; preserva os casos
prontos legados e não libera conteúdo clínico por mudança operacional.
`incomplete` também continua bloqueado clinicamente. Todas as transições são
simulações explícitas: não constituem prova de consentimento real do paciente.

Há bloqueio de linha no PostgreSQL e atualização condicionada ao estado anterior.
Falha de persistência do evento desfaz a mudança. Eventos novos não recebem o
deslocamento de datas das fixtures. Eventos antigos preservam seus dados e não
ganham autoria inventada. Não há rota HTTP ou botão de transição nesta etapa;
a validação manual está em `docs/state-engine.md`.

## 8. Operação e evidências técnicas

[docs/deploy.md](../deploy.md) é a referência única para instalação, variáveis
suportadas, PostgreSQL/SQLite, migrações, testes e preparação de homologação.
Cada desenvolvedor tem seu próprio `.env` e banco, não publicados. Não existe
fallback silencioso, conversão automática de banco nem implantação confirmada.

Resultados por entrega e backend ficam no [ROADMAP](ROADMAP.md), não são inferidos
da configuração do workflow. A base tem 86 testes, cobrindo autenticação/CSRF,
permissões, cadastro, rollback e estados. A CI real da `main` de referência passou
com PostgreSQL 17.11 e 86 testes em 11/10/2026; isso não é uma execução da PR 00.

## 9. Colaboração, branches e publicação

Equipe de dois desenvolvedores, branches curtas por tarefa e revisão entre eles;
sem branches permanentes por pessoa. Não usar force push nem contornar proteção.
Este repositório foi iniciado vazio para receber o protótipo existente, mantendo
o código validado, sem copiar bancos ou arquivos locais. O histórico Git foi
preservado posteriormente, junto às branches e registros das etapas antigas.
A origem técnica foi o snapshot `5474f4f` da antiga branch
`feature/preconsultation-state-engine`; não é uma reescrita da aplicação.

Fluxo atual:

```text
main (projeto completo: autenticação, permissões, pacientes e motor de estados)
  ← novas branches curtas por card
```

As antigas PRs #1–#4 permanecem intactas no repositório anterior, sem bloquear
este repositório. A nova PR #1 foi mesclada em `main`, reunindo todos os módulos.
As novas PRs #2–#6 são registros históricos fechados sem merge, não entregas
pendentes nem aprovações transferidas. As branches antigas preservam seus SHAs;
a antiga `main` está em `archive/previous-main`. Consulte
`docs/repository-migration.md` para o mapa e o histórico.

Fluxo padrão: branches curtas a partir da `main` integrada. Exceção autorizada
em 14/10/2026: PR 01 empilhada sobre `chore/prepare-pre-ai`, dependente de #8,
sem aguardar seu merge. Nenhum merge autorizado; aguardar CI real e revisão.
Proteção/rulesets não estavam
configurados na nova `main` durante a migração; configurá-los é uma pendência
para colaboração, não uma regra que tenha sido removida ou contornada.
Consultar `CONTRIBUTING.md` e a proteção atual; a autorização do solicitante para
merge não substitui os requisitos de revisão/checks do GitHub.

## 10. Decisões de produto e tarefas futuras

Não tratar os pontos abaixo como já aprovados ou implementados:

- Coleta real e prova/versionamento do consentimento e da confirmação do paciente.
- Permissões de transição em produção, interface para operar o motor e origens reais.
- Critérios/motivos de incompletude e cancelamento, timeout, retomada e reabertura.
- Elegibilidade clínica dos casos incompletos e liberação de conteúdo.
- Geração, revisão e promoção da síntese para `ready`, sem confundir coleta concluída
  com conteúdo pronto para revisão médica.
- Integração LLM, WhatsApp, transcrição, jobs, tentativas, idempotência e falhas externas.
- Armazenamento externo, upload, retenção e proteção de documentos reais.
- Agendamento completo, prontuário e eventual experiência do paciente.
- Hardening, gestão de segredos, backup, observabilidade, implantação e conformidade
  para uso com dados reais. A arquitetura atual não constitui certificação disso.
- Otimização da busca normalizada de pacientes em grande volume.

Não houve leitura atual do Notion para este snapshot. Novas regras devem ser
confirmadas com a equipe e com documentos de produto autorizados, sem preencher
lacunas por suposição. Planejamento pode propor alternativas, não marcá-las como
decisões já tomadas nem declarar cards concluídos.

## 11. Como usar este contexto em outro chat

Anexe este arquivo e descreva o objetivo do planejamento. Peça que a IA separe:
implementado, demonstrativo, pendente de validação técnica e pendente de decisão
de produto. Para cada card, solicite escopo, dependências, critérios de aceite,
testes, riscos e decisões necessárias, preservando as permissões já acordadas.

Antes de orientar uma implementação, confira o SHA e os arquivos atuais: este
documento é um snapshot, não sincronização automática do código ou do Notion.
Não envie `.env`, SQLite, senhas, tokens, documentos privados ou dados de pacientes
ao chat. Mais contexto técnico pode ser obtido no README da raiz,
`docs/state-engine.md`, testes e arquivos do domínio — sempre sem segredos.

## 13. Identidade de telefone e tentativas de WhatsApp — 13/12/2026

Aurora apresenta telefone brasileiro com DDI `+55` e máscara nacional; o backend
centraliza parsing/validação em `preconsultas.phone_numbers` e persiste novos
cadastros sem pontuação, em dígitos E.164. Entradas nacionais brasileiras são
interpretadas como BR; entradas internacionais precisam indicar o país por `+`,
`00` ou pelo seletor. Não se acrescenta `55` por suposição a números estrangeiros.
Convites, destinatários e remetentes dos webhooks usam essa mesma identidade; as
comparações aceitam valores legados formatados ou nacionais, sem migração em massa
nem deduplicação baseada somente no telefone.

O E4/E9 mantém um registro de tentativa com ID interno, estado, etapa, timestamp,
status HTTP opcional e categoria genérica. Corpo de resposta do provedor, telefone,
token e mensagem não são copiados para esse registro. Erros HTTP em POST de envio
permanecem incertos, salvo rejeição de autenticação ou endpoint comprovada; status
400 isolado não comprova que nada foi entregue. Convite incerto não é reenviado pelo
worker: a recuperação é uma ação única, autenticada e confirmada pela recepção,
reutilizando o mesmo atendimento e a mesma sessão. Respostas tardias continuam
idempotentes. O procedimento operacional está em [docs/deploy.md](../deploy.md).

O telefone é dado pessoal e o canal permanece restrito ao piloto. A validação da
biblioteca não verifica titularidade, elegibilidade de uso do WhatsApp ou consentimento
para contato; esses controles continuam fora do escopo desta mudança.

## 12. Divisão de responsabilidades e limites da trilha Pré-IA

O produto-alvo é SaaS Pré Consulta. “Lume Saúde” permanece a identidade visual
demonstrativa existente; PR 00 não faz rebranding ou muda telas. Multi-clínica
hoje significa vínculos e filtros no servidor, não um novo modelo de tenant
ou isolamento por schemas PostgreSQL. Não redesenhar essa arquitetura por suposição.

Desenvolvedor de backend (solicitante): domínio/regras, consentimento/estados,
entrada unificada, persistência/versionamento/rastreabilidade, orquestração
determinística, contratos de integração, provedor fictício, consumo/publicação
e revisão médica, testes, segurança, infraestrutura e documentação.

Outro desenvolvedor (IA): modelos reais, entrevista adaptativa/perguntas,
extração/estruturação, resumos/pontos de atenção, prompts e validação semântica
dos resultados. O backend também valida formato, versão, fontes, contexto,
idempotência e autorização; essas garantias não são delegadas à IA.

Sprint posterior: WhatsApp Cloud API, webhooks/mensagens reais e recebimento de
mídia. Agora, nenhuma chamada real a LLM, WhatsApp, transcrição ou storage externo.
Não implementar portal de pacientes, apps vazios de agendamento/prontuário,
dados reais ou substituição ampla de tecnologias dentro desta preparação.

## 13. Fluxo-alvo e interface de IA — planejamento, não implementação

Fluxo-alvo da trilha: cadastro → evidência versionada de consentimento → entrada
de mensagens/eventos simulados → fontes preservadas e dados versionados →
orquestração determinística/FakeAIProvider → validação de resultado → publicação
clínica controlada → revisão médica/correções/feedback. Gates e dependências
ficam no [ROADMAP](ROADMAP.md). Hoje o cadastro e o simulador de estados existem;
coleta/consentimento reais não existem. A branch PR 05 implementa publicação
controlada de resultados simulados, sem integração real ou pipeline automático.

Interface prevista (a acordar com o desenvolvedor de IA em PR 04): o backend
entrega contexto/fontes autorizados e versionados, por um contrato independente
do provedor; o adaptador retorna resultado estruturado com versão e proveniência.
O backend valida e persiste ou rejeita, registrando falha/tentativa sem liberar
conteúdo clínico. Retentativa/execução técnica não é estado operacional duplicado.
Na auditoria inicial DTOs e fake não existiam. A branch PR 04 agora implementa
`ai.v1`, Protocol/FakeAIProvider e orquestrador síncrono, sem filas. Referência
normativa única: [contrato IA](../ai/README.md); revisão/aprovação ainda pendentes.

Após aprovação do contrato da PR 04 e seus artefatos de conformidade, a IA pode
ser desenvolvida independentemente, sem aguardar PR 06; o backend continua com
o fake. Critérios e responsabilidades constam no [ROADMAP](ROADMAP.md).

A IA não gerencia autenticação, escopos médico/clínica, consentimento, status
autoritativo, persistência direta, entrega de mensagens ou liberação `ready`.
Resultado gerado não constitui diagnóstico nem decisão de publicação. Esses
limites devem orientar contrato e testes futuros, não criar endpoints nesta PR 00.

## 14. Auditoria histórica da base: reutilizar, não reimplementar

Auditoria de 14/10/2026; classificação por recurso, não certificação de produção.
Evidências apontam para arquivos revisados na base `1e199b4`:

| Recurso | Situação | Evidência e lacuna |
| --- | --- | --- |
| Apps e composição | Implementado | `medprep`, `accounts`, `preconsultas`, URLs/views/templates por app; preservar limites |
| Sessão, login, logout/CSRF, next seguro | Implementado | `accounts/views.py`, `accounts/tests.py`; não criar outro login |
| Escopo médico/recepção/Admin | Implementado | `permissions.py`, views, `admin.py`, `test_permissions.py`; não é isolamento completo de SaaS em produção |
| Cadastro/reutilização explícita | Implementado | `forms.py`, `test_patient_registration.py`; nome+telefone, escopo e transação; busca normalizada em Python pode precisar de otimização |
| Grafo e auditoria de estados | Demonstrativo, serviço implementado | `state_engine.py`, `test_state_engine.py`; só local_simulation, sem endpoint ou evidência real de consentimento |
| Consentimento versionado | Simulado na branch PR 01; ausente na base auditada | ConsentEvidence/consent.py, referência de versão e evento auditado; não é termo jurídico ou consentimento real |
| Entrada interna unificada e simulador | Simulada na branch PR 02; ausente na base auditada | ingestion.py/ingestion_simulator.py; entradas duráveis privadas, nenhuma transformação em fontes clínicas |
| Idempotência de entrada | Implementada para local_simulation na PR 02 | Chave origem/consulta/ID, comparação canônica, row lock PostgreSQL e unicidade; namespace real pendente |
| Fontes, vínculo item–fonte e correções | Parcial; proveniência de novas fontes na PR 03 | Fonte materializada aponta para InboundMessage; legados sem vínculo inventado, fixtures atualizáveis. Captura de correções explícita, não pipeline integrado |
| Resultados estruturados e histórico longitudinal | Snapshots/histórico restrito na PR 03; pipeline IA ausente | SummaryRevision captura estrutura atual, não schema de IA. Histórico somente ready do médico atribuído/clínica; patient_id não amplia escopo |
| Mídias privadas | Parcial/demonstrativo | Mapeamento local + FileResponse autorizado, teste de bytes fictícios; sem upload, retenção ou storage privado provisionado |
| Orquestrador/contratos/FakeAIProvider | Simulado na branch PR 04; ausente na main auditada | ai.v1/port/fake, execução privada/retry/obsolescência; sem publicação ou modelo real |
| Revisão médica | Parcial | Views/templates de notas/correções/feedback existem; sem ator registrado nesses modelos, versionamento de saída/publicação ou controle completo de concorrência |
| Pronta versus concluída | Fronteira preservada, liberação futura ausente | Views só abrem ready; motor não produz ready; fixtures e ORM podem definir estado, não há serviço de publicação validada |
| PostgreSQL, SQLite explícito, migrações | Implementado | `database.py`, requirements, `0001`–`0005`; base validada em CI, sem transferência automática de dados |
| Testes e CI | Implementado com lacunas | 86 testes, PostgreSQL 17 em CI; falta E2E pipeline novo, concorrência real, smokes browser no workflow e deploy validation |
| Produção/homologação | Ausente | WSGI entrypoint não é provisionamento; faltam hardening, servidor, static pipeline, backup/restore e monitoramento |
| Governança Git | Documentada, não imposta remotamente | main sem proteção/rulesets; CI existente, revisão do outro dev recomendada, habilitação depende de autorização |

Riscos transversais: flags de usuário não substituem vínculo; compartilhamento de
Patient não amplia escopo clínico; eventos operacionais devem continuar sem payload
clínico; source/result versionados não podem sobrescrever origem; preservar fixtures
sem tratá-las como dados do pipeline. Correções concorrentes e autoria completa
merecem validação no incremento de revisão, não correção oportunista nesta PR 00.

O grafo de simulação aceita transições por perfis vinculados, mas não verifica
consentimento real. No shell, o caller passa um User ativo; o serviço verifica
escopo, não autentica uma sessão ou a identidade do paciente. O shell é uma
ferramenta administrativa, não uma entrada pública. Essa política não está
aprovada para produção. Agendamento
demonstrativo usa deslocamento de data; não reutilizá-lo como relógio de auditoria.
As migrações não trazem um contrato para processamento externo ou isolamento
longitudinal. Nenhuma dessas lacunas requer reescrever modelos/UI na PR 00.

## 15. Referências oficiais e documentação contínua

- Este arquivo: conceito, arquitetura, responsabilidades e implementado versus alvo.
- [Deploy](../deploy.md): única fonte dos procedimentos/configuração de ambiente.
- [ROADMAP](ROADMAP.md): sequência 00–06, gates, decisões, execução e evidências.
- [Motor atual](../state-engine.md): grafo/validação manual do simulador existente.
- [Migração de repositório](../repository-migration.md): histórico preservado, não backlog.
- [CONTRIBUTING](../../CONTRIBUTING.md): governança e política permanente de atualização.
- [AGENTS](../../AGENTS.md): leitura e atualização obrigatórias para execuções do Codex.

Ao terminar cada incremento, aplicar a política de CONTRIBUTING: atualizar conceito
e deploy conforme impacto, registrar SEMPRE resultado/próximo passo no ROADMAP e
manter o README da raiz como navegação. Não manter guias operacionais conflitantes
nem declarar conclusão/CI por configuração ou intenção. Publicação da PR 01
empilhada foi autorizada; a execução atual autoriza também PR 02 empilhada,
sem merge. Posteriormente, D06 e a implementação/publicação da PR 03 empilhada foram
autorizadas expressamente. Posteriormente o prompt PR 04 aprovou D07 técnica e
implementação/publicação empilhada. O prompt PR 05 aprovou complemento D04 e
publicação/revisão empilhadas; merge e PR 06 não estão autorizados.

Posteriormente o prompt PR 06 autorizou consolidação/publicação empilhadas e
recorte D08 de validação/documentação/handoff. Sem merge ou integração real.

## 16. Contrato de ingestão PR 02 — D05 restrita à simulação

Canal é o transporte futuro (não implementado). Mensagem/evento recebido é uma
entrada durável `InboundMessage`, não um evento operacional de estado. Fonte
clínica `SourceItem` é outra entidade: transformar entradas em fontes versionadas
pertence à PR 03. Nenhuma chamada externa, arquivo binário, transcrição ou síntese.

Serviço interno `preconsultas.ingestion.ingest_message(payload, actor=operador)`.
O operador vem do contexto interno, nunca do payload. Somente perfis/vínculos da
PR 01; sessão HTTP/paciente não é autenticada por esse serviço de shell/testes.
Consulta inexistente/externa recebe `PermissionDenied` uniforme. Todas as chamadas,
inclusive reentregas, exigem escopo atual, `in_progress` e último aceite simulado
consistente com `consent_version`, reutilizando `require_consent` da PR 01.
Caso legado em coleta sem evidência não recebe consentimento inventado e é negado.

Exemplo fictício completo (ID substituído pela consulta isolada de teste):

```json
{
  "origin": "local_simulation",
  "contract_version": "sim.v1",
  "consultation_id": 123,
  "external_event_id": "sim-text-1",
  "kind": "text",
  "declared_at": "2026-01-01T12:01:00Z",
  "consent_version": "sim-v1",
  "text": "Mensagem exclusivamente fictícia."
}
```

Para `audio`, `image` ou `pdf`, substituir `text` por `media` com exatamente
`reference`, `mime_type`, `filename`, `size_bytes`. Referência é identificador
opaco fictício, não URL/caminho. Exemplo: `{"reference":"sim-media-audio",
"mime_type":"audio/mpeg","filename":"arquivo-ficticio.mp3","size_bytes":1024}`.

Limites técnicos v1 do simulador, NÃO limites aprovados de WhatsApp/produção:

- Consulta: inteiro positivo de 64 bits, nunca booleano/string.
- ID/referência: até 120 caracteres ASCII alfanuméricos, ponto, `_`, `:`, `-`;
  primeiro caractere alfanumérico. Texto: até 8000 caracteres, não vazio/branco.
- Versão de consentimento: até 80 caracteres e correspondência explícita.
- Horário declarado: ISO 8601 com timezone; normalizado UTC, sem assumir ordem
  de entrega. Horário real de recebimento é gerado pelo servidor.
- Nome de mídia: até 180 caracteres, sem controles/separadores de caminho;
  tamanho declarado inteiro positivo até 25 MiB (metadado, não arquivo recebido).
- MIME: áudio mpeg/ogg/wav; imagem jpeg/png/webp; PDF application/pdf.
- Campos desconhecidos, identidade de paciente/operador, binários, texto misturado
  com mídia, URL, versão incompatível e estruturas inválidas são rejeitados.

Idempotência: constraint única `(origin, consultation_id, external_event_id)` e
bloqueio da consulta compartilhado com os serviços de consentimento/estado no
PostgreSQL. Mesmo ID/conteúdo: `redelivered`; conteúdo diferente: `conflict`, sem
sobrescrever. IDs distintos com conteúdo igual e IDs iguais em consultas distintas
são entradas válidas. Recebimento original/operador nunca são sobrescritos.

Equivalência usa JSON canônico em memória, com chaves ordenadas, delimitadores
estáveis e horário declarado convertido a UTC com microssegundos. Inclui versão,
tipo, texto exato, metadados e versão do consentimento; exclui horário gerado,
operador e IDs internos. Espaços/Unicode do texto não são normalizados; mudanças
reais de texto/metadados/horário declarado são conflito. Não há campo genérico
de payload armazenado ou segunda máquina de estados.

Retorno `IngestionReceipt`: apenas `status` (`created`, `redelivered`, `conflict`),
`message_id` interno e `is_simulated=True`. Nunca retorna texto, mídia ou hashes.
Contrato inválido: `InvalidEnvelope`, mensagem genérica/código `invalid_envelope`;
estado/consentimento: `InvalidTransition`; escopo: `PermissionDenied`;
falha de banco: `IngestionPersistenceError` sanitizado e rollback. Não há logs de
payload nem novo `OperationalEvent`; operador/momento/evidência ficam na entrada
privada. Isso não autoriza leitura clínica pela recepção/admin.

Entradas fora de ordem preservam horário declarado e ordem de recebimento,
sem reordenar estados. O simulador interno retorna fixtures fixas e replays;
execução segura em banco temporário está em [deploy](../deploy.md). Não cria
usuários, consentimento ou consultas automaticamente; testes fazem setup explícito.

Pendências para canais reais: autenticação/origem, namespace por conta/integrador,
limites/mídias, semântica de ordem/reentrega após encerramento, identidade e
retenção. Proteção de métodos de instância não é WORM; SQL/QuerySet privilegiados
podem alterar dados. D06 foi aprovada para o recorte simulado da seção 17;
isso não aprova contratos ou retenção de canais reais.

## 17. Proveniência e revisões PR 03 — D06 técnica aprovada

Escopo fictício aprovado pelo solicitante em 14/10/2026: materialização, associação
entrada–fonte, snapshots da estrutura atual e histórico restrito. Sem IA,
publicação clínica, prontuário, transporte ou armazenamento externo. D08 mantém
retenção/infra produtivas pendentes; D07 define contrato final da IA na PR 04.

Interfaces internas de `preconsultas.traceability`:

- `materialize_message(consultation_id, message_id, actor=medico)`: médico ativo,
  consulta atribuída e clínica vinculada; mensagem da MESMA consulta, contrato e
  evidência simulada persistida válidos. Uma mensagem → uma fonte, OneToOne único,
  transação e lock da consulta PostgreSQL. Repetição retorna mesma fonte, sem
  sobrescrita. Retorna apenas `MaterializationReceipt(source_id, created)`.
- A entrada histórica validada pode ser materializada depois da coleta, sem
  alterar estado nem conceder leitura. A autorização aqui é de escrita interna;
  não é liberação de conteúdo ao operador/recepção. Médico é o perfil habilitado
  neste recorte, não staff/admin por privilégio técnico. Futuro ator automático
  precisará de contrato/autorização explícitos em incremento posterior.
- `source_provenance(consultation_id, source_id, actor=medico)`: exige clínica,
  médico atribuído E `ready`. Retorna IDs/origem/versão/horários/operadores/mídia
  da entrada original por vínculo, não copia ou reinterpreta identidade do paciente.
  Para legado retorna `legacy=True, message_id=None`, sem inventar mensagem.
- `record_summary_revision(consultation_id, item_id, actor=medico)`: exige leitura
  clínica `ready`; captura um SummaryItem já existente, sem gerar/alterar resumo
  ou correção. Retorna ID da revisão. Conteúdo/referências observados iguais são
  idempotentes; mudanças acrescentam revisão numerada, nunca sobrescrevem anterior.
- `summary_revisions(consultation_id, item_id, actor=medico)`: mesmo gate `ready`,
  devolve snapshots e IDs de fontes da própria consulta. IDs forjados/inexistentes
  ou fora de escopo recebem negação uniforme; referências inconsistentes rejeitadas.
- `patient_history(patient_id, actor=medico)`: lista metadados das consultas `ready`
  já atribuídas ao médico em clínicas vinculadas. Não consulta paciente fora do
  escopo, não prefetch de fontes e não inclui outros médicos ou casos inéditos,
  incompletos/cancelados/concluídos sem publicação. Mesmo patient_id não é permissão.

SourceItem mantém texto/horário declarado; metadados de mídia, horário real de
ingestão, origem, ID externo, operador simulador, consentimento e versão ficam
preservados em InboundMessage/ConsentEvidence. Materialização registra operador
e momento próprios. Autor de apresentação é “Entrada simulada”, não paciente
autenticado nem IA executada. Novas referências de mídia não têm duração/transcrição
inventadas, download ou arquivo binário; tipo imagem é apenas referência.
Nenhum conteúdo clínico entra em OperationalEvent, logs ou erros operacionais.

Modelagem de versões: SummaryRevision guarda consulta, SummaryItem e sua chave
lógica estável, número, data/operador, seção/rótulo/atribuição/valor original,
valor apresentado e ocultação existentes. Correção é referência numérica de
snapshot, NÃO autoria retroativa nem FK que impeça o reset demonstrativo. A última
correção/último update são capturados conforme a apresentação atual. Tabela
SummaryRevisionSource preserva fontes com FK protegida e unicidade; serviço e
validação de modelo rejeitam referências entre consultas. Não há JSON genérico,
DTO de IA, prompt ou diagnóstico aprovado nesta modelagem: é versionamento da
estrutura existente, independente de D07. Contrato real pode exigir evolução aditiva.

As views médicas antigas não disparam snapshots automaticamente: integrar captura
ao fluxo de revisão/publicação, com autoria/concorrência completas, fica na PR 05.
Os locks serializam os NOVOS serviços entre si; não certificam concorrência de
todos os escritores legados/ORM. Sem endpoints novos nem exposição no Admin.

Legados permanecem editáveis pelo load_demo e sem vínculo artificial. Somente
fontes materializadas têm proteção de sobrescrita/desvínculo nos métodos de
instância. Revisões preservam valores/referências próprios mesmo quando fixtures
restauram valores/correções. Fontes legadas ainda podem ser atualizadas pelo seed;
não tratá-las como evidência imutável de produção. SQL/QuerySet/bulk privilegiados
podem contornar validações de aplicação (incluindo integridade entre consultas);
FKs/unicidades não são WORM nem políticas completas de retenção.

## 18. Orquestração PR 04 — D07 técnica fictícia aprovada

`ai_orchestration.execute(consultation_id, operation, actor=medico, provider=fake,
retry=False)` valida médico ativo atual/consulta/clínica, estado permitido por
operação e último aceite simulado consistente. Seleciona somente fontes da consulta
e valida sua origem; todas entram no contexto versionado, inclusive conteúdo de
legados mutáveis. Não inclui nome/telefone/patient_id no DTO.

Reserva sob lock da consulta/fontes PostgreSQL com identity única, cria tentativa
e referências e encerra transação. Chama port fora do lock; nova transação revalida
escopo/estado/aceite/contexto antes de persistir resultado. Provider não autentica
nem publica. Retorno é só ExecutionReceipt com IDs/status/contagem/código sanitizado.
Recepção/admin sem médico continuam negados; nenhuma falha altera status operacional.

AIExecution/AIAttempt/AIExecutionSource mantêm request privado, contexto e provedor
versionados, fontes/versões, tentativas, resultado validado ou código sanitizado e
horários/atores. Não reutilizam SummaryRevision nem escrevem SummaryItem/Correction.
Execução mesma identidade é idempotente; retry explícito só transitório/indisponível,
máximo 3 tentativas. Concorrente recebe running, sem duplicar resultado aceito.
Mudança material cria outra execução; obsoletos são preservados, nunca consumidos
como atuais. `current_result` exige médico/clínica/ready e revalida contexto, output
e referências no momento de uso; completed continua sem leitura/publicação.

FakeAIProvider determinístico implementa três operações e cenários inválido/
indisponível/transitório, sem dependências/rede. Cita textos fictícios literalmente,
não inventa análise de mídia, diagnóstico ou transcrição. Contrato `ai.v1`, exemplos,
limites de operação/estado, port e testes independentes de Django estão em
[docs/ai](../ai/README.md), sem duplicar referência operacional/roadmap.

Limites: capturas técnicas privadas não integram UI/publicação; não há timeout,
fila ou recuperação automática de reserva running após crash/falha finalização.
Locks/constraints não são WORM/RLS contra ORM/SQL privilegiados ou certificação
semântica clínica. D08 e recuperação produtiva permanecem pendentes. IA independente
só após aprovação humana do [handoff](../ai/handoff.md), sem aguardar PR 05/06.

## 19. Publicação e revisão PR 05 — complemento D04 aprovado

Médico ativo atual, consulta atribuída e clínica vinculada publica explicitamente
uma consulta completed com execução build_summary fake bem-sucedida/ai.v1 atual,
aceite simulado consistente e fontes/versionamento/referências válidos. Camada
`ai_orchestration._validated_result` é INTERNAL: valida conteúdo sob autorização
separada de publicação OU leitura, não é API de leitura clínica. Current_result
mantém gate ready e exige publicação atual (ou fixture legada explícita); para novo
caso só retorna a execução escolhida pela publicação. Não há ready temporário.

`publication.publish_consultation` bloqueia consulta/fontes no PostgreSQL, revalida
execução, registra ClinicalPublication/evento e cria SummaryItem com fontes/kind/
key/basis rastreáveis. Chaves globais `pub-<id>-<kind>-<ordem>` não colidem com demo.
Attribution AI mantém convenção existente, mas interface identifica SÍNTESE SIMULADA,
nunca declaração autenticada do paciente. Pontos de atenção aparecem como observações
para revisão, não diagnóstico/prescrição. Snapshot de saída/referências e resultado
técnico original são preservados; publicação não substitui evidência original.
Estado ready e snapshots iniciais são gravados na MESMA transação. Recibo é só
publication_id/created. Mesma publicação repetida não duplica; outra execução em
ready não publica. Exigir >=1 item de síntese é aceite conservador técnico: resposta
vazia ou attention-only bloqueada, sem inventar conteúdo. Não sobrescrever itens
prévios para publicar uma consulta híbrida; caso sem síntese técnica não ganha botão.

Painel revela somente execução disponível e ação POST/CSRF, nunca texto técnico
enquanto completed. Depois, usa a página clínica existente e suas fontes/ações.
Novos casos sem idade não mostram “None anos”; não há campo novo no cadastro.
Indicador de prontas conta acessibilidade clínica, sem mudar status persistido.

`clinical_access.require_clinical` é gate comum de detalhes, anexos, escrita,
proveniência, histórico e current_result. Verifica usuário ativo atual, médico/
clínica, ready e validade de publicação/contexto/referências/itens. Locks da consulta
e fontes acompanham leitura/escrita transacional. Fonte/metadado/resultado mudou:
nega uniformemente, sem servir conteúdo antigo. ClinicalPublication guarda
requires_validation_at/validation_requested_by uma única vez; execução torna-se
obsolete, mantendo resultado e publicação. Guard desfaz escritas clínicas antes de
registrar só metadados de invalidação. Restaurar conteúdo não remove o marcador.
Painel mostra bloqueio; histórico exclui registros inválidos; status operacional
permanece ready. Política de revalidação/republicação está PENDENTE, sem ação
automática para contornar. Caller ORM/SQL/atomic privilegiado não é fronteira WORM/RLS.

Compatibilidade: legacy_demo é False por padrão, não editável nos forms/Admin.
Migração reconhece somente `demo-pronta` ready, paciente fictícia/CRM fictício/
clínica do seed, nove fontes legadas exatas, doze itens e nenhuma ingestão/execução.
`load_demo` marca explicitamente sua própria fixture conhecida; não é migração de
registros genéricos nem concessão de autorização por slug/ready. Fixtures de testes
históricos receberam marca EXPLÍCITA, sem alterar as asserções de isolamento; ensaios
de migrações usam modelos históricos/fixtures criadas antes do downgrade temporário.
Registros ready não identificados permanecem bloqueados, sem backfill clínico.

`publication.review_action` revalida gates/item e grava actor em notas/correções/
feedback. Correção e record_summary_revision são atômicos; captura antes e depois
preserva valor original/fontes/resultado técnico. Repetição da última correção
idêntica pelo mesmo ator não duplica correção/snapshot. Outras capturas têm número
ordenado sob lock; ator da captura não é autoria retroativa de legados. Actor antigo
nulo permanece nulo. Sem snapshots artificiais de notas ou feedback. Modelos
clínicos/publicação continuam fora do Admin; sem endpoints novos de paciente/IA.

Sem chamadas externas. Ready não é validação clínica; D08, segurança semântica,
assinatura/laudo, consentimento real, recuperação/republicação e produção permanecem
pendentes. Contrato/handoff IA ainda exigem aprovação humana própria.

## 20. Consolidação pré-IA — PR 06

Arquitetura simulada final preserva os apps e suas fronteiras: accounts autentica
sessão; preconsultas autoriza médico/clínica/recepção, registra cadastro e estado,
consentimento versionado e entrada sim.v1. traceability materializa entradas em
fontes e captura revisões; ai_orchestration constrói contexto/versionamento e
chama port/fake sem locks longos; publication valida/publica explicitamente e
clinical_access controla leitura/revisão/obsolescência. UI/URLs continuam no app.
Fluxo E2E positivo usa esses serviços, não promove estado via ORM para simular
integração. Materialização posterior pode invalidar resultado/publicação sem
apagar histórico ou alterar estado operacional. Correções não mudam a fonte/IA.

PR 06 não altera models, migrações 0001–0010, DTO ai.v1, grafo, autorização ou
serviços funcionais. Acrescenta 16 testes integrados (dois concorrentes PG),
consolida smokes isolados/portáveis e documentação. Os 219 testes anteriores
permanecem. Não há libs/serviços produtivos novos, mídia real, IA/WhatsApp,
storage, infraestrutura, republicação ou recuperação automática de running.

Referências atuais (a tabela da seção 14 é auditoria HISTÓRICA da main):
[matriz de prontidão](READINESS.md), [cenários/evidências](PRE_AI_VALIDATION.md),
[execução segura](../deploy.md), [handoff versionado](../ai/handoff.md).
Backend controla gates/persistência/publicação; IA implementa provedor/semântica
no contrato único aprovado. Revisão humana deve registrar revisor/data/SHA;
CI/publicação desta PR não a substituem. Após essa aprovação, IA independente
não depende de merge das PRs 05/06 ou de homologação/produção. D08 produtiva,
segurança jurídica/clínica e implantação permanecem pendentes.


## 21. Piloto WhatsApp/IA — contratos E1, 19/11/2026

O solicitante aprovou nesta conversa o plano E0–E10, roteiro genérico P0–P9,
dois esclarecimentos, fechamento com documentos pendentes, estados independentes
e publicação/revisão versionadas. E0 foi aprovada e a autorização atual permite
formalizar E1. Não autoriza iniciar E2 ou as integrações subsequentes.

[Contratos do piloto](../contracts/pilot/README.md) especificam channel.v1,
interview.v1, ai.v2, document.v1, outbound.v1, publication.v1, medical_review.v1 e
evidence.v1. Há esquemas, fixtures e validação offline independente, sem dependência
Django. ai.v1/port/fake/orquestrador e sua documentação permanecem inalterados.

A implementação Django atual continua sendo a trilha simulada documentada acima.
Nenhum motor de entrevista, transporte EvolutionAPI, modelo local, fila, upload,
republicação ou estado novo foi ligado à aplicação em E1. Os estados e operações
novos são especificação de alvo, não funcionalidades já disponíveis. A matriz
distingue testes de contrato executáveis de cenários futuros de serviço/integração.

## 22. Ambiente local dedicado ao piloto — E2

A configuração Compose da E2 define bancos PostgreSQL, Redis, redes e volumes
dedicados ao piloto, com portas de desenvolvimento limitadas ao computador local.
O Django executa as mesmas migrações da aplicação existente em seu próprio banco.
Celery fornece a infraestrutura da fila. EvolutionAPI e Ollama são serviços
independentes e as etapas de adaptadores e processamento seguem o ROADMAP.
O procedimento e os limites da validação ficam em [deploy](../deploy.md#12-ambiente-docker-isolado-do-piloto--e2).


## 23. Motor da entrevista fictícia — E3

O pacote preconsultas.interview persiste uma sessão de entrevista com revisão
monotônica, cópia do roteiro generic-1 e histórico de eventos e evidências
privadas. A sessão é vinculada à consulta. Uma coleta subsequente exige ação
explícita e vínculo com a sessão terminal anterior. Os serviços verificam o
escopo já existente de médico e clínica. A recepção recebe etapa, revisão e
andamento, enquanto a simulação de falas e documentos exige médico atribuído.

O aceite em P0 e a confirmação em P9 usam manifestações explícitas no
ensaio. P2 exige início e evolução para resposta completa e a dispensa de
P2/P3 depende de rotina confirmada. A sessão reserva no máximo dois
esclarecimentos por pergunta e distingue envio aceito, falha antes do envio
e resultado incerto. Mudanças concorrentes são serializadas por sessão no
PostgreSQL e revisão anterior não autoriza nova transição.

Ao apresentar P9, a sessão já tem o identificador da recapitulação gerada.
Uma correção volta à pergunta afetada, conserva o histórico e exige apresentar
e confirmar a nova recapitulação. O fechamento congela o snapshot, inclusive
documentos fictícios pendentes. Entrada tardia fica no histórico privado e
preserva a revisão do snapshot fechado.

A E3 mantém estado da entrevista separado do estado operacional legado e
do acesso clínico. Convite, apresentação, respostas e documentos são
simulados pelos serviços internos e testes. Consulte [fluxos e estados](../contracts/pilot/FLOWS.md)
e [procedimento de validação](../deploy.md#13-validação-do-motor-da-entrevista--e3).


## 24. Piloto WhatsApp — E4

A instância dedicada EvolutionAPI 2.3.7 recebe uma configuração de webhook
com chave própria e endpoint na rede isolada. O adaptador aceita um único
convite por sessão. Convites novos orientam o participante a responder
`CONFIRMO` ou `RECUSO`, sem código visível. A entrada sem código só pode ser
associada quando o remetente corresponde exatamente ao destino e há uma única
sessão elegível na instância. `CONFIRMO` em P0 e P9 é diferenciado pelo estado e
pela pergunta corrente; códigos existentes são apenas históricos e não são aceitos em novos eventos. Resposta
antiga, sessão cancelada e correspondência ambígua não avançam o motor. A caixa
de entrada registra a resposta normalizada e elimina duplicidades antes de
processá-la.

O Celery consulta o PostgreSQL para localizar os trabalhos pendentes.
O estado do envio é reservado antes da chamada externa. Repetições cabem
somente antes da tentativa de envio e resultados incertos exigem conferência.
O comprovante de aceite pelo provedor permite ao motor passar para
aguardando aceite. A decisão P0 usa a resposta persistida como evidência.
Após aceite, P1 fica pronta para apresentação. A E4 não interpreta conteúdo
livre nem envia perguntas seguintes. [Guia de teste](../deploy.md#14-piloto-whatsapp--e4).

Esse parágrafo registra um procedimento de homologação já aposentado em I7.1.
Atualmente, evento sem identidade PN/LID comprovada pelo provedor ou com conflito
permanece na quarentena cifrada; os dados/migrações históricos permanecem para
auditoria, mas os endpoints operacionais foram removidos.


## 25. Avaliação local da entrevista — E5

O serviço interno `interview.evaluate_response` recebe a fala fictícia, a pergunta
esperada e a revisão da sessão. A avaliação local usa regras determinísticas em
P1–P8. O motor aplica as transições, preserva a fala e sua classificação no
histórico privado e exige a participação explícita registrada em P0. A confirmação
em P9 continua vinculada à versão apresentada da recapitulação.

Respostas suficientes avançam pelo roteiro congelado. Desconhecimento e recusa
explícitos ficam registrados como tais. Uma resposta fora do assunto retoma a
pergunta ativa. Uma resposta parcial pode pedir o campo que falta. Os
esclarecimentos reservados consomem um dos dois slots da pergunta quando o
operador registra seu recibo no ensaio. Após o limite, o motor oferece uma
decisão e aguarda a manifestação do participante. O aceite de uma resposta
suficiente enviada espontaneamente continua possível.

As regras cobrem padrões do ensaio e tratam linguagem não reconhecida como
ambígua. O ensaio usa o serviço interno e dados fictícios, com a entrada real do
WhatsApp mantida no fluxo de P0 validado na E4. A avaliação de modelos
e o transporte das perguntas seguintes ficam para validação própria.
[Procedimento de validação](../deploy.md#15-avaliação-local-da-entrevista--e5).

## 26. Ensaio de modelo local — E6

O ensaio do Qwen3 4B Instruct roda no Ollama da rede isolada. O avaliador recebe
uma pergunta de `generic-1` e uma resposta fictícia por caso. Ele devolve um rótulo
e trechos de evidência. O adaptador acrescenta os campos obrigatórios faltantes,
a referência exata à fonte e, quando aplicável, a pergunta de retorno do roteiro.
O par resultante passa pela validação `ai.v2`.

O relatório compara classificação, intenção e ação candidata com a expectativa
do caso. A ação fica no relatório, sem execução sobre a entrevista. O fluxo
interno de regras da E5 e as operações do `ai.v1` permanecem em uso. O ensaio
usa apenas mensagens fictícias e dá origem a um registro local de métricas.
[Como executar o ensaio](../deploy.md#16-ensaio-local-de-modelo--e6).

## 27. Processamento local de documentos — E7

Em P7, o serviço interno registra PDFs, JPEGs e PNGs fictícios com o médico
atribuído à consulta e a revisão atual da entrevista. A mídia é conferida pelos
bytes. O original recebe uma referência opaca e um SHA-256 e fica no volume
privado do piloto. O PostgreSQL registra a versão, as tentativas e os resultados
validados pelo contrato `document.v1`.

O trabalhador de documentos usa Poppler para ler texto nativo de PDFs e
Tesseract em português para ler imagens e páginas digitalizadas. Mantém as
páginas em ordem com referências versionadas e sinaliza o uso de OCR. Em falhas
temporárias, duas novas tentativas podem ocorrer. Uma substituição preserva o
original e impede que uma extração antiga se torne a atual.

P9 pode confirmar a entrevista com um documento pendente. O resultado posterior
fica disponível para consulta privada na versão vigente do documento e preserva
o registro confirmado. O texto extraído e o relato do participante permanecem
em registros distintos. O ponto de entrada desta etapa é o serviço interno.
[Procedimento de validação](../deploy.md#17-processamento-local-de-documentos--e7).

## 28. Continuidade para o segundo desenvolvedor

O [handoff E0–E7](../contracts/pilot/HANDOFF.md) reúne os passos para obter
a branch do PR, iniciar no ambiente mínimo, escolher o ponto de entrada da
tarefa e carregar um novo chat de IA. Os contratos permanecem no catálogo e
os procedimentos ficam no guia de deploy.

## 29. E8 — publicação versionada e revisão médica

E8 acrescenta um fluxo versionado ao piloto E0–E7, separado de `ClinicalPublication`
e do publicador simulado de `ai.v1`. P9 continua apenas encerrando a entrevista:
nenhum candidato é publicado automaticamente. `preconsultas.pilot_publication`
constrói snapshots explícitos a partir do fechamento P9, respostas estruturadas,
eventos de origem, versões atuais de documentos e resultado/páginas processadas.
Cada versão registra hash do candidato/contexto, revisão da entrevista, revisão
de evidências e referências exatas. Conteúdo original, proveniência, lacunas e
correções ficam em registros distintos.

Modelos E8 aditivos: `PilotEvidenceContext`, `PilotPublicationCandidate`,
`PilotPublication`, `MedicalReview`, `MedicalCorrection` e `PilotPublicationEvent`
(migração `0014_e8_publication_review`). Os eventos e correções são append-only
no serviço/modelo; candidatos e conteúdo de publicação não podem ser sobrescritos.
Uma restrição parcial no PostgreSQL garante no máximo um candidato e publicação
atuais por entrevista. `PilotDocument`/`PilotDocumentVersion`/`PilotDocumentAttempt`
continuam sendo as fontes E7; nenhuma tabela ou texto é copiado para o publicador
legado.

Documentos pendentes são reconhecidos por documento, versão e estado exatos;
documentos com falha/rejeição também podem ser reconhecidos, mas a publicação
permanece parcial. Mudança material de versão, conteúdo, sucesso/falha ou pendência
altera o contexto, marca candidato anterior como superado e publicação corrente
como `requires_revalidation`. A conclusão posterior de P7/P9 não altera o snapshot
P9 nem publica automaticamente. Mudanças transitórias entre estados pendentes
(por exemplo, `queued`/`processing`) não mudam o contexto material; a ação ainda
confere o estado exato reconhecido. A atualização de contexto e o evento
`evidence.v1 changed` são gravados com o resultado E7 na transação que mantém
o lock da sessão como primeiro lock.

A primeira publicação exige P9 confirmado, consulta operacional `completed`,
candidato e reconhecimento explícitos. A própria ação médica grava publicação,
revisão pendente, evento e `completed → ready` em uma transação. Republicação
exige novo candidato e autorização explícita, cria revisão seguinte e mantém
`ready`; a versão anterior segue como `requires_revalidation`. Retirada registra
autor, horário e motivo, preserva a versão e elimina a publicação vigente sem
apagar histórico. O leitor serve apenas uma versão `current` cuja revisão/contexto
continuam atuais; histórico expõe somente metadados, nunca conteúdo retirado ou
ultrapassado.

Cada versão cria uma revisão médica própria: `pending → in_review → completed`.
Correções append-only preservam o valor anterior, substituição, motivo, autor,
data, revisão da publicação e referências de evidência. Não reescrevem o snapshot,
não alteram a origem e não são copiadas à versão seguinte. Concluir revisão parcial
exige reconhecer novamente as lacunas atuais exatas. Ser `staff`/superusuário não
autoriza o acesso; o serviço bloqueia usuário ativo, sessão, consulta, perfil
médico atribuído e vínculo médico–clínica. Recepção, IDs conhecidos e URLs diretas
não liberam conteúdo. O endpoint usa login, POST/CSRF e a interface está no painel
médico em `/medico/piloto/sessoes/<id>/publicacao/`.

As comparações candidato/documento mantêm as duas origens lado a lado e exigem
comparação médica; não há classificador semântico de contradições. Não se faz
inferência clínica ou decisão automática de divergência. Nenhuma operação chama
LLM, WhatsApp, transcrição ou storage externo. O publicador legado continua
inalterado e suas rotas não leem publicações E8.

Aceite cobre PUB-01–08, AUTH-01–03 e DOC-07 em
`preconsultas.test_pilot_publication`; os testes de corrida PUB-07/08 exigem
PostgreSQL real e são ignorados no SQLite. Os resultados por branch/SHA e os
limites efetivamente validados constam no [ROADMAP](ROADMAP.md) e no
[procedimento de teste E8](../deploy.md#18-publicação-e-revisão-médica--e8).

## 30. E9 — entrevista pelo WhatsApp

E9 conecta uma consulta já criada pela recepção ao transporte E4, reutilizando
o motor P0–P9 de E3 e o avaliador determinístico E5. Não cria Patient/Consultation,
não chama LLM/Ollama e não implementa as telas Aurora. O detalhe de serviços,
rotas, segurança, fila e limitações está no [handoff E9](../contracts/pilot/E9-WHATSAPP.md).
O aceite autenticado pode reconciliar uma resposta tardia de convite `uncertain`
quando instância, código e remetente coincidem exatamente. O worker mantém o
inbox idempotente e usa `interview.operate(action="invite")` e
`interview.record_whatsapp_agreement` para registrar os eventos E3 e avançar P0;
`InterviewSession.state` não é promovido diretamente pelo transporte. P9
apresenta uma recapitulação e aceita `CONFIRMO` simples; a versão vigente fica
vinculada no servidor ao prompt/outbound apresentado, e respostas obsoletas são
rejeitadas. O formato legado com hash permanece aceito apenas quando confere. Antes da
resposta autenticada, `created`/revisão 0 é o estado esperado para um envio de
resultado incerto. Logs e eventos operacionais allowlist registram etapas sem
telefone, JID, código ou conteúdo clínico.
O estado desta entrega, SHA, testes e pendências será registrado no
[ROADMAP](ROADMAP.md) sem concluir E10 ou implantar migração no banco compartilhado.

## 31. Aurora funcional — camada de recepção

A Central Aurora em `/recepcao/` integra fila, agenda e gestão administrativa de
pacientes em uma SPA. Views JSON e serviços no próprio app `preconsultas` consomem
`Consultation`, `Patient`, `Doctor`, `Clinic`, `ReceptionProfile` e os eventos
operacionais já existentes. Não foi criado outro motor de entrevista/agendamento.

`PatientClinic` registra o escopo administrativo das unidades com as quais o
cadastro de paciente está relacionado. A migração 0016 infere os vínculos legados
das consultas existentes e acrescenta duração e estado de agenda separado de
`Consultation.status`. Essa relação não expande acesso clínico nem substitui os
vínculos de recepção/médico. `ReceptionActivity` guarda só eventos administrativos
allowlist, sem notas livres.

Duplicidade exige escolha por nome completo normalizado e telefone normalizado;
sem merge, chave única de telefone ou busca por telefone isolado. Ações de agenda
persistem transacionalmente e verificam escopo, médico-clínica e conflitos no
servidor. Entrevistas E9 seguem separadas e podem ser iniciadas a partir de uma
consultation existente, somente depois da confirmação explícita de envio. Nenhum
estado é promovido pela recepção. A projeção operacional não inclui conteúdo de
entrevista/documentos nem publica o estado clínico `ready`.

Detalhes dos endpoints, migração, limites de privacidade e operação estão no
[handoff Aurora](aurora-functional-handoff.md) e em
[deploy §20](../deploy.md#20-central-da-recepção-aurora-funcional). O estado e os
resultados verificados ficam em [ROADMAP](ROADMAP.md). Implementação em branch
dependente E9 não significa integração/implantação na VM compartilhada.

## 32. Identidade WhatsApp PN/LID e quarentena

Telefone E.164, PN JID (@s.whatsapp.net) e LID (@lid) são identidades
distintas. PN só é telefone quando validado integralmente como número canônico;
não se adiciona nem remove o nono dígito brasileiro. LID só é associado por par
PN/LID fornecido pela Evolution no envio ou na mensagem e coincidente com o
paciente, convite e clínica. Vínculos incluem instância e clínica.

Eventos autenticados sem identidade resolvida entram em quarentena cifrada por
até 24 horas, deduplicada por HMAC e limpa pelo worker. Eventos sem prova confiável
não são associados nem reprocessados por procedimento manual. A quarentena não é
exposta à recepção nem ao Admin. Consulte o
[procedimento vigente](../deploy.md#30-operação-vigente-do-whatsapp--i71).

Na resolução pelo endpoint `chat/whatsappNumbers`, o sistema guarda HMACs
independentes do JID retornado e do telefone canônico consultado, além do horário
da prova. Assim um vínculo histórico pode receber evidência atual do provedor sem
alterar sua proveniência ou confiar apenas nela; a associação só é usada quando
ambos os valores conferem no escopo da instância e da clínica. A migration 0031
adiciona esses campos sem alterar vínculos antigos.

No envio, uma resposta da Evolution com representação PN alternativa só é
considerada aceita pelo provedor se o JID exato estiver associado à prova do
lookup para o mesmo destino e escopo. Isso não comprova entrega ou leitura; sem
correspondência exata, o resultado permanece incerto e não há reenvio automático.

## 33. Verificação auditada de identidade WhatsApp no piloto — aposentada em I7.1

> Histórico: os endpoints, tela, desafio por ligação, revisão e vínculo manual
> foram removidos do runtime. Migrações, modelos e registros anteriores permanecem
> intactos para preservar a auditoria.

### 34. Vínculo manual de identidade exclusivo para homologação — aposentado em I7.1

O endpoint, a interface e as flags de vínculo manual foram retirados. O fluxo por
ligação/prova também está aposentado para eventos novos. Modelos e registros
históricos não são apagados. Eventos autenticados sem associação confiável da
Evolution permanecem em quarentena cifrada por 24 horas; não há associação por
aproximação de número ou pelo código do convite. Consulte o
[procedimento atual](../deploy.md#30-operação-vigente-do-whatsapp--i71).

## 35. Aurora Médica I3.1 — histórico e progresso compartilhados

O dashboard e o workspace médico usam a mesma navegação e camada visual Aurora.
O workspace reconstrói a entrevista a partir de todos os `InterviewEvent` e
mensagens de saída persistidas, com ordenação temporal estável e deduplicação por
registro. Relatos em `response_evaluated` aparecem como tentativas recebidas, com
classificação e propostas de campos claramente não consolidadas; somente eventos
`response` alimentam os fatos confirmados por etapa. Perguntas repetidas,
esclarecimentos, pausas, avaliações e respostas tardias continuam auditáveis.

Uma projeção comum mede apenas etapas P1–P8 com resultado persistido. A etapa atual
é mostrada à parte e não conta como concluída; uma resposta parcial/“não sei” só
conta quando o motor a registra como resultado e avança. Recepção recebe somente
contagens, percentual e código da etapa, sem conteúdo clínico. A IA conversacional
permanece desligada; a melhoria determinística E5 trata os dois exemplos fictícios
de P2 preservando o texto-fonte e só avança com onset/evolução presentes no relato.

Envios marcados como incertos continuam incertos. Quando há evento persistido de
interação posterior autenticada, o workspace mostra esse fato sem declarar
entrega/leitura. Não há migration ou configuração nova. A direção de interação
entre entrevistas e telas segue descrita em `medical_workspace.py`; o estado e a
validação de I3.1 estão no [ROADMAP](ROADMAP.md).

## 36. I4 — E2E P0–P9/E8 e homologação do adaptador semântico

O teste integrado `test_pilot_i4_e2e_postgres.py` percorre o agendamento pelo
serviço Aurora, convite/aceite por webhook autenticado, P1–P8, recapitulação P9,
workspace médico, candidato E8, publicação explícita, correção e conclusão da
revisão. Celery usa worker e Redis descartável; Evolution fica atrás de um
transporte falso. Correção de resposta, pausa/retomada, contradição e webhook
duplicado são exercitados sem manipular diretamente `InterviewSession`. Depois
de P9, o teste percorre o consentimento **simulado** E8 por `consent.py` e pelas
transições permitidas, mantendo separado do aceite WhatsApp. P9 não publica.

No ambiente local SQLite essa classe é ignorada. A CI PostgreSQL 17 + Redis do
HEAD `7c80aae` passou no run `49539843695`: 471 testes, 3 skips, incluindo o
E2E e os testes PostgreSQL E9. O benchmark independente de múltiplos turnos usa
apenas textos fictícios e não grava saída textual. O ensaio Qwen 3.5 9B não
aprovou precisão e latência; E5 continua ativo e
`PRECONSULTA_CONVERSATIONAL_AI_ENABLED=false`. Consulte o [relatório I4](../reports/LUME_I4_2026-12-15.md)
e o estado completo no [ROADMAP](ROADMAP.md).

## 37. I5 — contrato semântico com evidência e gate de homologação

O adapter pode propor valores normalizados em vez de exigir que cada valor seja
uma cópia literal. Cada proposta associa campo e valor a citações literais
contíguas da mensagem atual ou de até oito falas anteriores da mesma entrevista.
Python revalida o vínculo da citação com a fonte, a lista de campos permitidos,
normalização conservadora e preservação de negação; texto sem evidência ou valor
que introduza fatos continua rejeitado. A normalização apenas permite variações
seguras de caixa, acentos, abreviações explícitas e números escritos por extenso;
não substitui julgamento clínico.

E5 mantém a autoridade determinística sobre fora de escopo/contradição e é o
fallback em falha, timeout ou proposta inválida. E3 segue controlando cobertura,
revisão, consentimento e transições. O modo de schema JSON e o formato JSON
object são selecionáveis para comparar compatibilidade entre provedores. Nenhum
endpoint hospedado foi configurado; a transmissão externa permanece bloqueada
sem aprovação explícita.

O runner independente `preconsultas.i5_ai_benchmark` define 61 cenários fictícios
em sete diálogos completos P1–P8, com erros, informação distribuída, parcialidade,
correção e contradição. O relatório não contém textos de falas. A suíte valida
estrutura, cobertura, evidências, classificação, ação, latência e fallback. Na
tentativa CPU-only local de Qwen 3.5 9B Q4, a resposta alvo excedeu o timeout de
20 s; o teste pontual de Qwen 3.5 4B Q4 também excedeu 20 s. Não houve execução
completa dos 61 casos com um modelo real e nenhum modelo foi aprovado. Proxmox
não tem nó individual com RAM para VM de 24–32 GiB; expansão
ou host de teste dedicado é pré-requisito para avaliar 8B–14B CPU-only com margem.
O código I5 foi implantado após CI em release isolado
`/opt/preconsulta/releases/i5-9c43e18`; a flag
`PRECONSULTA_CONVERSATIONAL_AI_ENABLED=false` permanece e E5 está ativo. Ver
[diagnóstico I5](../ai/incremento-2.md#i5--valores-normalizados-com-evidência-ancorada),
[deploy](../deploy.md#24-i5--evidência-semântica-e-release-de-homologação) e
[ROADMAP](ROADMAP.md).

## 38. Cancelamento transacional de sessão WhatsApp (I6.1, atualizado em I7.2C.1)

O serviço de cancelamento de agendamento agora integra o encerramento E3 da
entrevista e o ciclo WhatsApp na mesma transação. Desativa convite, encerra
sessões ativas, revoga o gate de IA por evento auditável, cancela outbounds
pendentes e marca respostas ainda pendentes como obsoletas. Recibos enviados ou
incertos e registros históricos não são apagados. Uma requisição externa já em
`sending` impede a operação completa sem alteração parcial; depois da
finalização/reconciliação, a recepção pode repetir. Repetição após cancelamento
é idempotente.

Convites e outbounds validam o estado agendado antes do despacho. A criação de
convites para uma mesma identidade de destinatário/instância é serializada no
PostgreSQL. Respostas que encontram uma ambiguidade histórica não são descartadas:
ficam cifradas em quarentena por 24 horas e o worker pode reprocessá-las pelo
webhook normal após a rota conflitante ser regularizada. A expiração remove o
payload cifrado, mas preserva a linha de auditoria e as relações protegidas.
Detalhes e limitações da entrega estão no [ROADMAP](ROADMAP.md#i72c1-ciclo-de-vida-de-agendamentos-entrevistas-e-convites).

## 39. Aurora A1–A3 — integração funcional em preparação

A1–A3 usam a camada existente da recepção em vez de criar um app ou motor
paralelo: `aurora_services` trata pacientes, duplicidades, agenda e projeção
operacional; as rotas de WhatsApp/E9 tratam o convite, o aceite e a quarentena.
O alias `/aurora/` mantém essa Central autenticada acessível junto do protótipo
Astra original em `/demo/`, que continua somente leitura e sem alterações. A
fidelidade visual do alias e das navegações específicas para Agenda, Diretório e
Acompanhamento ainda precisa ser comparada por Playwright aos protótipos; consulte
o estado e as pendências em [ROADMAP](ROADMAP.md#51-integração-funcional-da-aurora-a1-a3--em-preparação-16122026).

A autorização demonstrativa Groq é opcional, desligada por padrão, apenas para o
operador staff configurado em homologação. O registro de aprovação/revogação é
append-only, escopado por paciente, clínica e instância, e separado do gate
individual da entrevista. Nenhuma tela de recepção recebe conteúdo clínico.


### Memória semântica da entrevista

O worker monta uma projeção dos eventos da sessão com campos ausentes,
informados, negados, incertos, desconhecidos, recusados ou em conflito.
No provedor externo, a projeção usa somente eventos com identidade
verificada dentro da autorização pela política ativa e omite identificadores
internos. Achados de outras etapas são observações literais com origem no
evento do relato. Os mesmos eventos preservam versões anteriores. E3 continua
a confirmar cada etapa e E5 continua disponível como fallback. O roteiro e a
decisão de encerramento permanecem sob controle do E3.


O E3 pode consolidar etapas antecipadas quando todos os campos obrigatórios
têm evidência literal suficiente. A resposta consolidada referencia os
eventos originais usados em cada campo para leitura médica e publicação.
Incerteza e conflito não bastam para dispensar uma pergunta. O consentimento,
a decisão sobre documentos e a confirmação final seguem o fluxo explícito.

### Gateway conversacional I7.2C.2 — transportes desacoplados

O contrato de interpretação, a memória de sessão, as evidências literais e a
validação Python/E3 não dependem do provedor. O gateway monta um `ProviderConfig`
de deployment e seleciona Ollama, Chat Completions OpenAI-compatible ou o
endpoint oficial OpenAI Responses. Modelo, endpoint, credencial e opções de
saída estruturada, reasoning, temperatura e limite de saída ficam no adaptador
e na configuração externa ao motor. A chave não é incluída na representação da
configuração nem nos logs.

Uma falha externa não é apresentada ao paciente como incompreensão: a resposta
autenticada permanece pendente e é retentada com backoff limitado; uma resposta
posterior da mesma entrevista aguarda a anterior, preservando a ordem. Quando o
gateway está desligado, E5 segue como caminho determinístico normal. E3 continua
controlando cobertura, consentimento e transições; o provedor apenas propõe
interpretações com evidência ancorada. OpenAI ainda exige segredo operacional,
autorização da classe de dados e homologação real antes de uso com paciente.

Na I7.2D, o contrato semântico também associa cada esclarecimento a um único
campo obrigatório ainda ausente; E3 descarta perguntas cujo alvo já esteja
coberto ou seja opcional. A suficiência de P5 termina quando o uso do medicamento
foi informado, negado, desconhecido ou recusado; nome, dose e frequência não são
requisitos do MVP. A recapitulação P9 usa texto original rotulado em linguagem
simples, sem IDs P1–P9, e distingue desconhecimento, recusa e informação
divergente. Uma correção natural identificada pelo gateway reabre uma etapa por
meio do serviço E3, preserva campos não corrigidos com suas fontes e continua
exigindo `CONFIRMO` para concluir.

### Fundação multimodal I8A

| Camada | Componente reaproveitado / novo | Limite mantido |
| --- | --- | --- |
| Transporte | `channel.v1`, `PilotWhatsAppIncoming` e identidade E4 | O webhook continua autenticando e resolvendo identidade; I8A não altera o payload Evolution nem baixa mídia ainda. |
| Original privado | Volume `PILOT_DOCUMENT_ROOT` e novo `private_media_store.py`, também usado por E7 | UUID opaco, bytes fora do PostgreSQL, SHA-256/MIME/nome/tamanho/versionamento persistidos; nenhum endpoint público novo. |
| Associação | `PilotConversationMedia` → evento inbound → convite → sessão → consulta/paciente/clínica | Só entrada autenticada em entrevista ativa depois do P0 aceito. A leitura clínica usa a autorização médica E3 existente. |
| Extração | `document_extraction.extract_pages` e `document.v1` | Reusa Poppler/Tesseract/Pillow e fila existente; sem OCR ou worker paralelo. |
| Áudio | novo `transcription.v1` + port `Transcriber` | Contrato vincula evento, consentimento, revisão e versão. Não existe modelo/transcrição operacional nesta etapa; sem adapter, áudio não é classificado como entendido. |
| Interpretação | source de mídia existente `ai.v1`; gateway conversacional multiprovedor e memória E3 | I8A não cria gateway nem integra resultado à conversa. A futura integração deve validar evidência e transição no E3. |
| Assíncrono | Celery `document-worker`, fila `pilot_documents` | Jobs idempotentes, versionados, leased e ordenados por evento dentro da sessão. Nenhum serviço Docker novo. |

E7 permanece o caminho de documentos anexados no roteiro. A nova entidade de
mídia cobre a origem autenticada pelo canal sem reclassificar documento como
resposta clínica. Original, transcrição/OCR e interpretação permanecem artefatos
distintos. Essa fundação ainda requer a integração Evolution de download/ingress
e a ponte de resultados para memória E3; não habilita áudio/imagem/PDF para um
paciente no WhatsApp automaticamente.

### Evolução I8B — áudio de WhatsApp

I8B completa o ingresso de áudio sem criar outro sistema de filas ou arquivos:
Evolution resolve mídia pelo ID do evento, `PilotConversationMedia` preserva
origem e versão no volume privado de E7, e `pilot.media.drain` executa download
e transcrição na fila Celery `pilot_documents`. O adapter usa `transcription.v1`
independente do provedor; OpenAI é o padrão configurável e Groq é opcional para
desenvolvimento. Ambos exigem opt-in externo e gate por sessão. Eventos de texto
e mídia criam barreiras de ordem por sessão. O transcript fica como artefato
privado, ainda sem alimentar memória/E3 nem a conversa; essa ponte é o futuro
escopo da I8D. Falha de serviço, formato inválido, cancelamento e áudio
incompreensível são estados técnicos preservados, nunca resposta clínica
automática.

### I8C — imagens e PDFs pelo WhatsApp

I8C reutiliza a recepção de áudio I8B, `PilotConversationMedia`, storage privado, fila `pilot_documents` e extração E7. Mensagens Evolution `imageMessage`/`documentMessage` guardam legenda e metadados fornecidos; o tamanho, formato real e páginas são revalidados após download. São admitidos JPEG/PNG/WebP e PDF até 10 MiB, com extração por página e OCR E7 para digitalizados. Resultados e arquivo original são versionados separadamente. Mídias pendentes bloqueiam mensagens posteriores somente na mesma sessão, até um resultado terminal; falhas, cancelamento e duplicatas preservam o inbox e não alteram o E3. A saída não entra na memória nem é apresentada à entrevista antes da I8D.

O OpenAI Responses existente aceita anexos `input_image`/`input_file` por data URL, depois de resolver e validar a referência privada e o escopo da consulta. I8C não habilita envio externo nem chama OpenAI ou Groq. Sem mudança de modelo ou migration.
