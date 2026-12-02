# API

Servidor FastAPI em `backend/app/asgi.py`. Documentação interativa em `/docs` quando o servidor está rodando.

| Prefixo | Origem | Estado |
| --- | --- | --- |
| `/api/v1/*` | MoneyPrinterTurbo (gerar vídeo, áudio, legendas, tarefas, LLM) | Mantido sem mudanças |
| `/api/v2/*` | Plataforma TriumEdits | Em construção |

## `/api/v2`

### `GET /api/v2/health`

Público. Verifica banco (versão da migração), Redis, armazenamento e FFmpeg. Nunca devolve URLs ou senhas.

```json
{"ok": true, "version": "0.1.0", "components": {
  "database": {"ok": true, "detail": "migração 0001"},
  "redis": {"ok": true, "detail": ""},
  "storage": {"ok": true, "detail": ""},
  "ffmpeg": {"ok": true, "detail": ""}}}
```

### `GET /api/v2/providers`

Protegido pela chave `x-api-key` (quando configurada) até a autenticação de usuários da Fase 6.
Lista os provedores de IA, se estão configurados, licença e termos de uso. Não expõe chaves.

```json
[{"name": "elevenlabs", "display_name": "ElevenLabs", "capabilities": ["tts"], "runtime": "api",
  "license": "Serviço comercial", "requires_gpu": false,
  "usage_terms": "Plano Free: 10 mil créditos/mês, sem uso comercial…", "configured": true, "reason": ""}]
```

Próximas rotas (Fase 6): autenticação, upload para a biblioteca, listagem/busca de mídias, projetos e consulta de jobs.
