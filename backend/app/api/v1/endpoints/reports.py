from __future__ import annotations

import csv
import io
import json

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, DbDep
from app.schemas.common import Envelope, ok
from app.services import backtest_service

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/{backtest_id}", response_model=Envelope[dict])
async def get_report(db: DbDep, user: CurrentUser, backtest_id: int) -> Envelope[dict]:
    _, report, _ = await backtest_service.get_results(db, user.id, backtest_id)
    return ok({"metrics": report.metrics, "equity_curve": report.equity_curve})


@router.get("/{backtest_id}/export")
async def export_report(
    db: DbDep, user: CurrentUser, backtest_id: int, format: str = "json"
) -> StreamingResponse:
    """Export metrics + trades as JSON or CSV (PDF via reportlab is a follow-up)."""
    _, report, trades = await backtest_service.get_results(db, user.id, backtest_id)

    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            ["side", "entry_time", "entry_price", "exit_time", "exit_price", "pnl", "pnl_pct"]
        )
        for t in trades:
            writer.writerow(
                [t.side, t.entry_time, t.entry_price, t.exit_time, t.exit_price, t.pnl, t.pnl_pct]
            )
        buf.seek(0)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=backtest_{backtest_id}.csv"},
        )

    payload = json.dumps({"metrics": report.metrics, "equity_curve": report.equity_curve})
    return StreamingResponse(
        iter([payload]),
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename=backtest_{backtest_id}.json"},
    )
