from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from .config import get_settings
from .db import get_db
from .models import AuditLog, Category, Order, Payment, PricingRule, Product, RefundTransaction, SupplierOrder
from .providers.insightx import InsightXProvider
from .providers.payment_gateway import Sha7nawyPaymentProvider
from .schemas import OrderResponse, ProductActiveUpdate, ProductAdminUpdate, ProductPriceUpdate, ProductResponse
from .security import admin_api_guard, verify_hmac_signature
from .services.catalog import CatalogService
from .services.fulfillment import FulfillmentService
from .services.notifications import NotificationService
from .services.payments import PaymentService, PaymentWebhookError

logger = logging.getLogger(__name__)
router = APIRouter()
admin_router = APIRouter(prefix="/api/admin", dependencies=[Depends(admin_api_guard)])


def _providers():
    settings = get_settings()
    return settings, Sha7nawyPaymentProvider(settings), InsightXProvider(settings)


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    schema_ok = False
    if db_ok:
        try:
            db.execute(text("SELECT 1 FROM products LIMIT 1"))
            schema_ok = True
        except Exception:
            schema_ok = False
    return {
        "status": "ok" if db_ok and schema_ok else "degraded",
        "service": settings.app_name,
        "version": settings.app_version,
        "database": db_ok,
        "schema": schema_ok,
        "integrations": {
            "telegram_configured": bool(settings.telegram_bot_token),
            "payment_configured": settings.payment_is_configured(),
            "supplier_configured": settings.supplier_is_configured(),
        },
        "timestamp": datetime.now(UTC).isoformat(),
    }


@router.get("/api/catalog", response_model=list[ProductResponse])
def catalog(db: Session = Depends(get_db)) -> list[ProductResponse]:
    settings = get_settings()
    provider = InsightXProvider(settings)
    try:
        return CatalogService(db, provider, settings).list_products()
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database migrations are required") from exc


def _payment_webhook(request: Request, db: Session) -> dict:
    settings, payment_provider, supplier = _providers()
    raw = request.state.raw_body if hasattr(request.state, "raw_body") else None
    if raw is None:
        raise HTTPException(status_code=400, detail="Webhook body was not loaded")
    signature = request.headers.get("x-webhook-signature")
    if signature and settings.payment_gateway_webhook_secret and not verify_hmac_signature(raw, signature, settings.payment_gateway_webhook_secret):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
    try:
        payload = request.state.webhook_payload
        sender = None
        if settings.telegram_bot_token:
            from .telegram import TelegramClient

            sender = TelegramClient(settings)
        notifications = NotificationService(db, sender)
        fulfillment = FulfillmentService(db, supplier, settings, notifications)
        service = PaymentService(db, payment_provider, settings, fulfillment, notifications)
        return service.process_webhook(payload, raw, dict(request.headers))
    except PaymentWebhookError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("payment_webhook_failed")
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Payment processing temporarily unavailable") from exc


@router.post("/webhooks/payment")
@router.post("/api/webhooks/payment")
async def payment_webhook(request: Request, db: Session = Depends(get_db)) -> dict:
    try:
        raw = await request.body()
        request.state.raw_body = raw
        request.state.webhook_payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON webhook body") from exc
    return _payment_webhook(request, db)


@admin_router.get("/products", response_model=list[ProductResponse])
def admin_products(db: Session = Depends(get_db)) -> list[ProductResponse]:
    return list(db.scalars(select(Product).order_by(Product.name)))


@admin_router.patch("/products/{product_id}/price", response_model=ProductResponse)
def admin_price(product_id: int, update: ProductPriceUpdate, db: Session = Depends(get_db)) -> ProductResponse:
    settings = get_settings()
    try:
        product = CatalogService(db, InsightXProvider(settings), settings).set_manual_price(product_id, update.price)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return product


@admin_router.patch("/products/{product_id}/active", response_model=ProductResponse)
def admin_active(product_id: int, update: ProductActiveUpdate, db: Session = Depends(get_db)) -> ProductResponse:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    product.is_active = update.is_active
    db.add(AuditLog(actor_type="admin_api", actor_id="admin_api", event_type="PRODUCT_ACTIVE_UPDATED", details={"product_id": product_id, "is_active": update.is_active}))
    db.commit()
    return product


@admin_router.patch("/products/{product_id}", response_model=ProductResponse)
def admin_product_update(product_id: int, update: ProductAdminUpdate, db: Session = Depends(get_db)) -> ProductResponse:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    if update.category_id is not None and db.get(Category, update.category_id) is None:
        raise HTTPException(status_code=404, detail="Category not found")
    for field in ("name", "description", "category_id"):
        value = getattr(update, field)
        if value is not None:
            setattr(product, field, value)
    if update.price is not None:
        product.customer_price = update.price
        product.product_metadata = {**(product.product_metadata or {}), "manual_price_override": True}
    pricing_fields = {"markup_type": update.markup_type, "markup_value": update.markup_value, "payment_fee_percent": update.payment_fee_percent, "risk_reserve": update.risk_reserve, "minimum_profit": update.minimum_profit}
    if any(value is not None for value in pricing_fields.values()):
        if update.markup_type is not None and update.markup_type not in {"fixed", "percentage"}:
            raise HTTPException(status_code=422, detail="markup_type must be fixed or percentage")
        rule = db.scalar(select(PricingRule).where(PricingRule.product_id == product.id))
        if rule is None:
            rule = PricingRule(product_id=product.id, markup_type=update.markup_type or "fixed", markup_value=update.markup_value or 0, payment_fee_percent=update.payment_fee_percent or 0, risk_reserve=update.risk_reserve or 0, minimum_profit=update.minimum_profit or 0)
            db.add(rule)
        else:
            for field, value in pricing_fields.items():
                if value is not None:
                    setattr(rule, field, value)
    db.add(AuditLog(actor_type="admin_api", actor_id="admin_api", event_type="PRODUCT_UPDATED", details={"product_id": product_id}))
    db.commit()
    return product


@admin_router.post("/catalog/sync")
def admin_catalog_sync(db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    try:
        count = CatalogService(db, InsightXProvider(settings), settings).sync()
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Supplier catalog sync failed") from exc
    return {"synced": count}


@admin_router.get("/orders", response_model=list[OrderResponse])
def admin_orders(
    order_id: str | None = None,
    telegram_user_id: int | None = None,
    payment_id: str | None = None,
    supplier_order_id: str | None = None,
    db: Session = Depends(get_db),
) -> list[OrderResponse]:
    query = select(Order).options(joinedload(Order.payment), joinedload(Order.supplier_order)).order_by(Order.created_at.desc()).limit(200)
    if order_id:
        query = query.where(Order.internal_order_id == order_id)
    if telegram_user_id:
        query = query.where(Order.user.has(telegram_user_id=telegram_user_id))
    if payment_id:
        query = query.where(Order.payment.has(Payment.gateway_transaction_id == payment_id))
    if supplier_order_id:
        query = query.where(Order.supplier_order.has(SupplierOrder.supplier_order_id == supplier_order_id))
    return list(db.scalars(query))


@admin_router.post("/orders/{order_id}/retry", response_model=OrderResponse)
def admin_retry(order_id: int, db: Session = Depends(get_db)) -> OrderResponse:
    settings = get_settings()
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    service = FulfillmentService(db, InsightXProvider(settings), settings, NotificationService(db))
    try:
        return service.retry_order(order_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@admin_router.get("/finance/summary")
def finance_summary(db: Session = Depends(get_db)) -> dict:
    gross = db.scalar(select(func.coalesce(func.sum(Order.customer_amount), 0)).where(Order.status.in_(["FULFILLED", "PAYMENT_CONFIRMED", "FULFILLMENT_PENDING", "FULFILLMENT_PROCESSING"])))
    supplier = db.scalar(select(func.coalesce(func.sum(Order.supplier_cost), 0)).where(Order.status == "FULFILLED"))
    fees = db.scalar(select(func.coalesce(func.sum(Order.payment_fee), 0)).where(Order.status.in_(["FULFILLED", "PAYMENT_CONFIRMED", "FULFILLMENT_PENDING", "FULFILLMENT_PROCESSING"])))
    gross_profit = db.scalar(select(func.coalesce(func.sum(Order.gross_profit), 0)).where(Order.status.in_(["FULFILLED", "PAYMENT_CONFIRMED", "FULFILLMENT_PENDING", "FULFILLMENT_PROCESSING"])))
    refunds = db.scalar(select(func.coalesce(func.sum(RefundTransaction.amount), 0)).where(RefundTransaction.status == "COMPLETED"))
    net_profit = db.scalar(select(func.coalesce(func.sum(Order.net_profit), 0)).where(Order.status.in_(["FULFILLED", "PAYMENT_CONFIRMED", "FULFILLMENT_PENDING", "FULFILLMENT_PROCESSING"])))
    return {"gross_sales": gross, "supplier_costs": supplier, "payment_fees": fees, "gross_profit": gross_profit, "refunds": refunds, "net_profit_estimate": (net_profit or 0) - (refunds or 0), "currency": get_settings().default_currency}


@admin_router.get("/supplier/health")
def supplier_health(db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    provider = InsightXProvider(settings)
    if not settings.supplier_is_configured():
        return {"configured": False, "status": "blocked", "reason": "InsightX contract/configuration is incomplete"}
    try:
        balance = provider.get_balance()
        return {"configured": True, "status": "ok", "balance": balance.get("balance") or balance.get("amount"), "currency": balance.get("currency")}
    except Exception:
        return {"configured": True, "status": "error"}


router.include_router(admin_router)
