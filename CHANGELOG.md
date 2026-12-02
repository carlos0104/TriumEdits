# Changelog

## [Não lançado] — Fase 5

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
