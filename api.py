"""API HTTP do contrato descrito na AV1, montada pelo servidor BentoML."""
from __future__ import annotations

from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from recommender import ProductNotFoundError, RecommendationEngine
from data_access import CatalogDataError

app = FastAPI(
    title="Mockup — Módulo de Recomendação do Marketplace",
    version="1.0.0",
    description="API demonstrativa com catálogo e sinais sintéticos; não utiliza dados reais.",
)
engine = RecommendationEngine()


class DismissRequest(BaseModel):
    produtoId: str = Field(min_length=1, max_length=32, examples=["p002"])
    usuarioId: str = Field(min_length=1, max_length=64, examples=["sessao-demo-01"])


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Mapeia erros de contrato para HTTP 400, conforme a especificação da AV1."""
    return JSONResponse(
        status_code=400,
        content=jsonable_encoder({"erro": "parametro_ausente_ou_invalido", "detalhes": exc.errors()}),
    )


@app.get("/health", tags=["sistema"])
def health() -> dict[str, str]:
    return {"status": "ok", "servico": "recomendacao-marketplace"}


@app.get("/api/v1/recomendacoes", tags=["recomendacoes"])
def recommend(
    produtoId: str = Query(min_length=1, max_length=32, description="ID do produto aberto"),
    usuarioId: Optional[str] = Query(default=None, min_length=1, max_length=64, description="ID anonimizado da sessão; ausente ativa cold start"),
    quantidade: int = Query(default=5, ge=1, le=5, description="Quantidade desejada (1 a 5)"),
) -> dict:
    try:
        return engine.recommend(produtoId, usuarioId, quantidade, caller="GET /api/v1/recomendacoes")
    except ProductNotFoundError as exc:
        raise HTTPException(status_code=404, detail={"erro": "produto_nao_encontrado", "produtoId": str(exc)}) from exc
    except (CatalogDataError, OSError) as exc:
        raise HTTPException(status_code=503, detail={"erro": "dados_ou_log_indisponiveis"}) from exc


@app.post("/api/v1/recomendacoes/dispensar", status_code=200, tags=["recomendacoes"])
def dismiss(request: DismissRequest) -> dict[str, str]:
    try:
        return engine.dismiss(request.usuarioId, request.produtoId, caller="POST /api/v1/recomendacoes/dispensar")
    except ProductNotFoundError as exc:
        raise HTTPException(status_code=404, detail={"erro": "produto_nao_encontrado", "produtoId": str(exc)}) from exc
    except (CatalogDataError, OSError) as exc:
        raise HTTPException(status_code=503, detail={"erro": "dados_ou_log_indisponiveis"}) from exc
