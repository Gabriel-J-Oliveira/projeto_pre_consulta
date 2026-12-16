# Aurora · Gestão de Pacientes

## Entrega
A entrada continua sendo site/recepcao.html. Pacientes fica no cabeçalho e o nome no painel de acompanhamento abre o perfil. O diretório mantém pesquisa, seleção, unidade e filtro ao alternar de área. O filtro por unidade restringe a lista a quem tem consulta nessa unidade. O perfil mostra o histórico das unidades acessíveis. Pacientes sem consultas aparecem em Todas as clínicas. O relógio da demonstração está em 14/12/2026 às 09h10. Tudo é fictício e mantido em memória na aba. Recarregar descarta as mudanças.

Para reconstruir a Tela 05, executar py diretorio.py na pasta Lume-E9. A base preservada fica em site/recepcao-tela04.html. Os acréscimos estão em diretorio.js, diretorio.css e diretorio.py. O comando py central.py recompõe a base e chama o gerador. A geração por substituição de trechos é específica do protótipo. A integração deve usar componentes e serviços do projeto.

## Roteiro de avaliação
- Marina Alves tem consultas anteriores e futuras. Abra uma delas e volte em Pacientes. Compare as datas e a pesquisa.
- Cecília Torres e Enzo Ramos exemplificam cadastros sem consulta. Registre um contato ou agende a primeira consulta.
- Rafael Martins tem dois cadastros coincidentes. Compare os históricos sem juntar os registros. Ao criar ou editar, nome completo e telefone normalizados exigem escolha explícita quando ambos coincidem. Telefone isolado não identifica a pessoa.
- Edite um cadastro e consulte a fila. O protótipo propaga nome e telefone por identificador local, sem alterar eventos anteriores. Use Reiniciar demonstração para restaurar os exemplos.

## Fronteira da autorização
O modelo atual não possui vínculo direto Patient–Clinic. Segundo o contexto do projeto, existem pacientes, consultas, profissionais, clínicas, vínculos da recepção e cadastro operacional com comparação de nome e telefone. O fluxo atual pode inferir visibilidade a partir de consultas autorizadas. Isso não resolve a autorização de um cadastro sem consultas. Não houve auditoria de endpoints do Django nesta entrega.

O protótipo simula uma recepção com acesso a Jardins e Moema. Inclui cadastros locais sem consulta apenas para demonstrar a experiência. A marca local registeredHere e os filtros da interface não constituem autorização. Não usar o criador do cadastro como prova de acesso em produção.

Antes da integração, decidir se a identidade do paciente é compartilhada ou própria de cada clínica. É necessário modelar uma associação explícita de paciente e clínica, ou outro mecanismo equivalente aprovado, com escopo de leitura, edição e auditoria. Definir a unidade de origem no cadastro independente, inclusive quando o usuário atua em várias unidades. Definir como vincular registros legados, tratar revogações e evitar que uma edição global altere dados de outra clínica sem autorização.

## Serviços a implementar ou confirmar
- Diretório paginado por nome e telefone normalizados, perfil administrativo e histórico passado, futuro e cancelado. Limitar resultados, contagens e candidatos a duplicidade no servidor antes da resposta. Revalidar acesso em cada leitura e escrita. Usar chaves estáveis.
- Criação independente com vínculo na mesma transação. Edição com versão, prevenção de concorrência e auditoria. Sem mesclagem automática. A edição local não altera o vínculo da consulta. Definir política de atualização de contatos e preservação de dados históricos.
- Contato administrativo com categoria permitida, retorno combinado, autor e horário do servidor. Separar contato de paciente e de consulta. Definir unidade de cada registro e deduplicar a projeção. O protótipo não dispara lembretes nem agenda retornos automaticamente.
- Reutilizar a seleção explícita do paciente no agendamento, revalidando vínculo, profissional e clínica. Carregar horários por intervalo. Não inferir disponibilidade nem iniciar convite ao salvar.
- Restringir o histórico a dados administrativos e estados operacionais. Excluir mensagens, conteúdo documental, OCR, relatos, respostas e revisão médica. Não compartilhar o objeto clínico com o frontend da recepção.

## Verificações antes de produção
Validar isolamento entre unidades inclusive em pesquisa, contagens e URLs diretas. Cobrir pacientes sem consulta, registros coincidentes, edição concorrente, mudança de telefone, cancelamentos, paginação, autorização revogada, retorno à busca e navegação por teclado.
