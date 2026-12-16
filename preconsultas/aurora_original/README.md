# Protótipos Aurora originais

Estas cópias foram recuperadas de
`C:\Users\gabri\.codex\visualizations\2026\09\14\01a0a069-353a-7723-a546-fde993717de6\Lume-E9`.
Os arquivos em `site/` são as páginas originais autocontidas; CSS, JavaScript,
fontes WOFF2, SVGs e ilustrações estão incorporados no HTML. Os arquivos em
`source/` preservam os geradores, fontes e handoffs usados para produzir as
versões finais. Nenhum protótipo original foi editado.

## Páginas incluídas

- `site/recepcao.html`: Central da Recepção com navegação para Agenda, Pacientes,
  cadastro e acompanhamento.
- `site/agendamentos.html`: experiência autônoma de agendamento.
- `site/pacientes.html`: diretório e perfil administrativo.
- `site/acompanhamento.html`: acompanhamento operacional expandido.
- `site/index.html`: agenda médica original.
- `site/aurora.html`: workspace clínico com agenda lateral e revisão simulada.

O portal Django serve essas páginas por uma allowlist e sem processamento de
template. O hash da cópia é coberto por teste para impedir alterações acidentais.

## Limites da demonstração

As ações e os registros dos protótipos são locais à aba e fictícios. Os exemplos
não são gravados no PostgreSQL e não chamam Evolution, Groq, Celery nem APIs do
Django. A única exceção é o cartão separado “Entrevista real”, que consulta uma
projeção de leitura já existente, limitada ao médico autorizado para a consulta
explicitamente configurada. Abrir ou atualizar a tela não envia mensagem.

Os links de convite copiados por algumas telas são domínios `lume.example` de
demonstração, nunca convites reais.
