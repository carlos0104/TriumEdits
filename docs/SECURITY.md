# Segurança

## Regras

1. Chaves de API e senhas só em variáveis de ambiente do servidor (`.env` fora do git). Nunca no frontend nem no repositório.
2. Respostas da API nunca incluem chaves, URLs com senha ou stack traces (`/api/v2/providers` e `/api/v2/health` têm testes para isso).
3. Arquivos enviados são validados pelo conteúdo (FFprobe), não pela extensão. FFprobe só lê arquivos locais.
4. Blobs são somente leitura e endereçados por hash; chaves de armazenamento são validadas contra path traversal.
5. Uploads têm limite de tamanho (`TRIUM_MAX_UPLOAD_MB`), aplicado durante a escrita.
6. Mensagens de erro de jobs para o usuário são genéricas; detalhes ficam no log do servidor.
7. Senhas em scrypt (biblioteca padrão do Python), mínimo de 10 caracteres. Login de e-mail inexistente custa o mesmo tempo que senha errada e devolve a mesma mensagem.
8. Sessão em cookie HttpOnly/SameSite=Lax; o banco guarda só o hash do token. Ative `TRIUM_COOKIE_SECURE=true` atrás de HTTPS.
9. CSRF: escritas exigem o cabeçalho `x-trium-csrf`, que um site de terceiros não consegue enviar sem CORS. A proteção de `Origin` herdada (`app/asgi.py`) continua ativa.
10. Arquivos enviados são servidos com `nosniff` e `CSP: sandbox`; HTML, SVG e outros tipos vão sempre como download, nunca abertos no domínio do app.
11. Cada rota filtra pelo dono; recurso de outro usuário responde `404`.

## Estado atual

| Item | Situação |
| --- | --- |
| Autenticação de usuários e sessões | Feito (Fase 6). Sem cadastro público: contas pela CLI. `/api/v2/providers` ainda usa a chave `x-api-key` herdada |
| Limite de tentativas de login | Feito: 5 falhas em 15 min por e-mail+IP (Redis) |
| Controle de acesso por dono | Aplicado em todas as rotas `/api/v2` com testes |
| CORS | Fechado por padrão (herdado) |
| Varredura de dependências | Trivy no CI herdado do MoneyPrinterTurbo |

## Pendências conhecidas

- O backend herdado traz as fontes `STHeiti*.ttc` e `MicrosoftYaHei*.ttc` (`backend/resource/fonts/`), que são fontes proprietárias da Apple e da Microsoft. Antes de uso comercial, substituí-las por fontes de licença aberta (ex.: Inter, Noto Sans).
- A WebUI Streamlit herdada não tem login e mostra chaves de API; não deve ser exposta na internet.

## Reportar vulnerabilidades

Abra uma issue privada (security advisory) no GitHub do repositório.
