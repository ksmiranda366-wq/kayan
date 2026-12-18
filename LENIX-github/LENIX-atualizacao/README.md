# LENIX AI Marketing Corporation

Empresa digital com 12 andares, 22 áreas e 76 funcionários de inteligência artificial. Tem prédio 3D navegável, centro de comando do CEO, portal de clientes e custo de R$ 0,00.

## Abrir no seu computador

1. Instale o [Python 3.11 ou mais novo](https://www.python.org/downloads/). No Windows, marque "Add Python to PATH".
2. Dê dois cliques em `iniciar.bat` (Windows) ou rode `./iniciar.sh` (macOS e Linux). A primeira vez leva alguns minutos.
3. Abra http://localhost:8000 e crie o acesso do proprietário.

Para renderizar vídeos no computador, instale também o [FFmpeg](https://ffmpeg.org/download.html). Na nuvem ele já vem incluído.

## Colocar na internet, sem cartão

Reserve cerca de 30 minutos. Você criará três contas gratuitas. Nenhum passo pede pagamento; se alguma tela pedir cartão, pare.

### 1. Código no GitHub
1. Crie uma conta em https://github.com e um repositório **privado** chamado `lenix`.
2. Em *Add file > Upload files*, arraste todo o conteúdo desta pasta, **exceto** `frontend/dist`, `.venv` e `backend/data`. A pasta `.github` precisa ir junto; no macOS, Cmd+Shift+ponto mostra pastas ocultas.

### 2. Banco de dados no Neon
1. Crie uma conta em https://neon.com e um projeto com PostgreSQL 17.
2. Copie a *connection string*, que começa com `postgresql://`.

### 3. Aplicação no Render
1. Crie uma conta em https://render.com entrando com o GitHub.
2. Escolha *New > Blueprint* e o repositório `lenix`. O arquivo `render.yaml` já traz a configuração no plano Free.
3. Cole a connection string em `DATABASE_URL` e confirme. A primeira montagem leva de 5 a 15 minutos.
4. Em *Environment*, copie o valor de `LENIX_SETUP_CODE`.
5. Abra o endereço `https://….onrender.com` e crie o acesso do proprietário com esse código.

### 4. Acordar a empresa a cada hora
O Render gratuito dorme depois de 15 minutos sem visitas. O GitHub acorda a LENIX uma vez por hora.
1. No repositório, abra *Settings > Secrets and variables > Actions*.
2. Crie `LENIX_URL` (o endereço do Render, sem barra no fim) e `LENIX_CRON_TOKEN` (o valor que está no *Environment* do Render).
3. Em *Actions > Acordar a empresa*, clique em *Run workflow* para testar.

### 5. Ligar a inteligência artificial
Em *Configurações > Inteligência artificial*, conecte um ou mais provedores. O botão *Testar agora* faz uma chamada real. Gemini e Groq escrevem e planejam; Cloudflare também gera imagens.

### 6. Instalar no celular
Abra o endereço no celular. No iPhone: Compartilhar > Adicionar à Tela de Início. No Android: menu > Instalar aplicativo.

## Documentação
- [Arquitetura, banco, agentes, memória e prédio](docs/ARQUITETURA.md)
- [Operação: backup, manutenção, segurança e testes](docs/OPERACAO.md)
- [Hospedagem e provedores: comparação e limites](docs/HOSPEDAGEM.md)
- [Limitações conhecidas](docs/LIMITACOES.md)
- [Relatório final da construção](docs/RELATORIO_FINAL.md)

## Testar como página do Claude
`cd frontend && npm run pagina` gera a pasta `frontend/dist-pagina`. É a mesma LENIX com o servidor Python rodando dentro do navegador (Pyodide) e o Claude da página como inteligência artificial. Os dados ficam só naquele navegador; use *Configurações > Sistema e backup* para guardar uma cópia. Sem internet nem FFmpeg nessa versão: pesquisa na web, redes sociais e montagem de vídeo ficam para a versão instalada ou hospedada.
