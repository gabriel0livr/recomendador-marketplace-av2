# AV2 — Dados e auditoria do recomendador de marketplace

Continuação do módulo de recomendação de produtos do PI/AV1, mantendo a API em BentoML/FastAPI. O catálogo, as vendas e as relações entre produtos são fictícios; a recomendação usa regras determinísticas, sem modelo treinado ou chave de API.

## 1. Como instalar e rodar

Requisitos: Git e Python 3.9 ou superior; o Dockerfile usa Python 3.11. Execute os comandos na raiz deste repositório.

```bash
git clone https://github.com/gabriel0livr/recomendador-marketplace-av2.git
cd recomendador-marketplace-av2
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
bentoml serve service:RecomendadorMarketplace --host 127.0.0.1 --port 3000
```

No Windows, a ativação é `.venv\Scripts\activate`. A API atende em `http://127.0.0.1:3000` e a documentação interativa fica em `/docs`. Em outro terminal:

```bash
curl -sS http://127.0.0.1:3000/health
```

Esperado: `{"status":"ok","servico":"recomendacao-marketplace"}`. A verificação de saúde não consulta o catálogo nem gera auditoria de dados.

**Execução mínima pelo terminal, sem instalar dependências ou iniciar servidor:**

```bash
python3 cli.py p001
python3 cli.py p001 --usuario sessao-demo-01 --quantidade 3
```

O CLI usa o mesmo `RecommendationEngine` da API. O log padrão é `logs/data_usage.jsonl`; a pasta é criada automaticamente. O CLI aceita `--log` e `--catalogo`; na API, as variáveis opcionais `DATA_USAGE_LOG` e `CATALOG_PATH` permitem escolher outros caminhos antes de iniciar o servidor. Sem essas opções, os caminhos são relativos à pasta do código, independentemente do diretório de execução.

## 2. Mini dicionário de dados

A base mockada está em [data/catalogo.json](data/catalogo.json), com **13 produtos** versionados e nenhum dado de clientes. A chave `produtos` contém o conjunto principal; `aviso` identifica a origem sintética e não participa do cálculo.

| Campo | Tipo | Significado no negócio e uso pelo módulo |
|---|---|---|
| `produtoId` | texto, `p` + 3 dígitos | Identificador único do produto no marketplace. Localiza o item aberto e identifica recomendações, dispensas e registros de auditoria. |
| `nome` | texto | Nome fictício de exibição do produto. É devolvido ao cliente para identificar visualmente a recomendação. |
| `categoria` | texto | Grupo específico do produto, como `notebooks`. Produtos da mesma categoria têm prioridade na seleção. |
| `categoriaPai` | texto | Agrupamento mais amplo, como `tecnologia`. Permite completar a lista quando a categoria específica tem poucos itens. |
| `preco` | número não negativo | Preço fictício em reais. É exibido na resposta e não altera a pontuação. |
| `estoque` | inteiro não negativo | Quantidade fictícia de unidades disponíveis. Um produto com zero unidades é excluído dos candidatos. |
| `vendas` | inteiro não negativo | Quantidade sintética de vendas em um mesmo período de referência. Define a popularidade e a ordenação dos mais vendidos. |
| `complementares` | lista de `produtoId` | Relações sintéticas de produtos que podem ser comprados juntos. Fornecem um bônus no ranking quando há uma sessão identificada. |

`usuarioId` é uma entrada opcional da API/CLI, não um campo do catálogo: representa uma sessão fictícia e suas dispensas em memória. Sua presença seleciona a estratégia com complementares, mas **não existe histórico real por usuário**; sem ele, o módulo faz cold start pelos mais vendidos.

Casos difíceis deliberados: `p013` é um telescópio sem outro produto na categoria, categoria-pai ou lista de complementares, gerando uma lista vazia; `p999` não existe e gera erro claro; `p006` tem estoque zero e nunca é recomendado.

## 3. Funções de acesso e experiência de alteração de dados

As funções estão em [data_access.py](data_access.py), na classe `CatalogRepository`:

| Função | Entrada | Retorno e valor para o cliente | Quando nada é encontrado |
|---|---|---|---|
| `buscar_produto(produto_id, chamador=...)` | ID do produto e origem da chamada | Um produto que serve de referência para a recomendação ou valida uma dispensa. | Lança `ProductNotFoundError`, registrado como erro; a API responde HTTP 404 e o CLI informa `produto_nao_encontrado`. |
| `buscar_candidatos(categoria, categoria_pai, complementares, excluidos, chamador=...)` | Categorias da referência, IDs complementares, IDs excluídos e origem | Lista de produtos relacionados em estoque, sem o produto aberto e sem itens dispensados na sessão. Essa lista alimenta o ranking. | Retorna `[]`, registrado como sucesso com zero registros; o módulo responde `recomendacoes: []`. |

O fluxo é `rota HTTP ou CLI → RecommendationEngine → funções do CatalogRepository → JSON + log`. A rota e o motor **não abrem o catálogo**; `_read()` é um detalhe privado da camada de acesso, executado dentro da auditoria de cada função. JSON inválido, campos inválidos, IDs duplicados e falhas de leitura geram erro registrado; problemas de catálogo ou escrita do log fazem a API responder HTTP 503 sem devolver uma recomendação sem auditoria.

O motor continua priorizando a mesma categoria e completando com a categoria-pai. Sem sessão, ordena por vendas dentro desses grupos; com sessão, usa popularidade e o sinal sintético de complementaridade, reservando espaço para um complementar disponível. A popularidade é `vendas / max(1, vendas da referência e dos candidatos retornados)`, recalculada a cada chamada; empates usam vendas e ID para manter uma resposta determinística. No cold start, a prioridade de categoria pode fazer a lista final ter scores fora de ordem global.

### Experiência: alterar estoque muda a resposta

```bash
python3 experiment.py
```

O programa copia o catálogo para uma pasta temporária, consulta `p001`, altera **somente o estoque de `p004`, de 5 para 0**, e consulta novamente no mesmo motor. Resultado esperado:

```text
antes:  [p004, p007, p002, p003, p005]
depois: [p007, p002, p003, p005]
catalogo_original_preservado: true
```

Assim, o notebook sem estoque deixa de ser recomendado imediatamente. O catálogo versionado fica preservado e as quatro chamadas de acesso da experiência são acrescentadas a `logs/experimento.jsonl`, separado da demonstração abaixo.

## 4. Como gerar o log com três chamadas

### Opção A — três chamadas HTTP ao módulo existente

Com o servidor da seção 1 iniciado, execute os comandos abaixo em outro terminal. Não execute o CLI no log padrão durante esta demonstração se quiser obter exatamente as contagens descritas.

```bash
curl -sS 'http://127.0.0.1:3000/api/v1/recomendacoes?produtoId=p001&usuarioId=sessao-demo-01&quantidade=5'
curl -sS 'http://127.0.0.1:3000/api/v1/recomendacoes?produtoId=p001&quantidade=5'
curl -sS -w '\nHTTP %{http_code}\n' 'http://127.0.0.1:3000/api/v1/recomendacoes?produtoId=p999'
```

Resultados esperados:

1. HTTP 200, estratégia `categoria_complementar`, IDs `[p002, p003, p004, p007, p005]`.
2. HTTP 200, estratégia `cold_start`, IDs `[p004, p007, p002, p003, p005]`.
3. HTTP 404, `detail.erro: produto_nao_encontrado`, referência `p999`.

Em um log inicialmente inexistente, isso gera **cinco linhas** em `logs/data_usage.jsonl`: duas funções na primeira recomendação, duas na segunda e somente `buscar_produto` no erro da terceira. O erro encerra o fluxo antes da busca de candidatos.

### Opção B — as mesmas três chamadas pelo terminal

Sem servidor ou dependências externas:

```bash
python3 demo.py
```

O programa realiza exatamente os três cenários acima pelo mesmo motor e acrescenta cinco linhas em **`logs/demo.jsonl`**, com `caller: CLI demo`. O erro da terceira chamada é esperado e apresentado em JSON; a demonstração termina normalmente.

### Abrir e entender o registro

```bash
cat logs/data_usage.jsonl
```

Para a opção B, use `cat logs/demo.jsonl`. No PowerShell, use `Get-Content` no lugar de `cat`.

Exemplo de uma linha (o horário real é gerado em UTC a cada chamada):

```json
{"timestamp":"2026-11-28T02:00:00+00:00","function":"buscar_produto","caller":"GET /api/v1/recomendacoes","parameters":{"produtoId":"p001"},"returned_count":1,"record_ids":["p001"],"status":"success","error":null}
```

Cada linha contém data/hora, função, rota ou ferramenta chamadora, parâmetros resumidos, quantidade de produtos retornados, seus IDs, sucesso/erro e a classe do erro quando houver. Na busca de candidatos, os parâmetros contêm categorias e IDs de produtos; **nomes de pessoas, sessões, entradas arbitrárias e mensagens de exceção não são copiados para o log**. O `usuarioId` nunca é registrado, e uma entrada que não segue o formato de ID de produto é representada por `[id_invalido]`.

O arquivo é aberto em modo **append (`a`)**, sem apagar linhas anteriores. Repetir a demonstração acrescenta outras cinco linhas; para avaliar uma execução isolada, escolha um nome de arquivo ainda não usado, por exemplo `python3 demo.py --log logs/turma-01.jsonl`. Na API, inicie o servidor com `DATA_USAGE_LOG=logs/turma-http-01.jsonl bentoml serve service:RecomendadorMarketplace --host 127.0.0.1 --port 3000` em um terminal POSIX. Os logs habituais do servidor BentoML continuam sendo exibidos no terminal.

Há também um registro real de referência versionado em [logs/exemplo_uso.jsonl](logs/exemplo_uso.jsonl), produzido pelo `demo.py`; ele permite conferir a estrutura mesmo antes de executar o módulo. Os arquivos gerados durante o uso são ignorados pelo Git, preservando apenas esse exemplo.

## 5. Como ver o resumo

Para o log HTTP da opção A:

```bash
python3 usage_summary.py --log logs/data_usage.jsonl
```

Para o log da opção B ou para o exemplo versionado:

```bash
python3 usage_summary.py --log logs/demo.jsonl
python3 usage_summary.py --log logs/exemplo_uso.jsonl
```

O relatório calcula os números a partir das linhas do arquivo: chamadas por função, erros totais/por função/por tipo, IDs solicitados como referência, produtos retornados com frequência e IDs do catálogo nunca retornados. Também informa os horários da primeira e da última chamada. Sem log, apresenta zero chamadas e todos os produtos como nunca retornados; uma linha inválida produz erro indicando o número da linha.

Resultados de **uma execução** das três chamadas:

| Indicador | Resultado |
|---|---|
| Chamadas às funções de acesso | 5 |
| `buscar_produto` | 3 chamadas, 1 erro |
| `buscar_candidatos` | 2 chamadas, 0 erros |
| Referências solicitadas | `p001`: 2; `p999`: 1 |
| Mais consultados, por retornos das funções | `p001`, `p002`, `p003`, `p004`, `p005`, `p007`: 2 retornos cada |
| Nunca retornados | `p006`, `p008`, `p009`, `p010`, `p011`, `p012`, `p013` |

**Critério de uso:** um produto é contado como consultado quando seu registro é devolvido por uma função ao motor; candidatos retornados contam mesmo se o limite final de recomendações os excluir. A leitura física do arquivo JSON percorre o catálogo, mas não significa que todos os registros sejam entregues ao módulo. O relatório lê diretamente o catálogo apenas como ferramenta administrativa para identificar os IDs nunca retornados, sem gerar chamadas artificiais de recomendação. As contagens consideram o catálogo atual; compare o exemplo com a versão fornecida nesta entrega.

## 6. Respostas (a), (b) e (c)

**(a)** Nas três chamadas demonstradas, `p001` é a referência mais solicitada, com duas consultas, e os registros `p001`, `p002`, `p003`, `p004`, `p005` e `p007` empatam com dois retornos cada, mostrando o uso das categorias, vendas, estoque e complementares de tecnologia. **(b)** `p006` e `p008` a `p013` nunca foram retornados: o primeiro foi filtrado por falta de estoque e os demais estão fora dos relacionamentos consultados, sugerindo ampliar os cenários de teste para casa e astronomia antes de concluir que esses dados são dispensáveis. **(c)** Houve um erro `ProductNotFoundError` porque `p999` foi consultado deliberadamente e não existe no catálogo; uma lista vazia para `p013`, por sua vez, é um resultado válido, não um erro.

## 7. Declaração de uso de IA generativa

Foi utilizado o Codex, da OpenAI, para auxiliar na adaptação do código, criação de dados sintéticos, documentação e testes desta entrega. O módulo executável usa regras e não chama serviços de IA generativa.

## Verificações adicionais e continuidade da AV1

Com o ambiente virtual ativo:

```bash
python -m pytest -q
```

Os testes verificam recomendação, cold start, dispensas, erros HTTP, log cumulativo, contagens do resumo, proteção de entradas no log, catálogo inválido/ausente, vendas zeradas, item sem semelhantes e alteração de estoque. Cada teste escreve em uma pasta temporária, sem contaminar os logs da avaliação.

Para conferir o caso sem semelhantes manualmente:

```bash
python3 cli.py p013 --log logs/sem_semelhantes.jsonl
```

Esperado: `recomendacoes: []`, com duas linhas de sucesso, sendo a última com `returned_count: 0`.

A dispensa da AV1 continua disponível:

```bash
curl -sS -X POST 'http://127.0.0.1:3000/api/v1/recomendacoes/dispensar' -H 'Content-Type: application/json' -d '{"produtoId":"p002","usuarioId":"sessao-demo-dispensa"}'
curl -sS 'http://127.0.0.1:3000/api/v1/recomendacoes?produtoId=p001&usuarioId=sessao-demo-dispensa'
```

`p002` não reaparece nessa sessão até reiniciar o servidor. A validação da dispensa consulta `buscar_produto` e gera sua própria linha de auditoria; a dispensa fica apenas na memória do processo. Parâmetros ausentes ou quantidade fora de 1 a 5 continuam gerando HTTP 400, antes de qualquer acesso ao catálogo.

### Docker opcional

```bash
docker compose up --build
```

O serviço usa a porta 3000 e monta `./logs` em `/app/logs`, preservando a auditoria no computador mesmo se o contêiner for recriado. Para encerrar, use `Ctrl+C` e `docker compose down`. Não é necessário Docker para avaliar o projeto.

### Organização

```text
api.py                   # rotas e validação do contrato HTTP
service.py               # serviço BentoML que hospeda a API
recommender.py           # regras de seleção e ranking
data_access.py           # duas funções de acesso ao catálogo
audit.py                 # gravação cumulativa em JSONL
cli.py                   # entrada pelo terminal
demo.py                  # três chamadas repetíveis
experiment.py            # alteração de estoque em cópia temporária
usage_summary.py         # resumo calculado a partir do log
data/catalogo.json       # 13 produtos inteiramente sintéticos
logs/exemplo_uso.jsonl    # cinco eventos reais de uma demonstração
tests/                   # testes da API, funções, log e relatório
```

O projeto não inclui treinamento, histórico real, CTR, painel, servidor de monitoramento nem garantias de desempenho em produção. O arquivo JSON é relido a cada acesso para tornar mudanças nos dados imediatamente demonstráveis; a auditoria usa um bloqueio entre threads do processo, sem infraestrutura externa.

**Identificação:** Gabriel Cavalcante Barros de Oliveira — 4º período regular. **Modalidade:** individual, conforme informado pelo participante.
