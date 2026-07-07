from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Team
from app.schemas import TeamMapCreateRequest, TeamMapResponse
from app.services.mapping_service import ensure_team_map

router = APIRouter(prefix='/api/v1', tags=['team-map'])


@router.post('/team-map', response_model=TeamMapResponse)
def create_team_map(
    payload: TeamMapCreateRequest,
    db: Session = Depends(get_db),
) -> TeamMapResponse:
    team = db.scalar(select(Team).where(Team.id == payload.team_id).limit(1))
    if team is None:
        raise HTTPException(status_code=404, detail='Team not found.')

    mapping = ensure_team_map(
        db,
        source=payload.source.strip().lower(),
        source_name=payload.source_name.strip(),
        team_id=payload.team_id,
    )
    db.commit()
    db.refresh(mapping)

    return TeamMapResponse(
        id=mapping.id,
        source=mapping.source,
        source_name=mapping.source_name,
        team_id=mapping.team_id,
    )
