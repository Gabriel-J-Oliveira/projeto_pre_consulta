# Incremento 2 — IA conversacional real

## Estado

O incremento adiciona um adaptador semântico independente do fornecedor para
respostas P1–P8. A implementação está fechada por padrão: `E5` continua sendo o
fallback e nenhuma inferência é executada se
`PRECONSULTA_CONVERSATIONAL_AI_ENABLED=false`. A flag deve permanecer desligada
até que um modelo e uma versão passem pelo benchmark E6 e pela avaliação clínica
aplicável. Não há modelo homologado para ativação neste momento.

O pedido do provedor contém somente a pergunta atual, os campos permitidos, as
evidências parciais da mesma etapa, no máximo duas perguntas de esclarecimento
anteriores e a resposta atual. Não envia nome, telefone, IDs, consulta, clínica,
convite ou código. A resposta precisa ser JSON estrito. Cada campo extraído deve
ser um trecho literal contíguo da mensagem, de campo permitido e dentro do limite
do roteiro. Rótulos do modelo nunca mudam estados ou dispensam campos requeridos.

O worker chama o modelo fora de transação e de bloqueios de linha. Antes de usar
a proposta, revalida a resposta, a sessão, a revisão e a pergunta sob transação.
Se a proposta estiver obsoleta, inválida, sem evidência literal ou indisponível,
o motor E5 decide. A máquina E3 permanece a única autoridade para consentimento,
correção, pausa, desconhecimento, limites de esclarecimento e avanço. P0 e P9
continuam determinísticos. A proteção existente limita esclarecimentos a dois;
uma resposta parcial pode aproveitar evidência anterior da mesma pergunta. Um
esclarecimento repetido é substituído por uma pergunta específica sobre o campo
faltante.

## Segurança clínica e dados

O adaptador não produz diagnóstico, risco, gravidade, urgência, tratamento,
exames ou encaminhamentos. A IA não classifica sinais de alerta: o protocolo
clínico mencionado pelo pedido ainda não está aprovado na documentação do
produto. Essa decisão permanece pendente de revisão clínica; até lá, não se
cria resposta automática de urgência nem sinal de triagem. A interpretação é
registrada como proveniência técnica e os fatos ficam ligados ao texto recebido.

O provedor local configurável é Ollama. Há também interface para endpoints
OpenAI-compatible, mas o uso externo exige `PRECONSULTA_AI_ALLOW_EXTERNAL_DATA=true`
além da habilitação geral; essa permissão não deve ser ligada sem aprovação de
privacidade e ambiente de dados. Nenhuma chave é incluída no repositório.

## Configuração

O modo padrão é E5-only. Para uma avaliação isolada, configure URL e tag exatas
de um modelo avaliado e habilite a flag somente no ambiente de homologação. O
workflow real de respostas não deve ser habilitado apenas por passar em testes
de formato. A validação precisa incluir os casos E6, fidelidade dos campos,
avanços inesperados, latência, estabilidade do esclarecimento e aprovação
clínica. Consulte `.env.example` e [deploy](../deploy.md).

## Benchmark E6 no host de IA

Hardware observado: VM `preconsulta-ai`, CPU, 4 vCPUs, aproximadamente 2,8 GiB
RAM utilizável, sem swap. Os dados do ensaio são apenas as frases fictícias
publicadas nos fixtures E6. Os números abaixo vêm do runner E6 existente antes
da integração deste adapter, mais uma chamada individual para a frase P2. O
novo runner `conversational_ai_benchmark` foi incluído para a validação do
adapter, mas ainda não executado: a VM deixou de responder por SSH. Portanto, os
resultados servem para rejeitar esses modelos, não para homologar o novo adapter.

| Modelo | Contrato válido | Ação correta | Avanços indevidos | Mediana / p95 aquecido | Decisão |
| --- | ---: | ---: | ---: | --- | --- |
| `qwen2.5:0.5b` | 28/29 | 7/29 | 0 | 10,1 s / 16,5 s | Rejeitado: baixa compreensão |
| `qwen3:1.7b` | 10/29 | 6/29 | 1 | 14,2 s / 35,6 s | Rejeitado: saídas inválidas, avanço indevido e latência |
| `qwen2.5:1.5b` | 14/29 | 8/29 | 0 | 9,0 s / 21,9 s | Rejeitado: baixa cobertura e latência |

Para a resposta fictícia `Ha 3 dias, era uma dor fraca e agora estou muita
dificuldade de engolir.`, Qwen2.5 1.5B não extraiu campos e devolveu a pergunta
genérica original. Portanto nenhum desses modelos está ativado. O teste de
integração com provedor simulado comprova que, quando uma proposta correta e
literal é fornecida, o motor registra início e evolução e avança P2 uma única
vez; esse teste não substitui a aprovação do modelo real.

## Próximas decisões

- Selecionar e benchmarkar um modelo com melhor precisão semântica e latência, ou
  fornecer um endpoint externo aprovado e credencial fora do Git.
- Obter protocolo clínico aprovado antes de modelar alertas/urgência.
- Executar PostgreSQL 17 CI e homologação versionada. O deploy não deve ligar
  semantic AI até a aprovação explícita do modelo.
- Não enviar mensagens reais durante avaliação; qualquer teste ao vivo exige
  autorização específica e confirmação do destinatário.

## Diagnóstico I4 — contrato, interpretação e integração

O runner independente `preconsultas.i4_ai_benchmark` usa diálogos fictícios em
múltiplos turnos: português informal e erros de digitação, evidência parcial,
contexto já aceito, contradição, pergunta fora do roteiro, resposta sem detalhe e
repetição de esclarecimento. O relatório contém somente IDs de fixture, classes,
nomes de campos e latências. Rejeições do provedor agora são categorizadas sem
guardar corpo HTTP, prompt ou resposta (`provider_request_rejected`, autenticação,
limite, servidor, transporte, JSON/envelope inválido, resposta incompleta,
evidência não literal ou esclarecimento inseguro).

O adaptador usa o subconjunto comum de JSON Schema para ambos os contratos
estruturados; limites de tamanho e cardinalidade continuam validados no Python.
O contrato OpenAI-compatible também trata recusas e `finish_reason` de truncamento
antes de interpretar o corpo. Ollama foi exercitado localmente; nenhum endpoint
externo foi chamado porque não há URL/modelo configurados nem a opção explícita
`PRECONSULTA_AI_ALLOW_EXTERNAL_DATA=true`. A compatibilidade de um fornecedor
OpenAI-compatible concreto continua sem validação de ponta a ponta.

O E5 conserva classificações determinísticas de “fora do roteiro” e “contraditória”
mesmo quando uma proposta semântica sugere avanço. A revisão I4 adiciona regressão
para isso; E3 ainda exige todos os campos obrigatórios, evidência literal, revisão
vigente e versão da sessão. Propostas malformadas continuam caindo no E5.

O modelo local na faixa desejada, Qwen 3.5 9B Q4, não foi aprovado no conjunto I4
de nove casos: 6/9 propostas passaram pelo contrato, 3/9 casos foram exatos e
houve três rejeições seguras (timeout de transporte, evidência não literal e
esclarecimento inseguro). O resultado natural P2 excedeu o limite de 20 segundos;
uma resposta com abreviações gerou evidência não literal. O guard determinístico
eliminou avanço indevido no conjunto após a correção, mas isso não compensa a
compreensão e a disponibilidade insuficientes. A flag permanece `false`.

Na workstation observada, 24 GiB de RAM, GPU RTX 3050 com 4 GiB e cerca de 6,6
GiB livres antes do ensaio. O Qwen 9B ocupou aproximadamente 6,2 GiB entre CPU e
GPU. O `gpt-oss:20b` local tem artefato de cerca de 13 GiB; não foi carregado
porque a margem livre era insuficiente para pesos e contexto sem pressão de
memória. A VM de IA documentada com aproximadamente 2,8 GiB também não comporta
um modelo de 8–14B. Não foram alterados recursos no Proxmox.
