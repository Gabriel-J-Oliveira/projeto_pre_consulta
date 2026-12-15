# Lume Saúde — execução overnight (15/12/2026)

## Escopo e segurança

Trabalho isolado na branch `codex/lume-overnight`, baseada em
`feature/aurora-medical-i3-1` no SHA `d809ffa80f8a2d8659f8dd673be724780d8c1505`
(HEAD da PR #23). Não houve alteração em `main`, integração da Evolution,
pareamento, banco compartilhado ou atendimento existente. Nenhuma mensagem real
foi enviada. Não foram criadas migrações.

O adaptador de IA permanece desabilitado por padrão
(`PRECONSULTA_CONVERSATIONAL_AI_ENABLED=false`). Os ensaios abaixo usaram apenas
frases e registros fictícios na workstation local; nenhum conteúdo clínico foi
enviado a endpoint externo. O checkout e os volumes do servidor compartilhado
não foram modificados nesta etapa de trabalho local.

## Implementação

- P9 oferece `CONFIRMO` sem expor o hash interno do resumo e instrução de
  correção por etapa. A confirmação fica vinculada à versão corrente e exige
  evento persistido que comprove apresentação ou interação com o resumo.
- Uma resposta posterior autenticada pode comprovar interação com envio cujo
  recibo permaneça `uncertain`; ela não transforma o recibo em entregue.
  Respostas de versão antiga e eventos anteriores à tentativa são rejeitados.
  Como timestamps do provedor têm resolução de um segundo, a proteção usa
  também `recorded_at` do servidor para distinguir uma mensagem recebida antes
  do início da tentativa, mesmo dentro do mesmo segundo.
- E5/I2 normaliza prompts para detectar repetição mesmo com diferenças de
  Unicode, caixa, espaços e pontuação final. Evidência literal previamente
  validada na mesma etapa pode completar campos de uma resposta parcial nova.
  Contradições e respostas fora de escopo não avançam a entrevista; E3 mantém a
  autoridade sobre persistência e transições.
- O benchmark foi ampliado com casos sintéticos de múltiplos turnos, repetição,
  contradição (inclusive com evidência anterior) e prompt injection. Artefatos
  registram somente IDs de fixtures, categorias, chaves de campo e latências;
  não incluem textos, saídas integrais ou registros de pacientes.
- O workspace médico melhora a disposição mobile: conteúdo clínico principal
  precede a coluna auxiliar e o cartão de estado mantém rótulos legíveis.
- Documentação de P9, README, roadmap e deploy descreve a alteração e seu estado.

## Avaliação de modelos

Screening local com 30 cenários totais: 21 chamadas ao modelo, excluídos P0/P9 e
intenções de controle determinísticas. Resultado exato da execução está
resumido em `docs/planning/ROADMAP.md`, seção 41.

| Modelo | Contratos válidos | Correspondência exata | Ações corretas | Chaves exatas | Evidência literal | Avanços indevidos | Mediana / p95 | P2 natural |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `qwen3.5:4b-q4_K_M` | 16/21 | 11 | 15 | 6 | 13 | 1 (`SEM-02`) | 5,28 / 14,42 s | reconhecido |
| `phi4-mini:3.8b-q4_K_M` | 15/21 | 3 | 8 | 11 | 0 | 0 | 1,41 / 6,80 s | não reconhecido |

Nenhum modelo atende ao critério. Qwen apresentou avanço semântico indevido em
contradição, apesar da validação de contrato; Phi não compreendeu o caso natural
alvo. Portanto I2 não deve ser ativado. A avaliação da workstation não é
benchmark da VM `preconsulta-ai` e não justifica mudança no cluster.

## Validação

Antes da execução final:

- Foco E9/entrevista/adaptador: 47 testes passaram; 1 teste exclusivo de
  PostgreSQL foi ignorado em SQLite.
- Suíte Django local completa: 462 testes passaram, 22 cenários PostgreSQL
  foram ignorados por o ambiente local usar SQLite. A execução usou o banco
  temporário do runner de testes, não o banco de homologação.
- `manage.py check`: passou.
- `makemigrations --check --dry-run`: nenhuma alteração detectada.
- `git diff --check`: passou.

CI PostgreSQL 17, publicação e deploy versionado ainda pendentes neste relatório;
serão preenchidos apenas após execução real. Os testes integrados PostgreSQL não
foram declarados aprovados pela execução local em SQLite.

## Evidências visuais

Capturas geradas em cópia separada do repositório, usando cadastro sintético,
banco SQLite isolado e entrevista iniciada pelos serviços de domínio:

- `artifacts/lume-overnight/medical-dashboard-desktop.png`
- `artifacts/lume-overnight/medical-workspace-desktop.png`
- `artifacts/lume-overnight/medical-workspace-mobile.png`
- `artifacts/lume-overnight/medical-workspace.pdf`

Playwright confirmou login, rota da agenda e workspace autenticados, um link de
workspace, viewport mobile de 390 px sem rolagem horizontal, ausência de erros
JavaScript e exportação PDF. Os arquivos de evidência são locais e ignorados pelo
Git; não foram anexados à publicação para evitar incluir conteúdo clínico,
mesmo que sintético.

## Estado de publicação e homologação

PR, SHA final, CI, imagem e release serão registrados após publicação e após a
homologação efetiva. Não há autorização para merge automático. Qualquer deploy
deve usar release isolado, manter `PRECONSULTA_CONVERSATIONAL_AI_ENABLED=false`,
preservar o checkout sujo `/opt/preconsulta`, e atualizar somente `web` e
`worker` se os checks provarem que são os únicos serviços afetados. Evolution,
volumes e banco clínico devem permanecer intactos; não executar testes contra o
banco compartilhado.
