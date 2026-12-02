# Implantação

Passo a passo para leigos: [INSTALL.md](INSTALL.md).

## Serviços

| Serviço | Imagem / comando | Observação |
| --- | --- | --- |
| `db` | `postgres:16-alpine` | Volume `db-data` |
| `redis` | `redis:7-alpine` | Broker e resultados do Celery |
| `api` | `backend/Dockerfile` + `uvicorn app.asgi:app` | Roda `alembic upgrade head` ao iniciar |
| `worker` | mesma imagem + `celery -A trium.jobs.celery_app worker` | Filas `default` e `render` |
| `web` | `web/Dockerfile` (build do Vite + nginx) | App em `127.0.0.1:8000`; repassa `/api` para a `api` mantendo o `Host` |
| `kokoro` | `ghcr.io/remsky/kokoro-fastapi-cpu` | Opcional (`--profile kokoro`), voz local gratuita |

```sh
cp .env.example .env        # defina POSTGRES_PASSWORD e as chaves que for usar
docker compose up --build -d
docker compose --profile kokoro up -d kokoro   # opcional
curl http://localhost:8080/api/v2/health
```

Portas são publicadas só em `127.0.0.1`. Para expor na internet, use um proxy reverso com HTTPS,
aponte para o serviço `web` (porta 8000), que já serve o app e a API (`/api`) no **mesmo domínio**, repasse o cabeçalho `Host`
original (a proteção de `Origin` da API compara com ele) e defina `TRIUM_COOKIE_SECURE=true`.

Crie as contas pela linha de comando (não há cadastro público):

```sh
docker compose exec api python -m trium.cli create-user --email voce@exemplo.com --name "Seu nome" --admin
```

## Variáveis de ambiente

| Variável | Padrão | Uso |
| --- | --- | --- |
| `TRIUM_DATABASE_URL` | `postgresql+psycopg://trium:trium@localhost:5432/trium` | Banco |
| `TRIUM_REDIS_URL` | `redis://localhost:6379/0` | Fila |
| `TRIUM_STORAGE_ROOT` | `backend/storage/trium` | Blobs |
| `TRIUM_MAX_UPLOAD_MB` | `2048` | Limite de upload |
| `TRIUM_COOKIE_SECURE` | `false` | Cookie de sessão só por HTTPS (ligar em produção) |
| `ELEVENLABS_API_KEY` | vazio | Voz ElevenLabs |
| `TRIUM_LLM_PROVIDER` | do `config.toml` | IA de texto do criador automático (`gemini`, `ollama`, `openai`, …) |
| `TRIUM_LLM_API_KEY` | vazio | Chave do provedor de texto (não precisa para `ollama`) |
| `TRIUM_LLM_MODEL`, `TRIUM_LLM_BASE_URL` | padrão do provedor | Modelo e endereço, se quiser trocar |
| `TRIUM_WHISPER_MODEL` | `small` | Modelo de transcrição (`base` é mais leve; `medium` mais preciso e ~3× mais lento) |
| `TRIUM_MODELS_DIR` | `backend/models/trium` | Onde os modelos baixados ficam (montar como volume para não baixar de novo) |

## Custos estimados

Tudo exceto geração de imagens roda em CPU: um servidor de 4 vCPU e 8 GB costuma custar US$ 20–40/mês
(estimativa a confirmar antes de contratar). GPU só sob demanda.
