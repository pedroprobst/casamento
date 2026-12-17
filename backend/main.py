import base64
import csv
import hashlib
import hmac
import io
import json
import logging
import os
import secrets
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from backend.database import BASE_DIR, Base, SessionLocal, engine, get_db
from backend.models import Message, Order, Present, RSVP
from backend.pix_service import (
    PixServiceError,
    create_pix_payment,
    fetch_payment_from_mercadopago,
    is_mock_mode,
    verify_webhook_signature,
)
from backend.schemas import (
    AdminLoginRequest,
    AdminLoginResponse,
    GiftChoiceCreate,
    GiftChoiceResponse,
    MessageCreate,
    MessageOut,
    OrderAdminOut,
    PixOrderCreate,
    PixOrderResponse,
    PixStatusResponse,
    PresentCreate,
    PresentOut,
    PresentUpdate,
    RSVPCreate,
    RSVPOut,
)
from backend.seed import seed_database

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

FRONTEND_DIR = BASE_DIR / "frontend"
TOKEN_TTL_SECONDS = 60 * 60 * 24  # 24 horas


def _ensure_schema_columns() -> None:
    """Garante compatibilidade de colunas em bancos SQLite/PostgreSQL já existentes."""
    inspector = inspect(engine)
    dialect = engine.dialect.name
    with engine.begin() as conn:
        if "presents" in inspector.get_table_names():
            present_cols = {col["name"] for col in inspector.get_columns("presents")}
            default_false = "0" if dialect == "sqlite" else "FALSE"
            if "always_available" not in present_cols:
                conn.execute(
                    text(f"ALTER TABLE presents ADD COLUMN always_available BOOLEAN NOT NULL DEFAULT {default_false}")
                )
            if "is_gifted" not in present_cols:
                conn.execute(
                    text(f"ALTER TABLE presents ADD COLUMN is_gifted BOOLEAN NOT NULL DEFAULT {default_false}")
                )
            if "gifted_by" not in present_cols:
                conn.execute(text("ALTER TABLE presents ADD COLUMN gifted_by VARCHAR(150)"))
            if "gifted_at" not in present_cols:
                ts_type = "DATETIME" if dialect == "sqlite" else "TIMESTAMP WITH TIME ZONE"
                conn.execute(text(f"ALTER TABLE presents ADD COLUMN gifted_at {ts_type}"))

        if "orders" in inspector.get_table_names():
            order_cols = {col["name"] for col in inspector.get_columns("orders")}
            if "gift_type" not in order_cols:
                conn.execute(
                    text("ALTER TABLE orders ADD COLUMN gift_type VARCHAR(30) NOT NULL DEFAULT 'virtual_pix'")
                )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    _ensure_schema_columns()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="Evelyn & Ramon - Site de Casamento",
    description="API do site de casamento de Evelyn & Ramon com Lista de Presentes via Pix (Mercado Pago), RSVP, Mural de Recados e Painel Administrativo.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _get_admin_password() -> str:
    return os.getenv("ADMIN_PASSWORD", "evelynramon2026").strip()


def _sign_admin_token(exp: int, secret: str) -> str:
    payload = f"admin:{exp}"
    sig = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    raw = f"{payload}:{sig}".encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def _verify_admin_token(token: str, secret: str) -> bool:
    if secrets.compare_digest(token, secret):
        return True
    try:
        decoded = base64.urlsafe_b64decode(token.encode("ascii")).decode("utf-8")
        role, exp_str, sig = decoded.split(":", 2)
        if role != "admin":
            return False
        exp = int(exp_str)
        if exp < int(time.time()):
            return False
        expected_sig = hmac.new(
            secret.encode("utf-8"), f"{role}:{exp_str}".encode("utf-8"), hashlib.sha256
        ).hexdigest()
        return secrets.compare_digest(sig, expected_sig)
    except Exception:
        return False


def require_admin(
    authorization: Optional[str] = Header(default=None),
    x_admin_token: Optional[str] = Header(default=None),
) -> None:
    token = ""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    elif x_admin_token:
        token = x_admin_token.strip()

    if not token or not _verify_admin_token(token, _get_admin_password()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Acesso não autorizado. Faça login novamente no painel.",
        )


def _serialize_present(p: Present) -> PresentOut:
    return PresentOut(
        id=p.id,
        title=p.title,
        description=p.description,
        category=p.category,
        price=float(p.price),
        image_url=p.image_url,
        is_active=p.is_active,
        always_available=bool(getattr(p, "always_available", False)),
        is_gifted=bool(getattr(p, "is_gifted", False)),
        gifted_by=getattr(p, "gifted_by", None),
        gifted_at=getattr(p, "gifted_at", None),
        purchased_count=p.purchased_count,
        created_at=p.created_at,
    )


def _confirm_order_payment(db: Session, order: Order, mp_status: str = "approved") -> Order:
    """Confirma o pagamento de forma idempotente e publica o recado autorizado no mural."""
    already_counted = order.status in {"pago", "pix_informado", "presenteado"}
    already_paid = order.status == "pago"
    order.mp_status = mp_status

    if not already_paid:
        order.status = "pago"
        order.paid_at = datetime.now(timezone.utc)
        if order.present:
            if not already_counted:
                order.present.purchased_count = (order.present.purchased_count or 0) + 1
            if not bool(getattr(order.present, "always_available", False)) and not order.present.is_gifted:
                order.present.is_gifted = True
                order.present.gifted_by = order.guest_name
                order.present.gifted_at = order.paid_at

    if order.publish_message and order.message and not order.message_published:
        present_title = order.present.title if order.present else None
        new_msg = Message(
            author_name=order.guest_name,
            content=order.message,
            source="presente",
            present_title=present_title,
            order_id=order.id,
            is_visible=True,
        )
        db.add(new_msg)
        order.message_published = True

    db.commit()
    db.refresh(order)
    return order


# ==============================================================================
# ROTAS PÚBLICAS DA API
# ==============================================================================


@app.get("/api/health")
def health_check():
    return {"status": "ok", "pix_mock_mode": is_mock_mode()}


@app.get("/api/presentes", response_model=list[PresentOut])
def list_presents(
    category: Optional[str] = Query(default=None),
    sort: str = Query(default="featured"),
    db: Session = Depends(get_db),
):
    query = db.query(Present).filter(Present.is_active.is_(True))
    if category and category != "Todos":
        query = query.filter(Present.category == category)

    if sort == "price_asc":
        query = query.order_by(Present.price.asc(), Present.id.asc())
    elif sort == "price_desc":
        query = query.order_by(Present.price.desc(), Present.id.asc())
    else:
        query = query.order_by(Present.id.asc())

    return [_serialize_present(p) for p in query.all()]


@app.post("/api/presentes/{present_id}/escolher", response_model=GiftChoiceResponse, status_code=status.HTTP_201_CREATED)
def choose_present(present_id: int, payload: GiftChoiceCreate, db: Session = Depends(get_db)):
    """Registra escolha de presente físico ou virtual via Pix manual e atualiza disponibilidade."""
    present = (
        db.query(Present)
        .filter(Present.id == present_id, Present.is_active.is_(True))
        .first()
    )
    if not present:
        raise HTTPException(status_code=404, detail="Presente não encontrado ou indisponível.")

    is_always_available = bool(getattr(present, "always_available", False))
    if not is_always_available and present.is_gifted:
        raise HTTPException(
            status_code=409,
            detail="Este presente já foi escolhido por outro convidado.",
        )

    now = datetime.now(timezone.utc)
    is_physical = payload.gift_type == "fisico"
    order_status = "presenteado" if is_physical else "pix_informado"

    order = Order(
        present_id=present.id,
        gift_type=payload.gift_type,
        guest_name=payload.guest_name,
        guest_email=payload.guest_email or "",
        guest_whatsapp=payload.guest_whatsapp or "",
        message=payload.message,
        publish_message=payload.publish_message,
        amount=present.price,
        status=order_status,
        paid_at=now,
    )
    db.add(order)

    if not is_always_available:
        present.is_gifted = True
        present.gifted_by = payload.guest_name
        present.gifted_at = now

    present.purchased_count = (present.purchased_count or 0) + 1
    db.flush()

    message_published = False
    if payload.publish_message and payload.message:
        msg = Message(
            author_name=payload.guest_name,
            content=payload.message,
            source="presente",
            present_title=present.title,
            order_id=order.id,
            is_visible=True,
        )
        db.add(msg)
        order.message_published = True
        message_published = True

    db.commit()
    db.refresh(order)
    db.refresh(present)

    return GiftChoiceResponse(
        pedido_id=order.id,
        present_id=present.id,
        present_title=present.title,
        gift_type=order.gift_type,
        amount=float(order.amount),
        status=order.status,
        is_gifted=bool(present.is_gifted),
        message_published=message_published,
        created_at=order.created_at,
    )


@app.post("/api/pix/criar", response_model=PixOrderResponse, status_code=status.HTTP_201_CREATED)
def create_pix_order(payload: PixOrderCreate, db: Session = Depends(get_db)):
    present = (
        db.query(Present)
        .filter(Present.id == payload.present_id, Present.is_active.is_(True))
        .first()
    )
    if not present:
        raise HTTPException(status_code=404, detail="Presente não encontrado ou indisponível.")

    order = Order(
        present_id=present.id,
        guest_name=payload.guest_name,
        guest_email=str(payload.guest_email),
        guest_whatsapp=payload.guest_whatsapp,
        message=payload.message,
        publish_message=payload.publish_message,
        amount=present.price,
        status="pendente",
    )
    db.add(order)
    db.commit()
    db.refresh(order)

    try:
        pix_data = create_pix_payment(
            order_id=order.id,
            amount=float(present.price),
            description=f"Presente Casamento Evelyn & Ramon - {present.title}",
            payer_name=payload.guest_name,
            payer_email=str(payload.guest_email),
        )
    except PixServiceError as exc:
        order.status = "cancelado"
        order.mp_status = "error"
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Erro inesperado ao gerar Pix para pedido %s", order.id)
        order.status = "cancelado"
        order.mp_status = "error"
        db.commit()
        raise HTTPException(
            status_code=502,
            detail="Não foi possível gerar o Pix neste momento. Tente novamente em instantes.",
        ) from exc

    order.mp_payment_id = pix_data["mp_payment_id"]
    order.mp_status = pix_data["mp_status"]
    order.qr_code = pix_data["qr_code"]
    order.qr_code_base64 = pix_data["qr_code_base64"]
    db.commit()
    db.refresh(order)

    return PixOrderResponse(
        pedido_id=order.id,
        present_id=present.id,
        present_title=present.title,
        amount=float(order.amount),
        status=order.status,
        mp_payment_id=order.mp_payment_id,
        qr_code=order.qr_code or "",
        qr_code_base64=order.qr_code_base64 or "",
        mock_mode=bool(pix_data.get("mock_mode")),
        created_at=order.created_at,
    )


@app.get("/api/pix/status/{pedido_id}", response_model=PixStatusResponse)
def get_pix_status(pedido_id: int, db: Session = Depends(get_db)):
    order = db.query(Order).filter(Order.id == pedido_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Pedido não encontrado.")

    # Fallback ativo: se estiver pendente e não for mock, consulta a API do Mercado Pago
    if order.status == "pendente" and order.mp_payment_id and not is_mock_mode():
        mp_info = fetch_payment_from_mercadopago(order.mp_payment_id)
        if mp_info:
            mp_status = mp_info.get("status", "")
            if mp_status == "approved":
                order = _confirm_order_payment(db, order, mp_status="approved")
            elif mp_status in {"cancelled", "rejected", "refunded", "charged_back"}:
                order.status = "cancelado"
                order.mp_status = mp_status
                db.commit()
                db.refresh(order)

    return PixStatusResponse(
        pedido_id=order.id,
        present_id=order.present_id,
        present_title=order.present.title if order.present else "Presente",
        amount=float(order.amount),
        status=order.status,
        mp_status=order.mp_status,
        message_published=order.message_published,
        paid_at=order.paid_at,
    )


@app.post("/api/pix/mock-confirm/{pedido_id}", response_model=PixStatusResponse)
def mock_confirm_pix(pedido_id: int, db: Session = Depends(get_db)):
    """Endpoint exclusivo para ambiente de testes (PIX_MOCK_MODE=true) simular o webhook."""
    if not is_mock_mode():
        raise HTTPException(
            status_code=403,
            detail="Simulação desativada em produção (PIX_MOCK_MODE=false).",
        )

    order = db.query(Order).filter(Order.id == pedido_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Pedido não encontrado.")

    order = _confirm_order_payment(db, order, mp_status="approved")
    return PixStatusResponse(
        pedido_id=order.id,
        present_id=order.present_id,
        present_title=order.present.title if order.present else "Presente",
        amount=float(order.amount),
        status=order.status,
        mp_status=order.mp_status,
        message_published=order.message_published,
        paid_at=order.paid_at,
    )


@app.post("/api/webhooks/mercadopago")
async def mercadopago_webhook(
    request: Request,
    x_signature: Optional[str] = Header(default=None),
    x_request_id: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    raw_body = await request.body()
    body: dict = {}
    if raw_body:
        try:
            body = json.loads(raw_body.decode("utf-8"))
        except Exception:
            body = {}

    query_params = request.query_params
    event_type = body.get("type") or body.get("topic") or query_params.get("type") or query_params.get("topic")
    data_id = (
        (body.get("data") or {}).get("id")
        or query_params.get("data.id")
        or query_params.get("id")
        or body.get("id")
    )
    if data_id is not None:
        data_id = str(data_id)

    if not verify_webhook_signature(
        x_signature=x_signature,
        x_request_id=x_request_id,
        data_id=data_id,
    ):
        logger.warning("Assinatura de webhook Mercado Pago inválida.")
        raise HTTPException(status_code=401, detail="Assinatura inválida.")

    if event_type and event_type not in {"payment", "payment.updated", "payment.created"}:
        return {"received": True, "ignored": True, "type": event_type}

    if not data_id:
        return {"received": True, "ignored": True, "reason": "missing_data_id"}

    order = db.query(Order).filter(Order.mp_payment_id == data_id).first()

    # Em modo mock, aceita confirmação direta via webhook se enviado external_reference ou payment id
    if is_mock_mode():
        if not order and body.get("external_reference"):
            try:
                order = db.query(Order).filter(Order.id == int(body["external_reference"])).first()
            except ValueError:
                order = None
        if order:
            mock_status = body.get("status", "approved")
            if mock_status == "approved":
                _confirm_order_payment(db, order, mp_status="approved")
            else:
                order.mp_status = mock_status
                if mock_status in {"cancelled", "rejected"}:
                    order.status = "cancelado"
                db.commit()
        return {"received": True, "mock_mode": True}

    mp_info = fetch_payment_from_mercadopago(data_id)
    if not mp_info:
        return {"received": True, "verified": False}

    mp_status = mp_info.get("status", "")
    ext_ref = mp_info.get("external_reference")

    if not order and ext_ref:
        try:
            order = db.query(Order).filter(Order.id == int(ext_ref)).first()
        except ValueError:
            order = None

    if not order:
        logger.warning("Webhook recebido para pagamento %s sem pedido local correspondente.", data_id)
        return {"received": True, "matched": False}

    if mp_status == "approved":
        _confirm_order_payment(db, order, mp_status="approved")
    elif mp_status in {"cancelled", "rejected", "refunded", "charged_back"}:
        if order.status != "pago":
            order.status = "cancelado"
            order.mp_status = mp_status
            db.commit()
    else:
        order.mp_status = mp_status
        db.commit()

    return {"received": True, "matched": True, "status": order.status}


@app.post("/api/rsvp", response_model=RSVPOut, status_code=status.HTTP_201_CREATED)
def create_rsvp(payload: RSVPCreate, db: Session = Depends(get_db)):
    adults = payload.adults_count if payload.attending else 0
    children = payload.children_count if payload.attending else 0
    if payload.attending and adults == 0 and children == 0:
        adults = 1

    rsvp = RSVP(
        guest_name=payload.guest_name,
        whatsapp=payload.whatsapp,
        attending=payload.attending,
        adults_count=adults,
        children_count=children,
        companions=payload.companions if payload.attending else None,
        notes=payload.notes,
    )
    db.add(rsvp)
    db.commit()
    db.refresh(rsvp)
    return rsvp


@app.get("/api/recados", response_model=list[MessageOut])
def list_messages(db: Session = Depends(get_db)):
    return (
        db.query(Message)
        .filter(Message.is_visible.is_(True))
        .order_by(Message.created_at.desc(), Message.id.desc())
        .all()
    )


@app.post("/api/recados", response_model=MessageOut, status_code=status.HTTP_201_CREATED)
def create_message(payload: MessageCreate, db: Session = Depends(get_db)):
    msg = Message(
        author_name=payload.author_name,
        content=payload.content,
        source="mural",
        is_visible=True,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg


# ==============================================================================
# PAINEL ADMINISTRATIVO
# ==============================================================================


@app.post("/api/admin/login", response_model=AdminLoginResponse)
def admin_login(payload: AdminLoginRequest):
    secret = _get_admin_password()
    if not secrets.compare_digest(payload.password, secret):
        raise HTTPException(status_code=401, detail="Senha incorreta.")
    exp = int(time.time()) + TOKEN_TTL_SECONDS
    token = _sign_admin_token(exp, secret)
    return AdminLoginResponse(token=token, expires_in=TOKEN_TTL_SECONDS)


@app.get("/api/admin/dashboard")
def admin_dashboard(
    _: None = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rsvps = db.query(RSVP).order_by(RSVP.created_at.desc(), RSVP.id.desc()).all()
    orders = db.query(Order).order_by(Order.created_at.desc(), Order.id.desc()).all()
    presents = db.query(Present).order_by(Present.id.asc()).all()
    messages = db.query(Message).order_by(Message.created_at.desc(), Message.id.desc()).all()

    confirmed_rsvps = [r for r in rsvps if r.attending]
    declined_rsvps = [r for r in rsvps if not r.attending]
    confirmed_adults = sum(r.adults_count for r in confirmed_rsvps)
    confirmed_children = sum(r.children_count for r in confirmed_rsvps)
    confirmed_total_people = confirmed_adults + confirmed_children

    paid_orders = [o for o in orders if o.status == "pago"]
    reported_pix_orders = [o for o in orders if o.status == "pix_informado"]
    physical_orders = [o for o in orders if getattr(o, "gift_type", "virtual_pix") == "fisico"]
    pending_orders = [o for o in orders if o.status == "pendente"]
    total_raised = float(sum(float(o.amount) for o in orders if o.status in {"pago", "pix_informado"}))

    return {
        "summary": {
            "rsvp_responses": len(rsvps),
            "confirmed_rsvps": len(confirmed_rsvps),
            "declined_rsvps": len(declined_rsvps),
            "confirmed_adults": confirmed_adults,
            "confirmed_children": confirmed_children,
            "confirmed_total_people": confirmed_total_people,
            "total_orders": len(orders),
            "paid_orders": len(paid_orders) + len(reported_pix_orders),
            "confirmed_pix_orders": len(paid_orders),
            "reported_pix_orders": len(reported_pix_orders),
            "physical_gifts": len(physical_orders),
            "pending_orders": len(pending_orders),
            "total_raised": round(total_raised, 2),
            "total_messages": len(messages),
            "pix_mock_mode": is_mock_mode(),
        },
        "rsvps": [RSVPOut.model_validate(r).model_dump() for r in rsvps],
        "orders": [
            OrderAdminOut(
                id=o.id,
                present_id=o.present_id,
                present_title=o.present.title if o.present else "Presente removido",
                gift_type=getattr(o, "gift_type", "virtual_pix") or "virtual_pix",
                guest_name=o.guest_name,
                guest_email=o.guest_email,
                guest_whatsapp=o.guest_whatsapp,
                message=o.message,
                publish_message=o.publish_message,
                amount=float(o.amount),
                status=o.status,
                mp_payment_id=o.mp_payment_id,
                paid_at=o.paid_at,
                created_at=o.created_at,
            ).model_dump()
            for o in orders
        ],
        "presents": [_serialize_present(p).model_dump() for p in presents],
        "messages": [MessageOut.model_validate(m).model_dump() for m in messages],
    }


@app.get("/api/admin/rsvps/csv")
def export_rsvps_csv(
    _: None = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rsvps = db.query(RSVP).order_by(RSVP.created_at.desc(), RSVP.id.desc()).all()
    buffer = io.StringIO()
    buffer.write("\ufeff")  # BOM UTF-8 para compatibilidade imediata com Excel
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(
        [
            "ID",
            "Nome Completo",
            "WhatsApp",
            "Comparecerá",
            "Adultos",
            "Crianças",
            "Total Pessoas",
            "Acompanhantes",
            "Observações",
            "Data Confirmação",
        ]
    )
    for r in rsvps:
        writer.writerow(
            [
                r.id,
                r.guest_name,
                r.whatsapp,
                "Sim" if r.attending else "Não",
                r.adults_count,
                r.children_count,
                r.adults_count + r.children_count,
                r.companions or "",
                r.notes or "",
                r.created_at.strftime("%d/%m/%Y %H:%M") if r.created_at else "",
            ]
        )

    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="rsvps_evelyn_ramon.csv"'},
    )


@app.delete("/api/admin/rsvps/{rsvp_id}")
def admin_delete_rsvp(
    rsvp_id: int,
    _: None = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rsvp = db.query(RSVP).filter(RSVP.id == rsvp_id).first()
    if not rsvp:
        raise HTTPException(status_code=404, detail="Confirmação de convidado não encontrada.")
    db.delete(rsvp)
    db.commit()
    return {"deleted": True, "id": rsvp_id}


@app.post("/api/admin/presentes", response_model=PresentOut, status_code=status.HTTP_201_CREATED)
def admin_create_present(
    payload: PresentCreate,
    _: None = Depends(require_admin),
    db: Session = Depends(get_db),
):
    present = Present(**payload.model_dump())
    db.add(present)
    db.commit()
    db.refresh(present)
    return _serialize_present(present)


@app.put("/api/admin/presentes/{present_id}", response_model=PresentOut)
def admin_update_present(
    present_id: int,
    payload: PresentUpdate,
    _: None = Depends(require_admin),
    db: Session = Depends(get_db),
):
    present = db.query(Present).filter(Present.id == present_id).first()
    if not present:
        raise HTTPException(status_code=404, detail="Presente não encontrado.")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(present, field, value.strip() if isinstance(value, str) else value)

    if updates.get("always_available") is True and updates.get("is_gifted") is not True:
        present.is_gifted = False
        present.gifted_by = None
        present.gifted_at = None

    if updates.get("is_gifted") is False:
        present.gifted_by = None
        present.gifted_at = None
    elif updates.get("is_gifted") is True and not present.gifted_at:
        present.gifted_at = datetime.now(timezone.utc)
        if not present.gifted_by:
            present.gifted_by = "Marcado pelos noivos"

    db.commit()
    db.refresh(present)
    return _serialize_present(present)


@app.post("/api/admin/pedidos/{pedido_id}/confirmar", response_model=PixStatusResponse)
def admin_confirm_order(
    pedido_id: int,
    _: None = Depends(require_admin),
    db: Session = Depends(get_db),
):
    order = db.query(Order).filter(Order.id == pedido_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Pedido não encontrado.")
    order = _confirm_order_payment(db, order, mp_status="approved_manual")
    return PixStatusResponse(
        pedido_id=order.id,
        present_id=order.present_id,
        present_title=order.present.title if order.present else "Presente",
        amount=float(order.amount),
        status=order.status,
        mp_status=order.mp_status,
        message_published=order.message_published,
        paid_at=order.paid_at,
    )


@app.delete("/api/admin/pedidos/{pedido_id}")
def admin_delete_order(
    pedido_id: int,
    _: None = Depends(require_admin),
    db: Session = Depends(get_db),
):
    order = db.query(Order).filter(Order.id == pedido_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Pedido não encontrado.")

    present = order.present
    counted_statuses = {"pago", "pix_informado", "presenteado"}
    was_counted = order.status in counted_statuses

    # Remove recado vinculado ao pedido antes de excluir o registro
    db.query(Message).filter(Message.order_id == order.id).delete()
    db.delete(order)
    db.flush()

    if present:
        if was_counted and (present.purchased_count or 0) > 0:
            present.purchased_count = max(0, (present.purchased_count or 0) - 1)

        if not bool(getattr(present, "always_available", False)) and present.is_gifted:
            remaining_order = (
                db.query(Order)
                .filter(Order.present_id == present.id, Order.status.in_(counted_statuses))
                .order_by(Order.created_at.desc(), Order.id.desc())
                .first()
            )
            if remaining_order:
                present.is_gifted = True
                present.gifted_by = remaining_order.guest_name
                present.gifted_at = remaining_order.paid_at or remaining_order.created_at
            else:
                present.is_gifted = False
                present.gifted_by = None
                present.gifted_at = None

    db.commit()
    return {"deleted": True, "id": pedido_id}


@app.patch("/api/admin/recados/{message_id}/toggle", response_model=MessageOut)
def admin_toggle_message(
    message_id: int,
    _: None = Depends(require_admin),
    db: Session = Depends(get_db),
):
    msg = db.query(Message).filter(Message.id == message_id).first()
    if not msg:
        raise HTTPException(status_code=404, detail="Recado não encontrado.")
    msg.is_visible = not msg.is_visible
    db.commit()
    db.refresh(msg)
    return msg


@app.delete("/api/admin/recados/{message_id}")
def admin_delete_message(
    message_id: int,
    _: None = Depends(require_admin),
    db: Session = Depends(get_db),
):
    msg = db.query(Message).filter(Message.id == message_id).first()
    if not msg:
        raise HTTPException(status_code=404, detail="Recado não encontrado.")
    db.delete(msg)
    db.commit()
    return {"deleted": True, "id": message_id}


# ==============================================================================
# ARQUIVOS ESTÁTICOS DO FRONT-END
# ==============================================================================

if (FRONTEND_DIR / "css").exists():
    app.mount("/css", StaticFiles(directory=str(FRONTEND_DIR / "css")), name="css")
if (FRONTEND_DIR / "js").exists():
    app.mount("/js", StaticFiles(directory=str(FRONTEND_DIR / "js")), name="js")
if (FRONTEND_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR / "assets")), name="assets")


@app.get("/", include_in_schema=False)
def serve_index():
    return FileResponse(str(FRONTEND_DIR / "index.html"))


@app.get("/index.html", include_in_schema=False)
def serve_index_alias():
    return FileResponse(str(FRONTEND_DIR / "index.html"))


@app.get("/admin", include_in_schema=False)
@app.get("/admin.html", include_in_schema=False)
def serve_admin():
    return FileResponse(str(FRONTEND_DIR / "admin.html"))
