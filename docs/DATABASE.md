# Banco de dados

PostgreSQL 16. Modelos em `backend/trium/db/models.py`, migrações em `backend/trium/db/migrations/versions/`.

```sh
cd backend
uv run alembic upgrade head                       # aplicar
uv run alembic revision --autogenerate -m "..."   # nova migração após mudar os modelos
uv run alembic check                              # falha se modelos e migrações divergem
```

O teste `test/trium/test_migrations.py` garante que modelos e migrações batem e que o `downgrade` remove tudo.

## Tabelas

| Tabela | Para quê | Regras importantes |
| --- | --- | --- |
| `users` | Contas | E-mail único sem diferenciar maiúsculas; `password_hash` em scrypt; contas criadas pela CLI (`python -m trium.cli`) |
| `user_sessions` | Sessões de login (migração `0002`) | Guarda só o SHA-256 do token do cookie; expira em 30 dias; apagada no logout ou troca de senha |
| `blobs` | Bytes armazenados, chave = SHA-256 | Imutáveis; um arquivo idêntico é guardado uma vez para todos |
| `media_assets` | Item da biblioteca de um usuário | Um asset vivo por (usuário, blob): reenviar o mesmo arquivo reaproveita o existente; exclusão é lógica (`deleted_at`); `thumbnail_sha256` aponta a miniatura JPEG gerada pelo job (migração `0002`) |
| `media_folders` | Pastas da biblioteca | Nome único por pasta-pai, inclusive na raiz (`NULLS NOT DISTINCT`) |
| `tags`, `media_asset_tags` | Tags | Nome único por usuário |
| `projects` | Projetos de vídeo ou arte | `current_revision_id` aponta a revisão vigente |
| `project_revisions` | Snapshot imutável do documento do projeto (JSONB) | Numeração única por projeto, começando em 1 |
| `project_assets` | Quais mídias cada projeto usa | Impede apagar mídia em uso (`RESTRICT`) |
| `templates` | Modelos de vídeo/arte | `owner_id` nulo = modelo da plataforma |
| `jobs` | Trabalhos em segundo plano | `progress` entre 0 e 1; estados `queued → running → succeeded/failed/cancelled` |
| `exports` | Exportações de um projeto | Ligadas à revisão exportada e ao job |
| `operation_log` | Histórico de operações | Quem fez o quê em qual projeto |
| `voice_generations` | Histórico do Estúdio de Voz | Provedor, voz, texto e áudio gerado |
| `provider_usage` | Consumo por provedor | Base para cotas e alertas (ex.: créditos ElevenLabs) |

## Documento de projeto

`trium/project_format.py` define o JSON salvo em `project_revisions.document` (versão de esquema 1):
tela (proporção, resolução, FPS), faixas (vídeo, sobreposição, áudio, texto, legendas), clipes com
referência ao asset, ponto de entrada, velocidade, volume, transformações, ajustes de cor e transições.
O validador rejeita clipes sobrepostos na mesma faixa, IDs repetidos e campos desconhecidos.
