# Motor de vídeo

## Hoje

- **Validação e metadados:** `trium/media/probe.py` roda FFprobe (só protocolo `file`, tempo limite de 60 s) e classifica o arquivo como vídeo, imagem ou áudio, com duração, resolução, FPS e presença de áudio. Arquivo que o FFprobe não decodifica é rejeitado.
- **Importação:** `trium/media/library.py` guarda o arquivo como blob imutável, cria o asset e um job `media.probe`, executado pelo worker Celery.
- **Herdado do MoneyPrinterTurbo:** `app/services/video.py` (render com MoviePy) e `app/services/video_project.py` (projetos por cena com revisões e re-render só do que mudou, via FFmpeg).

## Editor (Fase 7)

- Tela `web/src/editor/`: mídia à esquerda, prévia no centro, propriedades à direita e linha do tempo embaixo.
- Faixas: Vídeo, Sobreposição, Áudio e Legendas. As faixas podem ser ocultadas, silenciadas e bloqueadas.
- Operações puras em `editor/document.ts`, testadas: adicionar, mover entre faixas, aparar pelas bordas, dividir, excluir, velocidade e transição fade. As operações nunca deixam itens sobrepostos e respeitam o tamanho do arquivo original.
- Ímã nas bordas dos itens e no cursor, desfazer/refazer com até 200 passos (arrastar um controle conta como um passo) e atalhos de teclado: espaço, S, Delete, Ctrl+Z e setas.
- Salvamento automático 1,5 s depois da última edição. Cada salvamento vira uma revisão; uma edição feita em outra aba gera aviso de conflito em vez de sobrescrever.
- Prévia: elementos `<video>`, `<img>` e `<audio>` do navegador, sincronizados por um relógio único.
  - Escolhemos isso em vez de Konva + WebCodecs, que estavam no plano, porque cobre cortes, camadas, texto e transições sem dependência nova.
  - WebCodecs volta à mesa se for preciso precisão de quadro na prévia.
  - Volume acima de 100% só vale na exportação, porque o navegador limita.

## Exportação (Fase 8)

- `trium/render/graph.py` transforma o documento num `filter_complex` do FFmpeg. As regras de layout são as mesmas da prévia:
  - as faixas são camadas na ordem do documento;
  - na escala 1, a mídia cabe inteira na tela;
  - posição, rotação, opacidade, brilho, contraste e saturação são aplicados;
  - o fade escurece até a cor de fundo.
- Textos são desenhados em PNG com Pillow e a fonte Inter (OFL), com quebra de linha, fundo e alinhamento iguais aos da prévia.
- O job `render.export` roda na fila `render` e reporta progresso. O MP4 final (H.264 + AAC, `faststart`) entra na Biblioteca como origem `export`, com miniatura.
- Qualidades: Alta (CRF 18), Padrão (CRF 21) e Leve (CRF 26, lado maior até 1280 px).
- Transições `crossfade`, `slide_*` e `zoom` existem no formato, mas a exportação recusa essas transições com mensagem clara até serem implementadas. O editor oferece só fade.

## Automação (Fases 9–10)

- **Remover silêncios** (`removeSilences` em `editor/document.ts`): usa os silêncios da análise dentro do trecho do item,
  deixa 0,15 s de respiro, descarta sobras menores que 0,3 s, divide o item e puxa os itens seguintes da faixa. Uma única ação de desfazer.
- **Reels automáticos** (`trium/automation.py`): escolhe os melhores trechos, cria um projeto 9:16 por trecho com o vídeo
  em escala "cobrir" (sem barras) e, se houver transcrição, legendas na faixa de legendas a 72% da altura. Cada Reel é um projeto normal, editável e exportável.
- **Legendas** viram itens de texto comuns; SRT/VTT saem da mesma faixa.

## Editor de artes (Fase 11)

- Documento próprio (`trium/design_format.py` e `web/src/design/document.ts`): tela em pixels, camadas de imagem, texto e forma desenhadas em ordem, cada uma com caixa (x, y, largura, altura), rotação em torno do centro e opacidade.
- Um único desenhista em Canvas 2D (`web/src/design/render.ts`) faz a prévia e o arquivo exportado, então o PNG/JPG sai igual à tela.
- As fontes vêm empacotadas com o app (`@fontsource`, licença OFL); o editor espera todas carregarem antes de desenhar ou exportar.
- Ajustes de cor das fotos usam `ctx.filter`, que o Safari ainda não aplica no canvas; nesse navegador a foto sai sem o ajuste.

## Planejado

1. Proxies de baixa resolução gerados na importação, para o preview no navegador.
4. Presets de exportação (Reels, Stories, Feed, WhatsApp Status, YouTube, Shorts, TikTok).

FFmpeg roda sempre como processo separado; o produto não linka bibliotecas GPL.
