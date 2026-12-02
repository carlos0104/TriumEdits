# Guia de instalação

## Jeito mais fácil: GitHub Codespaces (grátis, sem cartão)

Roda o TriumEdits num computador do GitHub, pelo navegador. Só você acessa, e os projetos ficam guardados.
A conta gratuita do GitHub dá cerca de 60 horas de uso por mês (a máquina desliga sozinha depois de 30 minutos parada).

1. **Senhas e chaves** (uma vez só): abra https://github.com/settings/codespaces, em *Codespaces secrets* clique em **New secret** e crie cada uma abaixo, marcando o repositório `carlos0104/TriumEdits` em *Repository access*:
   - `TRIUM_ADMIN_EMAIL`: seu e-mail para entrar no app
   - `TRIUM_ADMIN_PASSWORD`: a senha para entrar (10 caracteres ou mais)
   - `TRIUM_LLM_PROVIDER`: `gemini`
   - `TRIUM_LLM_API_KEY`: sua chave grátis de https://aistudio.google.com/apikey
   - `ELEVENLABS_API_KEY`: opcional
   - `CLOUDFLARE_ACCOUNT_ID` e `CLOUDFLARE_API_TOKEN`: opcionais, para **gerar imagens com IA de graça** (veja abaixo)
2. **Criar**: abra https://codespaces.new/carlos0104/TriumEdits e clique em **Create codespace**. Na primeira vez leva uns 10 minutos.
3. **Abrir o app**: quando terminar, uma aba abre sozinha com o TriumEdits. Se não abrir, vá na aba **Portas** (embaixo) e clique no globo ao lado de **TriumEdits (7860)**.
4. **Voltar outro dia**: https://github.com/codespaces, clique no seu codespace. O app liga sozinho.

Para receber atualizações do código, no terminal do codespace: `git pull && bash deploy/codespaces/setup.sh && bash deploy/codespaces/run.sh`.

## Servidor próprio (Docker)

Passo a passo para colocar o TriumEdits no ar num servidor seu (ou no seu computador). Leva uns 20 minutos, a maior parte esperando o Docker baixar e montar as imagens.

## 1. O que você precisa

- Um computador ou servidor Linux com **4 vCPU e 8 GB de RAM** (o mínimo confortável para exportar vídeos). Em VPS isso costuma custar entre US$ 20 e 40 por mês; confirme o preço antes de contratar.
- **Docker** com o plugin **Compose** (`docker compose version` deve responder). No Ubuntu: `curl -fsSL https://get.docker.com | sh`.
- Uns 20 GB livres em disco, mais o espaço dos seus vídeos.

Nada precisa de GPU.

## 2. Baixar e configurar

```sh
git clone https://github.com/carlos0104/TriumEdits.git
cd TriumEdits
cp .env.example .env
nano .env
```

No `.env`, preencha:

| Campo | O que colocar |
| --- | --- |
| `POSTGRES_PASSWORD` | Uma senha longa qualquer (só o banco usa) |
| `TRIUM_LLM_PROVIDER` | `gemini` |
| `TRIUM_LLM_API_KEY` | Sua chave gratuita do Google AI Studio: https://aistudio.google.com/apikey |
| `ELEVENLABS_API_KEY` | Opcional, se for usar vozes da ElevenLabs |
| `CLOUDFLARE_ACCOUNT_ID` / `CLOUDFLARE_API_TOKEN` | Opcionais: gerar imagens com IA (Biblioteca → Gerar imagem) |

O `.env` fica só no servidor. Ele está no `.gitignore` e nunca deve ir para o GitHub.

## 3. Subir

```sh
docker compose up --build -d
docker compose ps                       # api, worker, web, db e redis "running"
curl http://localhost:8080/api/v2/health
```

## 4. Criar sua conta

Não há cadastro público. Crie as contas pela linha de comando:

```sh
docker compose exec api python -m trium.cli create-user --email voce@exemplo.com --name "Carlos" --admin
```

Abra **http://localhost:8000** e entre.

## 5. Acessar de fora (celular, outra rede)

As portas ficam presas em `127.0.0.1` por segurança. Para usar pela internet:

1. Aponte um domínio para o servidor.
2. Coloque um proxy com HTTPS na frente da porta 8000. O mais simples é o Caddy, com este `Caddyfile`:

   ```
   seu-dominio.com.br {
       reverse_proxy 127.0.0.1:8000
   }
   ```

3. No `.env`, defina `TRIUM_COOKIE_SECURE=true` e rode `docker compose up -d` de novo.

O Caddy emite o certificado HTTPS sozinho e repassa o endereço original, que a API confere em cada pedido.

## 6. Extras opcionais

- **Voz local gratuita (Kokoro)**: `docker compose --profile kokoro up -d kokoro`.
- **Transcrição**: na primeira vez que gerar legendas, o servidor baixa o modelo Whisper (`small`, ~500 MB). Fica guardado no volume `models`.

## Atualizar

```sh
git pull
docker compose up --build -d
```

As migrações do banco rodam sozinhas quando a API inicia.

## Backup

Guarde os volumes `db-data` (projetos e contas) e `storage` (arquivos):

```sh
docker compose exec db pg_dump -U trium trium > backup-$(date +%F).sql
docker run --rm -v triumedits_storage:/data -v "$PWD":/backup alpine tar czf /backup/arquivos-$(date +%F).tgz -C /data .
```

## Problemas comuns

| Sintoma | Causa provável |
| --- | --- |
| Login volta para a tela de entrada | Acessando por HTTP com `TRIUM_COOKIE_SECURE=true`, ou o proxy não repassa o `Host` |
| "Criar" diz que a IA de texto não está configurada | Faltou `TRIUM_LLM_PROVIDER`/`TRIUM_LLM_API_KEY` no `.env`; rode `docker compose up -d` depois de editar |
| Exportação parada em "Na fila" | O `worker` não está rodando: `docker compose logs worker` |
| Legendas automáticas falham | O servidor não consegue baixar o modelo do Hugging Face; verifique a internet do servidor |


## Gerar imagens com IA de graça (Cloudflare)

O botão **Gerar imagem** da Biblioteca usa o modelo FLUX.1 schnell da Cloudflare Workers AI. O plano gratuito
dá 10.000 "neurônios" por dia, cerca de 170 a 230 imagens, e o limite volta à meia-noite UTC (21h em Brasília).

1. Crie uma conta grátis em https://dash.cloudflare.com/sign-up (só e-mail e senha; se pedir cartão, pare).
2. No painel, copie o **Account ID** (menu da conta → "Copy account ID", ou na página "Workers AI").
3. Crie um token em https://dash.cloudflare.com/profile/api-tokens → **Create Token** → modelo **"Workers AI"** → Create.
4. Guarde os dois como segredos (`CLOUDFLARE_ACCOUNT_ID` e `CLOUDFLARE_API_TOKEN`) e reinicie o app.
