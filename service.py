"""Serviço BentoML que hospeda as rotas REST do mockup."""
import bentoml

from api import app


@bentoml.service(name="recomendador_marketplace")
@bentoml.asgi_app(app, path="/")
class RecomendadorMarketplace:
    """Serviço BentoML com contrato HTTP definido pela AV1."""

    @bentoml.api
    def versao(self) -> dict[str, str]:
        return {"servico": "recomendador_marketplace", "versao": "1.0.0", "servidor": "BentoML"}
