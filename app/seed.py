from pathlib import Path

from sqlalchemy import select

from app.db import SessionLocal
from app.imports import import_csv, tenant_by_slug
from app.models import Product, Tenant, Warehouse

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "fixtures"

TENANTS = [
    {
        "slug": "larkfield",
        "name": "Larkfield Tools",
        "products": [
            ("BLT-0850", "Hex bolts M8x50"),
            ("WSH-0088", "Washers M8"),
            ("ANC-0010", "Wall anchors, 10 mm"),
        ],
        "warehouses": ["DOCK", "MAIN"],
    },
    {
        "slug": "northfield",
        "name": "Northfield Stores",
        "products": [
            ("TEA-0100", "Black tea 100 g"),
            ("MUG-0200", "Clay mug"),
        ],
        "warehouses": ["SHOP"],
    },
]


def seed() -> None:
    session = SessionLocal()
    try:
        for spec in TENANTS:
            tenant = session.scalar(select(Tenant).where(Tenant.slug == spec["slug"]))
            if tenant is None:
                tenant = Tenant(slug=spec["slug"], name=spec["name"])
                session.add(tenant)
                session.flush()
            for sku, name in spec["products"]:
                exists = session.scalar(
                    select(Product).where(Product.tenant_id == tenant.id, Product.sku == sku)
                )
                if exists is None:
                    session.add(Product(tenant_id=tenant.id, sku=sku, name=name))
            for code in spec["warehouses"]:
                exists = session.scalar(
                    select(Warehouse).where(
                        Warehouse.tenant_id == tenant.id, Warehouse.code == code
                    )
                )
                if exists is None:
                    session.add(Warehouse(tenant_id=tenant.id, code=code))
            session.flush()

        larkfield = tenant_by_slug(session, "larkfield")
        inventory = (FIXTURES / "larkfield-inventory.csv").read_bytes()
        sales = (FIXTURES / "larkfield-sales.csv").read_bytes()
        import_csv(session, larkfield, "inventory", inventory, "seed-inventory")
        import_csv(session, larkfield, "sales", sales, "seed-sales")
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    seed()
