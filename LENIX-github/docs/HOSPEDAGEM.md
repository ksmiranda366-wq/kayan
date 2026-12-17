# Hospedagem e provedores

Consulta feita em 17/12/2026. Planos gratuitos mudam: confira as páginas oficiais antes de contratar qualquer coisa.

## Escolha: Render + Neon + GitHub Actions
| Opção | Papel | Por quê |
|---|---|---|
| **Render Free** | Aplicação | Aceita Docker (necessário para o FFmpeg), 750 horas por mês, sem cartão. Dorme após 15 minutos e leva cerca de um minuto para acordar. Não guarda arquivos locais, por isso tudo fica no banco. [Fonte](https://render.com/docs/free) |
| **Neon Free** | PostgreSQL | 1 GB e 100 CU-horas por projeto, sem prazo e sem cartão; suspende após 5 minutos parado. Ao atingir o limite, para em vez de cobrar. [Fonte](https://neon.com/faqs/free-plan-limits-and-quotas) |
| **GitHub Actions** | Acorda a empresa | Uma chamada por hora cabe na cota gratuita de repositório privado. |
| Render Postgres | Descartado | O banco gratuito expira em 30 dias. [Fonte](https://render.com/docs/free) |
| Supabase Free | Alternativa ao Neon | Também é PostgreSQL; pausa projetos após uma semana sem uso. [Comparação do Neon](https://neon.com/guides/neon-vs-supabase-free-plan) |
| Cloudflare Workers, Vercel, Netlify, Firebase | Descartados para o servidor | São voltados a funções curtas, sem FFmpeg nem processo de fila contínuo. Servem para hospedar só a interface. |
| Servidor próprio | Alternativa | `docker compose up -d` sobe aplicação e banco. |

**Consumo**: com uma chamada por hora, o servidor fica acordado cerca de 6 horas por dia, bem abaixo das 750 mensais. O trabalhador não consulta o banco quando não há nada a fazer, o que permite ao Neon dormir. Deixar o painel aberto o dia inteiro mantém os dois acordados.

**Uso comercial**: leia os termos de cada plano gratuito antes de atender clientes pagantes.

## Provedores de IA
| Provedor | Uso | Observação |
|---|---|---|
| Gemini (Flash, Flash-Lite, Gemma) | Texto | Gratuito sem faturamento vinculado. Os modelos de imagem e vídeo são pagos. O Google pode usar o conteúdo do plano gratuito. [Fonte](https://apidog.com/blog/gemini-api-free-tier/) |
| Groq | Texto | Sem cartão. A documentação lista 100 chamadas por dia como base por modelo. [Fonte](https://console.groq.com/docs/rate-limits.md) |
| Cloudflare Workers AI | Texto e imagem | 10.000 neurons por dia no plano Free. No plano Paid, o excedente é cobrado. [Fonte](https://developers.cloudflare.com/workers-ai/platform/pricing/) |
| OpenRouter | Texto | Só modelos `:free`. |
| Ollama | Texto | Roda em máquina própria. |

Uma tarefa com IA usa em geral duas chamadas. Uma campanha completa usa cerca de 20. Com 100 chamadas por dia, são umas quatro campanhas diárias (a LENIX para em 90%); conectar dois provedores soma as cotas.

Nomes de modelo mudam. Use *Ver modelos* em Configurações para consultar o catálogo atual do provedor.

## Trava de custo zero
- Todo provedor exige a confirmação de que a conta está no plano gratuito.
- Modelos sabidamente pagos do Gemini e do OpenRouter são recusados.
- A LENIX para em 90% do limite diário que você informou e retoma sozinha quando a cota volta.
- O orçamento de R$ 0,00 não pode ser alterado por nenhuma tela.

A trava não enxerga o faturamento da sua conta. A proteção definitiva é não cadastrar cartão nos provedores.
