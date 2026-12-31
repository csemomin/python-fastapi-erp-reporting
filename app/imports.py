import csv
import hashlib
import io
from datetime import date
from decimal import Decimal, InvalidOperation
from json import dumps

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ImportBatch, ImportRow, Movement, Product, Sale, Tenant, Warehouse

INVENTORY_HEADERS = [
    "sku",
    "warehouse",
    "movement_type",
    "quantity",
    "unit_cost",
    "occurred_on",
    "source_ref",
]
SALES_HEADERS = ["sku", "warehouse", "quantity", "sold_on", "invoice_ref"]
MOVEMENT_TYPES = {"receipt", "issue", "adjustment"}


class ImportError_(ValueError):
    pass


def file_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def tenant_by_slug(session: Session, slug: str) -> Tenant:
    tenant = session.scalar(select(Tenant).where(Tenant.slug == slug))
    if tenant is None:
        raise ImportError_("Unknown tenant")
    return tenant


def existing_import(
    session: Session, tenant_id: str, digest: str, idempotency_key: str | None
) -> ImportBatch | None:
    found = session.scalar(
        select(ImportBatch).where(
            ImportBatch.tenant_id == tenant_id, ImportBatch.file_hash == digest
        )
    )
    if found is not None:
        return found
    if idempotency_key:
        return session.scalar(
            select(ImportBatch).where(
                ImportBatch.tenant_id == tenant_id,
                ImportBatch.idempotency_key == idempotency_key,
            )
        )
    return None


def import_csv(
    session: Session,
    tenant: Tenant,
    kind: str,
    content: bytes,
    idempotency_key: str | None,
) -> tuple[ImportBatch, bool]:
    digest = file_hash(content)
    previous = existing_import(session, tenant.id, digest, idempotency_key)
    if previous is not None:
        if previous.kind != kind or previous.file_hash != digest:
            raise ImportError_("Idempotency-Key was already used with a different file")
        return previous, True

    text = content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    expected = INVENTORY_HEADERS if kind == "inventory" else SALES_HEADERS
    if reader.fieldnames is None or [name.strip() for name in reader.fieldnames] != expected:
        raise ImportError_(f"CSV headers must be {','.join(expected)}")

    batch = ImportBatch(
        tenant_id=tenant.id,
        kind=kind,
        file_hash=digest,
        idempotency_key=idempotency_key or None,
    )
    session.add(batch)
    session.flush()

    products = {
        product.sku: product
        for product in session.scalars(select(Product).where(Product.tenant_id == tenant.id))
    }
    warehouses = {
        warehouse.code: warehouse
        for warehouse in session.scalars(select(Warehouse).where(Warehouse.tenant_id == tenant.id))
    }
    seen_refs: set[str] = set()
    accepted = 0
    rejected = 0

    for index, raw in enumerate(reader, start=2):
        row = {key: (raw.get(key) or "").strip() for key in expected}
        error = (
            _apply_inventory(session, tenant, batch, row, products, warehouses, seen_refs)
            if kind == "inventory"
            else _apply_sale(session, tenant, batch, row, products, warehouses, seen_refs)
        )
        session.add(
            ImportRow(
                import_id=batch.id,
                line_no=index,
                status="rejected" if error else "accepted",
                error=error,
                payload=dumps(row),
            )
        )
        if error:
            rejected += 1
        else:
            accepted += 1

    batch.accepted = accepted
    batch.rejected = rejected
    session.flush()
    return batch, False


def _product_and_warehouse(
    row: dict[str, str],
    products: dict[str, Product],
    warehouses: dict[str, Warehouse],
) -> tuple[Product, Warehouse] | str:
    product = products.get(row["sku"])
    if product is None:
        return f"Unknown sku {row['sku']}"
    warehouse = warehouses.get(row["warehouse"])
    if warehouse is None:
        return f"Unknown warehouse {row['warehouse']}"
    return product, warehouse


def _decimal(value: str, field: str) -> Decimal | str:
    try:
        number = Decimal(value)
    except (InvalidOperation, ValueError):
        return f"{field} must be a number"
    return number


def _day(value: str, field: str) -> date | str:
    try:
        return date.fromisoformat(value)
    except ValueError:
        return f"{field} must be YYYY-MM-DD"


def _apply_inventory(
    session: Session,
    tenant: Tenant,
    batch: ImportBatch,
    row: dict[str, str],
    products: dict[str, Product],
    warehouses: dict[str, Warehouse],
    seen_refs: set[str],
) -> str | None:
    if not row["source_ref"]:
        return "source_ref is required"
    if row["source_ref"] in seen_refs:
        return "source_ref is repeated in this file"
    found = _product_and_warehouse(row, products, warehouses)
    if isinstance(found, str):
        return found
    product, warehouse = found
    if row["movement_type"] not in MOVEMENT_TYPES:
        return "movement_type must be receipt, issue or adjustment"
    quantity = _decimal(row["quantity"], "quantity")
    if isinstance(quantity, str):
        return quantity
    unit_cost = _decimal(row["unit_cost"], "unit_cost")
    if isinstance(unit_cost, str):
        return unit_cost
    occurred_on = _day(row["occurred_on"], "occurred_on")
    if isinstance(occurred_on, str):
        return occurred_on
    if unit_cost < 0:
        return "unit_cost cannot be negative"
    if row["movement_type"] in {"receipt", "issue"} and quantity <= 0:
        return "quantity must be greater than zero"
    if row["movement_type"] == "adjustment" and quantity == 0:
        return "adjustment quantity cannot be zero"
    already = session.scalar(
        select(Movement).where(
            Movement.tenant_id == tenant.id, Movement.source_ref == row["source_ref"]
        )
    )
    if already is not None:
        return "source_ref was already imported"
    signed = quantity if row["movement_type"] != "issue" else -quantity
    if row["movement_type"] == "adjustment":
        signed = quantity
    session.add(
        Movement(
            tenant_id=tenant.id,
            product_id=product.id,
            warehouse_id=warehouse.id,
            import_id=batch.id,
            movement_type=row["movement_type"],
            quantity=signed,
            unit_cost=unit_cost,
            occurred_on=occurred_on,
            source_ref=row["source_ref"],
        )
    )
    seen_refs.add(row["source_ref"])
    return None


def _apply_sale(
    session: Session,
    tenant: Tenant,
    batch: ImportBatch,
    row: dict[str, str],
    products: dict[str, Product],
    warehouses: dict[str, Warehouse],
    seen_refs: set[str],
) -> str | None:
    if not row["invoice_ref"]:
        return "invoice_ref is required"
    if row["invoice_ref"] in seen_refs:
        return "invoice_ref is repeated in this file"
    found = _product_and_warehouse(row, products, warehouses)
    if isinstance(found, str):
        return found
    product, warehouse = found
    quantity = _decimal(row["quantity"], "quantity")
    if isinstance(quantity, str):
        return quantity
    sold_on = _day(row["sold_on"], "sold_on")
    if isinstance(sold_on, str):
        return sold_on
    if quantity <= 0:
        return "quantity must be greater than zero"
    already = session.scalar(
        select(Sale).where(Sale.tenant_id == tenant.id, Sale.invoice_ref == row["invoice_ref"])
    )
    if already is not None:
        return "invoice_ref was already imported"
    session.add(
        Sale(
            tenant_id=tenant.id,
            product_id=product.id,
            warehouse_id=warehouse.id,
            import_id=batch.id,
            quantity=quantity,
            sold_on=sold_on,
            invoice_ref=row["invoice_ref"],
        )
    )
    seen_refs.add(row["invoice_ref"])
    return None
