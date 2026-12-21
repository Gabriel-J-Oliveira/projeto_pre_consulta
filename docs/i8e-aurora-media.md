# I8E — originais privados no workspace médico

A interface lê os eventos multimodal_evidence da sessão autorizada, as entradas media_pending e media_failed e os downloads E7 existentes. O salto do resumo requer coincidência única do instante da evidência e do texto original. Sem correspondência única, o campo exibe sua própria fonte. A lista de anexos leva ao mesmo player ou documento da conversa.

## Contrato pendente no Django

Fornecer original_url em event.channel_incoming.private_media, por exemplo uma propriedade resolvida com reverse para GET /medico/entrevistas/<session_id>/midias/<media_id>/original/. Não expor blob_ref. A URL deve ser da mesma origem. Sem ela, a interface informa a indisponibilidade e mantém o texto acessível.

A rota deve revalidar usuário autenticado, médico atribuído, clínica, aceite e sessão visível a cada acesso. Reutilizar conversation_media.read_media_original(session_id, media_id, actor=request.user), que verifica o escopo e a integridade do arquivo. Retornar 404 uniforme quando indisponível ou sem acesso. Em sucesso, retornar bytes originais, MIME validado, Content-Disposition attachment com nome seguro, Cache-Control private, no-store e X-Content-Type-Options nosniff. Os controles usam Blob local, sem serviço externo. Incluir os estados das mídias na versão da atualização automática e pré-carregar as relações para evitar consultas por item. Testar sessão cruzada, cancelamento, recepção, arquivo ausente e checksum inválido.

## Demonstração

Na raiz, com dependências Django, Pillow, Playwright Python e Chrome, executar `python scripts/i8e_demo.py`. Abrir `artifacts/i8e/Aurora-I8E.html`. O script renderiza o template com dados fictícios, gera um tom WAV de oito segundos, uma foto e um PDF de duas páginas e intercepta as requisições no navegador. A transcrição é um exemplo visual independente do tom. As capturas são geradas em 1536 × 980 e 390 × 844. O teste não autentica no servidor nem comprova a rota pendente.
