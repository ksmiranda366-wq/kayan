# Limitações conhecidas

## Dependem de você
- **Hospedagem**: o código está preparado, mas a aplicação ainda não está publicada. É preciso criar as contas.
- **Inteligência artificial**: sem um provedor conectado, a equipe não escreve, não planeja e não debate.
- **Redes sociais**: cada conta precisa de autorização oficial.

## Impostas pelas plataformas
| Recurso | Situação |
|---|---|
| Publicar no Instagram | Conta profissional, conectada pelo botão Conectar Instagram, e LENIX hospedada em https. Para contas de terceiros, a Meta exige revisão do aplicativo e verificação da empresa. [Fonte](https://developers.facebook.com/documentation/instagram-platform/overview) |
| Publicar no TikTok | Sem auditoria do TikTok, o conteúdo sai apenas como privado. A LENIX prepara e você publica. [Fonte](https://developers.tiktok.com/docs/en/content-sharing-guidelines) |
| Publicar no YouTube | Exige OAuth e verificação do Google. A LENIX prepara e você publica. |
| Mensagens diretas | Registro manual. |
| Trocar biografia, foto ou nome | Não existe nas APIs usadas. |
| Botão "Conectar Instagram" | Feito com o login oficial do Instagram (a senha fica no Instagram). Exige um app gratuito no Meta for Developers, cadastrado uma vez, e a LENIX hospedada em https. Enquanto o app não passa pela revisão da Meta, só conectam as contas adicionadas como testadoras do app; para contas de clientes, a Meta exige a revisão. Não funciona na página do Claude, que não tem endereço de retorno. |

## Da versão gratuita
- **Vídeo por IA**: a geração automática exigiria a API paga do Google. Com uma assinatura do Gemini, você gera as cenas no aplicativo ou no Flow e a LENIX monta o vídeo (tarefa de vídeo > Usar vídeos do Gemini). Sem clipes, ela usa peças gráficas, movimento, narração e legenda.
- **Legenda sobre clipes**: o tempo é estimado pelo tamanho da fala, então pode não coincidir exatamente com a voz do clipe.
- **Narração**: inteligível, com timbre robótico.
- **Vídeo na nuvem**: sai em 540x960. O Render gratuito tem pouco processador, então a renderização pode levar vários minutos.
- **Primeiro acesso**: depois de 15 minutos parada, a LENIX leva cerca de um minuto para abrir.
- **Arquivos**: 600 MB reservados dentro do banco de 1 GB, até 15 MB por envio.

## De método
- Pesquisa na web cobre notícias, Wikipédia, GitHub, OpenStreetMap, YouTube e sites informados. Não há busca geral no Google.
- A prospecção depende do que existe no OpenStreetMap, que é incompleto em muitas cidades.
- A auditoria de SEO avalia uma página por vez. Posição e tráfego exigem o Search Console.
- A nota de qualidade dada por IA é a opinião de um modelo, útil para comparar, não uma medida exata.
- A verificação de código do GitHub procura padrões perigosos conhecidos. Não garante que um projeto seja seguro.
- Skills do GitHub são instaladas sozinhas (uma tentativa por dia, mais as encontradas nos treinamentos da Academia), mas só as de texto (SKILL.md): procedimentos que os funcionários consultam. Antes, passam por licença livre, análise do código, varredura contra instruções escondidas e aprovação de um auditor. Código de terceiros nunca é executado, porque o servidor gratuito não tem um ambiente isolado para isso. A instalação automática ainda não foi testada contra o GitHub real; a busca foi.

## Não verificado nesta construção
O ambiente de desenvolvimento não tinha acesso a estes serviços. O código segue os protocolos documentados e foi testado com um servidor simulado:
- chamadas reais a Gemini, Groq, Cloudflare e OpenRouter;
- Instagram, Facebook, TikTok e YouTube reais;
- Google Notícias, Wikipédia e OpenStreetMap reais;
- montagem da imagem Docker e publicação no Render e no Neon;
- `iniciar.bat` em Windows;
- 3D em aparelhos físicos (foi testado em navegador com renderização por software).

A busca do GitHub foi testada com o serviço real.
