"""Customer health back-test (Admin only).

POST   /admin/health/backtests            start a run (one at a time)
GET    /admin/health/backtests            settings check + recent runs
GET    /admin/health/backtests/{id}       one run: progress, summary
POST   /admin/health/backtests/{id}/stop  ask a running back-test to stop
GET    /admin/health/backtests/{id}/export  Excel report
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import models
from ..audit import write_audit
from ..database import SessionLocal, get_db
from ..deps import require_admin
from ..health import backtest
from ..health.reviewer import Gemini

router = APIRouter(prefix="/admin/health", tags=["health"])

# Background jobs open their own database session (tests swap this).
session_factory = SessionLocal
STALE = timedelta(minutes=20)      # a "running" row not touched for this long died with a restart
_IST = timezone(timedelta(hours=5, minutes=30))


class BacktestStart(BaseModel):
    as_of: date
    sample: int = Field(150, ge=0, le=2000)     # 0 = every active customer
    cap_inr: float = Field(100, gt=0, le=2000)
    window_days: int = Field(60, ge=30, le=120)


def _out(row: models.HealthBacktestRun, full: bool = False) -> dict:
    out = {"id": row.id, "as_of": row.as_of.isoformat(), "window_days": row.window_days, "sample": row.sample,
           "cap_inr": row.cap_inr, "status": row.status, "total": row.total, "done": row.done,
           "cost_inr": row.cost_inr, "models_used": row.models_used or {}, "summary": row.summary,
           "error": row.error,
           "created_at": row.created_at.replace(tzinfo=timezone.utc).isoformat() if row.created_at else None,
           "finished_at": row.finished_at.replace(tzinfo=timezone.utc).isoformat() if row.finished_at else None}
    return out


def _expire_stale(db: Session) -> None:
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - STALE
    for row in db.query(models.HealthBacktestRun).filter(models.HealthBacktestRun.status.in_(("running", "stopping"))):
        if (row.updated_at or row.created_at) and (row.updated_at or row.created_at) < cutoff:
            row.status, row.error = "failed", "Stopped when the server restarted. Start it again."
    db.commit()


@router.get("/backtests")
def list_backtests(db: Session = Depends(get_db), admin: models.User = Depends(require_admin)):
    _expire_stale(db)
    g = Gemini()
    rows = db.query(models.HealthBacktestRun).order_by(models.HealthBacktestRun.id.desc()).limit(10).all()
    today = datetime.now(_IST).date()
    return {"ready": g.ready, "stand_in": g.fake, "models": g.models,
            "latest_as_of": (today - timedelta(days=60)).isoformat(),
            "runs": [_out(r) for r in rows]}


@router.post("/backtests")
def start_backtest(payload: BacktestStart, tasks: BackgroundTasks, db: Session = Depends(get_db),
                   admin: models.User = Depends(require_admin)):
    _expire_stale(db)
    g = Gemini()
    if not g.ready:
        raise HTTPException(409, "AI isn't set up: add GEMINI_API_KEY in Render's Environment settings.")
    today = datetime.now(_IST).date()
    if payload.as_of > today - timedelta(days=payload.window_days):
        raise HTTPException(422, f"Pick a day at least {payload.window_days} days ago, so we can see what happened after it.")
    if db.query(models.HealthBacktestRun.id).filter(models.HealthBacktestRun.status.in_(("running", "stopping"))).first():
        raise HTTPException(409, "A back-test is already running. Wait for it or stop it first.")
    row = models.HealthBacktestRun(created_by=admin.id, as_of=payload.as_of, window_days=payload.window_days,
                                   sample=payload.sample, cap_inr=payload.cap_inr, status="running")
    db.add(row)
    write_audit(db, "health_backtest_started", admin, new={"as_of": payload.as_of.isoformat(), "sample": payload.sample,
                                                           "cap_inr": payload.cap_inr})
    db.commit()
    tasks.add_task(backtest.run, row.id, session_factory)
    return _out(row)


@router.get("/backtests/{run_id}")
def get_backtest(run_id: int, db: Session = Depends(get_db), admin: models.User = Depends(require_admin)):
    _expire_stale(db)
    row = db.get(models.HealthBacktestRun, run_id)
    if not row:
        raise HTTPException(404, "Back-test not found")
    return _out(row)


@router.post("/backtests/{run_id}/stop")
def stop_backtest(run_id: int, db: Session = Depends(get_db), admin: models.User = Depends(require_admin)):
    row = db.get(models.HealthBacktestRun, run_id)
    if not row:
        raise HTTPException(404, "Back-test not found")
    if row.status == "running":
        row.status = "stopping"
        db.commit()
    return _out(row)


@router.get("/backtests/{run_id}/export")
def export_backtest(run_id: int, db: Session = Depends(get_db), admin: models.User = Depends(require_admin)):
    row = db.get(models.HealthBacktestRun, run_id)
    if not row:
        raise HTTPException(404, "Back-test not found")
    if not row.rows:
        raise HTTPException(409, "This back-test has no results yet.")
    data = backtest.export_xlsx(db, row)
    name = f"health-backtest-{row.as_of.isoformat()}.xlsx"
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
