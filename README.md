# FastAPI Payment Service (Bakong KHQR & Stripe)

A FastAPI Payment Service integrated with our Spring Boot e-commerce microservices platform (`gateway-server`, `iam-service`, `business-service`, `customer-service`, `order-service`) and React storefront.

## Features
- **Bakong KHQR (from scratch):** Custom TLV, CRC-16, and MD5 dynamic KHQR generation + PNG QR rendering + all 10 Bakong Open APIs (`httpx` async, auto-renew token on `401`, receiver/currency/amount verification, daily rate-limit cooldown & MD5 batch check).
- **Stripe (`2026-03-25.dahlia`):** Supports all 4 Checkout UI modes (`hosted_page`, `embedded_page`, `form`, `elements`) and verified webhook handling (`Stripe-Signature`).
- **E-Commerce Integration:** Verifies IAM JWTs via JWKS, reads order totals directly from `order-service` (never from the frontend), prevents duplicate payments, stores all payments in PostgreSQL, updates paid orders, and pushes live status via WebSocket.

---

## Quick Setup

### 1. Configure Environment
```bash
cp .env.example .env
```
Fill in your Bakong token/account and Stripe test keys in `.env` (never commit `.env`).

### 2. Run with Docker Compose
```bash
docker compose up -d --build
```
- API Docs (Swagger): `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/actuator/health`

### Or Run Locally (with `uv`)
```bash
# Start PostgreSQL only
docker compose up -d postgres

# Install dependencies & start FastAPI
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

### 3. Forward Stripe Webhooks (Local Testing)
```bash
stripe listen --forward-to http://localhost:9999/api/payments/webhooks/stripe
```
Copy the `whsec_...` signing secret into `STRIPE_WEBHOOK_SECRET` in `.env` and restart FastAPI.

---

## Core API Endpoints

| Method | Endpoint | Auth | Purpose |
| --- | --- | --- | --- |
| `POST` | `/api/payments` | JWT | Create a `BAKONG` or `STRIPE` payment for an order |
| `GET` | `/api/payments/{id}` | JWT | Get payment status (`PENDING`, `PAID`, `FAILED`, `EXPIRED`) |
| `GET` | `/api/payments/{id}/qr` | JWT | Return dynamic KHQR image (`image/png`) |
| `POST` | `/api/payments/webhooks/stripe` | Stripe Signature | Confirm Stripe payments & mark order `PAID` |
| `WS` | `/api/payments/ws/{id}` | — | Real-time payment status updates |
| `POST` | `/api/payments/bakong/reconcile` | JWT | Batch-check up to 50 pending KHQR payments via MD5 list |
| `POST` | `/api/stripe/demo-session` | — | Create a demo Checkout Session for all 4 Stripe UI modes |

### Example Requests

**Create Bakong KHQR Payment**
```bash
curl -X POST http://localhost:8000/api/payments \
  -H "Authorization: Bearer <ACCESS_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"order_id": "<ORDER_UUID>", "method": "BAKONG"}'
```

**Create Stripe Elements Payment**
```bash
curl -X POST http://localhost:8000/api/payments \
  -H "Authorization: Bearer <ACCESS_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"order_id": "<ORDER_UUID>", "method": "STRIPE", "stripe_ui_mode": "elements"}'
```

**Check Payment Status**
```bash
curl http://localhost:8000/api/payments/<PAYMENT_UUID> \
  -H "Authorization: Bearer <ACCESS_TOKEN>"
```

**Check Bakong Account (one of the 10 Bakong Open APIs under `/api/bakong/*`)**
```bash
curl -X POST http://localhost:8000/api/bakong/check-account \
  -H "Authorization: Bearer <ACCESS_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"accountId": "your_account@aclb"}'
```

---

## Stripe Checkout UI Modes Comparison

| `ui_mode` | React Component | Who Hosts the Page | Customization Level | When to Use |
| --- | --- | --- | --- | --- |
| `hosted_page` | None (redirect to `session.url`) | **Stripe** (`checkout.stripe.com`) | **Low** (logo & accent color in Stripe Dashboard) | Fastest setup with minimal frontend code; acceptable to leave your domain during payment |
| `embedded_page` | `<EmbeddedCheckout />` | **Stripe iframe** inside your page | **Low–Medium** (embedded cleanly in your layout) | Keep customers on your site while letting Stripe handle the entire checkout UI |
| `form` | `<CheckoutForm />` | **Hybrid** (Stripe form inside your layout) | **Medium** (control surrounding summary, branding & confirm flow) | You want your own checkout layout/summary paired with Stripe's pre-built payment form |
| `elements` | `<PaymentElement />` | **Your website** (card inputs via Stripe Elements) | **High** (full control over layout, theme, styling & multi-provider tabs) | Custom branded checkout pages combining Stripe with local methods like **Bakong KHQR** |

### Stripe Test Cards
- **Success:** `4242 4242 4242 4242`
- **Declined:** `4000 0000 0000 0002`
- **3DS Authentication Required:** `4000 0025 0000 3155`