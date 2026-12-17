# Operação

## Rotinas automáticas
| Rotina | Intervalo mínimo |
|---|---|
| Publicar o que foi aprovado e chegou a hora | 5 min |
| Cobrar prazos, vigiar limites | 1 h |
| Auditar registros | 6 h |
| Avaliar carga e erros, lembrar contatos, fechar experimentos | 12 h |
| Atualizar métricas das contas | 20 h |
| Backup interno | 22 h |
| Relatório diário | na virada do dia |

Elas rodam enquanto o servidor está acordado. Com o gatilho horário do GitHub, uma publicação programada pode sair até cerca de uma hora depois do horário.

## Backup e restauração
- O sistema guarda cinco cópias internas, sem arquivos de mídia.
- Baixe a **cópia completa** toda semana em *Configurações > Sistema e backup* e guarde fora do banco.
- Para restaurar, escolha o arquivo `.json.gz` na mesma tela e digite RESTAURAR. A restauração é tudo ou nada e confere a integridade antes.
- Guarde também o valor de `LENIX_SECRET`. Com outro valor, os dados voltam, mas as chaves de IA e os tokens das redes precisam ser cadastrados de novo.
- O backup contém dados de clientes e senhas cifradas. Trate-o como confidencial.

## Manutenção
- Erros aparecem em *Configurações > Sistema e backup*. Um erro repetido três vezes vira proposta de correção.
- Para atualizar o código, envie as mudanças ao GitHub. Os testes rodam sozinhos e o Render publica a nova versão; no painel do Render dá para voltar à versão anterior.
- O GitHub desativa agendamentos de repositórios públicos após 60 dias sem atividade. Mantenha o repositório privado e confira *Actions* de vez em quando.
- Os agentes nunca alteram o código em produção. Eles diagnosticam e propõem.

## Segurança
- Senhas com scrypt; sessões em cookie HttpOnly guardadas como resumo criptográfico; chaves e tokens cifrados.
- Toda consulta do portal é filtrada pela empresa da sessão. Há testes que tentam ler dados de outro cliente.
- Proteção contra requisição forjada, força bruta, acesso a endereços internos pelo leitor de sites, envio de arquivo disfarçado e script injetado.
- Ações importantes ficam em *Governança > Registro de operações*.
- Não há recuperação de senha por e-mail, porque isso exigiria um serviço de envio. Guarde a senha do proprietário em um gerenciador.

## Testes
```
cd backend
pip install -r requirements.txt pytest
python -m pytest -q
TEST_DATABASE_URL=postgresql://usuario:senha@localhost/banco_de_teste python -m pytest -q   # apaga o banco indicado
cd .. && python testes_interface/percorrer.py http://localhost:8000 email senha
```
Os testes usam um servidor simulado (`backend/tests/fake.py`) no lugar de provedores de IA e redes sociais.


## Conectar o Instagram

1. Em Redes sociais, clique em **Conectar Instagram**.
2. Na primeira vez, a LENIX mostra o endereço de redirecionamento e pede o ID e a chave secreta do app do Instagram. Crie o app (gratuito) em developers.facebook.com/apps com o produto Instagram, opção "Configuração da API com login do Instagram", cole o endereço mostrado e adicione o seu Instagram como testador do app.
3. Escolha o cliente e clique em **Ir para o Instagram**. Entre com usuário e senha na página do Instagram e autorize.
4. A conta volta conectada, com o nome real. A autorização vale 60 dias e a LENIX renova sozinha a cada verificação de 12 horas, quando faltam menos de 15 dias. Se a renovação falhar, aparece um aviso para clicar em **Reconectar Instagram**.

A LENIX nunca recebe a senha do Instagram. Também é possível definir o app pelas variáveis LENIX_IG_APP_ID e LENIX_IG_APP_SECRET.
