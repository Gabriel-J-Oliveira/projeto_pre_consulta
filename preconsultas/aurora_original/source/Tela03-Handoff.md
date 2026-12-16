# Aurora · Tela 03

## Artefato
Execute py novo.py na pasta Lume-E9. O gerador usa recepcao.template, agenda.js, agenda.css, novo.js, novo.css e o tema compartilhado. A saída site/agendamentos.html é independente. A versão anterior continua em site/recepcao.html. As duas páginas não compartilham dados. A nova experiência mantém estado em memória entre Central e Agenda. Recarregar descarta as alterações.

## Roteiro
- Abra a Central e escolha Novo agendamento. Pesquise por nome ou telefone. Enter escolhe o primeiro resultado. Trocar mantém os dados do atendimento.
- Em Novo paciente, use Marina Alves e (11) 90000-0010. Reutilize o cadastro indicado ou marque explicitamente a criação de outro. Nome e telefone normalizados devem coincidir. Telefone isolado não basta.
- Compare 14/12/2026 às 09h com Helena Costa em Jardins e 16/12/2026. Toque num horário ocupado para sugerir o fim desse atendimento. Outras sobreposições continuam sinalizadas. Um espaço sem compromisso não representa vaga garantida.
- Na Agenda, clique numa célula sem início registrado. Confira data, hora, médico e unidade antes de confirmar. Mude o profissional ou a unidade. As opções seguem apenas os vínculos deduzidos dos dados de demonstração.
- Alterne o indicador de conexão do WhatsApp. Salve mesmo indisponível. Escolha preparar ou adiar o convite. O registro criado permite preparar depois e simular o envio separadamente. Após o envio, use os controles de cenário fictício no fim do painel para simular resposta e aceite.
- Hoje é 14/12/2026. Outros dias aparecem em Outras datas na Central e no dia correspondente na Agenda. Use a mesma aba. Confirme que um segundo clique durante o salvamento não cria outro registro.

## Contrato de integração proposto
O contexto fornecido descreve paciente, clínica, profissional, vínculo, consulta, identificação de candidatos e autorização da recepção no Django. Não houve verificação de uma versão implantada. Reaproveitar os serviços existentes após conferir suas assinaturas e requisitos.

Busca paginada deve aplicar as clínicas autorizadas antes de retornar candidatos. Expor apenas nome, contato e identificador opaco. Revalidar no servidor todos os vínculos e o direito de reutilização do paciente. Para duplicidade, registrar a escolha explícita entre paciente existente e cadastro novo. Usar identificadores estáveis, nunca nome como identidade. A lista em memória representa apenas cadastros fictícios visíveis à recepção de demonstração.

Na confirmação, enviar a escolha do paciente, clínica, profissional, data e hora no fuso da unidade e chave de idempotência. Validar permissões e disponibilidade novamente dentro da transação de paciente e consulta. Retornar conflito em caso de concorrência conforme política futura. Atualizar fila, contadores e agenda a partir do registro persistido. O bloqueio do botão no protótipo cobre apenas a interação local.

Tipo, duração, política de sobreposição, horário de funcionamento, reagendamento, preparação de convite e recuperação de rascunho entre sessões exigem validação de produto e suporte no servidor. A duração inicial é 30 minutos. Não há agendamento atravessando a meia-noite neste protótipo.

Separar criação da consulta e envio. Preparação não implica despacho. O envio real exigirá ação explícita, autorização, conexão disponível, idempotência e rastreio. Resposta e consentimento virão de eventos autenticados, nunca de ações da recepção. Remover os comandos de simulação na integração. Não incluir documentos, relatos ou resumos clínicos nas respostas da recepção.
