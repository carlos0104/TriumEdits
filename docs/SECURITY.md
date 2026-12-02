# Segurança

## Regras

1. Chaves de API e senhas só em variáveis de ambiente do servidor (`.env` fora do git). Nunca no frontend nem no repositório.
2. Respostas da API nunca incluem chaves, URLs com senha ou stack traces (`/api/v2/providers` e `/api/v2/health` têm testes para isso).
3. Arquivos enviados são validados pelo conteúdo (FFprobe), não pela extensão. FFprobe só lê arquivos locais.
4. Blobs são somente leitura e endereçados por hash; chaves de armazenamento são validadas contra path traversal.
5. Uploads têm limite de tamanho (`TRIUM_MAX_UPLOAD_MB`), aplicado durante a escrita.
6. Mensagens de erro de jobs para o usuário são genéricas; detalhes ficam no log do servidor.

## Estado atual

| Item | Situação |
| --- | --- |
| Autenticação de usuários e sessões | Pendente (Fase 6). Até lá, `/api/v2/providers` usa a chave única `x-api-key` herdada |
| Limite de requisições | Pendente (Fase 6) |
| Controle de acesso por dono | Modelado no banco (`owner_id`); aplicado nas rotas da Fase 6 |
| CORS | Fechado por padrão (herdado) |
| Varredura de dependências | Trivy no CI herdado do MoneyPrinterTurbo |

## Pendências conhecidas

- O backend herdado traz as fontes `STHeiti*.ttc` e `MicrosoftYaHei*.ttc` (`backend/resource/fonts/`), que são fontes proprietárias da Apple e da Microsoft. Antes de uso comercial, substituí-las por fontes de licença aberta (ex.: Inter, Noto Sans).
- A WebUI Streamlit herdada não tem login e mostra chaves de API; não deve ser exposta na internet.

## Reportar vulnerabilidades

Abra uma issue privada (security advisory) no GitHub do repositório.
