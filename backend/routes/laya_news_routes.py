"""
Rotas FastAPI para o Laya News Sentinel (Escudo de Noticias Macro/Cripto — System 1).
"""
from fastapi import APIRouter, Query
from services.laya_news_sentinel import laya_news_sentinel

router = APIRouter(prefix="/api/v1/laya", tags=["Laya News Sentinel"])


@router.get("/news-sentinel")
async def get_laya_news_sentinel():
    """Retorna o estado atual do escudo de noticias e as manchetes classificadas pela Laya."""
    return laya_news_sentinel.get_status()


@router.post("/news-sentinel/scan")
async def trigger_laya_news_scan(
    allow_neural: bool = Query(default=True, description="Usa o modelo Laya Neural 0.4.31 na CPU"),
):
    """Executa uma varredura imediata dos feeds RSS e classifica com a Laya System 1."""
    return await laya_news_sentinel.scan_once(allow_neural=allow_neural)
