# Handoff — integração funcional Aurora

## Escopo

A branch `feature/aurora-functional-integration` deriva de E9 (`eb6c86e`). Esta
entrega conecta as experiências de recepção aprovadas a consultas JSON do Django.
Na implementação original, a migração não foi aplicada ao PostgreSQL compartilhado;
a homologação autorizada posterior está registrada no ROADMAP e no guia de deploy.
A Central `/recepcao/` é a
entrada Aurora única; a URL antiga `/recepcao/pre-consultas/` permanece como rota
de compatibilidade para a suíte e integrações E3–E9 existentes, sem link na nova
navegação.

## Limite administrativo e clínico

- Toda página e endpoint Aurora exigem sessão autenticada e perfil de recepção com
  clínicas. A consulta é novamente filtrada/validada no servidor em cada ação.
- A migração `0016_consultation_appointment_status_and_more`, dependente de `0015`,
  cria a relação administrativa `PatientClinic` e a tabela `ReceptionActivity`.
  Relações paciente-clínica são preenchidas a partir das consultas existentes.
  Isso dá escopo a cadastros sem atendimento e preserva as consultas/entrevistas/
  documentos existentes; não concede acesso médico nem substitui `Doctor.clinics`
  ou `ReceptionProfile.clinics`.
- `Consultation.appointment_status` registra agenda cancelada separadamente de
  `Consultation.status` e `InterviewSession.state`. Duração é armazenada em
  `duration_minutes`, com padrão 30 minutos. Nenhuma ação administrativa promove
  estado clínico ou estado de entrevista.
- O resumo recebido pela recepção contém somente nome/telefone, médico, clínica,
  horário, rótulo operacional, progresso percentual, estado documental genérico e
  histórico allowlist. Não serializa fontes, respostas, mensagens, textos de
  eventos, OCR, anexos, publicação ou revisão médica. `ready` aparece como “Em
  acompanhamento”, sem sinalizar publicação clínica.
- A busca de duplicidades compara nome completo (NFKC, espaços compactados e
  casefold) e telefone (dígitos). Só consulta pacientes em clínicas acessíveis.
  A escolha de reutilizar/criar separado é obrigatória se houver correspondência;
  telefone sozinho não reutiliza e não existe mesclagem nem unicidade de telefone.
- O histórico é append-only em `ReceptionActivity`; tipos e payloads são
  limitados a data/horário e resultado de contato, sem notas clínicas. Eventos
  legados/WhatsApp são traduzidos para rótulos conhecidos, sem `detail`.

## Serviços e rotas

Serviços de domínio em `preconsultas.aurora_services` implementam escopo de
clínicas, normalização, duplicidades, projeção segura, cadastro, agendamento,
reagendamento, cancelamento e contato. `transaction.atomic` envolve criação de
paciente/consulta/eventos; locks de clínica, paciente e médico serializam busca de
duplicados e checagem de disponibilidade. A sobreposição é rejeitada no servidor.

O app `preconsultas` mantém as URLs e views da recepção. `/recepcao/api/` fornece
referências, consultas por período, pacientes, detalhes, candidatos de duplicidade,
salvamento, cancelamento e contatos. Mutations aceitam apenas POST com CSRF. A
Central atualiza os dados a cada 15 segundos quando a página está visível.

O convite reutiliza `start_from_consultation`/E9 para uma Consultation existente.
Salvar paciente ou agendamento não cria InterviewSession e não enfileira mensagens.
No painel operacional, o telefone registrado é mostrado em uma confirmação; só
após “Confirmar e enviar convite” a interface envia o POST com `confirm_send=true`
ao endpoint E9 já existente. Respostas de status E9 permanecem sanitizadas e não
iniciam P1–P9 automaticamente.

## Experiência integrada

CSS original Aurora do protótipo aprovado, incluindo tipografia embutida, tokens,
estados e motion, é servido como asset estático. A camada de dados usa a mesma
identidade para Central/Fila, Agenda semanal, cadastro independente, prevenção de
duplicidades, perfil administrativo/timeline e acompanhamento compacto. As telas
permanecem na mesma página e retêm filtros/navegação. O Diretório não exibe o
conteúdo clínico. Seleções e ações usam botões/controles nativos, nomes acessíveis,
`dialog`, foco visível e estilos responsivos/redução de movimento.

## Validação e implantação

Testes `preconsultas.test_aurora_reception` usam o banco temporário do runner
Django. A validação completa e skips por backend ficam registrados no ROADMAP.
Para implantações regulares em PostgreSQL, aplicar 0016 após a cadeia PR #16 → #17
estar integrada e a revisão/aprovação do PR Aurora concluída. Uma homologação
controlada anterior exige autorização explícita e segue o procedimento registrado
em `docs/deploy.md`. Atualizar `web` conforme o Compose do ambiente; não executar
`load_demo`, `flush` ou testes contra a base compartilhada. A migração é aditiva e
backfilla vínculos paciente-clínica; executar backup operacional conforme o runbook
vigente antes da atualização.

## Próximas decisões técnicas

- Uma política de reagendamento para consultas com entrevista E9 ativa: a tela
  mantém `InterviewSession` intacta e o serviço não a reescreve.
- Consulta com agenda cancelada não pode iniciar um novo convite E9. Essa
  verificação ocorre no serviço de domínio, considerando o campo de agenda e o
  estado legado cancelado. Uma entrevista já ativa não é interrompida nem tem
  seu estado alterado pelo cancelamento administrativo. Uma transição explícita
  para interromper entrevistas continua pendente de decisão da equipe.
- Vínculo paciente-clínica é administrativo e foi escolhido porque o modelo
  anterior não o tinha; a migração infere vínculos históricos das consultas. A
  equipe deve confirmar a semântica de pacientes compartilhados entre unidades
  antes de ampliar acesso a outras áreas.
- Horários não têm política de feriados, fuso por unidade ou bloqueios de agenda;
  apenas intervalos sobrepostos para mesmo médico/paciente são rejeitados.

## Workspace médico Aurora — I3

`/medico/atendimentos/<slug>/` apresenta a consulta clínica ao médico vinculado,
sem substituir a Central da Recepção. O painel médico encaminha consultas com
entrevista para esse workspace; a tela existente continua disponível para casos
legados sem `InterviewSession`. Nenhum model novo ou migração foi necessário.

A view usa a projeção read-only de `preconsultas.medical_workspace` e a consulta
é novamente escopada por médico/clínica no servidor. A página mostra o estado e
progresso da entrevista, motivo, respostas estruturadas, texto original em
timeline cronológica, fontes, documentos/OCR e histórico de publicação/correção
E8. Os campos estruturados são identificados como organizados a partir do relato;
o texto literal continua marcado como relato. Lacunas só são exibidas para
respostas parciais, e contradições são apresentadas para conferência humana. A
entrevista incompleta é sempre preliminar; completar P9 não cria nem publica
automaticamente um candidato E8.

Sem aceite P0 registrado, respostas, timeline e documentos permanecem ocultos.
O download de anexo chama novamente o serviço E7, que revalida escopo e acesso.
O endpoint `/medico/atendimentos/<slug>/estado/` devolve somente revisão,
estado, progresso e marcador de atualização, com `Cache-Control: no-store,
private`; o navegador o consulta a cada 15 segundos e recarrega a página quando
há nova versão. A origem semântica I2 só aparece em proveniência quando presente
nos eventos. A flag de IA permanece desativada e não é requisito da interface.

O preview navegável usa dados inteiramente fictícios em SQLite temporário e não
modifica a base compartilhada. A release compartilhada ainda depende de SSH
restabelecido, CI PostgreSQL 17 aprovada, revisão e procedimento operacional de
release; não aplicar migrações nem substituir containers com esta branch antes
dessas etapas.

## Telefones e recuperação de convite — 13/12/2026

O campo reutilizável da Aurora mostra seletor de DDI (Brasil `+55` inicialmente),
máscara de celular BR e estado de validação. Novo paciente, edição e criação de
paciente dentro do agendamento enviam o número com DDI explícito; a persistência
e a Evolution usam dígitos E.164. `phonenumbers` é a fonte de validação do
servidor. Registros legados são comparados por identidade canônica sem alteração
em massa.

O atendimento com convite `uncertain` expõe ação única de recuperação. A rota
`POST /recepcao/consultas/<id>/pre-consulta/whatsapp/recuperar/` exige sessão,
CSRF e `{"confirm_send":true}`. O destinatário é obtido do cadastro autorizado,
não do payload; o serviço reutiliza convite/sessão e recusa segunda recuperação,
clínica incompatível, consulta cancelada ou entrevista já avançada. Nenhuma tela
operacional expõe conteúdo clínico. O botão apenas aparece para convite incerto
e precisa de confirmação explícita, pois autorizará uma chamada real ao worker.

A tabela `PilotWhatsAppDeliveryAttempt` registra metadados sanitizados de tentativas
de convite e mensagens E9. O backfill da migração 0017 marca as tentativas
anteriores como `legacy_unclassified`; o status HTTP histórico descartado pela
versão anterior não pode ser recuperado. Ver [deploy](../deploy.md) para a
operação e [ROADMAP](ROADMAP.md) para o resultado do ensaio/deploy.
