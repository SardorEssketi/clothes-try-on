from app.engines.base import GenerationResult, OutfitItem, TryOnEngine
from app.engines.mock_engine import MockEngine


def get_engine(real: bool = False) -> TryOnEngine:
    """MockEngine unless the caller explicitly passes real=True (the --real flag).

    Real generations should go through app.budget.build_service, which adds the
    caps, cache and usage log around the engine.
    """
    if not real:
        return MockEngine()
    from app.budget.service import build_service
    return build_service(real=True).engine


__all__ = ["GenerationResult", "OutfitItem", "TryOnEngine", "MockEngine", "get_engine"]
