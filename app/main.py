from datetime import date
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.imports import ImportError_, import_csv, tenant_by_slug
from app.models import ImportBatch, Tenant
from app.reports import reconciliation, rejected_rows, stock_movements, valuation
from app.schemas import (
    ImportResult,
    MovementPage,
    ReconciliationPage,
    RejectedPage,
    ValuationPage,
)

app = FastAPI(
    title="ERP reporting",
    description="Import inventory and sales CSV files and read stock reports.",
)


def current_tenant(
    session: Annotated[Session, Depends(get_session)],
    x_tenant: Annotated[str | None, Header()] = None,
) -> Tenant:
    if not x_tenant:
        raise HTTPException(status_code=400, detail="X-Tenant is required")
    try:
        return tenant_by_slug(session, x_tenant)
    except ImportError_ as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/imports/{kind}", response_model=ImportResult)
async def create_import(
    kind: Literal["inventory", "sales"],
    session: Annotated[Session, Depends(get_session)],
    tenant: Annotated[Tenant, Depends(current_tenant)],
    file: UploadFile = File(),
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> ImportResult:
    content = await file.read()
    try:
        batch, repeated = import_csv(session, tenant, kind, content, idempotency_key)
    except ImportError_ as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except UnicodeDecodeError as error:
        raise HTTPException(status_code=400, detail="CSV must be UTF-8") from error
    return ImportResult(
        id=batch.id,
        kind=batch.kind,
        accepted=batch.accepted,
        rejected=batch.rejected,
        repeated=repeated,
        created_at=batch.created_at,
    )


@app.get("/api/v1/imports/{import_id}", response_model=ImportResult)
def read_import(
    import_id: str,
    session: Annotated[Session, Depends(get_session)],
    tenant: Annotated[Tenant, Depends(current_tenant)],
) -> ImportResult:
    batch = session.scalar(
        select(ImportBatch).where(ImportBatch.id == import_id, ImportBatch.tenant_id == tenant.id)
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Import not found")
    return ImportResult(
        id=batch.id,
        kind=batch.kind,
        accepted=batch.accepted,
        rejected=batch.rejected,
        repeated=False,
        created_at=batch.created_at,
    )


@app.get("/api/v1/imports/{import_id}/rejects", response_model=RejectedPage)
def read_rejects(
    import_id: str,
    session: Annotated[Session, Depends(get_session)],
    tenant: Annotated[Tenant, Depends(current_tenant)],
    page: int = Query(1),
    page_size: int = Query(20),
) -> RejectedPage:
    batch = session.scalar(
        select(ImportBatch).where(ImportBatch.id == import_id, ImportBatch.tenant_id == tenant.id)
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Import not found")
    try:
        return rejected_rows(session, tenant, import_id, page, page_size)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.get("/api/v1/reports/stock-movements", response_model=MovementPage)
def read_movements(
    session: Annotated[Session, Depends(get_session)],
    tenant: Annotated[Tenant, Depends(current_tenant)],
    year: int,
    month: int,
    page: int = Query(1),
    page_size: int = Query(20),
) -> MovementPage:
    try:
        return stock_movements(session, tenant, year, month, page, page_size)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.get("/api/v1/reports/valuation", response_model=ValuationPage)
def read_valuation(
    session: Annotated[Session, Depends(get_session)],
    tenant: Annotated[Tenant, Depends(current_tenant)],
    as_of: date,
    page: int = Query(1),
    page_size: int = Query(20),
) -> ValuationPage:
    try:
        return valuation(session, tenant, as_of, page, page_size)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.get("/api/v1/reports/reconciliation", response_model=ReconciliationPage)
def read_reconciliation(
    session: Annotated[Session, Depends(get_session)],
    tenant: Annotated[Tenant, Depends(current_tenant)],
    year: int,
    month: int,
    page: int = Query(1),
    page_size: int = Query(20),
) -> ReconciliationPage:
    try:
        return reconciliation(session, tenant, year, month, page, page_size)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
