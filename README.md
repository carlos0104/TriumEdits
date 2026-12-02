# TriumEdits

Plataforma web de criação audiovisual com IA: edição de vídeo com timeline, artes para redes sociais,
cortes automáticos, legendas, narração e exportação para Reels, Shorts, TikTok, YouTube e WhatsApp.

> Estado atual: **Fases 5 a 15 prontas.** Para instalar, siga o [guia de instalação](docs/INSTALL.md). O plano completo está em [docs/ROADMAP.md](docs/ROADMAP.md) e as mudanças em [CHANGELOG.md](CHANGELOG.md).

## O que já funciona

- **Biblioteca**: envio com progresso, deduplicação, miniaturas, pastas, tags e busca. Os originais nunca são alterados.
- **Editor de vídeo**: linha do tempo multifaixa, cortes, textos, ajustes, fade, desfazer/refazer e salvamento automático com versões.
- **Exportação MP4 ou WebM** em segundo plano, com presets para Reels, Stories, Feed, WhatsApp Status, YouTube, Shorts e TikTok, prévia das configurações e botão Compartilhar.
- **Automação**: remover silêncios, Reels 9:16 automáticos a partir dos melhores trechos, legendas por palavra (faster-whisper, local) animadas no estilo Reels e SRT/VTT.
- **Estúdio de Voz**: ElevenLabs (chave da equipe no servidor), Kokoro e Edge TTS.
- **Editor de artes**: posts, stories, capas e banners com textos, formas e fotos; exporta PNG/JPG.
- **Criador automático**: descreva o vídeo (ou cole o roteiro) e receba um projeto montado com cenas, narração e legendas.
- Login por conta (sem cadastro público), layout para computador e celular.

## Estrutura do repositório

| Pasta | Conteúdo |
| --- | --- |
| `backend/app/` | Backend do [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) (MIT), mantido como motor de mídia e IA: TTS, legendas, LLM, render |
| `backend/trium/` | Código novo da plataforma: banco, armazenamento, filas, provedores de IA, API `/api/v2` |
| `backend/test/trium/` | Testes da plataforma |
| `web/` | Frontend React + TypeScript |
| `docs/` | Documentação técnica |

O código novo fica em `trium/`, separado de `app/`, para que correções do projeto original possam ser
incorporadas sem conflitos.

## Rodando localmente

Requisitos: Docker com Compose **ou** Python 3.11, PostgreSQL 16, Redis 7 e FFmpeg.

```sh
cp .env.example .env            # ajuste senhas e chaves; o arquivo não vai para o git
docker compose up -d db redis   # banco e fila
cd backend
uv sync
uv run alembic upgrade head     # cria as tabelas
uv run uvicorn app.asgi:app --port 8080
uv run celery -A trium.jobs.celery_app worker --queues=default,render --concurrency=2
```

Crie sua conta e abra o app web:

```sh
uv run python -m trium.cli create-user --email voce@exemplo.com --name "Seu nome" --admin
cd ../web && npm install && npm run dev   # http://localhost:5173
```

Ou tudo em contêineres, com o app em http://localhost:8000: `docker compose up --build -d` (veja o [guia de instalação](docs/INSTALL.md)).

Detalhes em [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Testes

```sh
cd backend
export TRIUM_TEST_DATABASE_URL=postgresql+psycopg://postgres@localhost:5432/trium_test
export TRIUM_TEST_REDIS_URL=redis://localhost:6379/15
uv run pytest test/trium        # plataforma
uv run pytest test               # tudo, incluindo os testes do MoneyPrinterTurbo
cd ../web && npm test && npm run typecheck
```

## Documentação

[Instalação](docs/INSTALL.md) · [Arquitetura](docs/ARCHITECTURE.md) · [Banco de dados](docs/DATABASE.md) · [API](docs/API.md) ·
[Integrações de IA](docs/AI_INTEGRATIONS.md) · [Redes sociais](docs/INTEGRATIONS.md) · [Motor de vídeo](docs/VIDEO_ENGINE.md) ·
[Implantação](docs/DEPLOYMENT.md) · [Segurança](docs/SECURITY.md) · [Roadmap](docs/ROADMAP.md) ·
[Changelog](CHANGELOG.md)

## Licenças

O backend herdado do MoneyPrinterTurbo é MIT; o aviso original está em `backend/LICENSE` e deve ser mantido.
A licença do código próprio do TriumEdits ainda não foi definida.
