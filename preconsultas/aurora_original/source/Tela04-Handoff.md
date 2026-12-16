# Tela 04 · Acompanhamento da recepção

A versão site/acompanhamento.html deriva de site/pacientes.html. Para gerar novamente, use py operacao.py na pasta Lume-E9. Os arquivos operacao.js e operacao.css concentram a evolução. A sessão usa dados fictícios e relógio fixo de 14/12/2026 às 09h10. Recarregar restaura os exemplos.

## Roteiro visual

- Marina Alves tem entrega confirmada, sem resposta e uma ligação não atendida. Registre retorno combinado e horário. Veja Contatos no histórico. O lápis permite notas administrativas por categoria. Preparar lembrete não envia mensagem.
- Rafael Martins mostra falha. Conferir o telefone habilita uma nova tentativa simulada. Luísa Gomes tem envio incerto. Verificar o resultado simula aceite do provedor, ainda sem confirmação de entrega.
- Alex Paiva recusou. Alex Matos tem documento em processamento. Alex Duarte aguarda confirmação final. Beatriz Rocha tem documento ilegível. Ana Ribeiro está em pausa. Carolina Lima está em coleta. Sofia Andrade aguarda consentimento.
- Bruno Ferreira concluiu a entrevista e aguarda publicação. Felipe Mendes apresenta material disponibilizado e nenhuma pendência. O protótipo não atesta a realização da consulta presencial.
- Isabela Ramos está agendada sem convite. Camila Lopes tem convite preparado. Também é possível criar ambos os cenários pelo Novo agendamento.
- Em Cancelados, no fim do painel, abra o exemplo de 11/12. Cancelar um novo compromisso exige confirmação dentro do painel. O histórico fica disponível e o horário sai da fila ativa.
- Compare Central e Agenda na mesma aba. Os indicadores podem se sobrepor. Por exemplo, uma entrevista em andamento pode ter falha documental. A recusa não cancela o compromisso.

## Fronteiras para integração

O inventário abaixo se baseia no contexto do projeto. Não foi feita auditoria da versão implantada nesta etapa.

| Camada | Situação |
|---|---|
| Interface preexistente | Central, Agenda, busca, cadastro, criação e edição são experiências do protótipo. No Django, o contexto informa cadastro operacional parcial, identificação de pacientes e autorização por vínculo. |
| Domínio já descrito, sem conexão a este painel | Estados e eventos da pré-consulta, consentimento, ingestão, entrevistas, processamento documental, transporte E4 e publicação versionada E8. Confirmar os estados realmente disponíveis e os contratos de leitura antes da integração. |
| Simulação local | Todos os dados e transições deste HTML. Eventos de referência são exemplos fictícios. As ações da sessão recebem a marca Simulação. O provedor, a consulta de entrega e o processamento documental não são chamados. Não há controle de aceite, resposta, retomada ou publicação pela recepção. |
| Trabalho futuro | Projeção operacional autorizada, histórico paginado, identificação e auditoria da recepcionista, lembretes, canal autorizado, prevenção de reenvio, retorno combinado, critérios de atraso e política de cancelamento. Validar suporte no backend antes de habilitar cada comando. |

A projeção deve filtrar por clínica e perfil no servidor em cada leitura e escrita. Retornar apenas identificação operacional, contatos, horário, vínculos, estados, contagens e ações permitidas. Derivar a jornada de eventos efetivos. Ausência de evento não confirma entrega nem recusa. Distinguir envio solicitado, aceite do provedor e confirmação de entrega por tentativa. Não enviar ao navegador payloads de conversa, nomes de arquivos, OCR ou dados de revisão. Usar categorias administrativas permitidas e horários para contato em vez de texto livre.

Comandos reais precisam de revisão vigente, idempotência, autorização e trilha de autoria, data e origem. Consultar o resultado incerto antes de qualquer repetição. Persistir agendamento e consentimento separadamente. Ao receber uma atualização externa, atualizar fila, painel e agenda e preservar o contexto da seleção. Em produção, verificar isolamento entre clínicas, eventos tardios, ausência de evidência, concorrência e acessibilidade por teclado.
