from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from .db import Base, engine, get_session
from .ev import compute_ev
from .models import EVModelVersion, Feature, Score
from .schemas import (
    BulkScoreUpsert,
    CSVCommitResponse,
    CSVPreviewResponse,
    CSVPreviewRow,
    EVBreakdown,
    EVModelCreate,
    EVModelRead,
    FeatureCreate,
    FeatureListResponse,
    FeatureRead,
    FeatureUpdate,
    ScoreRead,
)

DEFAULT_WEIGHTS = {"impact": 0.4, "reach": 0.35, "confidence": 0.25}

app = FastAPI(title="ev-backlog")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    Base.metadata.create_all(bind=engine)
    with Session(engine) as session:
        existing = session.scalar(select(EVModelVersion).where(EVModelVersion.is_active.is_(True)))
        if existing is None:
            model = EVModelVersion(name="Default", weights=DEFAULT_WEIGHTS, is_active=True)
            session.add(model)
            session.commit()


def get_active_model(session: Session) -> EVModelVersion:
    model = session.scalar(select(EVModelVersion).where(EVModelVersion.is_active.is_(True)))
    if model is None:
        raise HTTPException(status_code=404, detail="No active model")
    return model


def build_feature_response(feature: Feature, weights: dict[str, float]) -> FeatureRead:
    scores = {score.parameter_key: score.value for score in feature.scores}
    ev = None
    if scores:
        try:
            ev, _, _ = compute_ev(scores, feature.effort, weights)
        except ValueError:
            ev = None
    return FeatureRead(
        id=feature.id,
        title=feature.title,
        description=feature.description,
        external_id=feature.external_id,
        effort=feature.effort,
        created_at=feature.created_at,
        scores=[ScoreRead.model_validate(score) for score in feature.scores],
        ev=ev,
    )


@app.get("/models", response_model=list[EVModelRead])
def list_models(session: Session = Depends(get_session)) -> list[EVModelRead]:
    models = session.scalars(select(EVModelVersion).order_by(EVModelVersion.created_at.desc())).all()
    return [EVModelRead.model_validate(model) for model in models]


@app.post("/models", response_model=EVModelRead)
def create_model(payload: EVModelCreate, session: Session = Depends(get_session)) -> EVModelRead:
    model = EVModelVersion(name=payload.name, weights=payload.weights, is_active=False)
    session.add(model)
    session.commit()
    session.refresh(model)
    return EVModelRead.model_validate(model)


@app.post("/models/{model_id}/activate", response_model=EVModelRead)
def activate_model(model_id: int, session: Session = Depends(get_session)) -> EVModelRead:
    model = session.get(EVModelVersion, model_id)
    if model is None:
        raise HTTPException(status_code=404, detail="Model not found")
    session.execute(update(EVModelVersion).values(is_active=False))
    model.is_active = True
    session.commit()
    session.refresh(model)
    return EVModelRead.model_validate(model)


@app.get("/features", response_model=FeatureListResponse)
def list_features(session: Session = Depends(get_session)) -> FeatureListResponse:
    model = get_active_model(session)
    features = session.scalars(
        select(Feature).options(selectinload(Feature.scores)).order_by(Feature.created_at.desc())
    ).all()
    items = [build_feature_response(feature, model.weights) for feature in features]
    items.sort(key=lambda item: item.ev or 0.0, reverse=True)
    return FeatureListResponse(items=items)


@app.post("/features", response_model=FeatureRead)
def create_feature(payload: FeatureCreate, session: Session = Depends(get_session)) -> FeatureRead:
    model = get_active_model(session)
    feature = Feature(
        title=payload.title,
        description=payload.description,
        external_id=payload.external_id,
        effort=payload.effort,
    )
    session.add(feature)
    session.commit()
    session.refresh(feature)
    return build_feature_response(feature, model.weights)


@app.get("/features/{feature_id}", response_model=FeatureRead)
def get_feature(feature_id: int, session: Session = Depends(get_session)) -> FeatureRead:
    model = get_active_model(session)
    feature = session.scalar(
        select(Feature).options(selectinload(Feature.scores)).where(Feature.id == feature_id)
    )
    if feature is None:
        raise HTTPException(status_code=404, detail="Feature not found")
    return build_feature_response(feature, model.weights)


@app.put("/features/{feature_id}", response_model=FeatureRead)
def update_feature(feature_id: int, payload: FeatureUpdate, session: Session = Depends(get_session)) -> FeatureRead:
    model = get_active_model(session)
    feature = session.get(Feature, feature_id)
    if feature is None:
        raise HTTPException(status_code=404, detail="Feature not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(feature, field, value)
    session.commit()
    session.refresh(feature)
    feature = session.scalar(
        select(Feature).options(selectinload(Feature.scores)).where(Feature.id == feature_id)
    )
    return build_feature_response(feature, model.weights)


@app.delete("/features/{feature_id}")
def delete_feature(feature_id: int, session: Session = Depends(get_session)) -> dict[str, str]:
    feature = session.get(Feature, feature_id)
    if feature is None:
        raise HTTPException(status_code=404, detail="Feature not found")
    session.delete(feature)
    session.commit()
    return {"status": "deleted"}


@app.post("/scores/bulk")
def bulk_upsert_scores(payload: BulkScoreUpsert, session: Session = Depends(get_session)) -> dict[str, int]:
    created = 0
    updated = 0
    for item in payload.items:
        score = session.scalar(
            select(Score).where(
                Score.feature_id == item.feature_id, Score.parameter_key == item.parameter_key
            )
        )
        if score is None:
            score = Score(
                feature_id=item.feature_id, parameter_key=item.parameter_key, value=item.value
            )
            session.add(score)
            created += 1
        else:
            score.value = item.value
            updated += 1
    session.commit()
    return {"created": created, "updated": updated}


@app.get("/features/{feature_id}/ev", response_model=EVBreakdown)
def ev_breakdown(feature_id: int, session: Session = Depends(get_session)) -> EVBreakdown:
    model = get_active_model(session)
    feature = session.scalar(
        select(Feature).options(selectinload(Feature.scores)).where(Feature.id == feature_id)
    )
    if feature is None:
        raise HTTPException(status_code=404, detail="Feature not found")
    scores = {score.parameter_key: score.value for score in feature.scores}
    ev, numerator, components = compute_ev(scores, feature.effort, model.weights)
    return EVBreakdown(
        feature_id=feature.id,
        effort=feature.effort,
        ev=ev,
        numerator=numerator,
        components=[
            {
                "parameter_key": component.parameter_key,
                "score": component.score,
                "weight": component.weight,
                "weighted_log": round(component.weighted_log, 6),
            }
            for component in components
        ],
    )


@app.post("/csv/import/preview", response_model=CSVPreviewResponse)
def csv_import_preview(file: UploadFile = File(...), session: Session = Depends(get_session)) -> CSVPreviewResponse:
    model = get_active_model(session)
    content = file.file.read().decode("utf-8")
    reader = csv.DictReader(io.StringIO(content))
    rows: list[CSVPreviewRow] = []
    for idx, row in enumerate(reader, start=2):
        errors: list[str] = []
        title = row.get("title")
        effort_raw = row.get("effort")
        if not title:
            errors.append("title is required")
        try:
            effort_value = int(effort_raw)
            if effort_value < 1 or effort_value > 5:
                errors.append("effort must be 1-5")
        except (TypeError, ValueError):
            errors.append("effort must be an integer")
        for key in model.weights.keys():
            try:
                score_value = int(row.get(key, ""))
                if score_value < 1 or score_value > 5:
                    errors.append(f"{key} must be 1-5")
            except (TypeError, ValueError):
                errors.append(f"{key} must be an integer")
        rows.append(CSVPreviewRow(row_number=idx, data=row, errors=errors))
    return CSVPreviewResponse(rows=rows, has_errors=any(row.errors for row in rows))


@app.post("/csv/import/commit", response_model=CSVCommitResponse)
def csv_import_commit(file: UploadFile = File(...), session: Session = Depends(get_session)) -> CSVCommitResponse:
    model = get_active_model(session)
    content = file.file.read().decode("utf-8")
    reader = csv.DictReader(io.StringIO(content))
    created = 0
    updated = 0
    for row in reader:
        title = row.get("title")
        if not title:
            raise HTTPException(status_code=400, detail="title is required")
        external_id = row.get("external_id") or None
        try:
            effort = int(row.get("effort", 1))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="effort must be an integer")
        if effort < 1 or effort > 5:
            raise HTTPException(status_code=400, detail="effort must be 1-5")
        feature = None
        if external_id:
            feature = session.scalar(select(Feature).where(Feature.external_id == external_id))
        if feature is None:
            feature = Feature(
                title=title,
                description=row.get("description"),
                external_id=external_id,
                effort=effort,
            )
            session.add(feature)
            session.flush()
            created += 1
        else:
            feature.title = title
            feature.description = row.get("description")
            feature.effort = effort
            updated += 1
        for key in model.weights.keys():
            try:
                value = int(row.get(key, 1))
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail=f"{key} must be an integer")
            if value < 1 or value > 5:
                raise HTTPException(status_code=400, detail=f"{key} must be 1-5")
            score = session.scalar(
                select(Score).where(
                    Score.feature_id == feature.id, Score.parameter_key == key
                )
            )
            if score is None:
                session.add(Score(feature_id=feature.id, parameter_key=key, value=value))
            else:
                score.value = value
    session.commit()
    return CSVCommitResponse(created=created, updated=updated)


@app.get("/csv/export")
def csv_export(session: Session = Depends(get_session)) -> Response:
    model = get_active_model(session)
    features = session.scalars(select(Feature).options(selectinload(Feature.scores))).all()
    items = [build_feature_response(feature, model.weights) for feature in features]
    items.sort(key=lambda item: item.ev or 0.0, reverse=True)
    output = io.StringIO()
    fieldnames = ["title", "description", "external_id", "effort", *model.weights.keys(), "ev"]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for item in items:
        scores = {score.parameter_key: score.value for score in item.scores}
        row = {
            "title": item.title,
            "description": item.description or "",
            "external_id": item.external_id or "",
            "effort": item.effort,
            **scores,
            "ev": item.ev or 0.0,
        }
        writer.writerow(row)
    return Response(content=output.getvalue(), media_type="text/csv")
