from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import HealthResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=['health'])


@router.get('/health', response_model=HealthResponse)
def health(db: Session = Depends(get_db)) -> HealthResponse | JSONResponse:
    """Health check that verifies database connectivity."""
    try:
        db.execute(text('SELECT 1'))
        return HealthResponse(status='ok', database='ok')
    except Exception as exc:
        logger.error('Health check failed — database unreachable: %s', exc)
        return JSONResponse(
            status_code=503,
            content={'status': 'degraded', 'database': 'unreachable'},
        )
