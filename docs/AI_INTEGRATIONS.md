# Integrações de IA

## AI Provider Manager

`backend/trium/providers/`. Cada provedor é um adaptador com:

- `info`: nome, capacidades (`tts`, `transcription`, `scene_detection`, `llm`, `image_generation`, `background_removal`, `music`), execução local ou API, licença, necessidade de GPU e **termos de uso** mostrados ao usuário;
- `status()`: se está configurado agora, **sem gastar créditos**;
- métodos da capacidade (ex.: `list_voices()`, `synthesize()` para TTS).

Erros usam `ProviderError` (com `retryable`) e `ProviderNotConfigured`. O registro (`get_registry()`) responde
"quais provedores configurados têm a capacidade X".

Para adicionar um provedor: criar a classe do adaptador, registrá-la em `trium/providers/__init__.py` e cobrir com testes.

## Provedores atuais

| Provedor | Capacidade | Execução | Licença / termos | Configuração |
| --- | --- | --- | --- | --- |
| ElevenLabs | TTS | API | Free: 10 mil créditos/mês, sem uso comercial, atribuição obrigatória. Planos pagos: licença comercial | `ELEVENLABS_API_KEY` (ou `[elevenlabs] api_key`) |
| Kokoro | TTS | Local (CPU) | Apache 2.0, uso comercial permitido | Servidor Kokoro-FastAPI; `[kokoro] base_url` |
| Edge TTS | TTS | API não oficial | Gratuito, sem contrato nem garantia | Nenhuma |

Os adaptadores delegam para `app.services.voice.tts`, o motor já testado do MoneyPrinterTurbo
(retentativas, bloqueio de redirecionamento com chave, limite de 50 MB, escrita atômica).

### ElevenLabs

- Endpoints: `POST /v1/text-to-speech/{voice_id}`, `GET /v2/voices?is_favorite=true`, `POST /v1/music/video-to-music`.
- O repositório não traz chave: a cota e o direito de uso comercial são os do plano da conta dona da chave usada.
- Apenas vozes marcadas como favoritas na conta aparecem.
- A trilha por vídeo (`music_v2`) exige plano pago.

## Planejado

| Capacidade | Ferramenta | Fase |
| --- | --- | --- |
| Transcrição pt-BR e tempo por palavra | faster-whisper (já no backend) + WhisperX | 10 |
| Detecção de cenas | PySceneDetect | 9 |
| Silêncios | Silero VAD | 9 |
| Enquadramento 16:9 → 9:16 | MediaPipe | 9 |
| Remoção de fundo | rembg / BiRefNet | 11 |
| Geração de imagens | ComfyUI + FLUX.2 klein 4B (GPU ≥ 13 GB) | 11, opcional |

Evitar: Ultralytics YOLO (AGPL), FLUX.2 klein 9B e FLUX.1 dev (não comerciais), Coqui XTTS (não comercial).
