# Changelog

## [Não lançado] — Identidade visual

### Alterado
- Tema azul da Trium (marinho #000F39, azul #2264FC, azul-claro #74B0FC) no lugar do roxo.
- Logo oficial (marca e "TriumEdits") recortada do arquivo original, sem redesenho, na barra lateral, no topo do celular e na tela de entrada.
- Ícone do navegador, ícone da tela inicial do celular e manifesto do app.

## [Fase 15]

### Adicionado
- Legendas animadas: destacar a palavra falada (karaokê), uma palavra por vez ou surgir com impacto, com contorno e cor de destaque. As legendas automáticas já saem nesse estilo.
- Serviço `web` no Docker Compose: o app completo sobe com um comando em http://localhost:8000.
- Guia de instalação (`docs/INSTALL.md`).

### Alterado
- O build das imagens usa os espelhos oficiais do Debian e do PyPI.

## [Fase 14]

### Alterado
- Editor de vídeo no celular: barra compacta, linha do tempo por toque (tocar seleciona, arrastar move o item selecionado, alças maiores).
- Barra de navegação e janelas respeitam a área segura do iPhone.

## [Fase 13]

### Adicionado
- Exportação em WebM (VP9 + Opus) além de MP4.
- Presets por rede (Reels, Stories, Feed, WhatsApp Status, YouTube, Shorts, TikTok) e ajustes de resolução, FPS, qualidade, bitrate e áudio.
- Prévia das configurações antes de exportar (`POST /projects/{id}/exports/preview`) e `GET /export-presets`.
- Botão "Compartilhar" usando a folha de compartilhamento do celular.
- INTEGRATIONS.md com o estudo das APIs oficiais das redes.

### Corrigido
- Exportação sem áudio não deixa mais uma saída de áudio solta no FFmpeg.

## [Fase 12]

### Adicionado
- Criador automático (`/criar`): roteiro pela IA de texto ou pela pessoa, escolha de arquivos por cena, revisão, narração, títulos, legendas e música, gerando um projeto editável.
- Adaptador de LLM que reaproveita o motor do MoneyPrinterTurbo, configurável por `TRIUM_LLM_*`.

## [Fase 11]

### Adicionado
- Editor de artes: posts, stories, capas, banners e folhetos com textos, formas e fotos, guias, alinhamento, camadas, modelos iniciais e exportação PNG/JPG (download ou Biblioteca).
- 8 fontes livres embutidas no app (Inter, Montserrat, Poppins, Oswald, Bebas Neue, Playfair Display, Lora, Pacifico).
- `GET /design-presets` e projetos com `kind: "design"`.

## [Fases 9 e 10]

### Adicionado
- Análise de vídeo com FFmpeg (silêncios, cortes de cena, energia) e "Remover silêncios" no editor.
- Reels automáticos: escolhe os melhores trechos e cria projetos 9:16 editáveis, com legendas quando há transcrição.
- Transcrição local com faster-whisper e "Gerar legendas" no editor; exportação SRT e VTT.
- Estúdio de Voz (ElevenLabs, Kokoro, Edge TTS) com histórico e uso do mês.
- Migração `0003`: análise e transcrição guardadas em `media_assets`.

## [Fases 7 e 8]

### Adicionado
- Editor de vídeo: linha do tempo com faixas de vídeo, sobreposição, áudio e legendas.
  - Arrastar, aparar, dividir e excluir itens, com ímã e zoom.
  - Textos; posição, escala, rotação, opacidade e cor de cada item; velocidade e volume.
  - Transição fade; desfazer/refazer; atalhos de teclado.
  - Prévia sincronizada e salvamento automático com detecção de conflito.
- Exportação MP4 (H.264/AAC) em segundo plano, em três qualidades, com progresso. O vídeo exportado entra na Biblioteca.
- `?download=1` para baixar arquivos.
- Imagem Docker inclui as fontes Inter e DejaVu para os textos exportados.

## [Fase 6]

### Adicionado
- Login com e-mail e senha (scrypt), sessão em cookie HttpOnly, proteção CSRF, limite de 5 tentativas em 15 minutos e CLI para criar contas, trocar senha e desativar usuários.
- API da biblioteca: envio com deduplicação, listagem com busca e filtros, pastas aninhadas, tags, prévia com `Range`, miniaturas JPEG, reprocessamento e exclusão segura (bloqueada se um projeto usa o arquivo).
- API de projetos com revisões imutáveis, detecção de conflito ao salvar e histórico de operações; API de tarefas e do Dashboard.
- Migração `0002`: tabela `user_sessions` e miniatura em `media_assets`.
- Frontend: telas de login, Dashboard, Biblioteca e Projetos, com layout para desktop e celular.

### Corrigido
- Proxy do Vite passava o host da API e a proteção de `Origin` herdada bloqueava o login no navegador.

## [Fase 5]

### Adicionado
- Pacote `backend/trium/` com a camada da plataforma, separado do código herdado.
- Banco PostgreSQL com 14 tabelas (usuários, blobs, biblioteca, pastas, tags, projetos, revisões, templates, jobs, exportações, histórico, gerações de voz, consumo de provedores) e migração Alembic `0001`.
- Armazenamento de arquivos por SHA-256: o mesmo arquivo é guardado uma vez; originais ficam somente leitura.
- Validação e leitura de metadados de mídia com FFprobe.
- Fila Celery + Redis; primeiro job real: `media.probe` (valida o upload e preenche duração, resolução, FPS e áudio).
- AI Provider Manager com adaptadores de voz ElevenLabs, Kokoro e Edge, reaproveitando o motor existente.
- Formato do documento de projeto (timeline) com validação.
- Rotas `GET /api/v2/health` e `GET /api/v2/providers`.
- `docker-compose.yml` (db, redis, api, worker, kokoro opcional), CI e documentação em `docs/`.
- Esqueleto do frontend em `web/`.

### Herdado
- Backend do MoneyPrinterTurbo (MIT, upstream `7248b48`) importado em `backend/`.
