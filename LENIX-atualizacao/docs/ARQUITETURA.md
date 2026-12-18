# Arquitetura

```
Navegador (React, TypeScript, Three.js, PWA)
        |  HTTPS, sessão em cookie HttpOnly
Servidor (Python, FastAPI)
  api.py       área do proprietário
  main.py      acesso, portal do cliente, arquivos, gatilho
  directorate  interpreta ordens, monta projetos, aplica decisões
  engine       fila persistente, execução, revisão, auditoria, reuniões, academia
  kinds        30 tipos de trabalho: dados coletados, pedido à IA, gravação, modo sem IA
  providers    camada de modelos: limites, reserva, consumo, trava de custo
  tools        sites, notícias, Wikipédia, GitHub, OpenStreetMap, YouTube
  media        logos, peças, narração, legendas e vídeo
  social       Instagram, Facebook, TikTok e YouTube pelas APIs oficiais
  ops          métricas, projeções, experimentos, simulador, finanças, relatórios
  autonomy     rotinas, auditoria de integridade, evolução da empresa
  memory       memória em três níveis e mensagens
        |
PostgreSQL (nuvem) ou SQLite (computador), inclusive arquivos
```

Tudo depende só de um banco PostgreSQL e de um contêiner Docker. Para trocar de provedor, baixe o backup, suba o contêiner em outro lugar e restaure.

## Estrutura de arquivos
| Pasta | Conteúdo |
|---|---|
| `backend/app` | Servidor |
| `backend/tests` | Testes automáticos e servidor simulado |
| `frontend/src/pages` | Telas |
| `frontend/src/three` | Prédio: `plan.ts` (planta) e `hq3d.ts` (cena) |
| `testes_interface` | Percurso de todas as telas em navegador |
| `render.yaml`, `Dockerfile`, `docker-compose.yml` | Hospedagem |

## Banco de dados
São 43 tabelas em `backend/app/models.py`. As principais: `units`, `agents`, `projects`, `tasks`, `task_events`, `reviews`, `approvals`, `channels`, `messages`, `meetings`, `memories`, `files`, `clients`, `brands`, `leads`, `finance`, `accounts`, `metrics`, `posts`, `experiments`, `trainings`, `proposals`, `audit_findings`, `providers`, `usage` e `oplog`. Versões novas criam sozinhas as tabelas e colunas que faltarem.

## Como uma ordem vira entrega
1. O CEO escreve no Comando. Com IA, a diretoria planeja de 1 a 9 tarefas, e o código descarta tipos inexistentes e dependências impossíveis. Sem IA, entra um plano de referência.
2. Cada tarefa vai para o funcionário competente com menor carga e recebe um revisor diferente do autor.
3. O trabalhador reserva a tarefa no banco. Se o servidor cair, ela volta para a fila.
4. O funcionário reúne marca, memória, entregas anteriores e fatos de ferramentas, e então produz.
5. A revisão aplica regras objetivas (promessa de resultado, tema proibido, campo vazio, arquivo e fonte) e depois o parecer de outro agente.
6. Pedido de ajuste gera nova versão. Depois de três versões sem acordo, a decisão vai para o CEO.
7. A entrega final passa pela auditoria e pela aprovação do CEO.

Uma tarefa só chega a "concluída" com revisão aprovada ou decisão humana registrada. O código impede outro caminho e o conselho confere.

## Agentes
Cada funcionário é um registro com cargo, superior, especialidades, ferramentas permitidas, tipos de tarefa, regras e estilo. Eles não ficam rodando: são acionados quando há trabalho, com uma chamada de IA para produzir e outra para revisar. O texto do modelo vem com a etiqueta "escrito por IA"; fatos do sistema, com "registro automático".

**Desempenho**: entregas, nota, aprovação, prazo, confiabilidade, retrabalho e colaboração são calculados de tarefas e revisões. Sem registro, aparece "sem dados".

**Memória**: individual (experiências e erros), departamental (procedimentos e descobertas) e coletiva. A busca usa BM25. O conhecimento de um cliente só aparece em trabalho daquele cliente.

**Reuniões**: cinco falas, uma chamada de IA para cada. Um propõe, um critica, um traz alternativa, um confere dados e a diretora decide.

**Academia**: 12 etapas. O avaliador cria uma prova prática, o aluno resolve e o avaliador corrige. Sem aprovação, a habilidade não entra no perfil.

## Áreas e andares
| Andar | Departamento | Núcleos no mesmo andar |
|---|---|---|
| 12 | Presidência e Diretoria | Conselho de Auditoria, Million Growth Engine |
| 11 | Inteligência Estratégica | Novos Negócios |
| 10 | Dados e Inteligência de Mercado | Inteligência de Concorrência |
| 9 | Branding e Identidade Visual | |
| 8 | Produção Audiovisual | Laboratório de Viralização |
| 7 | Redes Sociais | Experimentação de Conteúdo, Central de Comunidade |
| 6 | Copywriting e Comunicação | |
| 5 | Tráfego Pago | |
| 4 | SEO e Crescimento Orgânico | Inteligência de Distribuição |
| 3 | Comercial e Relacionamento | |
| 2 | Gestão de Projetos e Qualidade | Academia de Inteligência |
| 1 | Tecnologia, Automação e Segurança | Laboratório de Inovação |

Uma proposta aprovada em Governança pode criar áreas e andares acima do 12º, e o prédio cresce junto.

## Prédio 3D
- O interior detalhado é montado só quando você entra no andar e descartado quando sai.
- Funcionário em pé está livre; sentado, na fila ou trabalhando; à mesa, em reunião. Tela acesa e luz verde só aparecem com execução registrada.
- Qualidades: planta simples (sem 3D), 3D leve, médio e alto. O sistema escolhe uma inicial e guarda a sua preferência.

## O que funciona sem IA
Auditoria de SEO, palavras-chave do site, logo e paleta, peça com texto informado, vídeo a partir de roteiro, prospecção, leitura de concorrentes, notícias, métricas, projeções, simulador, proposta comercial padrão, triagem de comentários, relatórios e diagnóstico.
