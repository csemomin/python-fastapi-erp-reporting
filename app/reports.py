from calendar import monthrange
from datetime import date
from decimal import Decimal

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models import ImportRow, Movement, Product, Sale, Tenant, Warehouse
from app.schemas import (
    MovementLine,
    MovementPage,
    ReconciliationLine,
    ReconciliationPage,
    RejectedPage,
    RejectedRow,
    ValuationLine,
    ValuationPage,
)


def _page(page: int, page_size: int) -> tuple[int, int]:
    if page < 1:
        raise ValueError("page must be at least 1")
    if page_size < 1 or page_size > 100:
        raise ValueError("page_size must be between 1 and 100")
    return page, page_size


def rejected_rows(
    session: Session, tenant: Tenant, import_id: str, page: int, page_size: int
) -> RejectedPage:
    page, page_size = _page(page, page_size)
    query = (
        select(ImportRow)
        .join(ImportRow.batch)
        .where(ImportRow.import_id == import_id, ImportRow.status == "rejected")
        .where(ImportRow.batch.has(tenant_id=tenant.id))
        .order_by(ImportRow.line_no)
    )
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.scalars(query.offset((page - 1) * page_size).limit(page_size)).all()
    return RejectedPage(
        page=page,
        page_size=page_size,
        total=total,
        items=[
            RejectedRow(line_no=row.line_no, error=row.error or "", payload=row.payload)
            for row in rows
        ],
    )


def month_bounds(year: int, month: int) -> tuple[date, date]:
    if month < 1 or month > 12:
        raise ValueError("month must be between 1 and 12")
    last = monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last)


def stock_movements(
    session: Session, tenant: Tenant, year: int, month: int, page: int, page_size: int
) -> MovementPage:
    page, page_size = _page(page, page_size)
    start, end = month_bounds(year, month)
    grouped: Select = (
        select(
            Product.sku,
            Warehouse.code,
            func.coalesce(
                func.sum(Movement.quantity).filter(Movement.movement_type == "receipt"), 0
            ).label("receipts"),
            func.coalesce(
                func.sum(-Movement.quantity).filter(Movement.movement_type == "issue"), 0
            ).label("issues"),
            func.coalesce(
                func.sum(Movement.quantity).filter(Movement.movement_type == "adjustment"), 0
            ).label("adjustments"),
            func.coalesce(func.sum(Movement.quantity), 0).label("net_quantity"),
        )
        .join(Product, Product.id == Movement.product_id)
        .join(Warehouse, Warehouse.id == Movement.warehouse_id)
        .where(
            Movement.tenant_id == tenant.id,
            Movement.occurred_on >= start,
            Movement.occurred_on <= end,
        )
        .group_by(Product.sku, Warehouse.code)
        .order_by(Product.sku, Warehouse.code)
    )
    total = session.scalar(select(func.count()).select_from(grouped.subquery())) or 0
    rows = session.execute(grouped.offset((page - 1) * page_size).limit(page_size)).all()
    return MovementPage(
        page=page,
        page_size=page_size,
        total=total,
        year=year,
        month=month,
        items=[
            MovementLine(
                sku=row.sku,
                warehouse=row.code,
                receipts=Decimal(row.receipts),
                issues=Decimal(row.issues),
                adjustments=Decimal(row.adjustments),
                net_quantity=Decimal(row.net_quantity),
            )
            for row in rows
        ],
    )


def valuation(
    session: Session, tenant: Tenant, as_of: date, page: int, page_size: int
) -> ValuationPage:
    page, page_size = _page(page, page_size)
    grouped = (
        select(
            Product.sku,
            Warehouse.code,
            func.coalesce(func.sum(Movement.quantity), 0).label("quantity"),
            func.coalesce(func.sum(Movement.quantity * Movement.unit_cost), 0).label("value"),
        )
        .join(Product, Product.id == Movement.product_id)
        .join(Warehouse, Warehouse.id == Movement.warehouse_id)
        .where(Movement.tenant_id == tenant.id, Movement.occurred_on <= as_of)
        .group_by(Product.sku, Warehouse.code)
        .order_by(Product.sku, Warehouse.code)
    )
    total = session.scalar(select(func.count()).select_from(grouped.subquery())) or 0
    total_value = session.scalar(
        select(func.coalesce(func.sum(Movement.quantity * Movement.unit_cost), 0)).where(
            Movement.tenant_id == tenant.id, Movement.occurred_on <= as_of
        )
    ) or Decimal("0")
    rows = session.execute(grouped.offset((page - 1) * page_size).limit(page_size)).all()
    return ValuationPage(
        page=page,
        page_size=page_size,
        total=total,
        as_of=as_of,
        total_value=Decimal(total_value),
        items=[
            ValuationLine(
                sku=row.sku,
                warehouse=row.code,
                quantity=Decimal(row.quantity),
                value=Decimal(row.value),
            )
            for row in rows
        ],
    )


def reconciliation(
    session: Session, tenant: Tenant, year: int, month: int, page: int, page_size: int
) -> ReconciliationPage:
    page, page_size = _page(page, page_size)
    start, end = month_bounds(year, month)
    sales = (
        select(
            Sale.product_id,
            Sale.warehouse_id,
            func.sum(Sale.quantity).label("sales_quantity"),
        )
        .where(Sale.tenant_id == tenant.id, Sale.sold_on >= start, Sale.sold_on <= end)
        .group_by(Sale.product_id, Sale.warehouse_id)
        .subquery()
    )
    issues = (
        select(
            Movement.product_id,
            Movement.warehouse_id,
            func.sum(-Movement.quantity).label("issued_quantity"),
        )
        .where(
            Movement.tenant_id == tenant.id,
            Movement.movement_type == "issue",
            Movement.occurred_on >= start,
            Movement.occurred_on <= end,
        )
        .group_by(Movement.product_id, Movement.warehouse_id)
        .subquery()
    )
    keys = (
        select(sales.c.product_id, sales.c.warehouse_id)
        .union(select(issues.c.product_id, issues.c.warehouse_id))
        .subquery()
    )
    grouped = (
        select(
            Product.sku,
            Warehouse.code,
            func.coalesce(sales.c.sales_quantity, 0).label("sales_quantity"),
            func.coalesce(issues.c.issued_quantity, 0).label("issued_quantity"),
        )
        .select_from(keys)
        .join(Product, Product.id == keys.c.product_id)
        .join(Warehouse, Warehouse.id == keys.c.warehouse_id)
        .outerjoin(
            sales,
            (sales.c.product_id == keys.c.product_id)
            & (sales.c.warehouse_id == keys.c.warehouse_id),
        )
        .outerjoin(
            issues,
            (issues.c.product_id == keys.c.product_id)
            & (issues.c.warehouse_id == keys.c.warehouse_id),
        )
        .order_by(Product.sku, Warehouse.code)
    )
    total = session.scalar(select(func.count()).select_from(grouped.subquery())) or 0
    rows = session.execute(grouped.offset((page - 1) * page_size).limit(page_size)).all()
    items = []
    for row in rows:
        sales_quantity = Decimal(row.sales_quantity)
        issued_quantity = Decimal(row.issued_quantity)
        items.append(
            ReconciliationLine(
                sku=row.sku,
                warehouse=row.code,
                sales_quantity=sales_quantity,
                issued_quantity=issued_quantity,
                difference=sales_quantity - issued_quantity,
            )
        )
    return ReconciliationPage(
        page=page, page_size=page_size, total=total, year=year, month=month, items=items
    )
