# Integrações com redes sociais

Estudo feito na Fase 13 (dezembro de 2026). Hoje o TriumEdits exporta o arquivo certo para cada rede e o envio é manual: o botão **Compartilhar** abre a folha de compartilhamento do celular (Web Share API com arquivos) e o botão **Baixar** salva o vídeo. Nada é publicado em nome da pessoa sem uma API oficial.

## O que cada rede permite

| Rede | API oficial | Requisitos | Limites relevantes |
|---|---|---|---|
| Instagram (Reels, Feed, Stories) | Instagram Graph API, Content Publishing | Conta profissional (Business ou Creator), app na Meta com revisão das permissões de publicação | O vídeo precisa estar num endereço público que a Meta baixa; limite diário de publicações por conta |
| Facebook (Página) | Graph API, vídeos da Página | Página administrada pela pessoa, app aprovado pela Meta | Mesmo app da Meta do Instagram |
| WhatsApp Status | Não existe | — | Só envio manual (compartilhar ou baixar) |
| YouTube e Shorts | YouTube Data API v3, `videos.insert` | Projeto no Google Cloud com OAuth | Cota padrão de 10 mil unidades por dia (cerca de 6 envios). Projetos não verificados pela auditoria do Google publicam só como **privado** |
| TikTok | Content Posting API | App aprovado no TikTok for Developers | Sem auditoria, os posts ficam **privados** |

Nenhuma dessas APIs cobra pelo uso, mas todas exigem cadastrar um app em cada rede, passar por revisão e ter o TriumEdits num servidor com endereço público (HTTPS) para o login OAuth e, no caso da Meta, para a rede baixar o vídeo.

## Como a arquitetura está preparada

- Cada exportação guarda o preset e as configurações usadas, então uma futura publicação sabe para qual rede o arquivo foi feito.
- Os arquivos ficam no armazenamento do TriumEdits com URL própria; para a Meta, basta expor uma URL assinada e temporária.
- A publicação entraria como um provedor novo em `trium/providers` (mesmo padrão de voz e LLM) e um job na fila `default`, com os tokens OAuth guardados criptografados no banco, nunca no navegador nem no Git.

## Quando ativar

Só faz sentido depois que o app estiver no servidor definitivo com domínio. Nessa hora, a ordem sugerida é YouTube (o mais simples), depois Meta (Instagram e Facebook juntos) e por último TikTok. Cada uma precisa que o Carlos crie o app na rede e aceite os termos dela.
