# API

Servidor FastAPI em `backend/app/asgi.py`. Documentação interativa em `/docs` quando o servidor está rodando.

| Prefixo | Origem | Estado |
| --- | --- | --- |
| `/api/v1/*` | MoneyPrinterTurbo (gerar vídeo, áudio, legendas, tarefas, LLM) | Mantido sem mudanças |
| `/api/v2/*` | Plataforma TriumEdits | Fase 6: login, biblioteca, projetos, tarefas, Dashboard |

## `/api/v2`

### `GET /api/v2/health`

Público. Verifica banco (versão da migração), Redis, armazenamento e FFmpeg. Nunca devolve URLs ou senhas.

```json
{"ok": true, "version": "0.1.0", "components": {
  "database": {"ok": true, "detail": "migração 0002"},
  "redis": {"ok": true, "detail": ""},
  "storage": {"ok": true, "detail": ""},
  "ffmpeg": {"ok": true, "detail": ""}}}
```

### `GET /api/v2/providers`

Protegido pela chave `x-api-key` herdada (quando configurada).
Lista os provedores de IA, se estão configurados, licença e termos de uso. Não expõe chaves.

```json
[{"name": "elevenlabs", "display_name": "ElevenLabs", "capabilities": ["tts"], "runtime": "api",
  "license": "Serviço comercial", "requires_gpu": false,
  "usage_terms": "Plano Free: 10 mil créditos/mês, sem uso comercial…", "configured": true, "reason": ""}]
```


## Autenticação e regras comuns

- Login cria um cookie `trium_session` (HttpOnly, SameSite=Lax, `Secure` quando `TRIUM_COOKIE_SECURE=true`). O token nunca aparece no corpo da resposta.
- Toda requisição que altera dados precisa do cabeçalho `x-trium-csrf: 1` (o frontend envia sempre). Sem ele: `403`.
- Sem sessão: `401`. Recursos de outro usuário respondem `404`, como se não existissem.
- Erros vêm como `{"detail": "mensagem"}` ou `{"detail": {"message": "...", ...}}`.

| Método e rota | O que faz |
| --- | --- |
| `POST /auth/login` | `{email, password}` → usuário. 5 falhas em 15 min por e-mail+IP → `429` |
| `POST /auth/logout` | Encerra a sessão (`204`) |
| `GET /auth/me` | Usuário logado |
| `POST /media` | Upload multipart (`file`, `folder_id` opcional). Devolve `{asset, job_id, duplicate}`. Mesmo arquivo de novo → `duplicate: true`, sem job. Acima do limite → `413` |
| `GET /media` | Lista com filtros `kind`, `folder_id`, `root`, `tag`, `q` (nome), `limit`, `offset` → `{items, total}` |
| `GET /media/{id}` | Detalhes (tipo, resolução, duração, FPS, tamanho, tags, pasta, estado) |
| `PATCH /media/{id}` | `{title?, folder_id?, tags?}` |
| `POST /media/{id}/reprocess` | Nova análise de um arquivo com falha (`409` se não falhou) |
| `DELETE /media/{id}` | Remove da biblioteca (lógico; o original continua guardado). Em uso por projeto → `409` com `projects` |
| `GET /media/{id}/content` | Arquivo original, com `Range` (busca no vídeo). `?download=1` força o download. Tipos fora de vídeo/áudio/imagem sempre vão como download |
| `GET /media/{id}/thumbnail` | Miniatura JPEG |
| `GET/POST /media-folders`, `PATCH/DELETE /media-folders/{id}` | Pastas aninhadas; nome repetido → `409`; ciclo → `422`; apagar pasta com subpastas → `409`; arquivos voltam para a raiz |
| `GET /media-tags` | Tags com contagem |
| `GET /projects` | Lista (`q`, `limit`, `offset`) |
| `POST /projects` | `{title, aspect_ratio: "9:16"|"1:1"|"4:5"|"16:9", fps}` → projeto com revisão 1 |
| `GET /projects/{id}` | Reabre: resumo + documento da revisão atual |
| `PUT /projects/{id}/document` | `{base_revision, document, message?}` → nova revisão. `base_revision` desatualizada → `409` com a revisão atual; documento inválido ou mídia de fora da biblioteca → `422` |
| `PATCH /projects/{id}`, `DELETE /projects/{id}` | Renomear; mover para a lixeira (revisões preservadas) |
| `GET /projects/{id}/revisions`, `GET /projects/{id}/revisions/{n}` | Histórico e documento de uma versão |
| `POST /projects/{id}/exports` | Exporta a versão salva (job `render.export`). Corpo: `preset`, `format` (`mp4`\|`webm`), `quality` (`alta`\|`padrao`\|`leve`), `long_side`, `fps`, `video_bitrate_kbps`, `audio`, `audio_bitrate_kbps`; campos vazios vêm do preset e depois da qualidade. Preset incompatível com a proporção, projeto vazio ou transição não suportada → `422`; arquivos ainda processando → `409` |
| `POST /projects/{id}/exports/preview` | Mesmo corpo; devolve largura, altura, FPS, resumo, duração e tamanho estimado (só com bitrate fixo), sem exportar |
| `GET /export-presets?aspect_ratio=9:16` | Presets de rede (Reels, Stories, Feed, WhatsApp Status, YouTube, Shorts, TikTok) com `compatible` para a proporção |
| `GET /projects/{id}/exports` | Exportações com preset, formato, resumo, estado do job e o arquivo gerado |
| `GET /export-qualities` | Qualidades disponíveis |
| `GET/POST /media/{id}/analysis` | Silêncios, cortes de cena e energia. `POST` inicia (ou reaproveita) o job → `{status: none|running|ready|failed, analysis, job}` |
| `GET/POST /media/{id}/transcript` | Transcrição com tempo por palavra (`{language}` no `POST`, padrão `pt`) → `{status, transcript, job}` |
| `POST /reels` | `{asset_id, count: 1–10, seconds: 5–90, captions}` → job `reels.create`; o resultado traz `project_ids`, `moments` e `warning` |
| `GET /projects/{id}/captions.srt`, `.vtt` | Legendas da faixa de legendas da versão salva |
| `GET /voice/providers` | Provedores de voz, se estão configurados, termos de uso e caracteres usados no mês |
| `GET /voice/providers/{name}/voices` | Vozes do provedor |
| `POST /voice/generations` | `{provider, voice_id, voice_name?, text (até 5000), rate}` → `202`; provedor sem configuração → `409` |
| `GET /voice/generations` | Histórico com job e áudio gerado |
| `GET /design-presets` | Formatos prontos de arte (id, nome, largura, altura) |
| `POST /projects` com `kind: "design"` | Cria uma arte a partir de `preset` ou `width` + `height` (16–8000 px). O documento é validado pelo formato de arte (`trium/design_format.py`); exportação MP4 e legendas não se aplicam (`422`/`404`) |
| `GET /creator/status` | Se há modelo de texto configurado e os termos de uso |
| `POST /creator/plan` | `{prompt, script?, seconds, aspect_ratio, asset_ids?}` → `{title, source, scenes, materials}`. Sem `script` usa o modelo de texto (`409` se não houver; `502` se ele falhar). Não grava nada |
| `POST /creator/build` | `{title, aspect_ratio, scenes, voice?, captions, music_asset_id?}` → job `creator.build`; o resultado traz `project_id` e `warnings` |
| `GET /jobs`, `GET /jobs/{id}` | Tarefas do usuário (`active=true` só em andamento) |
| `GET /dashboard` | Totais reais (projetos, arquivos, bytes), projetos e arquivos recentes, tarefas ativas |
