# Arquitetura

Aprovada em 02/12/2026 a partir do diagnóstico técnico (Fases 1–4).

## Visão geral

```
Frontend web (React + TS)  ->  API FastAPI (/api/v1 legado, /api/v2 plataforma)
                                   |            |              |
                              PostgreSQL     Redis+Celery    Armazenamento (blobs)
                                                 |
                       Worker de render (FFmpeg) · Worker de IA (CPU) · Worker GPU (opcional)
                                                 |
                                       AI Provider Manager (adaptadores)
```

Princípios:

1. **A API não processa mídia.** Ela grava um `job` e enfileira; workers fazem o trabalho e reportam progresso no banco.
2. **Edição não destrutiva.** Arquivos originais são blobs imutáveis endereçados por SHA-256. Projetos guardam só referências e pontos de corte.
3. **Projetos versionados.** Cada salvamento é uma revisão imutável (`project_revisions`), base do histórico e do desfazer.
4. **IA por adaptadores.** Funcionalidades pedem ao registro "um provedor configurado com a capacidade X"; trocar ElevenLabs por Kokoro é configuração.
5. **Reaproveitar antes de reescrever.** Os motores do MoneyPrinterTurbo (`app/services`) são chamados pelos adaptadores, não duplicados.

## Pacotes

| Pacote | Responsabilidade |
| --- | --- |
| `trium.settings` | Configuração por variáveis de ambiente `TRIUM_*` |
| `trium.db` | Modelos SQLAlchemy 2 e migrações Alembic |
| `trium.storage` | Armazenamento de blobs com deduplicação (local hoje, S3 depois) |
| `trium.media` | Validação/metadados via FFprobe e importação para a biblioteca |
| `trium.jobs` | App Celery, ciclo de vida dos jobs, tarefas |
| `trium.providers` | AI Provider Manager e adaptadores |
| `trium.project_format` | Formato do documento de projeto (timeline) |
| `trium.api` | Rotas `/api/v2` |
| `app.*` | Motor herdado do MoneyPrinterTurbo |

## Módulos do produto → onde vivem

| # | Módulo | Onde |
| --- | --- | --- |
| 1 | Interface e UX | `web/` |
| 2 | Projetos | `projects`, `project_revisions`, `trium.project_format` |
| 3 | Biblioteca de mídias | `media_assets`, `blobs`, `trium.media.library` |
| 4 | Editor de vídeo | `web/` + formato de projeto |
| 5 | Editor de artes | `web/` (projetos `kind=design`) |
| 6 | Motor de IA | `trium.providers` |
| 7 | Áudio | adaptadores TTS + `app.services.voice` |
| 8 | Vídeo | `trium.media`, `app.services.video_project` |
| 9 | Templates | tabela `templates` |
| 10 | Render e exportação | `exports` + worker de render (Fase 8) |
| 11 | Tarefas | `jobs` + Celery |
| 12 | Histórico | `operation_log` + revisões |
| 13 | Integrações externas | Fase 13 |
| 14 | Configuração e segurança | `trium.settings`, [SECURITY.md](SECURITY.md) |

## Decisões registradas

| Data | Decisão | Motivo |
| --- | --- | --- |
| 02/12/2026 | Manter Python/FastAPI do MoneyPrinterTurbo | Ecossistema de IA de mídia é Python; código testado (287 arquivos de teste) |
| 02/12/2026 | Código novo em `trium/`, separado de `app/` | Permite incorporar correções do projeto original |
| 02/12/2026 | PostgreSQL + Alembic | Biblioteca, busca, vínculos e multiusuário exigem banco relacional |
| 02/12/2026 | Celery + Redis | Redis já era suportado; Celery dá filas, re-entrega e workers separados |
| 02/12/2026 | Celery 5.5 (não a 5.7) | Celery/kombu 5.7 recusam redis-py < 6.1 e o backend herdado fixa redis-py 5.2.0 |
| 02/12/2026 | Blobs por SHA-256, imutáveis | Deduplicação e preservação dos originais |
| 02/12/2026 | Sem Remotion | Licença não é open source; pago acima de 3 pessoas |
