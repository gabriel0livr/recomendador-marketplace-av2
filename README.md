# Mockup — Módulo de Recomendação do Marketplace

Mockup executável da **Trilha A (recomendação / ranqueamento)**, derivado da AV1 do projeto *Módulo de Recomendação de Produtos (Marketplace)*. O serviço usa **BentoML** para subir a aplicação HTTP e implementa apenas o caminho feliz e alguns erros observáveis do contrato. Catálogo, vendas e relações de coocorrência são **inteiramente sintéticos**; não há integração com marketplace real, dados de clientes, modelo treinado ou persistência.

## Identificação da squad

- **Grupo:** `Individual (sem grupo)`
- **Projeto:** Módulo de Recomendação de Produtos (Marketplace)
- **Membros e turma:** `Gabriel Cavalcante Barros de Oliveira — 4º período regular`
- **Repositório GitHub:** `https://github.com/gabriel0livr/recomendador-marketplace-av2`

## O que está demonstrado

- Entrada `produtoId` e resposta com até cinco recomendações, score e motivo.
- Ordenação determinística por vendas e, para sessão identificada, um sinal sintético de coocorrência.
- Cold start quando `usuarioId` não é enviado: mais vendidos da categoria, completando com a categoria-pai.
- Neste mockup, a presença de usuarioId apenas seleciona a estratégia de coocorrência; não consulta histórico real por usuário.
- Filtro de produtos sem estoque.
- Dispensa de item persistida somente na memória do processo e limitada ao mesmo `usuarioId` anonimizado.
- Contrato visível em JSON; documentação interativa em `/docs`.

## Rastreabilidade AV1 → mockup

| Requisito AV1 | Endpoint ou ferramenta | Comportamento demonstrado / limite |
|---|---|---|
| RF-01 — mesma categoria e completar com categoria-pai | `GET /api/v1/recomendacoes` | Prioriza a categoria do produto; acrescenta a categoria-pai quando necessário. Score decrescente. |
| RF-02 — itens complementares | `GET /api/v1/recomendacoes?usuarioId=...` | O catálogo contém coocorrências sintéticas; o ranking inclui um complementar disponível quando há algum. |
| RF-03 — cold start | `GET /api/v1/recomendacoes` sem `usuarioId` | Ordena por vendas da categoria e completa com a categoria-pai. |
| RF-04 — dispensar recomendação | `POST /api/v1/recomendacoes/dispensar` | Exclui o produto das chamadas subsequentes com o mesmo `usuarioId`, até reiniciar o servidor. Estado volátil em memória. |
| RF-05 — atualização dinâmica | `GET /api/v1/recomendacoes` | Cada chamada calcula a lista para o `produtoId` informado, sem cache. |
| RF-06 — apenas itens em estoque | `GET /api/v1/recomendacoes` | Filtra `estoque == 0` antes de devolver a resposta. |
| RNF-03 — privacidade | Parâmetro `usuarioId` | Só aceita um identificador opaco; o dataset não contém PII. O mockup não grava identificadores em base de dados. |
| RNF-05 — observabilidade | Logs do servidor BentoML | O servidor regista chamadas no terminal; não há auditoria persistente de exibição/clique nem cálculo de CTR nesta entrega. |
| RNF-06 — portabilidade | `Dockerfile` e `docker-compose.yml` | Execução containerizada demonstrável; não equivale a uma implantação de produção. |
| RNF-01/02/04 — desempenho, disponibilidade e escala | Não implementados como garantias | O mockup não comprova 300 ms p95/500 rps, 99,5% de disponibilidade ou escala horizontal. |

## Contrato HTTP

### Recomendações

`GET /api/v1/recomendacoes?produtoId=p001&usuarioId=sessao-demo-01&quantidade=5`

| Campo | Local | Obrigatório | Regra |
|---|---|---:|---|
| `produtoId` | query | Sim | ID do produto aberto no catálogo sintético |
| `usuarioId` | query | Não | ID anonimizado/da sessão; omitir para ativar cold start |
| `quantidade` | query | Não | Inteiro de 1 a 5; padrão 5 |

Exemplo de resposta `200` (valores dependem do catálogo fixo):

```json
{
  "produtoId": "p001",
  "estrategia": "categoria_complementar",
  "recomendacoes": [
    {
      "produtoId": "p002",
      "nome": "Mouse sem fio Nimbus",
      "categoria": "perifericos",
      "preco": 89.9,
      "score": 0.5542,
      "motivo": "complementar"
    }
  ]
}
```

Sem `usuarioId`, `estrategia` é `cold_start`. Os erros de produto inexistente são `404`; parâmetros ausentes ou fora das regras de validação são `400`, conforme a AV1. `GET /health` indica estado do serviço. A interface navegável/OpenAPI fica em `http://localhost:3000/docs`.

### Dispensar recomendação

`POST /api/v1/recomendacoes/dispensar`

```json
{"produtoId":"p002","usuarioId":"sessao-demo-01"}
```

Resposta: `{"usuarioId":"sessao-demo-01","produtoId":"p002","estado":"dispensado"}`. O valor de `usuarioId` deve ser pseudónimo, nunca nome, email ou outro dado pessoal. Os dados de sessão são apagados quando o processo reinicia.

## Pré-requisitos

- Python 3.11 (ou versão compatível com BentoML 1.4)
- Git
- Opcional: Docker e Docker Compose

## Instalar e subir localmente

Na raiz clonada do repositório:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
bentoml serve service:RecomendadorMarketplace --host 0.0.0.0 --port 3000
```

A API ficará em `http://localhost:3000`; documentação em `http://localhost:3000/docs`. Para verificar a inicialização, abra outro terminal e execute:

```bash
curl -i http://localhost:3000/health
```

Esperado: `HTTP/1.1 200 OK` e JSON com `"status":"ok"`.

## Três casos de teste para o docente

Com o servidor em execução, copie e cole cada comando. As verificações abaixo usam `python` apenas para ler JSON e produzem `OK` se o contrato observado estiver correto.

### Caso 1 — sessão com histórico sintético: categoria, complementar e estoque

```bash
curl -fsS 'http://localhost:3000/api/v1/recomendacoes?produtoId=p001&usuarioId=docente-caso-1&quantidade=5' | python -c 'import json,sys; r=json.load(sys.stdin); ids=[x["produtoId"] for x in r["recomendacoes"]]; assert r["estrategia"] == "categoria_complementar"; assert "p001" not in ids; assert set(ids) & {"p002","p003"}; assert "p006" not in ids; assert [x["score"] for x in r["recomendacoes"]] == sorted([x["score"] for x in r["recomendacoes"]], reverse=True); print("OK — categoria/complementar, score decrescente e estoque filtrado")'
```

**Esperado:** `OK — categoria/complementar, score decrescente e estoque filtrado`.

### Caso 2 — cold start: mais vendidos e complementação da lista

```bash
curl -fsS 'http://localhost:3000/api/v1/recomendacoes?produtoId=p001&quantidade=5' | python -c 'import json,sys; r=json.load(sys.stdin); ids=[x["produtoId"] for x in r["recomendacoes"]]; assert r["estrategia"] == "cold_start"; assert ids[:2] == ["p004","p007"]; assert "p006" not in ids; assert len(ids) == 5; print("OK — cold start pelos mais vendidos e sem produtos sem estoque")'
```

**Esperado:** `OK — cold start pelos mais vendidos e sem produtos sem estoque`.

### Caso 3 — dispensar: produto não volta na mesma sessão

```bash
curl -fsS -X POST 'http://localhost:3000/api/v1/recomendacoes/dispensar' -H 'Content-Type: application/json' -d '{"produtoId":"p002","usuarioId":"docente-caso-3"}' && curl -fsS 'http://localhost:3000/api/v1/recomendacoes?produtoId=p001&usuarioId=docente-caso-3&quantidade=5' | python -c 'import json,sys; r=json.load(sys.stdin); ids=[x["produtoId"] for x in r["recomendacoes"]]; assert "p002" not in ids; print("OK — item dispensado não reaparece na sessão")'
```

**Esperado:** a primeira resposta termina em `"estado":"dispensado"`; a segunda imprime `OK — item dispensado não reaparece na sessão`.

### Testes automatizados adicionais

```bash
pytest -q
```

Esperado: `4 passed`.

## Docker (opcional)

```bash
docker compose up --build
```

A API ficará em `http://localhost:3000`. Para encerrar: `Ctrl+C` e `docker compose down`.

## Estrutura

```text
.
├── api.py                 # rotas HTTP e validação
├── service.py             # serviço BentoML
├── recommender.py         # lógica determinística/mock
├── data/catalogo.json    # 12 produtos sintéticos
├── tests/test_api.py     # quatro testes automatizados
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

## Como reproduzir a partir do GitHub

```bash
git clone <URL_DO_REPOSITORIO>
cd <NOME_DO_REPOSITORIO>
```

Depois siga os comandos da secção **Instalar e subir localmente**. Para esta versão ser publicada no GitHub, substituir os campos de identificação no início deste README e colocar o URL real do repositório.
