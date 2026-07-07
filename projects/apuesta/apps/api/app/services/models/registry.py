"""Model registry — factory for prediction models.

Uses lazy imports to avoid circular dependency with modeling_service.
"""
from __future__ import annotations

from functools import lru_cache

from app.services.models.base import PredictionModel


@lru_cache(maxsize=4)
def get_model(name: str) -> PredictionModel:
    """Get a prediction model instance by name.

    Raises ValueError if the model is not registered.
    Imports are deferred to avoid circular dependency with modeling_service.
    """
    if name == 'poisson':
        from app.services.models.poisson_model import PoissonModel
        return PoissonModel()
    elif name == 'dixon_coles':
        from app.services.models.dixon_coles_model import DixonColesModel
        return DixonColesModel()
    else:
        raise ValueError(f"Unknown model '{name}'. Available: poisson, dixon_coles")
