# Ambientes, execução e preparação de deploy

Referência operacional oficial. Auditoria de 14/10/2026 sobre a base
`1e199b4577d8a6c64b30c3744d4bea4adfd308bf`. Este documento não provisiona
infraestrutura, não instala serviços e não transforma o protótipo em produção.
Conceito: [planejamento](planning/README.md). Execução: [ROADMAP](planning/ROADMAP.md).

## 1. Situação real dos ambientes

| Ambiente | Situação e evidência |
| --- | --- |
| Desenvolvimento SQLite | Opção explícita; suíte de 86 testes executada na auditoria, em banco temporário |
| Validação demonstrativa anterior | Worktree separado, porta 8001 e SQLite local; dados preservados, disponibilidade deve ser conferida em cada sessão |
| PostgreSQL local | Não executado nesta auditoria; `psql`/Docker não encontrados no PATH. Isso não prova ausência de toda instalação possível |
| CI PostgreSQL 17 | Execução real da base: [run 38150293707](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/38150293707), sucesso, PostgreSQL 17.11 e 86 testes |
| Homologação | Não provisionada/validada; procedimento de preparação abaixo é proposto |
| Produção | Não há implantação ou URL pública de aplicação confirmada; pendências de segurança e operação abaixo |

Os bancos, `.env`, contas e mídias não acompanham clones do Git. Não copiar o
banco de validação para homologação/produção nem substituir dados existentes.
`runserver` é desenvolvimento, não servidor de produção.

## 2. Pré-requisitos e instalação local

Requisitos atuais: Python 3.14, Git, PostgreSQL 17 para o backend padrão;
`requirements.txt` fixa Django 6.1.1, python-dotenv 1.2.3 e psycopg[binary] 3.3.6.
SQLite pode ser escolhido explicitamente quando PostgreSQL não estiver disponível.
Não migrar tecnologias ou instalar serviços sem necessidade e autorização.

Para clone NOVO, com exemplos PowerShell:

```powershell
git clone https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta.git
Set-Location projeto_pre_consulta
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path -LiteralPath .env)) { Copy-Item .env.example .env }
```

Em checkout já existente, preserve `.venv`, `.env` e banco; não repetir bootstrap
por cima deles. Configure `.env` em editor local, sem anexá-lo ao chat ou ao Git.
Escolha credenciais próprias e chave secreta aleatória de alta entropia. Não há
conta/senha padrão. Variáveis do processo têm precedência sobre `.env`.

## 3. Variáveis realmente suportadas

| Variável | Uso atual |
| --- | --- |
| `DJANGO_SECRET_KEY` | Obrigatória; valor local/protegido, nunca publicado |
| `DJANGO_DEBUG` | Obrigatória; True somente em desenvolvimento. False não basta para habilitar produção |
| `DJANGO_ALLOWED_HOSTS` | Lista separada por vírgula; obrigatória, wildcard `*` rejeitado |
| `DB_BACKEND` | `postgresql` é o padrão; `sqlite` precisa ser explícito. Não há fallback silencioso |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Obrigatórias no PostgreSQL; porta entre 1 e 65535. Senha não é normalizada |
| `DEMO_MEDIA_ROOT` | Diretório local de mídias demonstrativas, padrão `demo_media` |
| `DJANGO_SESSION_COOKIE_NAME`, `DJANGO_CSRF_COOKIE_NAME` | Nomes de cookies; diferenciar instâncias no mesmo host, pois cookies não se isolam por porta |

`.env.example` contém apenas placeholders. Flags de HTTPS, cookies seguros,
HSTS/proxy e política de senha NÃO são configuráveis pelas variáveis acima;
não inventar suporte por `.env` que o código ainda não lê. Essas alterações
exigem incremento técnico próprio antes de qualquer exposição real.

## 4. PostgreSQL de desenvolvimento e migrações

Use um banco e usuário próprios para o protótipo, nunca banco de pacientes ou
produção. Se PostgreSQL já estiver disponível e houver autorização, exemplos
com ferramentas nativas (substitua os nomes fictícios pelas escolhas locais):

```powershell
createuser --host 127.0.0.1 --port 5432 --username seu_administrador --pwprompt --createdb preconsulta_dev
createdb --host 127.0.0.1 --port 5432 --username seu_administrador --owner preconsulta_dev preconsulta_local
```

`--pwprompt` solicita a senha interativamente. `CREATEDB` serve ao usuário local
que roda testes, pois Django cria banco temporário; não concedê-lo ao runtime
de produção. Não registrar senhas em comandos/logs nem URLs de conexão.

Se Docker JÁ existir, uma opção descartável, ainda não executada nesta auditoria:

```powershell
docker run --name preconsulta-dev-pg --rm -d --env-file .env.postgres -p 127.0.0.1:5433:5432 postgres:17
```

Prepare antes `.env.postgres` local ignorado, com os nomes de variáveis
`POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, sem credenciais padrão.
Configure os campos DB no `.env` Django com o mesmo banco/usuário/senha e porta
5433. O exemplo não usa volume: parar esse container remove seus dados; NÃO é
um desenho de persistência/backup para homologação ou produção.

Com o backend escolhido e configurado:

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py showmigrations preconsultas --plan
python manage.py migrate
```

Migrações de domínio nesta branch PR 06: `0001`–`0010`; não apagar, renumerar, fazer
`--fake` ou reiniciar o histórico. PR 00 não cria/aplica migração. SQLite usa
`db.sqlite3` da cópia atual; transferência de dados para PostgreSQL não é
automática nem está aprovada como operação desta preparação.

PR 01 acrescenta `0006_simulated_consent_evidence`, sem migração de dados ou
backfill. Aplicar com `migrate` somente na cópia/banco que receber esse incremento,
após revisar `migrate --plan`; não migrar a instância preservada em outra branch
para validar este trabalho. Reverter 0006 remove a tabela de evidências: não
executar rollback sobre evidências existentes sem plano e autorização.
Validação interna por shell e consentimento simulado: [motor](state-engine.md).
Não há nova variável, credencial, dependência ou serviço externo.

PR 02 acrescenta `0007_inboundmessage` sobre 0006, somente tabela/constraints.
Não cria mensagens históricas nem transforma SourceItem/SummaryItem. Upgrade
incremental validado por teste em banco temporário. Reverter 0007 remove entradas
duráveis: não reverter sobre dados preservados sem plano/autorização. Nenhuma
dependência, variável de ambiente, endpoint ou serviço novo é necessário.

PR 03 acrescenta `0008_source_provenance_summary_revisions`: campos de origem
opcionais em SourceItem, escolhas de imagem/simulação e tabelas de snapshots.
Não cria entradas/fontes/revisões para registros existentes. Revisar migrate
--plan e aplicar somente no banco/cópia que receber a branch; não executar nas
instâncias preservadas para validar. Reversão apaga tabelas/vínculos de origem:
exige plano/autorização se houver dados. Sem nova configuração ou dependência.
`load_demo` mantém legados sem vínculos artificiais, preserva fontes materializadas
e snapshots; seu reset demonstrativo ainda apaga correções, não os snapshots.

### Validação isolada da rastreabilidade

```powershell
python manage.py test preconsultas.test_traceability
```

Runner cria banco temporário, consulta fictícia, operador de recepção vinculado,
médico atribuído, aceite simulado e entrada. Testa materialização, mídia como
metadado, reentrega, snapshots, escopos, rollback e upgrade 0007→0008. Dois novos
testes concorrentes usam PostgreSQL; SQLite os ignora. Nenhum usuário padrão,
endpoint ou processo de IA criado. Não executar setup por shell no banco preservado.
Interfaces/justificativa do modelo: [conceito, seção 17](planning/README.md#17-proveniência-e-revisões-pr-03--d06-técnica-aprovada).

### Orquestrador/fake — execução isolada PR 04

`0009_ai_orchestration` cria AIExecution/AIAttempt/AIExecutionSource e constraints,
sem alteração/backfill de domínio, execuções antigas ou tabelas de resumo. Revisar
plano e aplicar só no banco/cópia autorizados para esse incremento. Upgrade 0008→0009
é ensaiado no banco de testes, não no SQLite preservado. Reverter 0009 apaga auditoria
técnica: sem downgrade automático ou autorização para apagar execuções existentes.
Nenhuma dependência, variável de ambiente, credencial ou serviço novo.

Com ambiente de testes configurado (SQLite explícito ou PG descartável):

```powershell
python -m preconsultas.ai_examples
python manage.py test preconsultas.test_ai_contract preconsultas.test_ai_orchestration
```

O primeiro comando imprime somente fixtures fixas fictícias, sem Django/DB/rede.
O segundo usa banco temporário, perfis explícitos e aceite simulado; não cria contas
ou senhas padrão. Não executar setup por shell, seed ou migração no banco preservado.
Dois testes novos concorrentes precisam PostgreSQL; ignorados no SQLite, não confundir
com aprovação de concorrência. CI existente PG17 em qualquer base executa toda suíte.
Execuções `running` após interrupção/falha de finalização exigem investigação humana;
sem timeout/recuperação/retry automático e sem remoção de linhas por conveniência.
Port/fake/contrato/retry e limites: [referência IA](ai/README.md).

### Publicação/revisão simuladas — PR 05

`0010_clinical_publication` acrescenta ClinicalPublication, vínculo de itens,
actor nullable em notas/correções/feedback e identificação de fixture legada.
Autoria anterior permanece nula; nenhum aceite, execução, publicação histórica
ou fonte é inventado. RunPython marca SOMENTE o caso-base ready conhecido com
identidade fictícia, fontes/síntese do seed e sem ingestão/execução; outros ready
permanecem bloqueados. A operação não altera seus estados nem apaga conteúdo.
load_demo marca sua fixture explicitamente, continua ferramenta de bootstrap,
nunca executar no banco preservado para validar essa entrega.

Revisar migrate --plan e aplicar apenas no banco/cópia autorizados para PR 05.
Upgrade 0009→0010 é ensaiado no banco temporário dos testes. Downgrade remove
auditoria/campos de autoria: requer plano/autorização, sem rollback automático.
Não há nova dependência Python/configuração/credencial/serviço externo.

```powershell
python manage.py test preconsultas.test_publication
python manage.py test
```

Testes criam completed/aceite fictícios e execução fake; médico atribuído/clínica
publica pelo serviço ou POST/CSRF do painel. Conteúdo só abre após publicação.
Serviço não chama provedor nem cria usuário padrão. Testes PG ensaiam publicação
inicial e correções concorrentes; ignorados no SQLite, não confundir com aprovação.
Publicação obsoleta é preservada/bloqueada; marca momento/usuário de necessidade
de validação e execução obsolete. Nenhuma mudança de estado ou republicação automática.

Smokes opt-in reutilizam scripts existentes com Node/Playwright e navegador
previamente instalado; configuração detalhada na seção 6:

```powershell
python manage.py test preconsultas.visual_smoke
```

Esse módulo NÃO é descoberto pela suíte padrão/CI. StaticLiveServerTestCase cria
banco temporário e porta livre (não 8000/8001); credencial aleatória só no processo
de teste, sem imprimir/salvar segredo ou credencial padrão. Executa dashboard_smoke,
browser_smoke, publication_smoke (inclusive obsolescência), reception_smoke,
permissions_smoke e patient_registration_smoke em desktop/mobile; seed/feedback/correção somente
no banco TEMPORÁRIO. Capturas de dados fictícios em subdiretórios UUID de artifacts/
ignorados; não incluir no commit. Node deve resolver Playwright instalado (NODE_PATH
do runtime local se necessário); não é nova dependência da aplicação/CI. Nenhum
servidor preservado é parado. PR 06 não acrescenta migração nem altera schema ai.v1.

### Simulador de ingestão — somente banco fictício isolado

Use o ambiente de testes configurado acima, nunca conexão de produção, e execute:

```powershell
python manage.py test preconsultas.test_ingestion.IngestionTests.test_out_of_order_preserves_declared_and_arrival_order
python manage.py test preconsultas.test_ingestion
```

O runner cria/remove banco temporário e fixtures fictícias com operador sem senha
utilizável, perfil/clínica, aceite simulado e coleta iniciada explicitamente.
`ingestion_simulator.run_simulation` envia texto fora de ordem, duplicata e mídia,
e repete a sequência para conferir idempotência. Não cria contas padrão nem envia
mensagens. Não executar a função por shell no banco preservado; sua interface
recebe uma consulta e não consegue comprovar que seus dados sejam fictícios.
Contrato e retornos: [contexto conceitual, seção 16](planning/README.md#16-contrato-de-ingestão-pr-02--d05-restrita-à-simulação).
Concorrência no PostgreSQL usa testes com conexões/barreira; no SQLite são ignorados.

## 5. Dados fictícios, contas e inicialização

Somente em banco demonstrativo novo ou com autorização para restaurar fixtures:

```powershell
python manage.py load_demo
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8000
```

`load_demo` é idempotente, cria fontes/sínteses fictícias e não cria usuários.
Atualiza também estados/datas dos casos-base; não usá-lo para testar o motor sobre
registros cujo estado se deseja preservar. `--reset-interactions` apaga notas,
correções e feedback do caso-base; não executar sem pedido explícito. Não usar `flush`.

`createsuperuser` solicita credenciais e usa hash nativo. Conta técnica só entra
no Admin; acesso às telas depende de vínculos explícitos. Configure User em
Doctor e suas clínicas para médico, ou ReceptionProfile/clínicas para recepção.
Um 403 para superusuário sem perfil é esperado, não motivo para retirar proteção.

Rotas de validação: `/accounts/login/`, `/medico/painel/`,
`/medico/pre-consultas/demo/`, `/recepcao/pre-consultas/` e `/admin/`.
Casos incompletos/concluídos operacionalmente não liberam conteúdo clínico.

Para outra cópia local, escolha porta disponível (ex.: 8001), banco separado e
cookies de nomes distintos no processo dessa instância. Não parar nem reconfigurar
uma instância usada pelo solicitante sem necessidade/autorização. Encerrar um
`runserver` de terminal com Ctrl+C; para processo em background, identificar
primeiro o PID/porta/cópia corretos e encerrar apenas esse processo.

## 6. Testes e verificações

No ambiente configurado de desenvolvimento/teste, nunca com conexão de produção:

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --plan
python manage.py test
```

Django usa banco temporário no backend escolhido. Não apontar o teste para um
banco de validação como `TEST.NAME`, nem usar `--keepdb` sobre dados preservados.
No PostgreSQL, o usuário de teste precisa poder criar o banco de teste.

### E2E de backend e contrato offline

```powershell
python manage.py test preconsultas.test_pre_ai_integration
python -S -m preconsultas.ai_examples
```

O E2E usa cadastro HTTP, consentimento/estados/ingestão/proveniência, três operações
fake, publicação e revisão. Sem migração no DB preservado, estado forçado no caminho
positivo ou serviço externo. Dois novos ensaios concorrentes exigem PostgreSQL;
os dez anteriores permanecem. SQLite aprovado não comprova serialização de linhas.
O comando com -S usa apenas biblioteca padrão e fixtures, sem Django/.env/DB.
Início do adaptador stubado e fronteiras: [handoff](ai/handoff.md).

### Smokes isolados, desktop/mobile

Requerem Node e Playwright já disponíveis; não fazem npm install, download de
navegadores ou alteração de configurações pessoais automaticamente. O runner
`python manage.py test preconsultas.visual_smoke` usa DB temporário/porta livre
e cria senha aleatória somente em memória/processo de teste. Executa seis scripts
reutilizados, oito invocações incluindo perfis recepção/admin e caso obsoleto.
Não exige conta padrão nem lê senha de conta local. Capturas UUID em artifacts/
ficam ignoradas pelo Git. Não rodar scripts mutantes contra DB preservado.

Seleção centralizada em `scripts/smoke_browser.cjs`, nesta ordem:

1. `SMOKE_BROWSER_PATH`: caminho ABSOLUTO de um navegador existente.
2. OU `SMOKE_BROWSER_CHANNEL`: `chromium`, `chrome` ou `msedge`. Não combinar
   caminho e canal. Chromium deve estar provisionado; Chrome/Edge são canais locais.
3. Sem seleção explícita: Chromium do Playwright se instalado; depois Edge em
   dois caminhos Windows conhecidos. Sem fallback silencioso se a opção explícita falhar.

Se nenhum existir, o smoke falha com diagnóstico e NÃO conta como aprovado.
Não baixar browser automaticamente para resolver a falha. Em outras plataformas,
use Chromium já disponível ou seleção explícita; disponibilidade não é presumida.
`SMOKE_NODE_BINARY` pode apontar ao executável Node; alternativamente use PATH.
`NODE_PATH` é opcional para localizar Playwright previamente instalado fora do
projeto. Nenhum caminho de runtime pessoal é distribuído como configuração padrão.

```powershell
node --test scripts/smoke_browser.test.cjs
python manage.py test preconsultas.visual_smoke
```

Oito testes Node verificam seleção/erros sem navegador. São diferentes de executar
smokes reais. Invocação direta de scripts exige `SMOKE_BASE_URL`, `SMOKE_USERNAME`,
`SMOKE_PASSWORD` no ambiente e pasta artifacts/ existente no diretório de execução;
prefira o runner isolado. Não imprimir credenciais. `permissions_smoke` usa
`SMOKE_ROLE`; `patient_registration_smoke` usa `SMOKE_PATIENT_*`, `SMOKE_DOCTOR_ID`
e `SMOKE_CLINIC_ID`. O runner preenche tudo com fixtures locais temporárias.
`publication_smoke` usa `SMOKE_CASE_SLUG`; modo obsoleto usa `SMOKE_EXPECT_STALE=1`
e `SMOKE_SOURCE_KEY` após materialização legítima de fonte adicional pelo runner.

Evidências por cenário: [validação pré-IA](planning/PRE_AI_VALIDATION.md).
Capturas inspecionadas não são homologação clínica nem produtiva.

## 7. CI existente e gates propostos

`.github/workflows/ci.yml`: Python 3.14, PostgreSQL 17 descartável; executa check,
drift de migrações, migrate, duas cargas de demo e toda a suíte. PRs de qualquer
base disparam CI; pushes apenas para `main`. Nome do check: `Django checks and tests`.
Valores do serviço são exclusivos de CI, não contas padrão da aplicação.

A CI não faz deploy, smoke browser, backup/restore ou validação de HTTPS. PR 01
inclui dois ensaios concorrentes de domínio no PostgreSQL; isso não constitui
teste de carga nem validação completa de produção. Check aprovado não comprova
prontidão para dados reais.
Na PR 06, a suíte padrão inclui o E2E e doze testes de concorrência PostgreSQL
(dez anteriores + dois novos). Smokes permanecem opt-in LOCAIS: workflow não
provisiona Node/Playwright/browser. Não foi adicionado gate dependente de browser
ausente nem workflow manual não validado. Um job visual futuro exige navegador
explicitamente provisionado e validação própria; helper já suporta Chromium.
Publicação da PR 00 autorizada após revisão local; resultados da CI da entrega
serão registrados no ROADMAP, sem inferir aprovação da configuração do workflow.
Evidência histórica da base e resultados locais ficam no [ROADMAP](planning/ROADMAP.md).

## 8. Atualização e rollback — procedimento proposto

Não executado em homologação/produção, pois esses ambientes não estão provisionados.

1. Confirmar SHA alvo, CI, revisão, alterações de dependências e plano das migrações.
2. Em checkout limpo, atualizar sem sobrescrever trabalho local (`git fetch` e
   atualização fast-forward da branch apropriada). Registrar SHA anterior.
3. Fazer backup PRIVADO do banco/mídias do ambiente, e confirmar que restauração
   foi ensaiada em ambiente separado. Não gravar dumps no Git ou enviá-los ao chat.
4. Planejar janela/manutenção, instalar dependências do SHA, aplicar migrações
   revisadas e executar validações de configuração, login, escopos e anexos.
5. Reiniciar somente a instância alvo usando o processo de deploy que ainda será
   escolhido, observar erros e registrar resultado no ROADMAP.

Rollback de código só é seguro se compatível com o esquema/dados atuais; usar
o SHA anterior validado em checkout limpo/separado, sem reset destrutivo. Reversão
de migração pode apagar dados (ex.: auditoria de 0005); não oferecer um downgrade
automático. Exige plano específico e autorização, com restore privado validado
ou correção progressiva. Nunca recriar banco, fazer flush ou restaurar backup
por cima de dados novos sem conciliação e decisão humana.

## 9. Homologação e produção — ainda pendentes

Antes de homologar, aprovar hosting e processo WSGI, banco persistente separado,
gestão de segredos, TLS/domínio/proxy, distribuição de estáticos, armazenamento
privado de mídias, backup/restore e coleta de logs sem conteúdo clínico. Não há
Gunicorn, Dockerfile, manifestos de cloud ou pipeline de deploy implementados.
`WSGI_APPLICATION` existir não significa um serviço WSGI provisionado.

Antes de expor a instância, executar `python manage.py check --deploy` sob a
configuração REAL proposta e investigar os avisos. Hoje faltam configuração
de HTTPS/cookies seguros/HSTS, `STATIC_ROOT`/pipeline de `collectstatic`, política
de validação de senha (`AUTH_PASSWORD_VALIDATORS=[]`), limites de login, retenção,
observabilidade e restore ensaiado. Não alterar essas configurações na PR 00.

Homologação da trilha Pré-IA usa dados fictícios e provedores simulados. Produção
com pacientes reais depende de segurança, conformidade, consentimento e processo
operacional aprovados. Revisão documental, CI e `DEBUG=False` não substituem esses gates.

## 10. Manutenção deste documento

Atualizar dependências/variáveis/procedimentos quando mudarem, segundo a
[política de contribuição](../CONTRIBUTING.md). Registrar sempre no ROADMAP
o que foi executado, em qual backend/SHA, resultados e limitações; separar
planejamento de infraestrutura efetivamente provisionada.


## 11. Especificação offline E1 do novo piloto — 19/11/2026

O pacote preconsultas.pilot_contracts usa apenas biblioteca padrão e não está
conectado a settings, URLs, models ou serviços da aplicação. Não requer .env,
banco ou rede. [Uso offline e exportação explícita](contracts/pilot/README.md#uso-offline)
e [cenários](contracts/pilot/SCENARIOS.md) documentam os comandos específicos.

requirements.txt, seleção de banco, configurações existentes e migrações não
mudaram. A suíte Django continua usando o procedimento desta referência.
Nenhuma instalação, Docker Compose ou integração foi executada em E1.
EvolutionAPI v2.3.7 e Celery/Redis são decisões para a futura preparação E2;
imagem/digest, compatibilidade e pins completos serão verificados nessa etapa.

## 12. Ambiente Docker isolado do piloto — E2

Use o checkout de trabalho do piloto no Docker Desktop para Windows, com
contêineres Linux. O projeto Compose se chama preconsulta-e2. Antes de baixar
imagens, confira o espaço livre no disco que armazena a imagem do Docker
(Configurações → Resources → Advanced). Para usar a GPU
NVIDIA no contêiner do Ollama, o Docker Desktop precisa do backend WSL 2.

~~~powershell
.\infra\e2\pilot.ps1 -Action up
.\infra\e2\pilot.ps1 -Action check
.\infra\e2\pilot.ps1 -Action status
~~~

O primeiro comando gera quatro credenciais aleatórias em .env.e2.local,
ignorado pelo Git, e constrói a imagem da aplicação. Guarde o arquivo junto
dos volumes deste ambiente. Ele permanece em uso nas próximas inicializações.
As migrações existentes são aplicadas por um serviço de execução única no
PostgreSQL da E2. A suíte cria e descarta um banco de teste separado nesse
PostgreSQL. O comando check usa os nomes padrão dos cookies apenas no processo
da suíte, conforme os testes existentes. A configuração nativa do Django continua
em sua própria pasta.

| Serviço | Acesso e persistência |
| --- | --- |
| Django | http://127.0.0.1:18000/accounts/login/ |
| EvolutionAPI 2.3.7 | http://127.0.0.1:18080/, com chave gerada para a E2 |
| PostgreSQL 17.11 da aplicação | Rede app, banco e volume próprios |
| PostgreSQL 15.18 da EvolutionAPI | Rede channel, banco e volume próprios |
| Celery 5.7.0 e Redis 7.4.9 | Rede app, Redis próprio com AOF |
| Cache Redis 7.4.9 da EvolutionAPI | Rede channel, volume próprio |
| Armazenamento de documentos | Volume privado documents em /var/lib/preconsulta/documents |
| Ollama 0.17.7 | Perfil opcional ai, acessível por nome de serviço na rede app |

A E2 abre a tela de login com banco novo. O ambiente usa apenas os serviços
do Compose e a cópia de trabalho. As duas portas publicadas estão vinculadas
a 127.0.0.1. O Compose reserva redes e volumes com seu próprio nome e a imagem
da aplicação é construída uma vez para web, migrador e worker. As imagens
externas são fixadas por versão e digest. As dependências Python adicionais e
transitivas desta imagem ficam fixadas em infra/e2/requirements.txt.

Para subir também o servidor de modelos com acesso à GPU:

~~~powershell
.\infra\e2\pilot.ps1 -Action up -Ai -Gpu
.\infra\e2\pilot.ps1 -Action status -Ai -Gpu
~~~

Use -Ai sozinho para executar o Ollama em CPU. A E2 testa a disponibilidade
do servidor e da GPU. Seleção, download e avaliação do modelo ficam na E6.
O worker Celery disponibiliza a infraestrutura da fila. O adaptador e o
pareamento da conta do WhatsApp ficam na E4.

Para suspender os contêineres mantendo os volumes:

~~~powershell
.\infra\e2\pilot.ps1 -Action stop
~~~

Use -Action restart com os mesmos parâmetros -Ai/-Gpu usados na inicialização
para reiniciar o ambiente desejado. A reinicialização preserva os volumes.
Os documentos conceituais do piloto estão em
[contratos e cenários da E1](contracts/pilot/README.md).

Referências técnicas:
- [EvolutionAPI 2.3.7](https://github.com/evolution-foundation/evolution-api/releases/tag/2.3.7)
- [Celery 5.7](https://docs.celeryq.dev/en/stable/history/whatsnew-5.7.html)
- [GPU no Docker Desktop para Windows](https://docs.docker.com/desktop/features/gpu/)
- [Ollama em Docker](https://docs.ollama.com/docker)


## 13. Validação do motor da entrevista — E3

No checkout do piloto, suba a cópia isolada e rode a suíte de regressão:

~~~powershell
.\infra\e2\pilot.ps1 -Action up -Ai -Gpu
.\infra\e2\pilot.ps1 -Action check -Ai -Gpu
~~~

O migrador do Compose aplica 0011_interview_engine apenas ao PostgreSQL da
aplicação do piloto. A migração cria duas tabelas e suas restrições, sem
preencher dados existentes. O comando check exercita o roteiro fictício em
banco temporário, inclusive a concorrência no PostgreSQL. Os acessos usados
pelos testes são temporários e o banco do portal não recebe os casos de teste.

O roteiro é validado pelos testes de serviço. A tela de login e os painéis
existentes continuam disponíveis no ambiente da E2. Um roteiro visível no
portal, pareamento de WhatsApp e processamento de documentos pertencem aos
incrementos próprios.


## 14. Piloto WhatsApp — E4

> Histórico da implantação original. Para o fluxo vigente de convite, consentimento e associação de identidade, use a seção 30; instruções de código de aceite e revisão manual abaixo foram aposentadas em I7.1.

No checkout isolado, habilite a extensão do Compose e prepare a instância
preconsulta-piloto-e4:

~~~powershell
.\infra\e2\pilot.ps1 -Action up -Ai -Gpu -WhatsApp
.\infra\e2\pilot.ps1 -Action wa-configure
.\infra\e2\pilot.ps1 -Action wa-status
~~~

O Compose gera uma chave de webhook nesta cópia e liga somente web e worker à
rede da EvolutionAPI. O comando de configuração cadastra o callback interno
com autenticação própria. A versão 2.3.7 aceita cabeçalhos no cadastro do evento.
Veja o [código oficial da versão](https://github.com/evolution-foundation/evolution-api/blob/2.3.7/src/api/integrations/event/webhook/webhook.controller.ts).

Com o telefone dedicado do piloto em mãos, gere um QR novo:

~~~powershell
.\infra\e2\pilot.ps1 -Action wa-pair
~~~

Abra artifacts/e4-pareamento.png imediatamente. No telefone dedicado use
**WhatsApp → Aparelhos conectados → Conectar um aparelho** e escaneie o QR.
Se expirar, gere outro. O arquivo fica em uma pasta ignorada pelo Git.
A opção wa-status deve mostrar open antes de enviar o convite.

Em um PowerShell interativo, use um segundo número autorizado para o piloto:

~~~powershell
.\infra\e2\pilot.ps1 -Action wa-invite
.\infra\e2\pilot.ps1 -Action wa-result
~~~

O número é informado no terminal com entrada oculta, no formato internacional
com DDI e DDD. Confirme ENVIAR para criar um único convite. No aparelho que
recebeu o convite, responda exatamente ACEITO ou RECUSO seguido do código
mostrado na própria mensagem. O resultado mostra o estado do convite e a
manifestação. accepted significa aceite pelo provedor para envio. A resposta
aplicada comprova a chegada do código ao aparelho e a volta do evento.

Se houver resultado incerto, consulte o aparelho antes de qualquer nova
tentativa. A fila mantém o registro e evita novo envio automático. O comando
de demonstração bloqueia um segundo convite para o mesmo ensaio.

A E4 usa apenas um convite e a decisão do P0. O aceite posiciona a sessão em P1.
Reserve a conta e os números para o piloto com dados fictícios. Use
-WhatsApp ao reiniciar ou conferir a instalação para manter a configuração
do canal:

~~~powershell
.\infra\e2\pilot.ps1 -Action check -Ai -Gpu -WhatsApp
~~~

O Compose versionado usa a imagem oficial fixada da Evolution API. O ensaio
real concluído em 29/11/2026 usou uma imagem local da mesma versão com ajustes
no Baileys para pareamento e recepção. O registro documenta as propostas
testadas e o resultado. O override e a imagem ajustada ficaram no ambiente
do ensaio. Em um checkout novo, os testes automatizados validam o conector
com eventos fictícios e o ensaio com aparelhos deve ser repetido para confirmar
a compatibilidade da imagem instalada.
[Histórico do ensaio](planning/ROADMAP.md#20-e4--convite-e-resposta-inicial-pelo-whatsapp--20112026).

## 15. Avaliação local da entrevista — E5

No PostgreSQL do piloto, os testes usam consultas e respostas fictícias
num banco temporário. O comando abaixo exercita o motor E5 com o roteiro
P0–P9, o retorno à pergunta ativa e o limite de esclarecimentos.

~~~powershell
docker --context desktop-linux exec preconsulta-e2-web-1 python manage.py test preconsultas.test_answer_evaluation --noinput
~~~

O ponto de entrada é `preconsultas.interview.evaluate_response`, disponível no
shell Django com um médico ativo atribuído à consulta fictícia, ID da sessão,
pergunta atual já apresentada e revisão esperada. O resultado inclui o estado e,
quando necessário, um texto de esclarecimento ou de decisão. Para confirmar a
apresentação de um esclarecimento no ensaio, chame `interview.clarify` com
`action="accepted"` e a revisão devolvida pela avaliação. Use `not_sent` quando
a apresentação falhar de forma conhecida. Esta operação é interna. O teste real
por WhatsApp usa o caminho P0 da E4.

## 16. Ensaio local de modelo — E6

No checkout isolado, mantenha o Docker Desktop em execução. O volume do
Ollama guarda o modelo baixado. Na GTX 1650 Ti usada no ensaio, o
complemento GPU da E6 seleciona CUDA 12 e desativa Flash Attention.
Se o portal já estiver ativo, a operação abaixo só ajusta o Ollama.

~~~powershell
docker --context desktop-linux compose -p preconsulta-e2 --env-file .env.e2.local -f compose.e2.yaml -f compose.e2.gpu.yaml -f compose.e6.gpu.yaml --profile ai up -d --no-deps ollama
docker --context desktop-linux exec preconsulta-e2-ollama-1 ollama pull qwen3:4b-instruct-2507-q4_K_M
~~~

Construa a imagem Django da cópia isolada e rode o ensaio num contêiner
descartável. Os dados de entrada são fixos e fictícios. O ensaio usa a
rede interna para chamar o Ollama. A saída JSON Lines contém o digest,
o resultado por caso e as métricas do lote.

~~~powershell
docker --context desktop-linux compose -p preconsulta-e2 --env-file .env.e2.local -f compose.e2.yaml build web
docker --context desktop-linux compose -p preconsulta-e2 --env-file .env.e2.local -f compose.e2.yaml run --rm --no-deps -T web python -B -S -m preconsultas.pilot_model_benchmark
~~~

Para medir uma partida fria separadamente, descarregue esse modelo do
Ollama antes da execução. Um resultado rejeitado pelo contrato é
registrado como falha do ensaio e não produz ação na entrevista.

## 17. Processamento local de documentos — E7

O Compose isolado inclui o trabalhador `document-worker` na fila
`pilot_documents`, com um processo. O worker principal agenda a consulta da
fila a cada cinco segundos. O volume privado `documents` é compartilhado com
o Django e o trabalhador. A migração `0013_pilot_documents` cria as tabelas
de documentos, versões e tentativas no banco do piloto.

Com o piloto iniciado pela configuração isolada habitual, rode os testes com
PDFs e imagens gerados a partir de texto fictício. O Django usa um banco
temporário para o teste.

~~~powershell
docker --context desktop-linux exec preconsulta-e2-web-1 python manage.py test preconsultas.test_pilot_documents --noinput
docker --context desktop-linux exec preconsulta-e2-document-worker-1 celery -A infra.e2.worker:app inspect --timeout=5 --destination=documents@localhost active_queues
~~~

Para o ensaio no shell Django, use uma sessão fictícia em P7, com a pergunta
já apresentada e o médico atribuído. Com o arquivo fictício aberto em modo
binário dentro do contêiner, chame `preconsultas.pilot_documents.register_document`
com o ID da sessão, `actor`, a `expected_revision` atual, `upload`,
`filename` e `declared_type`. O recibo traz o `document_id`. Consulte a
versão vigente e o resultado com `read_document(session_id, document_id,
actor=actor)`. Para substituir em P7 ou após a conclusão, passe também o
`document_id` à função de registro.

O piloto aceita arquivos de até 10 MiB, PDFs de até 50 páginas, imagens de
até 16 milhões de pixels e texto de até 8000 caracteres por página. PDF
protegido, arquivo inválido e página ilegível retornam erro explícito. Cada
tentativa tem prazo de 180 segundos, com repetição apenas em falha transitória
e intervalos de 5 e 30 segundos antes das próximas tentativas. O resultado
final mantém escopo privado e o status após P9 é consultado na versão do
documento. Use apenas dados e arquivos fictícios no ensaio.

## 18. Publicação e revisão médica — E8

O painel versionado fica em `/medico/piloto/sessoes/<session_id>/publicacao/`.
O link aparece na agenda do médico para uma entrevista P9 concluída. O acesso
confere usuário ativo, cadastro médico atribuído, clínica vinculada e consulta;
recepção, `staff`/superusuário sem vínculo e acesso direto fora do escopo recebem
bloqueio no servidor. POSTs têm CSRF. A página permite gerar/atualizar candidato,
reconhecer lacunas, publicar, iniciar/concluir revisão, registrar correção e retirar.

A migração aditiva `0014_e8_publication_review` contém os snapshots, evidências,
versões e eventos do fluxo E8. Em um ambiente isolado, o runner de testes cria um
banco temporário e aplica a migração automaticamente:

~~~powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test preconsultas.test_pilot_publication --noinput
python manage.py test --noinput
~~~

Para comprovar PUB-07/08, configure uma instância PostgreSQL **descartável e
separada** conforme as variáveis já documentadas para o backend local e execute
os mesmos testes nessa configuração. As corridas são ignoradas em SQLite; um
resultado SQLite não comprova concorrência PostgreSQL. Não aponte os testes ao
banco da aplicação em execução. Não execute `migrate`, `load_demo`, reinicialize
Compose ou altere os dados E2 preservados para revisar a E8.

`publication.v1`, `medical_review.v1` e `evidence.v1` são validados no serviço
`preconsultas.pilot_publication`; seus recibos e eventos ficam no histórico E8.
As ações são explícitas e internas. Não há chamada a IA, WhatsApp, transcrição,
serviço externo ou envio de mensagem. Uma publicação parcial mantém o sinalizador
parcial mesmo após reconhecimento de falha. Evidência material posterior invalida
a versão corrente e exige novo candidato/republicação; a interface não apresenta
conteúdo obsoleto/retirado como publicação atual. Correções são vinculadas a uma
revisão e preservam snapshot, origem e valor original. A comparação de respostas
com documentos é lado a lado e requer avaliação médica; não há detector semântico
automático de divergências.

## 19. Entrevista pelo WhatsApp — E9

> Esta seção documenta a implantação histórica E9. Para o comportamento vigente do consentimento e identidade no canal, use a seção 30; códigos e verificação manual abaixo não devem ser usados para novos eventos.

E9 estende o E4 em uma branch aditiva. O início acontece a partir de uma
consulta já existente e autorizada, com telefone conferido ao contato registrado
e confirmação explícita do envio. A rota autenticada/CSRF usada pela futura
Central é `POST /recepcao/consultas/<id>/pre-consulta/whatsapp/`; o payload é
`{"recipient":"<contato cadastrado>","confirm_send":true}`. Não envie esse POST
até o titular e o destinatário autorizarem o teste. Não cria paciente ou consulta.

O endpoint `GET /recepcao/consultas/<id>/pre-consulta/operacao/` retorna estado
e eventos allowlist; respostas, conversa, documentos, telefone e códigos não
aparecem para a recepção. Médicos continuam usando os gates existentes. A
descrição técnica completa e as limitações estão no [handoff E9](contracts/pilot/E9-WHATSAPP.md).

Após revisão/integração da branch, aplique a migração `0015_interviewevent_channel_incoming_and_more`
somente no banco de implantação apropriado e atualize apenas Django e worker
com o Compose E4 habilitado. Nunca aplique ao banco demonstrativo para testar a
branch. A fila existente `pilot.whatsapp.drain` processa mensagens e envios; não
adicione outro worker ou engine. Em laboratório isolado, valide com banco
temporário e `Mock` de transporte:

~~~powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test preconsultas.test_pilot_whatsapp preconsultas.test_pilot_whatsapp_e9 --noinput
python manage.py test --noinput
~~~

O percurso automatizado E9 não envia mensagens. Teste de provedor real exige
consulta demonstrativa nova, contato autorizado e confirmação explícita do
titular. P7 não recebe arquivos nesta entrega; sua decisão apenas respeita os
documentos já associados pelo fluxo E7. Não inicie E10 como parte desta operação.

### Reconciliação de aceite incerto e telemetria operacional

Um JID telefônico com 10 ou 11 dígitos sem `55` pode ser interpretado como
número nacional brasileiro somente após validação `phonenumbers`; todos os
outros formatos continuam usando a interpretação internacional explícita. O
resultado ainda precisa coincidir com o destinatário normalizado do convite,
instância e código. Um sufixo numérico de dispositivo do Baileys é removido
antes da validação do PN. JIDs LID continuam exigindo um `remoteJidAlt` ou
`senderPn` telefônico válido. A validação do telefone não substitui essa
associação.

Se um convite estiver `uncertain` e o destinatário enviar resposta autenticada
`ACEITO <código>` compatível, o inbox persiste primeiro o evento. O worker aceita
essa evidência tardia, reconcilia o convite e chama os serviços E3 para registrar
P0/consentimento e preparar P1. Não se atualiza o estado da entrevista por ORM/SQL.
Sem resposta correspondente, `created`/revisão 0 permanece correto; não retente o
convite automaticamente.

Logs `pilot_wa` registram etapa, resultado, motivo categórico e apenas indicadores
sanitizados de JID; nunca conteúdo, telefone, JID, código, token ou credencial.
Eventos operacionais allowlist (`inbound_received`, `inbound_processed`,
`outbound_queued`, `outbound_accepted`) aparecem na timeline da recepção sem
informação clínica. `0018_alter_pilotwhatsappoperationalevent_kind` só atualiza
as opções do campo de evento; não acrescenta ou apaga colunas nem reescreve dados.

Para a regressão do worker Celery, instale também `infra/e2/requirements.txt`.
Em PostgreSQL isolado, `test_pilot_whatsapp_e9_postgres` inicia um worker Celery
de teste com broker em memória e transporte Evolution simulado; ele valida o
percurso completo sem Redis compartilhado nem envio real. Nunca execute esse
teste apontando para o banco de homologação.

## 20. Central da Recepção Aurora funcional

### Release A1–A3 em homologação (16/12/2026)

A release isolada `aurora-a1-a3-d67a07f` usa o código funcional do commit
`d67a07f125820af9b7fde8086a622ec91a85db3a` e a imagem
`preconsulta-e2-app:aurora-a1-a3-d67a07f`. A migration aditiva 0027 foi aplicada
após backup PostgreSQL. Somente `web` e `worker` foram atualizados; Evolution,
PostgreSQL, Redis e worker documental foram mantidos. A rota `/aurora/` exige
login e perfil de recepção com clínica vinculada. A política de autorização
demonstrativa Groq é habilitada por override privado apenas em homologação; a IA
conversacional segue desligada. A interface não envia convites durante cadastro
ou agendamento.

Para validação pelo computador que mantém o túnel SSH, abra
`http://127.0.0.1:18000/aurora/`. O estado de serviços, dados preservados, testes
e limitações de validação visual estão registrados na seção 51 do
[ROADMAP](planning/ROADMAP.md). Não considere a release como reprodução visual
pixel a pixel das páginas Astra: essa conferência autenticada com Playwright segue
pendente.

A interface Aurora da recepção entra em `/recepcao/`; exige login ativo e
`ReceptionProfile` com ao menos uma clínica. A navegação mantém Central, Agenda e
Gestão de Pacientes na mesma página. `/recepcao/pre-consultas/` segue como rota de
compatibilidade com a tela legada E3–E9 e não aparece no menu Aurora.

O trabalho usa APIs/serviços do app `preconsultas`; não exige dependências novas.
Para executar localmente, use o `.env` e o banco isolado já configurados, aplique
`python manage.py migrate` e crie/associe explicitamente o usuário de recepção,
`ReceptionProfile` e as clínicas no Admin. A rota central não é aberta para
`staff`/superusuário sem perfil de recepção. A migração `0016_consultation_appointment_status_and_more`
cria escopo administrativo Patient–Clinic, duração, estado de agenda separado,
auditoria operacional e preenche os vínculos históricos a partir das consultas.
Ela depende da `0015` E9; portanto aguarde a integração E8/E9 antes de aplicá-la
num banco compartilhado no fluxo normal. Uma homologação direta de branch exige
autorização explícita, CI aprovada, plano de migração revisado e backup; ela não
substitui a integração das PRs. Não rode `load_demo`, `flush` ou testes no banco
compartilhado para esta atualização.

Cadastro e agendamento não enviam WhatsApp. Convite é uma ação posterior dentro
do acompanhamento operacional: a recepção confere paciente e telefone e confirma
explicitamente antes do POST E9 existente. A tela mantém a entrevista independente
de `Consultation.status`, mostra apenas a projeção operacional sanitizada e atualiza
periodicamente; conversas, respostas, documentos, OCR, publicação e revisão médica
continuam restritos à equipe médica. Cancelar agenda não altera automaticamente
uma entrevista ativa; a regra de interrupção fica pendente de decisão da equipe.

Verificações da integração Aurora são registradas no [ROADMAP](planning/ROADMAP.md)
e no [handoff técnico](planning/aurora-functional-handoff.md). A suíte Django usa
banco temporário. Os testes de bloqueio concorrente ignorados em SQLite precisam
de execução real em PostgreSQL 17 na CI; não trate `check`, SQLite ou screenshots
como validação PostgreSQL.

### Telefone E.164 e recuperação auditada de convite

`phonenumbers==9.0.45` valida e normaliza telefones no servidor. A Aurora usa um
componente compartilhado com DDI selecionável (`+55` padrão), máscara brasileira
`(DD) 9xxxx-xxxx`, colagem de formatos comuns e feedback de DDD/número incompleto.
Novos cadastros salvam somente dígitos E.164, por exemplo `5511999000101`; a
Evolution recebe esse valor sem `+` ou pontuação. Não há atualização em massa:
busca, duplicidade, convites e remetentes do webhook normalizam valores legados
apenas ao comparar. Números internacionais devem trazer DDI explícito ou ser
informados com o seletor; o sistema não presume `55` para números estrangeiros.

A migração aditiva `0017_whatsapp_delivery_recovery` cria `PilotWhatsAppDeliveryAttempt`
e os campos de autorização única de recuperação em `PilotWhatsAppInvite`. O
backfill registra o estado/count dos convites já tentados com etapa
`legacy_unknown` e categoria `legacy_unclassified`; ele não inventa status HTTP,
não altera telefone, consulta, entrevista ou destinatário. Um status descartado
pela versão anterior não pode ser reconstruído. Novas tentativas guardam ID
interno, estado, etapa, status HTTP numérico opcional, categoria allowlist,
autorizador e timestamps, sem copiar corpo de resposta, telefone, token ou texto.
HTTP 400 em chamada de envio permanece `uncertain`; somente autenticação ou rota
rejeitada com evidência explícita é classificada como falha definitiva. O worker
nunca reenvia convite incerto automaticamente.

Antes de migrar a homologação, confira branch/código, plano de `0017`, saúde dos
serviços e faça backup restrito conforme a seção 20. Com o Compose E4 já ativo,
use a raiz `/opt/preconsulta` e o arquivo de ambiente local já configurado (não
mostre seu conteúdo):

~~~sh
sudo docker compose --env-file .env.e2.local -f compose.e2.yaml -f compose.e4.yaml build web worker
sudo docker compose --env-file .env.e2.local -f compose.e2.yaml -f compose.e4.yaml run --rm --no-deps web python manage.py migrate
sudo docker compose --env-file .env.e2.local -f compose.e2.yaml -f compose.e4.yaml up -d --no-deps web worker
sudo docker compose --env-file .env.e2.local -f compose.e2.yaml -f compose.e4.yaml ps
~~~

Neste Compose de homologação, `DEBUG=True` e o `runserver` serve os arquivos
encontrados pelo `staticfiles`; `STATIC_ROOT` não está configurado, portanto
`collectstatic` não se aplica a esse ambiente. Produção precisa de um pipeline
de estáticos próprio antes de usar `DEBUG=False`.

Não rode `down`, `down -v`, `load_demo`, `flush`, testes Django ou criação de
test database no PostgreSQL compartilhado. Evolution, seus bancos/volumes, sessão
conectada e webhook não precisam ser recriados. Os testes usam banco temporário;
os cenários marcados para PostgreSQL devem passar na CI PostgreSQL 17 antes de
serem declarados validados nessa plataforma.

Na Central `/recepcao/`, um convite `uncertain` elegível exibe **Recuperar convite
incerto**. A rota POST autenticada e protegida por CSRF exige uma confirmação
humana e usa o telefone atualizado do paciente autorizado. Ela reaproveita o
mesmo atendimento/convite, registra quem autorizou e só permite uma recuperação.
Se houver resposta tardia antes do despacho, o worker a processa antes de chamar
a Evolution; a chave de resposta e as restrições da sessão impedem duplicar
entrevista ou evento aplicado. A confirmação pode causar uma mensagem real e deve
ser usada somente após conferir o destinatário; nenhuma recuperação é automática.

### Homologação autorizada em 13/12/2026

Como exceção explícita ao gate de integração acima, o piloto compartilhado recebeu
o HEAD `37f2eb1e7aee657c467dffef3c8dd7d9cf360d8e` da branch Aurora, com CI
PostgreSQL 17 aprovada. As migrações `0015` e `0016` foram aplicadas depois da
revisão do plano e de um backup do banco em `/var/backups/preconsulta/`, protegido
por root e modo 0600. Nenhuma migração remove tabelas, colunas ou registros.
O banco manteve 9 pacientes, 9 consultas, 2 entrevistas, 2 documentos e 4 contas.

A imagem Django foi reconstruída e apenas `web`, `worker` e `document-worker`
foram recriados. PostgreSQL, Redis, Evolution, instância E4, webhook e volumes
não foram recriados. Após a atualização, checks, drift, migração pendente,
contratos, health checks e ping dos dois workers passaram; Evolution continuou
`open` e o webhook `MESSAGES_UPSERT` permaneceu habilitado. Não executar `load_demo`
nem a suíte de testes contra esse banco.

A URL de homologação no Windows é `http://127.0.0.1:18000/recepcao/`, por túnel
SSH para `preconsulta-app` com encaminhamento local `18000 → 127.0.0.1:18000`.
O perfil `recepcao.demo` está ativo e vinculado a uma clínica demonstrativa; a
senha existente não foi modificada nem documentada. Cadastro e agendamento não
enviam convite. Consultas canceladas são bloqueadas no serviço antes de iniciar
novo convite E9; entrevistas ativas não são alteradas automaticamente.

#### Identidade PN/LID, quarentena e resposta de envio

Telefone do paciente permanece em dígitos E.164; PN JID e LID são identidades
distintas. `remoteJid`, `remoteJidAlt` e `senderPn` são interpretados como
identidades tipadas. Um PN sem telefone canônico validado (incluindo PN brasileiro
de 12 dígitos) não é reparado por inserção/remoção do nono dígito. A associação
normal exige igualdade exata com o telefone do convite. Um LID exige mapeamento
PN/LID do provedor cujo PN canônico corresponda exatamente ao paciente, ou um
vínculo criado por serviço interno após confirmação independente por ator
autorizado. O código do convite não identifica o remetente sozinho; toda busca
também restringe instância, paciente e clínica.

`PilotWhatsAppIdentityBinding` guarda somente digest HMAC da identidade, paciente,
clínica, instância, proveniência, autor e momento de verificação. Não guarda JID
ou telefone bruto. Eventos autenticados sem identidade resolvida entram em
`PilotWhatsAppQuarantinedEvent`: payload mínimo cifrado com Fernet derivada de
`DJANGO_SECRET_KEY`, deduplicado por digest HMAC e removido em 24 horas. O Celery
agenda a limpeza a cada cinco minutos. Os serviços anteriores de prova/replay
manual foram removidos em I7.1. Eventos sem identidade resolvida não chegam ao
inbox clínico e permanecem cifrados até expirar; identidades são resolvidas por
PN canônico exato ou par PN/LID fornecido pela Evolution, escopado por instância
e clínica. Vínculos de proveniência legada não resolvem remetentes. A quarentena
e os vínculos não são registrados no Admin nem retornados à recepção. Se
`DJANGO_SECRET_KEY` for trocada antes do TTL, eventos pendentes deixam de ser
decifráveis e expiram normalmente.

O `sendText` é considerado aceito pelo provedor apenas com `fromMe` e ID de
mensagem válidos. A resposta pode apresentar PN/LID alternativo: a tentativa fica
aceita somente quando há PN canônico exato, ou par alternativo PN/LID exato para
o destinatário solicitado. Um ID válido sem identidade confirmada é preservado
como `uncertain`, com representação categórica, sem afirmar entrega e sem retry
automático. Essa distinção não envia mensagens reais durante testes.

A migração aditiva `0019_whatsapp_identity_quarantine` cria os vínculos e a
quarentena e acrescenta somente um campo categórico ao histórico de tentativas;
não tem backfill nem altera mensagens, pacientes, convites ou sessões. A nova
dependência `cryptography` é usada somente para cifrar a quarentena. Em branch de
homologação, aplique `0019` apenas depois dos checks/CI PostgreSQL 17, backup e
revisão da migration. Atualize `web` e `worker` sem dependências para a Evolution;
não reinicie Evolution, não altere pareamento e não limpe seus volumes.

A hipótese do nono dígito foi observada na tabela `IsOnWhatsapp` da Evolution
2.3.7: a cache tem um PN JID de 12 dígitos e opções com as formas de 12 e 13
dígitos que diferem somente pelo nono dígito. Isso é proveniência da cache
`IsOnWhatsapp`, não prova de um mapeamento `signalRepository.lidMapping` nem prova
do JID exato do evento antigo. A tabela `Message` não retinha mensagens e a
resposta de 19:01 só deixou indicadores sanitizados; não é possível reconstruir
essa tentativa nem inferir entrega. Não aplique o patch upstream que insere ou
remove o nono dígito como heurística automática.

### Homologação autorizada em 13/12/2026

Por autorização explícita, o piloto compartilhado recebeu o HEAD `37f2eb1e7aee657c467dffef3c8dd7d9cf360d8e` da branch Aurora, com CI PostgreSQL 17 aprovada. As migrações `0015` e `0016` foram aplicadas depois da revisão do plano e de um backup protegido por root. Os totais permaneceram: 9 pacientes, 9 consultas, 2 entrevistas, 2 documentos e 4 contas.

Somente `web`, `worker` e `document-worker` foram recriados. PostgreSQL, Redis, Evolution, a instância E4, o webhook, o número conectado e os volumes foram preservados. Checks, drift, contratos e health checks passaram; Evolution permaneceu `open`.

A URL de homologação no Windows é `http://127.0.0.1:18000/recepcao/`, acessada por túnel SSH para `preconsulta-app`. O perfil `recepcao.demo` está ativo e vinculado à clínica de demonstração; a senha existente não foi modificada nem documentada. Cadastro e agendamento não enviam convite; o envio exige ação explícita.

### Correção de identidade E4 implantada — 14/12/2026

A branch `fix/whatsapp-e4-acceptance`, commit `c2521b10c2eedd90931c8421ef32def10f784968`, foi implantada após CI PostgreSQL 17 aprovada. A imagem compartilhada é `preconsulta-e2-app:e4-c2521b1` (ID `sha256:e70942d2f40115c6f1c55174f4b5e4be9826246c095eac7b7bf146dfd35c9663`). O checkout de trabalho em `/opt/preconsulta` tinha alterações locais e ficou intocado; o build foi feito de um `git archive` extraído em `/opt/preconsulta/releases/e4-c2521b1`.

Antes de aplicar a migração aditiva `0019_whatsapp_identity_quarantine`, foi feito e validado backup PostgreSQL sob `/var/backups/preconsulta/`, root-only e modo 0600. A migração acrescenta o resultado categórico do JID de envio e cria tabelas para vínculos verificados por instância/clínica e eventos cifrados de quarentena; não reescreve pacientes, consultas, sessões, convites ou mensagens. Foram atualizados somente `web` e `worker`. Não reinicie nem recrie Evolution para esta alteração.

Validação pós-implantação: Django `check`, drift de migrações, login HTTP 200, web/worker/document-worker/PostgreSQL/Redis/Evolution saudáveis, migração 0019 marcada aplicada, Evolution `open`, webhook `MESSAGES_UPSERT` habilitado e contagens preservadas (10 pacientes, 10 consultas, 3 entrevistas, 2 documentos, 4 usuários). O worker E4 tem `PILOT_WA_ENABLED` ativo e Celery Beat agenda remoção de eventos cifrados expirados a cada 5 minutos. Não execute testes Django no banco compartilhado; a validação automatizada PostgreSQL está no run CI 49183097596.

Os logs descrevem apenas etapas, resultado, status e categorias allowlist; não registrar telefones, JIDs, código de aceite, QR, credenciais ou texto. Eventos sem identidade ficam cifrados por até 24 horas e deduplicados por HMAC. A versão 0019 aceitava uma flag textual como confirmação independente; essa flag não é prova e o caminho não deve ser usado. O código corrigido está registrado abaixo.

O estado `open` confirma a conexão do transporte, não valida a entrega de uma mensagem nem o percurso E4. A mensagem recebida às 19:01 não está persistida pela Evolution e não foi possível recuperar seu identificador; não solicite outro ACEITO até uma nova captura autorizada. Nenhuma mensagem real foi enviada durante esta atualização.

### Captura correlacionada E4 — 13/12/2026

Após CI PostgreSQL 17 aprovada no run
[49189686847](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49189686847),
o commit `9a9de68ebd61ea6ca622c0dfa7c0731bc9145409` foi preparado de um `git archive`
verificado por SHA-256 e implantado em `/opt/preconsulta/releases/e4-9a9de68`.
A imagem usada por `web` e `worker` é `preconsulta-e2-app:local`, ID
`sha256:11e3bff8381bff286ac5c581902ee4f10e4cbe7e8e1d7f30eb307d64e911c673`;
hashes dos módulos de identidade, webhook e migration dentro da imagem conferem
com o release. O checkout local existente em `/opt/preconsulta` não foi alterado.

Antes da migração, o backup
`/var/backups/preconsulta/e4-pre-0020-20261213.dump` foi validado com `pg_restore`
e ficou root-only, modo 0600. O plano listou somente `0020_whatsapp_event_correlation`,
que adiciona digest HMAC a inbox e outbox sem reescrever o conteúdo dos registros.
Ela foi aplicada; `manage.py check` e `showmigrations` confirmaram a versão. Apenas
`web` e `worker` foram recriados, sem dependências. O container e a imagem da
Evolution ficaram inalterados; seu estado atual segue `open`. Web, worker e
document-worker estão saudáveis, e Celery confirmou ambos os workers online.

O prefixo curto do HMAC de `event_digest(instance, provider_message_id)` é comum
nos logs do evento autenticado, quarentena/inbox, processamento Celery e outbox
P1. O digest completo fica apenas nos campos de correlação e na chave HMAC de
quarentena. A validação local cobriu o percurso com transporte falso, inclusive
P0→P1 e correlação; a CI PostgreSQL 17 aprovou o novo HEAD. Nenhuma mensagem
sintética foi escrita no banco compartilhado.

O reprocessamento foi endurecido: não aceita mais `confirmation_method` fornecido
por chamador, ignora vínculos legados `operator_confirmed` e exige PN canônico
exato ou vínculo `provider_pair` verificado e escopado. Não existe ainda fluxo
próprio de prova independente no produto; se a próxima tentativa não trouxer
identidade exata/par confiável, mantenha o evento em quarentena e não o associe
por número aproximado ou código.

No momento desta implantação, os dados seguem em 10 pacientes, 10 consultas, 3
entrevistas, 2 documentos e 4 contas. A quarentena válida, inbox e outbox estão
vazios; o convite continua `uncertain` (duas tentativas), e a entrevista `created`.
Nenhum convite foi reenviado e nenhuma sessão foi criada. O teste real acompanhado
continua pendente; só após ele será possível confirmar a entrega da pergunta P1
pela Evolution e sua apresentação na timeline Aurora.

### Verificação de identidade em quarentena pela Aurora — aposentada em I7.1

O endpoint, a interface de desafio por ligação e a revisão manual não fazem mais
parte do runtime. As tabelas e registros anteriores são preservados para
auditoria; não use os passos históricos desta seção. Eventos atuais sem identidade
PN/LID confiável permanecem cifrados na quarentena por até 24 horas.

### Vínculo manual de identidade para homologação isolada — aposentado em I7.1

A interface, as rotas e as flags de vinculação manual foram removidas. Nenhuma
associação nova usa número aproximado, código de convite ou confirmação de
operador. Os modelos e dados históricos permanecem; veja a
[operação vigente](#30-operação-vigente-do-whatsapp--i71).

## 18. Incremento 2 — interpretação semântica WhatsApp

O adaptador `preconsultas.conversational_ai` é desligado por padrão e executa no
worker, fora da transação que trava a sessão. Antes de aplicar a proposta, o
serviço revalida revisão, pergunta, texto e estado. Trechos extraídos precisam
ser literais, campos do roteiro e suficientes segundo a validação Python. Falha
de rede, schema ou evidência usa E5. P0/P9 e as ações de controle continuam
determinísticas.

Configuração da camada na aplicação:

```dotenv
PRECONSULTA_CONVERSATIONAL_AI_ENABLED=false
PRECONSULTA_CONVERSATIONAL_AI_PROVIDER=ollama
PRECONSULTA_OLLAMA_URL=http://<endpoint-privado>:11434
PRECONSULTA_OLLAMA_MODEL=<tag-exata-aprovada>
PRECONSULTA_AI_ALLOW_EXTERNAL_DATA=false
```

Mantenha `PRECONSULTA_CONVERSATIONAL_AI_ENABLED=false` enquanto a seleção de
modelo não passar em E6 e não receber revisão necessária. O endpoint externo
compatível com OpenAI exige também aprovação explícita da política de dados e
`PRECONSULTA_AI_ALLOW_EXTERNAL_DATA=true`; a chave fica apenas no ambiente
secreto, nunca no arquivo versionado. A VM de IA de 3 GiB comporta os modelos
pequenos ensaiados, mas os modelos avaliados até agora não atingiram a qualidade
necessária; consulte [`docs/ai/incremento-2.md`](ai/incremento-2.md).

A migration `0024_pilotwhatsappoperationalevent_outbound` adiciona uma FK nula
para correlacionar a atenção de transporte com o outbound exato. É aditiva e
preserva eventos antigos. Ao publicar uma versão que a inclua, seguir o processo
de backup/planejamento deste documento, aplicar a migração e atualizar apenas
`web` e `worker`; não reiniciar Evolution. Os testes não devem rodar contra o
banco compartilhado.

## 21. Aurora Médica I3.1 em homologação

Em 14/12/2026, o código funcional do commit `9cec0c04bad2fa2d439df80a78acab7346fd03ca`
foi implantado a partir do release isolado
`/opt/preconsulta/releases/i31-9cec0c0`. A imagem é
`preconsulta-e2-app:i31-9cec0c0`, ID
`sha256:94009e8734f88fa9b7fe0ef4a3b39a662b0f4d5e4a957a6c224e00d8c69f69aa`.
O HEAD da branch da PR #23 também contém o commit documental `b9cabec`; a única
diferença entre ele e o commit da imagem é `docs/planning/ROADMAP.md`, sem código
ou assets funcionais.

O checkout preexistente `/opt/preconsulta` tinha alterações locais e permaneceu
intacto. Foi usado um override novo em
`/opt/preconsulta/releases/i31-9cec0c0/compose-i31-image.yaml`, junto ao Compose E2,
E4 e override operacional LAN já existente. Somente `web` e `worker` foram
recriados com `--no-deps`; o serviço documental, Evolution, PostgreSQL, Redis,
configuração LAN, sessão, webhook e volumes não foram reiniciados ou substituídos.
Não houve migration; `0024_pilotwhatsappoperationalevent_outbound` já estava
aplicada. A variável `PRECONSULTA_CONVERSATIONAL_AI_ENABLED` permaneceu `false`.

Após a atualização, web e worker ficaram saudáveis na imagem versionada; Django
`check`, rota de login HTTP 200, Celery health check e Evolution `open` foram
confirmados. As contagens de 4 usuários, 10 consultas, 3 entrevistas e 2 documentos
permaneceram iguais antes/depois. O serviço médico reconstruiu a timeline do
atendimento piloto: os sete textos-fonte persistidos estavam representados, seis
como não validados; o perfil médico autorizado podia ler e o serviço recusou o
perfil de recepção. Não foi impresso nem versionado conteúdo clínico.

A entrada LAN é `http://192.168.106.112:18000/accounts/login/`; agenda médica:
`http://192.168.106.112:18000/medico/painel/`. O link específico do atendimento
deve ser aberto a partir da agenda após autenticação e não é gravado neste runbook.
A revisão visual final em desktop/mobile e impressão exige autenticação manual do
médico no navegador; credenciais não devem ser copiadas para chat. A PR #23 continua
aberta, sem merge; a CI PostgreSQL 17 do HEAD `b9cabec` passou no run
[49424175708](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49424175708).

## 22. Consolidação overnight P9, E5/I2 e workspace médico

A branch `codex/lume-overnight`, derivada do HEAD I3.1 da PR #23, reúne a
confirmação simples e versionada de P9, proteção contra resposta anterior a um
envio incerto, redução de esclarecimentos repetidos em E5/I2 e ajustes de
responsividade do workspace médico. Não adiciona migration. A avaliação local
com modelos pequenos não aprovou nenhum; `PRECONSULTA_CONVERSATIONAL_AI_ENABLED`
deve permanecer `false`.

Antes de qualquer publicação no ambiente compartilhado, confirme que a CI
PostgreSQL 17 da branch está aprovada e que o release é criado isoladamente sob
`/opt/preconsulta/releases/<versão>`. Não use o checkout preexistente
`/opt/preconsulta`, não rode a suíte de testes contra PostgreSQL compartilhado e
não reinicie Evolution, workers documentais, Redis ou banco. Se o container
precisar de atualização, construa uma imagem identificada pelo SHA e recrie
somente `web` e `worker`, com o Compose/overrides operacionais existentes e
`--no-deps`. Confirme antes/depois a variável de IA desabilitada, estado de
migrations (não há migration nesta entrega), saúde dos serviços e contagens
demonstrativas. Nenhuma mensagem WhatsApp deve ser enviada durante deploy ou
smoke test.

O relatório de execução
[`LUME_OVERNIGHT_2026-12-15.md`](reports/LUME_OVERNIGHT_2026-12-15.md) registra
o SHA, CI, estado da implantação e resultados efetivamente obtidos; este
procedimento não é evidência de que um release tenha sido aplicado.

### Release de 15/12/2026

O commit `a6d37998a79d0211dfb954f21fb44bac0f501b35`, PR #24 (draft, base PR #23),
foi implantado em `/opt/preconsulta/releases/overnight-a6d3799` na imagem
`preconsulta-e2-app:overnight-a6d3799` (`sha256:4d01abd32c5c851129963299058054619f65ef510519bac22d1faa6108cbcf09`).
A CI PostgreSQL 17 passou no run
[49443461919](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49443461919).
O estado pré e pós-deploy foi conferido sem rodar a suíte no banco compartilhado:
10 pacientes, 10 consultas, 3 entrevistas e 2 documentos; nenhum plano de migration
pendente. Somente `web` e `worker` foram recriados, ambos saudáveis, com IA
explicitamente desligada. Evolution permaneceu no mesmo container, saudável e
`open`; também permaneceram intactos o worker documental, PostgreSQL, Redis,
sessão, webhook e volumes. Login HTTP 200 e acesso LAN foram confirmados.
Nenhuma mensagem real foi enviada.

## 23. I4 — E2E P0–P9 e avaliação do adaptador em homologação

Em 15/12/2026, o código funcional do commit
`7c80aae212e720f58ec26eba8b2e9bfbae48b45a`, PR draft #25 baseada na cadeia da
PR #24, foi implantado após CI PostgreSQL 17 + Redis aprovada (run
[49539843695](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49539843695)).
O release é `/opt/preconsulta/releases/i4-7c80aae`; a imagem
`preconsulta-e2-app:i4-7c80aae` tem ID
`sha256:8188a8a38a9a084a07a5642bceb822b78377a58faa2f7507735ece81e1a7f568`.
O checkout compartilhado `/opt/preconsulta` não foi alterado.

Somente `web` e `worker` foram recriados, usando os Compose E2/E4 e overrides
operacionais preexistentes, com `--no-deps`. Não houve migration nem execução da
suíte contra o banco compartilhado. A migration mais recente continua sendo
`0024`; Django `check`, verificação de migrations, HTTP 200 no login, health
check do Celery e estado `open` da Evolution passaram após o deploy.
`PRECONSULTA_CONVERSATIONAL_AI_ENABLED=false` permanece ativo. Os serviços
document-worker, PostgreSQL, Redis e Evolution mantiveram seus IDs de container e
saúde; webhook, pareamento, volumes e dados foram preservados. As contagens antes
e depois foram 10 pacientes, 10 consultas, 3 entrevistas e 2 documentos.
Nenhuma mensagem WhatsApp real foi enviada.

O teste PostgreSQL/Redis da CI percorre criação de consulta via serviço, convite,
ACEITO via webhook simulado, worker Celery, P1–P9, pausa/retomada, duplicata,
respostas parciais/contraditórias/corrigidas, confirmação P9, candidato E8,
publicação explícita e revisão médica. Ele confirma que P9 não publica e que a
recepção não acessa o conteúdo clínico. O resultado completo está no
[relatório I4](reports/LUME_I4_2026-12-15.md).

O Qwen 3.5 9B Q4 foi reprovado: contrato válido em 6/9 casos, exatidão total
3/9, três rejeições seguras, zero avanços indevidos após a proteção E5, mediana
quente 10,708 s e p95 19,55 s; houve timeout na resposta natural de P2 e evidência
não literal em outro caso. Qwen 3.5 4B, Phi-4 mini e Gemma 3 4B também seguem
reprovados. A IA continua desabilitada e E5 segue como controlador/fallback; não
há endpoint externo autorizado. A homologação exige novo candidato/infraestrutura
e passar novamente pelos gates de fidelidade, evidência, segurança e latência.

## 24. I5 — evidência semântica e release de homologação

Em 15/12/2026, o commit `9c43e18c5212798cfd2d93ebd0706bafa18bda59` da PR draft
#26 passou na CI PostgreSQL 17 + Redis no run
[49559247125](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49559247125)
e foi implantado em release isolado `/opt/preconsulta/releases/i5-9c43e18`.
A imagem `preconsulta-e2-app:i5-9c43e18` (ID
`sha256:91d93a1d72b45dbc2fd98cff0d7e97d34a28bc033d98157bc99d974982353704`) foi
construída a partir do arquivo versionado desse commit. O checkout sujo
`/opt/preconsulta` permaneceu intacto no HEAD `37f2eb1e7aee657c467dffef3c8dd7d9cf360d8e`.

A PR #26 é baseada na PR #25 e ambas seguem abertas, sem merge. A mudança I5 não
contém models nem migrations. Antes do update, `makemigrations --check --dry-run`
não detectou alterações e `showmigrations` confirmou a migration mais recente
`0024_pilotwhatsappoperationalevent_outbound` aplicada. Não houve operação de
migração no banco compartilhado nem execução da suíte de testes contra ele.

Foram recriados somente `web` e `worker`, com `--no-deps`, utilizando os Compose
E2/E4 e os overrides operacionais já usados pelo projeto, mais o override de
imagem deste release. A IA ficou `PRECONSULTA_CONVERSATIONAL_AI_ENABLED=false`
nos dois containers. Django `check` passou; Celery respondeu `pong` nos dois
workers consultados. Web e worker ficaram saudáveis na imagem I5. Evolution
(container `a6a882f`), PostgreSQL, Redis e document-worker mantiveram seus IDs e
estado; pareamento, webhook e volumes não foram reiniciados. A leitura pós-deploy
registrou 10 pacientes, 10 consultas, 3 entrevistas e 2 documentos. Nenhuma
mensagem foi enviada.

O acesso HTTP pela LAN respondeu `200` em `/accounts/login/`; uma requisição
anônima a `/medico/pre-consultas/demo/` foi redirecionada ao login. URL interna:
`http://192.168.106.112:18000/`. O túnel local `127.0.0.1:18000` não estava
aberto nesta sessão Windows; use o endereço LAN enquanto estiver nessa rede ou
abra o túnel SSH existente.

A suíte local SQLite do commit passou com 483 testes e 23 skips; checks e drift
de migrations passaram. A CI executou os testes PostgreSQL 17/Redis. O benchmark
I5 tem 61 cenários fictícios, mas nenhum LLM foi avaliado no conjunto completo:
os testes CPU-only pontuais de Qwen 3.5 9B e 4B excederam 20 s. E5 permanece
ativo. Não ligar a IA até que candidato e ambiente passem pelo gate documentado
em [`docs/ai/incremento-2.md`](ai/incremento-2.md).

## 25. I5.1 — benchmark diagnóstico isolado

O runner `python -m preconsultas.i5_ai_benchmark` aceita
`PRECONSULTA_I5_EVALUATION_TIMEOUT_SECONDS` para diagnóstico, padrão 300 s e
limitado a 600 s, e `PRECONSULTA_I5_EVALUATION_NUM_CTX` (512–2048; padrão 2048).
No provider Ollama do runner, esse modo usa streaming para
medir o primeiro conteúdo e registra apenas medidas numéricas (carregamento,
avaliação do prompt e geração). O relatório mantém o formato sanitizado da I5 e
não inclui prompts, falas ou respostas.

Esse ajuste não aumenta o timeout de interpretação em atendimentos: a factory
operacional continua usando `OllamaProvider` sem modo de avaliação, resposta não
streaming e teto de 20 s. Não injete a variável `PRECONSULTA_I5_EVALUATION_TIMEOUT_SECONDS`
nos containers `web` ou `worker`. Execute o benchmark somente contra endpoint
privado de laboratório, com fixtures fictícias, e registre modelo, hardware,
quantização, configuração de threads e concorrência junto ao relatório.
Na VM AI de laboratório, Qwen2.5 1.5B Q4_K_M completou os 61 casos, mas obteve
1/61 exato; Qwen3 1.7B foi interrompido por OOM do cgroup Ollama (2 GiB) no
oitavo pedido. Qwen2.5 0.5B falhou os dois casos diagnósticos. A VM não foi
redimensionada e nenhum runtime novo foi instalado. A CI PostgreSQL 17 da PR
draft #27 passou no run
[49588310634](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49588310634).
O commit `3efe7d9e7d3448d404baa4569175a1583a4e9ac1` foi implantado em release
isolado `/opt/preconsulta/releases/i51-3efe7d9`, na imagem
`preconsulta-e2-app:i51-3efe7d9` (`sha256:6152fe46c33250a230d131ce6843e5ac0aa7b87641cbbc4b0572ebd18907cd0f`).
Somente `web` e `worker` foram recriados com `--no-deps`. A imagem passou
`check` e verificação de migrações antes da atualização; não há migration
pendente e nenhuma foi aplicada. Ambos ficaram saudáveis, o login respondeu HTTP
200, Celery respondeu `pong`, e a flag permaneceu `false`. Evolution,
document-worker, PostgreSQL, Redis, volumes, webhook, sessão e dados mantiveram
seu estado; as contagens permaneceram em 10 pacientes, 10 consultas, 3 entrevistas
e 2 documentos. Nenhuma mensagem WhatsApp foi enviada. Consulte
[`docs/reports/LUME_I5_1_2026-12-15.md`](reports/LUME_I5_1_2026-12-15.md).
Homologação da IA continua bloqueada; a feature flag permanece desligada.


## 26. I5.2 — comparação E5 e extração diagnóstica

O runner `preconsultas.i5_ai_benchmark` aceita `PRECONSULTA_I5_BENCHMARK_MODE`
com os valores `e5`, `current`, `extract` e `extract_compact`. `e5` executa os
61 fixtures sem modelo. `current` compara o contrato I5. `extract` e
`extract_compact` testam a proposta extract-only, sendo o segundo limitado aos
turnos mais relevantes. `PRECONSULTA_I5_BENCHMARK_CASES` restringe a execução a
IDs de cenários separados por vírgula; o dataset mantém IDs únicos, inclusive
quando uma pergunta ocorre mais de uma vez no diálogo.

Para avaliação Ollama, o runner usa `PRECONSULTA_I5_OLLAMA_URL` e
`PRECONSULTA_I5_OLLAMA_MODEL`; não necessita de endpoint público. A URL deve ser
da rede privada de laboratório e os dados são fixtures fictícios. O timeout
diagnóstico é configurável por `PRECONSULTA_I5_EVALUATION_TIMEOUT_SECONDS`
(padrão 300 s, máximo 600), o contexto por
`PRECONSULTA_I5_EVALUATION_NUM_CTX` (512–2048) e o limite de saída por
`PRECONSULTA_I5_EVALUATION_NUM_PREDICT` (64–1024, padrão 320). São configurações
do processo de benchmark e nunca devem ser colocadas nos containers `web` ou
`worker`: o runtime continua não-streaming, com `num_predict=320`, contexto 2048
e teto de 20 s. O benchmark registra somente categorias de erro, IDs fixos e
contagens/tempos sanitizados; nunca imprime o texto da entrada/saída.

O modo extract-only é experimental e não está selecionado pelo worker. A IA
continua desligada (`PRECONSULTA_CONVERSATIONAL_AI_ENABLED=false`) até aprovação
do modelo, dos 61 cenários e da revisão apropriada. Consulte o relatório
[`I5.2`](reports/LUME_I5_2_2026-12-15.md) para os limites medidos. O workflow CI
executa o E2E I4 três vezes sobre PostgreSQL 17/Redis descartáveis antes da
suíte geral; isso não usa o banco compartilhado.

### Release isolado I5.2 — 15/12/2026

O commit de código `80ac8ccd1d2ef7e1ff1b7216d76ca48e26ebee13`, da branch
`codex/i52-semantic-simplification` e PR draft #28 (base na PR #27), foi
construído de um `git archive` em `/opt/preconsulta/releases/i52-80ac8cc`. A
imagem `preconsulta-e2-app:i52-80ac8cc` tem ID
`sha256:a49303b72de8b138fe8eeb1da1499fcb4bb1e5cf238b8cc8ff2a473c0639a8d4`; o
SHA-256 do módulo extract-only na imagem confere com o arquivo do release.

Após CI PostgreSQL 17/Redis aprovada no run
[49615098574](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49615098574),
somente `web` e `worker` foram recriados com `--no-deps`. Não houve migration.
O checkout sujo `/opt/preconsulta` ficou intacto. A IA permaneceu desabilitada;
o extrator é acessível somente pelo benchmark offline e não participa do worker.
Django `check`, `makemigrations --check --dry-run`, login HTTP 200 e ping Celery
passaram. Contagens depois: 10 consultas, 3 entrevistas e 2 documentos.
Document-worker, Evolution (mesmo container/ID), PostgreSQL, Redis, sessão,
webhook e volumes permaneceram sem recriação. Nenhuma mensagem WhatsApp foi
enviada. A CI do HEAD do release repetiu três vezes o E2E I4 (todas passaram) e
executou 496 testes com 3 ignorados.

## 27. Cancelamento seguro e override operacional I6.1

Use o comando de diagnóstico antes de encerrar uma entrevista vinculada a um
convite. Ele é dry-run por padrão e exige um usuário ativo autorizado à consulta:

```sh
cd /opt/preconsulta/releases/<release-atual>
docker compose \
  --env-file /opt/preconsulta/.env.e2.local \
  -f compose.e2.yaml -f compose.e4.yaml -f compose-i61-image.yaml \
  -f compose-lume-homologation.yaml \
  exec web python manage.py cancel_pilot_interview 3 --actor recepcao.demo
```

O relatório mostra consulta, paciente, clínica, profissional, telefone mascarado,
convite, revisão e estados das mensagens. Para uma operação posterior autorizada,
confirme a revisão exibida e o mesmo ID explicitamente:

```sh
docker compose \
  --env-file /opt/preconsulta/.env.e2.local \
  -f compose.e2.yaml -f compose.e4.yaml -f compose-i61-image.yaml \
  -f compose-lume-homologation.yaml \
  exec web python manage.py cancel_pilot_interview 3 \
  --actor recepcao.demo --execute --confirm-session-id 3 \
  --expected-revision <revisao-atual> --reason "Encerrar atendimento fictício para novo teste"
```

O serviço valida novamente autorização/revisão, grava o evento E3 e desativa o
convite e saídas pendentes numa transação. Recibos aceitos/incertos são
preservados. Se houver requisição em `sending`, não há alteração: aguarde o
worker finalizar ou marcar o resultado como incerto, execute o dry-run novamente
e só então decida. O serviço é idempotente para sessão já cancelada. Isso não
cancela a consulta e não envia mensagens.

### Flags de homologação WhatsApp — mecanismos de identidade aposentados em I7.1

O overlay histórico abaixo desta versão usava flags de vínculo manual e allowlists
de pacientes. Essas flags e endpoints foram removidos; não as configure em novos
releases. A automação fictícia de agendamento continua sendo opt-in e independente
dessa associação. Para operação vigente, use a seção 30.

### I6.2 — release e estado da recuperação do aceite (16/12/2026)

O commit `d17ca2218ee4ae47f82a76385949d4e9ad630ecb` passou na CI PostgreSQL
17/Redis, run
[49860035594](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/49860035594),
e foi construído como `preconsulta-e2-app:i62-d17ca22` no release isolado
`/opt/preconsulta/releases/i62-d17ca22`. O overlay local de homologação limita
a funcionalidade ao paciente demonstrativo autorizado e mantém a IA desligada.
Somente `web` e `worker` foram recriados. Não houve migration; a mais recente
continua sendo `0024_pilotwhatsappoperationalevent_outbound`. O checkout sujo,
PostgreSQL, Redis, worker documental, Evolution, sessão, webhook e volumes foram
preservados.

Pós-deploy: `manage.py check`, `makemigrations --check --dry-run`, health checks
e login HTTP passaram. `web` e `worker` usam a imagem I6.2 e estão saudáveis;
Evolution permanece saudável no mesmo container. O banco conservou 11 consultas,
4 entrevistas e 2 documentos. A consulta demonstrativa alvo continua com a
entrevista em P0, convite `uncertain`, autorização de contato válida e nenhum
outbound P1. O serviço de listagem encontrou exatamente um evento recente
pendente elegível para `recepcao.demo` sem exibir identificadores de remetente.

A recuperação não é automática. Um operador da recepção deve abrir a Central,
revisar o paciente e a consulta demonstrativa exibidos, e confirmar uma vez
**Corrigir vínculo e continuar**. O POST revalida clínica, consulta, evento,
allowlist, autorização, destinatário, prazo e conflitos; grava auditoria e
reprocessa o evento preservado por inbox/Celery/E3. Só essa confirmação pode
iniciar o envio de P1. Nenhum convite ou mensagem foi enviado durante o release.

### I6.4 — Groq somente por concessão de sessão (16/12/2026)

O código I6.4 mantém os defaults desligados. A chave `PRECONSULTA_AI_API_KEY`
deve ser fornecida por arquivo de segredo operacional fora do repositório e
injetada somente no container `worker`; não use `docker compose config` nem
`printenv` completo para inspecioná-la. O Compose mantém a configuração normal
do anchor `x-app` e acrescenta a chave somente ao ambiente do worker.

Não habilite até obter resposta bem-sucedida da Groq para dados fictícios. A
configuração de demonstração, em overlay local não versionado, exige ambiente
`homologation`, provedor `openai_compatible`, autorização de dados externos,
flag global, flag do gate, endpoint/modelo e segredo, além de IDs explícitos da
consulta, sessão e paciente demonstrativos. A sessão precisa ter convite aceito e
autorização de contato compatível com a mesma clínica e instância. A chave não
deve ser copiada para `.env`, `.env.example`, logs ou documentação. Cada allowlist
deve conter exatamente um ID; listas vazias ou múltiplas bloqueiam a operação.

Depois de validar a API, recrie somente `worker` com o segredo e as flags
operacionais; não recrie PostgreSQL, Redis, Evolution ou worker documental. Um
administrador ativo concede ou revoga a sessão com:

```sh
docker compose exec worker python manage.py set_external_ai_session_gate <SESSION_ID> \
  --action enable --actor <USUARIO_STAFF> \
  --reason "Demonstração fictícia autorizada" --confirm-fictitious-data
```

Para voltar ao fallback E5, revogue primeiro o gate e desligue a flag global
`PRECONSULTA_CONVERSATIONAL_AI_ENABLED` no ambiente operacional; recrie apenas
`worker`. Preserve a entrevista e seus registros. A flag de IA permanece falsa
por padrão e a sessão precisa continuar na allowlist. Não aplique a migração de
auditoria no banco compartilhado até validar a chave, a chamada fictícia e o
gate operacional; ela cria somente
`PilotConversationalAISessionGateEvent`.

A validação de 16/12/2026 parou antes de uma chamada de chat: o endpoint de
catálogo respondeu HTTP 401, classificado sanitizadamente como chave rejeitada.
Nenhum conteúdo foi enviado à API. A Groq não foi habilitada na homologação, a
sessão não foi alterada e nenhum WhatsApp foi enviado. Atualize o arquivo
secreto fora do Git antes de retomar.

#### Atualização posterior da auditoria — Groq restrita à sessão 4 (16/12/2026)

A observação somente de metadados do release `i64-fe3cc6e` corrigiu o estado
acima: o gate foi ativado às 16:17:31 (America/Sao_Paulo), quando a consulta
demonstrativa 20/sessão 4 estava em P2/revisão 6. O worker, e somente ele, ficou
habilitado pela configuração e allowlist do piloto; a flag no web permaneceu
desligada. O primeiro processamento aceito pelo validador Python foi em P3 às
16:28:26, com modelo `qwen/qwen3.8-27b` e latência de 546 ms. Outro evento aceito
ocorreu em P5 às 16:30:24, com latência de 1.594 ms. Nenhum texto clínico,
telefone, credencial ou payload foi incluído neste registro. Isso documenta uso
da sessão autorizada; não aprova o modelo para uso geral.

## 23. Portal de demonstração Aurora original

O endpoint autenticado `/demo/` apresenta seis páginas originais em iframes:
Central da Recepção, Novo Agendamento, Gestão de Pacientes, Acompanhamento
Operacional, Dashboard Médico e Workspace Médico. As páginas são HTML
autocontido, servidas por uma allowlist em `/demo/prototipo/<slug>/`; CSS,
JavaScript, fontes e ilustrações embutidos permanecem nos arquivos originais.
Testes SHA-256 impedem alterações visuais acidentais. `.gitattributes` desativa
normalização de fim de linha para esses HTMLs; preserve essa regra para que o
hash seja idêntico no Windows e no runner Linux. A lista de versões e
proveniência está em `preconsultas/aurora_original/README.md`.

O portal pede login interno. Os protótipos usam conteúdo fictício e interações
locais à aba: não persistem em PostgreSQL, não chamam Evolution/Groq/Celery e
não preparam nem enviam convites. A única ponte real é um cartão separado,
somente leitura, para a entrevista configurada. A variável
`AURORA_DEMO_CONSULTATION_ID` é opcional e lida somente pelo serviço web; a
autorização reconsulta o vínculo médico/clínica antes de mostrar etapa e
progresso e reutiliza o workspace médico existente. Staff, recepção, usuário
anônimo ou médico sem vínculo não recebem o cartão. Defina a variável apenas no
ambiente privado de homologação para a consulta demonstrativa necessária; deixe-a
vazia para ocultar a ponte. Não inclua o ID em fixtures ou código.

Não há migration. Para atualizar homologação, prepare um release imutável e uma
imagem versionada, preserve os env files e overlays operacionais existentes, e
recrie **somente `web`** com `--no-deps`. Não recrie worker, worker documental,
Evolution, PostgreSQL ou Redis, nem aplique migrations por causa do portal. A flag
Groq, o gate e a allowlist do worker permanecem independentes e não devem ser
alterados para exibir o portal. Verifique `/demo/` após login, a ausência de
mensagens automáticas e o acesso médico pelo workspace autorizado. O release
atual e seus hashes/capturas são registrados no ROADMAP.

No release de demonstração `aurora-original-70748b5`, a imagem versionada foi
aplicada somente ao serviço `web`, sem dependências e sem migrations. Worker,
worker documental, Evolution, PostgreSQL e Redis permaneceram nos containers e
imagens existentes. A configuração privada do web aponta para uma consulta
demonstrativa e continua sujeita à autorização médica; não copie esse
identificador para fixtures ou para a configuração de produção.

## 28. I6.6 — Groq automática para contatos fictícios aprovados

Por padrão, a IA externa permanece desligada. A administração pode habilitar
a política no override privado do worker de homologação que já recebe a chave
Groq. Use as flags existentes de IA externa e gate. Configure
`PRECONSULTA_AI_DEMO_POLICY_OPERATOR` com o login de um administrador ativo e
`PRECONSULTA_AI_DEMO_APPROVED_CONTACTS` com entradas separadas por vírgula no
formato `paciente:clínica:instância:telefone_canônico`. Registre somente contatos
que autorizaram o teste e cadastros com conteúdo fictício. Mantenha os valores
fora do Git. Novas consultas de um mesmo contato aprovado não exigem configuração.

Opcionalmente, a interface `/aurora/politica-groq/` permite criar e revogar
autorizações fictícias com trilha append-only no banco. Ela só fica disponível
quando `PRECONSULTA_AI_DEMO_CONTACT_POLICY_UI_ENABLED=true`, o ambiente é
homologação e o usuário autenticado corresponde ao administrador ativo indicado
em `PRECONSULTA_AI_DEMO_POLICY_OPERATOR`. A ação registra a confirmação do
operador e a justificativa, sem enviar mensagens, substituir o aceite do
participante, validar identidade ou conceder o gate individual de uma entrevista.
O contato é vinculado ao paciente, clínica, instância e impressão HMAC do
telefone atual. A troca do telefone invalida a autorização anterior. As flags
globais de IA, gate, identidade e elegibilidade continuam obrigatórias.

Salve o agendamento com o envio automático desmarcado. Na Central, use
**Preparar convite WhatsApp** e confirme o envio quando estiver pronto.
O participante responde `CONFIRMO` em P0. O worker concede a autorização
individual antes de enfileirar P1 quando o inbox contém identidade verificada
e a entrevista pertence ao contato aprovado. Um vínculo obtido apenas pelo
código do convite permite o roteiro local, mas não libera dados à Groq. A IA
recebe apenas respostas autenticadas e verificadas daquela sessão após a concessão.

Para revogar uma sessão, use o comando auditado de gate existente. Para
desligar globalmente, altere `PRECONSULTA_AI_SESSION_GATE_ENABLED=false` e
recrie apenas o worker. A migração 0026 adiciona uma coluna booleana com
default falso no banco, compatível com a versão anterior. A atualização
requer web e worker, porque o webhook grava a comprovação que o worker lê.
Fixe a configuração de imagem web e preserve o override do portal Aurora.

## 29. Consolidação Astra Aurora — release `aurora-astra-31a068d`

Em 17/12/2026, o commit funcional `31a068d2148f1a4285f0bc0b01031a565f87cf68`
foi instalado em release isolado `/opt/preconsulta/releases/aurora-astra-31a068d`,
com imagem `preconsulta-e2-app:aurora-astra-31a068d`
(`sha256:c9bdbb0da22abe71ef2e8d53c1e7a886acb0ea2f0b3579a690147305a9f3bad3`).
A release foi criada de um `git archive`; o checkout `/opt/preconsulta`, que já
continha alterações locais, não foi alterado. Os overlays privados existentes
foram copiados sem editar `.env.e2.local`, chaves, webhook ou configuração da IA.

Antes da migração foi criado backup PostgreSQL restrito a root em
`/opt/preconsulta/.local/backups/pre-0028-31a068d.sql.gz` (modo 0600; SHA-256
`cd747b9239205907c8b5a92024fc8e1f070f7382c9a87ddb8d03a7e432a2e44d`). O plano
remoto mostrava somente `0028_consultation_reception_priority_and_more`, aplicado
com sucesso. É aditivo: acrescenta prioridade operacional e duas categorias de
atividade; sem backfill ou remoção de dados.

Somente `web` foi recriado com `--no-deps`. Worker, worker documental, Evolution
E4, PostgreSQL, Redis, bancos e volumes permaneceram nos mesmos containers.
Checks, `makemigrations --check --dry-run`, login HTTP e assets JS/CSS responderam
corretamente; `/aurora/` redireciona para login quando anônimo. As contagens antes
e depois foram 11 pacientes, 16 consultas, 5 entrevistas, 2 documentos e 4 usuários.
Nenhuma mensagem WhatsApp foi enviada. O workspace médico permanece protegido por
login, médico atribuído e clínica vinculada.

O código e a migration estão em homologação pelo túnel local
`http://127.0.0.1:18000/aurora/`; é necessário autenticar com uma conta de recepção
ou médico já autorizada. A CI PostgreSQL 17/Redis da PR #33 passou (run
`50068040583`). A captura final autenticada desktop/mobile não foi possível nesta
sessão; Playwright não está instalado no Windows e o helper do Edge falhou. A
homologação deve continuar em avaliação visual manual antes de retirar a PR #33 do
draft. A imagem anterior foi reconstruída em tag de rollback isolado
`preconsulta-e2-app:rollback-a1-a3-d67a07f`; nenhum container foi revertido.

## 30. Operação vigente do WhatsApp — I7.1

Convites novos enviam mensagem contextual mínima com nome do paciente, médico,
data, horário e clínica. Nenhum código de aceite é criado ou enviado. O participante
responde `CONFIRMO` ou `RECUSO`; uma única resposta posterior ao convite e ligada
a uma conversa não ambígua aplica consentimento P0 pelo worker. `CONFIRMO` em P9
continua sendo confirmação da recapitulação corrente, validada pelo fluxo da
entrevista. Após aceite P0, E3 registra o consentimento, o gate Groq já existente
é aplicado apenas se a sessão e o contato forem elegíveis, e P1 é enfileirada.

O envio Evolution registra pares de identidade em memória e persiste somente HMAC
escopado à instância e clínica quando a resposta do provedor contém o PN exatamente
igual ao telefone canônico do paciente. O webhook usa esse par para resolver LID;
não infere nem corrige o nono dígito. Identidades ausentes, concorrentes ou
conflitantes ficam na quarentena cifrada por 24 horas, sem associar paciente nem
entrevista. PN canônico exato também pode resolver diretamente uma conversa.

Não use ACEITO com código, desafio telefônico, revisão manual ou vinculação manual
para novos eventos. As rotas de operação desses mecanismos foram removidas; as
migrações e linhas históricas permanecem intactas para auditoria. A migration 0029
permite `reply_code=NULL` em convites novos e não altera os códigos antigos.

> As seções anteriores registram procedimentos históricos de releases anteriores;
> elas não são instruções operacionais atuais quando conflitam com esta seção.

### I7.1 atualizado — identidade confirmada pelo lookup da Evolution

Antes de enviar um convite, o worker consulta `POST /chat/whatsappNumbers/{instance}`
com o telefone canônico internacional e exige uma única resposta `exists=true`,
com `number` normalizado exatamente igual ao consultado e um JID PN/LID válido.
Uma representação PN curta do WhatsApp pode ter dígitos diferentes do telefone
administrativo; o vínculo só é aceito porque a mesma resposta atual da Evolution
associa explicitamente aquele JID ao número consultado. O Django persiste somente
o digest HMAC dessa identidade, limitado à instância, clínica e paciente. Não
adicione/remova o nono dígito localmente, não use semelhança como identidade e não
guarde o PN em claro.

O webhook usa esse vínculo exato para resolver respostas. Eventos autenticados
anteriores que ficaram em quarentena podem ser reaplicados pelo serviço interno
`resolve_existing_invite_identity(invite_id, client)`: ele consulta a Evolution,
persiste HMACs separados do JID e do telefone consultado, e só reapresenta eventos
pendentes, não expirados, de `CONFIRMO` cujo digest HMAC corresponda ao JID
retornado. A prova do telefone permite complementar um vínculo histórico sem
reescrever sua proveniência anterior; o digest, a data da consulta e o vínculo
continuam escopados à instância/clínica/paciente. O evento percorre novamente o
webhook/inbox e o worker normais; a função não altera estado de entrevista
diretamente. Conflitos e convites simultâneos permanecem sem associação. A
migration 0031 adiciona os dois campos de prova sem reescrever registros; faça
backup, confira o plano e aplique-a antes de atualizar web e worker. Não atualize
Evolution nem envie convite novo para reprocessar um evento preservado.

Se `sendText` responder com PN alternativo, o código da branch só considera o
recibo aceito pelo provedor quando o JID da resposta coincide exatamente com um
vínculo já confirmado pelo lookup para o mesmo telefone canônico e escopo. A
resposta não é chamada de entrega/leitura; sem essa prova permanece `uncertain` e
não há retry automático. Isso evita transformar diferença de dígitos em regra de
identidade.

#### Release I7.1 com recibos PN vinculados

Após CI aprovada no run
[50358160875](https://github.com/Gabriel-J-Oliveira/projeto_pre_consulta/actions/runs/50358160875),
o commit `a9918b4f04ccf1200b9e0bf4b11ae871bc7ff02e` foi publicado no release
isolado `/opt/preconsulta/releases/i71-a9918b4`, imagem
`preconsulta-e2-app:i71-a9918b4` (`sha256:4ef3ff00ead029e0adc1a92ce47015e43f42dc83faad48c637fadb1b48a29fa9`).
A migration 0031 já estava aplicada, sem alteração de schema nesta atualização.
Somente `web` e `worker` foram recriados com `--no-deps`; Evolution,
PostgreSQL, Redis, worker documental, sessão, webhook e volumes conservaram os
mesmos containers. Pós-deploy: `manage.py check` sem alertas,
`makemigrations --check --dry-run` sem mudanças, Celery `pong` e
`/accounts/login/` HTTP 200. A validação não enviou mensagens. O outbound P1 já
incerto segue sem retry e sem confirmação de entrega; a nova regra só reconhece
resposta PN quando coincide com a prova exata de lookup já persistida no escopo
do paciente/clínica/instância.
### I7.2C.1 — ciclo de vida de agendamento e WhatsApp

Antes de publicar esta alteração, aplique a migration `0032`, confira o estado
com `showmigrations` e execute `check`/`makemigrations --check`. Ela adiciona a
opção `expired` ao estado da quarentena e não reescreve eventos existentes. Faça
backup PostgreSQL conforme o procedimento operacional antes da migração.
Publique uma imagem versionada e recrie somente `web` e `worker` (`--no-deps`);
preserve Evolution, PostgreSQL, Redis, worker documental, pareamento, webhook e
volumes.

O cancelamento de uma consulta desativa convites, encerra entrevistas ativas
pelo E3, grava a revogação do gate de IA, cancela mensagens ainda pendentes e
mantém recibos enviados/incertos. Se existir envio externo em andamento, a
transação não altera o agendamento: atualize o acompanhamento, aguarde a
classificação do worker e repita o cancelamento. Novos convites para consultas
canceladas são rejeitados; duas rotas ativas com a mesma identidade/instância
são impedidas antes do despacho.

Eventos autenticados sem rota única ficam cifrados em quarentena por até 24
horas. O worker reavalia eventos marcados como rota ambígua depois que o conflito
desaparece. Ao atingir o TTL, a limpeza zera `encrypted_payload` e marca eventos
pendentes como `expired`, preservando a linha e os FKs de auditoria. Não apague
eventos nem remova constraints para contornar a proteção de auditoria.

## 31. Gateway conversacional I7.2C.2 — configuração de transporte

O gateway não exige dependência Python ou configuração permanente específica da
Groq. `PRECONSULTA_CONVERSATIONAL_AI_PROVIDER` seleciona `ollama`,
`openai_compatible` (Chat Completions) ou `openai_responses` (API oficial OpenAI
Responses). O modelo e a chave ficam em `PRECONSULTA_AI_MODEL` e
`PRECONSULTA_AI_API_KEY`; o endpoint é `PRECONSULTA_AI_BASE_URL`. Em
`openai_responses`, o endpoint oficial `https://api.openai.com/v1` é o padrão se
a variável não estiver definida. Credenciais devem permanecer no segredo/override
privado do worker e nunca em `.env` versionado, logs ou fixtures.

As capacidades do modelo são configuráveis fora do contrato clínico:
`PRECONSULTA_AI_RESPONSE_FORMAT` (`json_schema` por padrão ou `json_object`),
`PRECONSULTA_AI_REASONING_EFFORT`, `PRECONSULTA_AI_TEMPERATURE` e
`PRECONSULTA_AI_MAX_OUTPUT_TOKENS`. O adaptador envia apenas os parâmetros
configurados e normaliza respostas/refusals/erros para o contrato comum; Python
continua validando JSON, campos, evidências e segurança. O Chat Completions
compatível e a Responses API têm envelopes separados, sem diferenças no E3.

A política de dados externos, homologação, gate individual, identidade validada
e aprovação fictícia existentes permanecem obrigatórios. Não habilite OpenAI
antes de configurar o endpoint/modelo/chave, aprovar explicitamente o envio da
classe de dados autorizada e executar uma entrevista sintética completa pelo
pipeline. Nenhuma chamada ou chave OpenAI está configurada neste incremento.

Indisponibilidade do provedor mantém o evento autenticado no inbox com backoff
limitado e ordenação por entrevista; não aciona o E5 para fingir que o paciente
não foi entendido. E5 continua sendo o caminho normal quando o gateway está
desligado. Não altere migrações nem reinicie Evolution para configurar IA; após
aprovação, publique somente os serviços Django/Celery que contêm o gateway e
confirme flags e gate antes do teste.

### Release homologada — `i72c2-af526f3` (21/12/2026)

O commit `af526f3a62abe4ce4a603c80e0ce6c197f5d1529` passou na CI PostgreSQL/Redis
(run `50796426586`) e foi construído como `preconsulta-e2-app:i72c2-af526f3` em
`/opt/preconsulta/releases/i72c2-af526f3`. A migration `0033` adiciona apenas
`semantic_attempts` e `semantic_retry_at` a `PilotWhatsAppIncoming`; foi aplicada
após backup PostgreSQL validado em
`/var/backups/preconsulta/pre-i72c2-af526f3.dump` (root-only, modo 0600).

Foram recriados somente `web` e `worker` com `--no-deps`. Django `check`,
`makemigrations --check --dry-run`, login HTTP 200 e Celery `pong` passaram.
Web/worker, PostgreSQL, Redis, worker documental e Evolution estão saudáveis;
Evolution respondeu `open`. As contagens de 4 usuários, 11 pacientes, 21
consultas, 10 entrevistas e 2 documentos não mudaram. A configuração Groq já
existente no worker foi mantida; a chave não foi exibida nem copiada.

Uma única entrevista sintética foi tentada em banco de teste isolado, pelo
pipeline de webhook/inbox/E3 e com transporte Evolution simulado. A Groq retornou
429 duas vezes (`Retry-After` de 30 e 60 segundos); não houve interpretação
aceita e o caso não passou de P1. A base de teste foi destruída pelo runner.
Nenhuma mensagem foi enviada. Não considerar a condução conversacional validada
até uma entrevista sintética completa passar quando a quota estiver disponível.

## 32. Fundação multimodal I8A

I8A acrescenta a migração aditiva `0034_pilotconversationmedia...`, com origem
privada por evento inbound autenticado e tentativas/resultados de processamento.
Ela não faz backfill nem altera mensagens, entrevistas, documentos E7, consentimento
ou sessões. Verifique `migrate --plan` antes da primeira implantação e mantenha o
volume `documents` existente; nunca use `down -v`, limpe arquivos ou recicle o
banco para publicar esta alteração.

O armazenamento comum está em `PILOT_DOCUMENT_ROOT` e permanece privado. E7 e a
fundação de mídia usam o mesmo diretório, referência opaca e escrita exclusiva
com modo restrito; não é necessário volume, container ou dependência adicional.
O processamento de PDF/imagem usa o `document-worker` e a fila `pilot_documents`
existentes. O worker agenda `pilot.media.drain` a cada cinco segundos quando o
root privado está configurado. A ordem é pelo ID do evento inbound dentro de uma
sessão e a tentativa possui lease/retry limitado.

Áudio está preparado pelo contrato `transcription.v1`, sem credencial ou adapter
de provedor configurado nesta entrega. Sem transcriber injetado/configurado, o
job não é marcado como sucesso nem como incompreensão do paciente; permanece
pendente. `document.v1` continua sendo a saída de extração E7. A interpretação
de mídia continua usando o port `ai.v1` existente; nenhum gateway paralelo ou
modelo local foi adicionado.

A função `conversation_media.receive_media` é interna e exige um
`PilotWhatsAppIncoming` já autenticado/associado a convite aceito, evento P0 de
aceite e sessão ativa. I8A ainda não liga essa função ao download de anexos da
Evolution nem materializa transcrição/OCR no E3; não anunciar suporte ao paciente
até a próxima integração do transporte e do consumidor ordenado E3. Resultados
e bytes originais são legíveis apenas pelo serviço com autorização médica E3;
recepção não recebe conteúdo clínico.

## 33. I8B — áudio WhatsApp e transcrição assíncrona

Não há serviço ou volume Docker novo. O worker `pilot.media.drain`, já roteado
na fila `pilot_documents`, baixa `audioMessage` da Evolution e usa o armazenamento
privado `PILOT_DOCUMENT_ROOT`. O adapter Evolution usa
`/chat/getBase64FromMediaMessage/{instance}` e envia o `WebMessageInfo` original
do webhook (não apenas a chave da mensagem), cifrado no registro de mídia antes
da chamada. O envelope cifrado é apagado após download ou por TTL de 24 horas;
ele não é incluído em `channel.v1`, na interface nem nos logs. A resposta
codificada fica limitada a 15 MiB e o arquivo decodificado a
10 MiB. O formato nativo OGG/Opus é validado pela assinatura `OggS` e pelo
marcador `OpusHead`; bytes de áudio não ficam no PostgreSQL.

A migração aditiva `0035_pilotconversationmedia_failure_code_and_more` amplia
estados de download, registra código de falha e tamanho declarado de 64 bits.
Ela não remove nem altera conteúdo legado. Confirme `migrate --plan` antes de
aplicar; mantenha a release anterior para rollback de código, preservando o
schema aditivo e o volume privado.

Transcrição externa fica desligada por padrão. Para homologar explicitamente,
configure no ambiente privado da release; o Compose injeta essas variáveis no
`worker` e no `document-worker`, que executa `pilot.media.drain`:

```text
PRECONSULTA_TRANSCRIPTION_ENABLED=true
PRECONSULTA_TRANSCRIPTION_ALLOW_EXTERNAL_DATA=true
PRECONSULTA_TRANSCRIPTION_PROVIDER=groq
PRECONSULTA_TRANSCRIPTION_BASE_URL=https://api.groq.com/openai/v1
PRECONSULTA_TRANSCRIPTION_MODEL=whisper-large-v3-turbo
PRECONSULTA_TRANSCRIPTION_API_KEY=<secret operacional>
```

A chave pode reutilizar a credencial Groq já configurada para inferência textual,
sem duplicá-la no Git. Mantenha o arquivo de ambiente com permissões restritas.
No overlay E4, o `document-worker` recebe acesso à rede privada `channel`,
`PILOT_WA_INSTANCE`, `PILOT_WA_ENABLED` e `PILOT_WA_API_KEY` para obter mídia da
Evolution. Ele não recebe o segredo de autenticação do webhook. Também recebe
as mesmas configurações de provider e gate da IA do worker principal, sem
alterar as autorizações por sessão. A configuração de mídia valida somente os
dados necessários a essa chamada; o `web` continua responsável por validar o
segredo do webhook.
A atualização isolada usa `infra/e2/compose-i8e-media-worker.yaml`, passando
`I8E_MEDIA_WORKER_IMAGE` e `I8E_MEDIA_BUILD_CONTEXT` ao Compose. Se mudar somente
o consumidor multimodal, atualize `document-worker`; quando mudar o recebimento
do webhook ou a tarefa scheduler, atualize somente `web`, `worker` e
`document-worker`. Nunca inclua Evolution, PostgreSQL ou Redis nesse `up`.
A habilitação também exige gate externo ativo para a sessão; sem ele, o arquivo
permanece preservado e a tentativa registra `external_data_not_authorized`.
Falhas transitórias recebem retry limitado; áudio incompreensível e falhas finais
permanecem registradas sem virar resposta.
O resultado `transcription.v1` fica privado e ligado à versão original; não entra
na conversa, memória ou E3 até a I8D.

#### Verificação de áudio da sessão 13 e configuração do worker (29/12/2026)

O worker documental precisa receber o `WebMessageInfo` completo, original e
cifrado por até 24 horas para que a Evolution consiga baixar a mídia pelo
endpoint autenticado. O envio de apenas `message.key.id` não é suficiente. Se a
instância não persistiu mensagens e esse envelope não está mais disponível, a
mídia antiga fica irrecuperável: preserve a entrada e a trilha de tentativas,
registre `provider_message_unavailable` e libere a barreira de ordenação sem
criar transcrição.

Em homologação, a configuração não secreta de interpretação do
`document-worker` deve coincidir com o worker principal (`openai_compatible`,
base Groq, modelo homologado, `PRECONSULTA_DEPLOYMENT_ENV=homologation`, gates
externos habilitados). Chave, operador, contatos aprovados e IDs elegíveis não
devem ser copiados para arquivos versionados ou logs: os valores privados vêm
do overlay Compose protegido da release. O worker de mídia ainda verifica o
gate externo por sessão antes de cada chamada. Valide a configuração efetiva
no container sem imprimir chave, lista de contatos ou identificadores.

Se uma mídia de releases antigas não tiver o objeto original cifrado e a
Evolution não tiver uma cópia persistida, o worker registra
`provider_message_unavailable`, preserva o inbox/tentativas e libera a barreira
para mensagens posteriores. Esse resultado não inventa uma transcrição nem
reenvia a mensagem.

## 34. I8C — imagens e PDFs pelo WhatsApp

O webhook `messages.upsert` aceita mensagem `imageMessage` e `documentMessage` autenticada e associada a uma entrevista aceita. `channel.v1` persiste a entrada antes de baixar os bytes da Evolution pelo ID da mensagem. Legenda, nome sanitizado, MIME, tamanho e metadados de dimensão/páginas recebidos são preservados; os valores declarados pelo canal não substituem validação de conteúdo. Apenas JPEG/PNG/WebP e PDF de até 10 MiB seguem para o armazenamento privado I8A/E7. O arquivo é validado por assinatura, MIME e hash e permanece privado.

O worker `document-worker`, na fila já existente `pilot_documents`, executa `document_extraction`/E7 e registra `document.v1` com extração página a página; PDFs digitalizados passam por OCR. Arquivo original e resultado são artefatos versionados separados. Não há migration ou container novo. A barreira por sessão mantém ordenação entre texto, áudio, imagens e PDFs; falha terminal libera a sequência e preserva o motivo sanitizado. Cancelamento preserva evento e arquivo, impedindo aplicação posterior. Recepção não ganha acesso a conteúdo clínico.

A preparação OpenAI multimodal está no adapter `OpenAIResponsesProvider`: uma futura chamada `ai.v1` pode resolver fontes de imagem/PDF apenas para a consulta correspondente e enviá-las como `input_image`/`input_file`. I8C ainda não integra extração/transcrição à memória ou E3 (I8D), não realiza chamadas externas e não liga feature flags. Sem segredo, banco ou migration nova.

Verificações do código: `manage.py check`, `makemigrations --check --dry-run`, testes focalizados de I8B/I8C/E7/contratos/gateway, e `preconsultas` completa. Não declarar homologação até confirmar rede/SSH e publicar uma imagem isolada após CI aprovada.

#### PostgreSQL worker claim para mídia I8 (31/12/2026)

`PilotConversationMedia` deve ser reivindicada em uma transação explícita antes
de usar `select_for_update`. O worker Celery roda em autocommit, ao contrário de
`django.test.TestCase`, que envolve cada teste em transação e pode ocultar esse
erro. A regressão deve usar `TransactionTestCase` e percorrer download,
transcrição controlada e finalização. Se a mídia ficar `queued` sem tentativa
de transcrição, verifique o erro de claim do worker sem consultar ou registrar
o conteúdo do áudio.

Em 31/12/2026, o claim foi corrigido com `@transaction.atomic` e publicado na
imagem `preconsulta-e2-app:i8e-media-27c2443`, atualizando apenas o
`document-worker`. O áudio preservado da sessão 13 completou
`download → transcribe.v1 (Groq) → multimodal_evidence → E3`, avançando P2→P3.
O worker deve usar esse fluxo e a transação local do claim; não executar
`select_for_update` manualmente em autocommit.

## 35. I9.1 — pipeline semântico durável (02/01/2027)

A CI PostgreSQL 17/Redis da PR #48 (run `53332158246`) aprovou o commit
`d4f3dfa1f006ecf301887508990e22342e9eeb40`. O release isolado foi extraído em
`/opt/preconsulta/releases/i91-d4f3dfa`; a imagem
`preconsulta-e2-app:i91-d4f3dfa` tem digest
`sha256:d2d7df83709c045d508cd78eb23accae8e4b35aef7e2e02649a74fa087a93768`.
Antes da publicação, o plano mostrou somente `0037_durable_semantic_pipeline`.
Um dump PostgreSQL root-only em
`/var/backups/preconsulta/pre-i91-d4f3dfa.dump` foi validado com `pg_restore
--list`; a migração foi aplicada sem operação destrutiva.

Foram atualizados somente `web`, `worker` e `document-worker` com `--no-deps`.
PostgreSQL, Redis, Evolution, banco Evolution, volumes e checkout
`/opt/preconsulta` não foram recriados nem alterados. Os três containers da
aplicação estão saudáveis na imagem versionada; `manage.py check`, o estado das
migrations, Celery `pong` e `pilot_whatsapp status` (`open`) passaram. A rota
Aurora respondeu redirect para autenticação (`302`).

A mídia já persistida e transcrita da entrevista elegível foi reconciliada pelo
pipeline sem novo download ou transcrição. Houve uma tentativa semântica, a
evidência entrou em `multimodal_interpretation`, e o E3 avançou P1→P2. A outbox
da P2 ficou `accepted` pelo Evolution; isso não comprova entrega nem leitura.
O worker estava autorizado pela política da sessão. O provedor usado foi o
adapter OpenAI-compatible configurado para `api.groq.com`, com o modelo
operacional `qwen/qwen3.8-27b`; latência auditada de 685 ms. Isso não é validação
da API oficial OpenAI. Nenhum convite ou áudio foi solicitado novamente.

Validação local no commit: 634 testes aprovados e 26 ignorados em SQLite
isolado; 58 testes focados I9.1/I8B/I8D/E9; `check`, drift de migrations e
`git diff --check` aprovados. A suíte CI PostgreSQL 17/Redis passou antes da
publicação.

### I9.2 — Fila documental independente

O `document-worker` usa `pilot_documents` com concorrência limitada a quatro. O poller `pilot.media.drain` reconcilia trabalho semântico durável e despacha claims independentes; cada `pilot.media.drain_once` mantém as transações e leases do pipeline I9.1. Não aumente a concorrência do worker principal nem execute processos de polling paralelos fora do Celery.

Imagens e PDFs podem baixar, executar E7 e passar pelo gateway sem bloquear respostas posteriores. Texto e áudio continuam serializados por ordem da mensagem. A confirmação ao paciente significa apenas recebimento do arquivo; OCR/interpretação são estados separados. E3 aceita P8 durante o processamento, mas só cria P9 depois que os documentos e trabalhos semânticos da sessão chegam a estado terminal.

Após reiniciar apenas o `document-worker`, leases vencidos são reconciliados no poll seguinte. Para validar sessão sem reenviar arquivos, consulte inbox, `PilotConversationMedia`, tentativas, `PilotSemanticWork` e outbox; não altere estados diretamente. A versão deve passar `manage.py check`, saúde do Celery e teste isolado de quatro anexos antes da atualização controlada do worker.

A PR #49, commit `d3f7e2d4ebfd25d267b179d6ecb1207c3b413f14`, passou na CI PostgreSQL 17/Redis, run `53358278931`, e foi publicada em release isolado `/opt/preconsulta/releases/i92-d3f7e2d-release` com imagem `preconsulta-e2-app:i92-d3f7e2d`. Somente `worker` e `document-worker` foram atualizados; ambos iniciaram healthy, Django `check`, `migrate --check` e Celery `ping` passaram. Nenhuma migration foi necessária. A conexão SSH/LAN caiu durante a verificação da sessão 14 e da outbox após o reinício; a retomada da entrevista ainda precisa de confirmação operacional quando o acesso voltar.
