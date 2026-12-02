# Motor de vídeo

## Hoje

- **Validação e metadados:** `trium/media/probe.py` roda FFprobe (só protocolo `file`, tempo limite de 60 s) e classifica o arquivo como vídeo, imagem ou áudio, com duração, resolução, FPS e presença de áudio. Arquivo que o FFprobe não decodifica é rejeitado.
- **Importação:** `trium/media/library.py` guarda o arquivo como blob imutável, cria o asset e um job `media.probe`, executado pelo worker Celery.
- **Herdado do MoneyPrinterTurbo:** `app/services/video.py` (render com MoviePy) e `app/services/video_project.py` (projetos por cena com revisões e re-render só do que mudou, via FFmpeg).

## Planejado (Fases 7–8)

1. Proxies de baixa resolução gerados na importação, para o preview no navegador.
2. Preview no navegador com Konva + Mediabunny/WebCodecs, lendo o documento de projeto.
3. Render final no worker `render`: o documento de projeto vira um grafo de filtros do FFmpeg (cortes, velocidade, volume, transformações, textos, transições), evoluindo o `video_project.py`.
4. Presets de exportação (Reels, Stories, Feed, WhatsApp Status, YouTube, Shorts, TikTok).

FFmpeg roda sempre como processo separado; o produto não linka bibliotecas GPL.
