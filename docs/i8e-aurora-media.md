# I8E — mídia no workspace médico

A linha do tempo deriva eventos multimodais da sessão autorizada. Áudio mostra player, duração, posição, velocidade e transcrição expansível. Imagens mostram miniatura e zoom. PDFs abrem no visualizador integrado. A lista Anexos leva ao mesmo item da conversa. O salto de evidência aponta para a mensagem ou origem correspondente. Processamento pendente e falha aparecem no histórico sem criar conteúdo clínico.

## Acesso aos originais

GET `/medico/entrevistas/<session_id>/midias/<media_id>/original/` usa o serviço existente `conversation_media.read_media_original` em cada requisição. O serviço verifica autenticação do médico designado, clínica, aceite, sessão, associação do anexo e integridade do arquivo. A rota responde `404` para conteúdo fora do escopo ou indisponível. A resposta usa `private, no-store`, `nosniff` e nome de download sanitizado. Não expõe `blob_ref`. Não exige migração.

Os eventos e estados de mídia entram na projeção da linha do tempo e na versão consultada pelo polling do workspace. A Aurora acessa o endpoint na mesma origem, cria um Blob local para reprodução/visualização e revoga a URL ao fechar o modal.

## Demonstração

Na raiz, com Django, Pillow, Playwright Python e Chrome, executar `python scripts/i8e_demo.py`. Abrir `artifacts/i8e/Aurora-I8E.html`. Gera um WAV sintético, uma foto e PDF de duas páginas, com capturas desktop e mobile. O texto de transcrição é fictício e não foi derivado do áudio tonal.
