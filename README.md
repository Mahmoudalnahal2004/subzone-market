# Subzone Telegram Store Bot

Backend-centered Telegram commerce service for Subzone digital products. Telegram users browse a local catalog and the server owns payment creation, webhook verification, supplier fulfillment, order state, audit records, and financial snapshots.

## Run locally

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
# fill only server-side values in .env
alembic upgrade head
uvicorn app.main:app --reload
```

The service uses SQLite by default. Set `DATABASE_URL` to a PostgreSQL URL for production. `AUTO_CREATE_TABLES` is disabled by default; production starts with `alembic upgrade head` through the Docker command.

## Telegram commands

`/start`, `/store`, `/orders`, `/payments`, `/offers`, `/account`, and `/support`.

Set `TELEGRAM_BOT_TOKEN` to enable polling. The bot never sends supplier or payment API credentials to Telegram. The full wallet number is used only during the payment-creation request; persisted payments retain only the last four digits.

## HTTP endpoints

- `GET /health`
- `GET /api/catalog`
- `POST /webhooks/payment` (alias: `POST /api/webhooks/payment`)
- Admin API under `/api/admin/*`, protected by `ADMIN_API_KEY` via `X-Admin-Key` or `Authorization: Bearer ...`.

## Payment gateway status

The Sha7nawy Gate adapter follows the supplied Postman collection: public key for create/confirm, secret key for transaction info, and `vf_cash`/`or_cash`/`et_cash` methods. Webhooks are status-verified by calling the documented transaction-info endpoint and comparing transaction identity, reference, amount, and status. The supplied collection does not define a signature scheme, so no undocumented HMAC format is assumed.

## InsightX status

Phase 0.5 verified the read-only InsightX contract and implemented catalog, balance, product lookup, and order-history reads. The verified base URL and paths are documented in [docs/INSIGHTX_API_CONTRACT.md](/D:/subzone_market/docs/INSIGHTX_API_CONTRACT.md). InsightX costs are USDT while customer payments default to EGP, so configure `INSIGHTX_USDT_TO_CUSTOMER_RATE` before catalog synchronization. Create-order response, status, duplicate, and delivery semantics remain unknown, so `InsightXProvider.create_order()` is still fail-closed and no live supplier fulfillment is enabled.

## Tests

```powershell
pytest -q
```
