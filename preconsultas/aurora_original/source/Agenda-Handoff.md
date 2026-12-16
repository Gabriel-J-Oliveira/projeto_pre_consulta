# Agenda clínica Aurora | Handoff

Abra site/recepcao.html#agenda. O mesmo HTML contém a Central. Use a navegação do cabeçalho para preservar os registros em memória. Recarregar restaura os exemplos. A referência de hoje é 14/12/2026 às 09h10.

## Produto

O quadro diário compara inícios de atendimento por profissional. Cada cartão traz a duração, a unidade e a situação operacional. A cor de fundo identifica o profissional. A marca lateral, o texto e o painel contextual distinguem as pendências. A linha não representa ocupação contínua. O botão num intervalo sem início registrado é um atalho de criação, sem promessa de vaga.

O título do mês aceita uma data direta. As setas avançam uma semana em Dia e um mês em Mês. O calendário mensal agrega quantidades filtradas. A busca em outras datas inclui cancelamentos, mostra oito resultados por página e respeita unidade e médico. A Central volta ao dia de demonstração. O painel expõe apenas a situação de documentos e consentimento. Observações devem conter apenas informações operacionais.

## Cenários de avaliação

- 14/12/2026 às 09h há três profissionais em Jardins. Às 09h15 há dois inícios com Pedro e uma consulta anterior em curso. Clique no nome do médico para isolar sua coluna.
- Confirme o recebimento do documento de Lucas Nunes na agenda e abra Central para conferir a atualização.
- 15/12 tem 54 consultas. Alterne o modo compacto. Em 16/12 crie um horário, edite a data para 22/06/2027 e localize o registro. Após cancelar, consulte a busca global.
- Na busca em outras datas procure Marina Alves em 08/04/2025. Os atalhos Explorar removem os filtros.
- Em telas estreitas, deslize o quadro horizontalmente. Selecione um atendimento para abrir os detalhes.

## Integração futura

O contexto do projeto informa cadastro manual parcial de pré-consulta, vínculos médico–clínica e autorização da recepção por clínica. O protótipo é independente. Não houve validação de rotas ou modelos implantados nesta etapa. Os vínculos fictícios são derivados dos exemplos da Central. Não representam a matriz real.

A criação, edição, mudança de profissional e horário, cancelamento, busca, contatos e atualizações são simulações. A duração inicial de 30 minutos é editável. Coincidências de paciente ou médico com interseção temporal no mesmo dia geram aviso demonstrativo. Não há bloqueio de agenda real, cálculo de disponibilidade, tratamento de virada de dia ou decisão sobre o efeito de reagendar uma entrevista já iniciada.

Antes de integrar, mapear os campos de consulta existentes. Separar estado administrativo da consulta e etapa de pré-consulta. Revalidar vínculo, clínica autorizada e paciente no servidor em cada escrita. Tratar mudanças de clínica como decisão específica de autorização. Não transferir conteúdo protegido automaticamente. Definir política de cancelamento, remarcação, prazos, disponibilidade e conflitos com a equipe.

Propor consultas por intervalo semiaberto no fuso da unidade, índices por clínica, profissional e início, contagem mensal agregada e pesquisa paginada por início e identificador. O protótipo indexa os exemplos em memória por dia. Em produção, buscar apenas o intervalo visível e paginar no servidor. Para grande densidade, virtualizar linhas e carregar detalhes sob demanda.

Prever controle de versão, transação, auditoria de autor e data, idempotência e política de conflito concorrente. Projetar respostas exclusivas da recepção sem corpo de documentos, entrevistas ou resumos. Validar isolamento entre clínicas, datas limítrofes, alterações simultâneas, cancelamento e coerência da fila com a agenda. Não disparar comunicações como efeito implícito de uma alteração de horário.

## Manutenção

Edite agenda.js, agenda.css e recepcao.template. Execute py reception.py na pasta do protótipo para incorporar o tema compartilhado e gerar o HTML independente.
