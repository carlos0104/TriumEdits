# TriumEdits no Hugging Face Spaces

Roda o TriumEdits inteiro num Space gratuito (Docker, CPU básica, sem cartão).

O Space só precisa de dois arquivos:

- `Dockerfile` (este diretório): baixa o código do GitHub, monta o site e instala banco, fila e FFmpeg.
- `README.md` do Space com o cabeçalho abaixo.

```yaml
---
title: TriumEdits
emoji: 🎬
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---
```

## Segredos do Space (Settings → Variables and secrets → New secret)

| Nome | Para quê |
| --- | --- |
| `TRIUM_ADMIN_EMAIL` | E-mail para entrar no app |
| `TRIUM_ADMIN_PASSWORD` | Senha para entrar (mínimo 10 caracteres) |
| `TRIUM_LLM_PROVIDER` | `gemini` (pode ser variável comum) |
| `TRIUM_LLM_API_KEY` | Chave grátis do Google AI Studio |
| `ELEVENLABS_API_KEY` | Opcional, vozes ElevenLabs |
| `GITHUB_TOKEN` | Só se o repositório do GitHub for privado: token só de leitura |

## Limites do plano grátis

- **Sem disco permanente**: projetos e arquivos somem quando o Space reinicia ou dorme (após ~48 h sem uso). Baixe os vídeos exportados.
- 2 vCPU e 16 GB de RAM: exportar é mais lento que num servidor próprio.
- Para atualizar com o código novo do GitHub: Settings → **Factory rebuild**.
