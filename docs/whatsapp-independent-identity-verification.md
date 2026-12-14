# Verificação independente de identidade WhatsApp (piloto)

Este procedimento atende eventos autenticados que ficaram na quarentena porque a Evolution não entregou um PN canônico nem um vínculo PN/LID verificável. Ele não altera telefones, não infere dígitos, não usa o código do convite como única prova e não muda estado de entrevista diretamente.

## Pré-requisitos

- O evento original ainda está pendente dentro da retenção de 24 horas.
- Existe um convite para o mesmo paciente e clínica; o código do evento precisa corresponder a esse convite.
- O operador está autenticado como recepção vinculada à clínica.
- O telefone canônico já cadastrado pode ser contatado por uma ligação independente.
- A ligação gera um registro externo que possa ser revisado. A aplicação guarda somente a referência do registro e seu SHA-256, nunca áudio ou telefone.

## Fluxo

1. Um operador autenticado inicia `POST /pilot/whatsapp/identity-proof/` com `{ "event": <id-da-quarentena>, "patient": <id-do-paciente>, "clinic": <id-da-clinica> }` e o token CSRF da sessão.
2. A resposta fornece um código de oito dígitos válido por dez minutos. O operador liga para o número canônico já cadastrado, lê o código e pede que a pessoa o repita. Durante a mesma ligação, confirma que ela enviou a resposta WhatsApp preservada no evento.
3. O primeiro operador conclui `POST /pilot/whatsapp/identity-proof/<proof>/complete/` com o código repetido, a referência do registro da chamada e o SHA-256 do artefato revisável. Isso apenas coloca a prova em `awaiting_review`; ainda não cria vínculo nem reprocessa.
4. Um segundo operador de recepção, vinculado à mesma clínica e diferente de quem solicitou e confirmou a ligação, consulta `GET /pilot/whatsapp/identity-proof/<proof>/`, confere o artefato pela referência/digest e conclui `POST /pilot/whatsapp/identity-proof/<proof>/review/` com o mesmo SHA-256. Só então a transação cria o vínculo PN→paciente limitado à instância e clínica, marca o evento original como reprocessado e grava a mensagem no inbox idempotente.
5. O worker Celery aplica o aceite e prepara P1 pelo fluxo existente; a API apenas confirma que o replay foi enfileirado. O segundo operador confirma o resultado pela Central/Aurora. Se houver falha de transporte, a outbox permanece como fonte do resultado; não reenvie o convite nem crie outra sessão.

As rotas são `POST`, exigem login, autorização de recepção na clínica e CSRF padrão do Django. O revisor precisa ser outra pessoa autorizada na mesma clínica. O desafio é armazenado somente como HMAC. A quarentena permanece cifrada e a chave de identidade é armazenada como HMAC. A unicidade por `(instância, clínica, identidade)` impede associação conflitante nesse escopo.

## Limites operacionais

- Não registre em ticket ou log números, PN/JID, código do convite, código de voz, texto de mensagem ou áudio.
- O identificador externo e o hash precisam apontar para evidência que um segundo responsável consiga conferir fora do sistema; não use um valor inventado nem apenas marque “verificado”.
- Uma resposta recebida depois do prazo de quarentena não pode ser reconstruída; não peça novo ACEITO automaticamente.
- O processamento continua assíncrono. O reprocessamento do evento não força estado clínico: somente o inbox e o worker executam o contrato de consentimento e a transição P0→P1.
