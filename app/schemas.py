from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


class ImportResult(BaseModel):
    id: str
    kind: str
    accepted: int
    rejected: int
    repeated: bool
    created_at: datetime


class RejectedRow(BaseModel):
    line_no: int
    error: str
    payload: str


class Page(BaseModel):
    page: int
    page_size: int
    total: int


class RejectedPage(Page):
    items: list[RejectedRow]


class MovementLine(BaseModel):
    sku: str
    warehouse: str
    receipts: Decimal
    issues: Decimal
    adjustments: Decimal
    net_quantity: Decimal


class MovementPage(Page):
    year: int
    month: int
    items: list[MovementLine]


class ValuationLine(BaseModel):
    sku: str
    warehouse: str
    quantity: Decimal
    value: Decimal


class ValuationPage(Page):
    as_of: date
    total_value: Decimal
    items: list[ValuationLine]


class ReconciliationLine(BaseModel):
    sku: str
    warehouse: str
    sales_quantity: Decimal
    issued_quantity: Decimal
    difference: Decimal


class ReconciliationPage(Page):
    year: int
    month: int
    items: list[ReconciliationLine]
