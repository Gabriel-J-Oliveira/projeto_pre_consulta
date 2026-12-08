# Contratos do piloto — E1

Data: 19/11/2026. Base: 7be9a2727666604e41f1d12a9b5de69eb1436f22.
Branch local: chore/e1-pilot-contracts, na cópia isolada da E0.

Para trabalhar com a implementação E0–E7, consulte o
[handoff do piloto](HANDOFF.md). O texto abaixo registra a entrega original E1
e mantém os contratos, exemplos e validadores como referências.

## Escopo e autoridade

O solicitante aprovou o roteiro P0–P9, dois esclarecimentos por pergunta,
encerramento com documentos pendentes, estados, contratos, publicação/revisão
versionadas e o plano E0–E10. Autorizou agora apenas E1. Esta entrega especifica
DTOs e cenários, com validação offline. Não cria modelos, migrações, endpoints,
motor de sessão, fila, transporte, integração LLM, processamento real ou publicação.

Todos os exemplos são fictícios. Aceite tem escopo project_demo: não comprova
identidade do paciente nem consentimento jurídico real. IDs, versões e a presença
de um DTO válido não concedem autorização.

O ai.v1 existente permanece intocado, incluindo port, fake, harness, exemplos,
orquestrador e documentação normativa. Não há factory, fallback ou adaptação
automática entre versões. [Contrato anterior](../../ai/README.md).

## Artefatos e referência normativa

- [Catálogo de contratos](CATALOG.md): campos, semântica e limites.
- [Fluxos e decisões](FLOWS.md): estados, temporalidade e decisões do piloto.
- [Matriz de cenários](SCENARIOS.md): o que E1 verifica e o que depende de E3–E10.
- schemas/: oito documentos JSON Schema 2020-12 gerados e versionados.
- fixtures/valid.json: 33 mensagens completas, incluindo erros.
- fixtures/invalid.json: 17 mutações negativas e seus códigos esperados.
- fixtures/evaluation-cases.json: 24 casos para avaliação semântica FUTURA em E6.
- fixtures/ai-v1-baseline.json: hashes normalizados em LF dos oito arquivos preservados.
- preconsultas/pilot_contracts/: especificações e validador offline sem Django.
- preconsultas/test_pilot_contracts.py: testes executáveis dos contratos.

Os esquemas definem estrutura. As invariantes do catálogo e de validation.py
completam as regras entre campos/mensagens. Todas são cumulativas.
O validador executa somente o perfil de JSON Schema emitido por specifications.py;
não é um validador genérico de JSON Schema de terceiros. Não carrega URLs, refs
remotas ou código fornecido por mensagens. Não há dependência nova.

A validação estrutural e de referências não comprova que a derivação é correta,
que um conteúdo foi afirmado pelo paciente, ou que a síntese é clinicamente segura.

## Uso offline

Na raiz do checkout, com Python 3.14:

~~~powershell
python -B -S -m preconsultas.pilot_contracts
python -B -S -m unittest preconsultas.test_pilot_contracts -v
~~~

Os comandos não usam banco, Django, .env, rede, WhatsApp ou modelo.
Para regenerar explicitamente esquemas/fixtures após uma alteração autorizada:

~~~powershell
python -B -S -m preconsultas.pilot_contracts --export docs/contracts/pilot
~~~

O manifesto de compatibilidade ai.v1 é uma referência fixa; não é regenerado
por esse comando. A suíte Django existente também deve ser executada em banco
temporário, conforme [deploy](../../deploy.md), nunca no banco preservado.

Use validate para uma mensagem; use validate_pair OBRIGATORIAMENTE para consumir
uma resposta de IA/extrator/envio em relação à requisição armazenada. A primeira
função, isoladamente, não conhece fontes ou pergunta da requisição de IA.
loads rejeita chaves JSON duplicadas e valores não finitos. Decodificar antes
com parser permissivo perderia a evidência de uma chave duplicada.

## Limite da conclusão E1

Passar nestes testes não significa que transições, concorrência PostgreSQL,
autorização HTTP, downloads, entrega WhatsApp ou revisão clínica estejam implementados.
Esses cenários estão explicitamente atribuídos às etapas posteriores.
