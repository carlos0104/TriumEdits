# Roadmap

Cada bloco termina num portão: um teste de ponta a ponta que precisa passar antes do próximo.

| Bloco | Fases | Entregas | Portão | Estado |
| --- | --- | --- | --- | --- |
| 1 | 1–4 | Auditoria, pesquisa, arquitetura, prioridades | Arquitetura validada | Concluído (02/12/2026) |
| 2 | 5–6 | Estrutura, banco, filas, armazenamento; autenticação, Dashboard e Biblioteca | Enviar um vídeo, vê-lo na biblioteca e reabrir o projeto salvo | Concluído |
| 3 | 7–8 | Timeline multifaixa, cortes, textos, desfazer/refazer, preview, render FFmpeg em worker | Exportar MP4 montado na timeline sem travar a API | Concluído (teste de ponta a ponta) |
| 4 | 9–10 | Cenas, silêncios, melhores momentos, Reels 9:16, legendas por palavra, SRT/VTT, Estúdio de Voz | Gerar 3 Reels legendados a partir de um vídeo longo | Concluído (legendas dependem do modelo Whisper no servidor) |
| 5 | 11–15 | Editor de artes, criador automático, exportação, APIs oficiais das redes, mobile, testes finais | — | Fase 11 concluída |

## Fase 5 — Estrutura e banco (concluída)

- [x] Backend do MoneyPrinterTurbo importado em `backend/`
- [x] Pacote `trium` com configuração por ambiente
- [x] PostgreSQL: 14 tabelas e migração inicial testada
- [x] Armazenamento com deduplicação
- [x] Celery + Redis com job real (`media.probe`)
- [x] AI Provider Manager com adaptadores de TTS
- [x] Formato do documento de projeto
- [x] API `/api/v2/health` e `/api/v2/providers`
- [x] docker-compose, CI e documentação
- [x] Esqueleto do frontend

## Fase 6 — Login, Dashboard e Biblioteca (em revisão)

- [x] Login com sessão em cookie, CSRF, limite de tentativas e CLI de contas
- [x] Biblioteca: envio com progresso e arrastar-e-soltar, deduplicação, miniaturas, prévia com busca no vídeo, pastas, tags, busca, filtros, exclusão segura
- [x] Projetos: criar (9:16, 1:1, 4:5, 16:9), reabrir, renomear, excluir, histórico de versões, salvamento com detecção de conflito
- [x] Dashboard com números reais e tarefas em andamento
- [x] Layout desktop (barra lateral) e celular (navegação inferior)
- [x] Portão: enviar vídeo, vê-lo na biblioteca e reabrir o projeto salvo — passou no teste de ponta a ponta no navegador

## Fases 7–8 — Editor e exportação (concluídas)

- [x] Linha do tempo multifaixa: arrastar, aparar, dividir, excluir, ímã e zoom
- [x] Textos com cor, fundo, tamanho, alinhamento e posição
- [x] Posição, escala, rotação, opacidade, brilho, contraste, saturação, velocidade e volume
- [x] Transição fade
- [x] Desfazer/refazer e salvamento automático com detecção de conflito
- [x] Prévia sincronizada no navegador
- [x] Exportação MP4 em segundo plano com progresso; o resultado vai para a Biblioteca
- [ ] Proxies de baixa resolução para a prévia de vídeos pesados
- [ ] Transições crossfade, slide e zoom

## Fases 9–10 — Automação, legendas e voz (concluídas)

- [x] Análise com FFmpeg: silêncios, cortes de cena e energia do áudio (cache por arquivo)
- [x] "Remover silêncios" no editor: divide o item e puxa o resto da faixa, com desfazer
- [x] Melhores momentos por energia e cortes; Reels 9:16 automáticos (1 a 10, de 5 a 90 s) como projetos editáveis
- [x] Transcrição com faster-whisper (CPU, tempo por palavra) e "Gerar legendas" no editor
- [x] Exportação de legendas em SRT e VTT
- [x] Estúdio de Voz: ElevenLabs, Kokoro e Edge TTS, histórico e uso do mês; a narração vai para a Biblioteca
- [ ] Enquadramento automático do rosto no 9:16 (hoje centraliza)
- [ ] Silero VAD para separar fala de ruído (hoje usa limiar de volume)

## Fase 11 — Editor de artes (concluída)

- [x] Projetos do tipo "arte": post quadrado, retrato 4:5, story 9:16, capa do YouTube, banner 16:9, folheto A4 ou tamanho livre
- [x] Camadas de texto, formas (retângulo e círculo) e fotos da Biblioteca
- [x] Mover, redimensionar e girar na tela, com guias de centro e bordas; setas do teclado; alinhar; ordem das camadas; travar e ocultar
- [x] 8 fontes livres (OFL) embutidas, cor, fundo, sombra, entrelinha, espaçamento, maiúsculas
- [x] Fotos com encaixe, cantos arredondados, espelhar, brilho, contraste e saturação
- [x] Modelos iniciais (Promoção, Frase, Capa com foto) só com formas e textos de exemplo
- [x] Desfazer/refazer, salvamento automático com versões e detecção de conflito
- [x] Exportar PNG ou JPG (até 3× o tamanho), baixar ou salvar na Biblioteca
- [ ] Remoção de fundo de fotos (rembg, roda em CPU; requer baixar o modelo no servidor)

## Fase 12 — Criador automático (concluída)

- [x] Descrever o vídeo e a IA de texto escreve título, narração e cenas (ou a pessoa escreve o próprio roteiro)
- [x] Escolha automática de fotos e vídeos da Biblioteca por cena (palavras-chave, nomes e tags)
- [x] Revisão antes de montar: editar narração, título na tela e visual de cada cena; reordenar, incluir e remover cenas
- [x] Narração com a voz escolhida; o tempo das cenas acompanha a narração
- [x] Títulos, legendas (pela transcrição ou com tempo aproximado), música de fundo e transições fade
- [x] Resultado é um projeto editável, exportável como qualquer outro
- [ ] Gerar imagens com IA quando não houver material (exige GPU ou serviço pago)

## Fase 13 — Exportação e integrações (concluída)

- [x] MP4 (H.264 + AAC) e WebM (VP9 + Opus); PNG/JPG nas artes; SRT/VTT nas legendas
- [x] Presets: Reels, Stories, Feed, WhatsApp Status, YouTube, Shorts e TikTok, só os que cabem na proporção do projeto
- [x] Ajuste de resolução, FPS, qualidade, bitrate e áudio, com prévia dos números finais e tamanho estimado
- [x] Botão "Compartilhar" (folha de compartilhamento do celular) e download
- [x] Estudo das APIs oficiais das redes (ver INTEGRATIONS.md)
- [ ] Publicação direta pelas APIs: exige conta profissional, app aprovado por cada rede e servidor com endereço público

## Fase 14 — Celular e responsividade (concluída)

- [x] Todas as telas conferidas em celular (iPhone 13, 390 px) e tablet deitado, sem rolagem lateral
- [x] Editor de vídeo no celular: barra compacta com o botão Exportar sempre visível; prévia, linha do tempo, ajustes e biblioteca empilhados
- [x] Linha do tempo por toque: deslizar rola; tocar seleciona; arrastar o item selecionado move; alças maiores para aparar
- [x] Área segura do iPhone (barra inferior e janelas) e cor do navegador
- [x] Editor de artes e criador já preparados para celular nas Fases 11 e 12

## Fase 15 — Testes, correções e acabamento (concluída)

- [x] Legendas animadas estilo Reels: palavra falada em destaque, uma palavra por vez ou surgir com impacto, com contorno; iguais na prévia e no vídeo exportado
- [x] App web no Docker Compose (nginx servindo o app e repassando a API no mesmo endereço)
- [x] Imagens Docker com espelhos oficiais (antes usavam espelhos da China por padrão)
- [x] Guia de instalação passo a passo (INSTALL.md)
- [x] Suíte completa de testes da plataforma e do frontend

## Identidade visual (concluída)

- [x] Cores da Trium e a logo oficial (arquivos em `web/public/brand`, recortados do original com fundo transparente)

## Pendências

- Definir a licença do código próprio.
- Substituir fontes proprietárias herdadas (ver SECURITY.md).
- Confirmar o plano ElevenLabs da chave da equipe.
