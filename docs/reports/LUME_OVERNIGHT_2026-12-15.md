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
| `gemma3:4b` | 14/21 | 3 | 6 | 11 | 3 | 2 (`SEM-18`, `I2-CONTRADICTION-P6-prior`) | 3,15 / 11,80 s | reconhecido |

Nenhum modelo atende ao critério. Qwen apresentou avanço semântico indevido em
contradição, apesar da validação de contrato; Phi não compreendeu o caso natural
alvo; Gemma reconheceu o caso natural, mas avançou em duas contradições. Portanto
I2 não deve ser ativado. A avaliação da workstation não é benchmark da VM
`preconsulta-ai` e não justifica mudança no cluster.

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

CI PostgreSQL 17 passou nos runs
[49443461919](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49443461919)
e [49444574531](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49444574531)
da PR #24. Ambos executaram checks, plano e aplicação de migrations, `load_demo`
duas vezes e suíte de testes sobre PostgreSQL isolado. O segundo validou o HEAD
documental `b5b3ecb`.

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

As capturas permanecem no diretório local ignorado pelo Git e são fornecidas
como artefatos da execução; não são links publicados no GitHub.

## Estado de publicação e homologação

PR draft #24: [Overnight: harden interview flow and Aurora workspace](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/pull/24),
branch `codex/lume-overnight`, base `feature/aurora-medical-i3-1` (PR #23), sem
merge. Commit `a6d37998a79d0211dfb954f21fb44bac0f501b35`.

Em 15/12/2026 a homologação foi atualizada no release isolado
`/opt/preconsulta/releases/overnight-a6d3799`; a cópia `/opt/preconsulta` ficou
intacta. Imagem `preconsulta-e2-app:overnight-a6d3799`, ID
`sha256:4d01abd32c5c851129963299058054619f65ef510519bac22d1faa6108cbcf09`.
Somente `web` e `worker` foram recriados com `--no-deps --no-build`; ambos estão
saudáveis. A variável de IA foi definida e conferida como `false` nos dois.
Nenhuma migration foi aplicada: `migrate --plan` não apresentou operações
pendentes e 0024 permaneceu aplicada. Django `check`, login HTTP 200 e acesso
LAN responderam. Evolution continuou com o mesmo container, saudável e estado
`open`; worker documental, PostgreSQL, Redis, volumes, instância, webhook e
pareamento não foram reiniciados nem substituídos.

Contagens antes/depois: 10 pacientes, 10 consultas, 3 entrevistas e 2 documentos.
Nenhum teste foi executado contra o banco compartilhado e nenhum convite ou
mensagem WhatsApp foi enviado.

URLs para avaliação manual autenticada: [login pela LAN](http://192.168.106.112:18000/accounts/login/),
[painel médico pela LAN](http://192.168.106.112:18000/medico/painel/); pelo túnel
SSH use `http://127.0.0.1:18000/accounts/login/` e
`http://127.0.0.1:18000/medico/painel/`. Acesse o workspace selecionando o
atendimento na agenda. A PR continua aberta para revisão; não houve merge.
