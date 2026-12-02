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

## Automação (Fases 9–10)

| Função | Ferramenta | Onde |
| --- | --- | --- |
| Silêncios | FFmpeg `silencedetect` (−35 dB, 0,6 s) | `trium/media/analysis.py` |
| Cortes de cena | FFmpeg `select='gt(scene,0.3)'` | `trium/media/analysis.py` |
| Energia do áudio | FFmpeg `astats` (RMS por janela de 0,5 s) | `trium/media/analysis.py` |
| Melhores momentos | Heurística: energia média, sem silêncio, começando perto de um corte | `best_moments()` |
| Transcrição | faster-whisper (MIT), modelo `small`, CPU int8, tempo por palavra, VAD interno | `trium/media/transcribe.py` |
| Legendas | Agrupa até 4 palavras / 28 caracteres, quebra em pausas > 0,6 s | `trium/captions.py` e `editor/document.ts` |

- Análise e transcrição ficam salvas no próprio arquivo (`media_assets.analysis` e `.transcript`) e não são refeitas.
- O modelo Whisper é baixado do Hugging Face na primeira transcrição (~480 MB para `small`) para `TRIUM_MODELS_DIR`.
  Sem acesso, a transcrição falha com mensagem clara e os Reels são criados sem legenda, com aviso.
- Nenhuma dessas funções usa API paga nem GPU.

## Estúdio de Voz

`/api/v2/voice`. A geração roda no worker; o áudio vai para a Biblioteca (origem `narration`) e cada uso
grava `provider_usage` (caracteres), mostrado na tela como "usado este mês". O ElevenLabs só aparece como disponível
com `ELEVENLABS_API_KEY` no servidor; a chave nunca chega ao navegador.

## Criador automático (Fase 12)

- O roteiro é escrito pelo motor de LLM herdado do MoneyPrinterTurbo (`app.services.llm`, ~40 provedores), através do
  adaptador `trium/providers/llm.py`. O provedor vem do `config.toml` (`[app] llm_provider`) ou das variáveis `TRIUM_LLM_PROVIDER`,
  `TRIUM_LLM_API_KEY`, `TRIUM_LLM_MODEL` e `TRIUM_LLM_BASE_URL`.
- Opções sem custo: **Gemini** (`TRIUM_LLM_PROVIDER=gemini`, chave gratuita do Google AI Studio, sem cartão; no plano gratuito o
  Google pode usar os textos para melhorar os modelos) ou **Ollama** no próprio servidor (`TRIUM_LLM_PROVIDER=ollama`, sem chave).
- Sem modelo configurado, o criador funciona com o roteiro escrito pela pessoa.
- O prompt pede que dados que não estão no pedido (datas, preços, nomes) fiquem entre colchetes para a pessoa completar,
  para o vídeo não afirmar nada inventado.

## Planejado

| Capacidade | Ferramenta | Fase |
| --- | --- | --- |
| Alinhamento fino de palavras | WhisperX | depois da 15 |
| Fala x ruído | Silero VAD | depois da 15 |
| Enquadramento 16:9 → 9:16 pelo rosto | MediaPipe | depois da 15 |
| Remoção de fundo | rembg / BiRefNet | 11 |
| Geração de imagens | ComfyUI + FLUX.2 klein 4B (GPU ≥ 13 GB) | 11, opcional |

Evitar: Ultralytics YOLO (AGPL), FLUX.2 klein 9B e FLUX.1 dev (não comerciais), Coqui XTTS (não comercial).
