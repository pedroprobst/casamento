from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import relationship

from backend.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Present(Base):
    """Catálogo de presentes da lista dos noivos."""

    __tablename__ = "presents"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(150), nullable=False)
    description = Column(Text, nullable=False)
    category = Column(String(60), nullable=False, index=True)
    price = Column(Numeric(10, 2), nullable=False)
    image_url = Column(String(500), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    always_available = Column(Boolean, nullable=False, default=False)
    is_gifted = Column(Boolean, nullable=False, default=False)
    gifted_by = Column(String(150), nullable=True)
    gifted_at = Column(DateTime(timezone=True), nullable=True)
    purchased_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    orders = relationship("Order", back_populates="present")


class Order(Base):
    """Registros de escolha de presentes (físicos ou virtuais via Pix)."""

    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    present_id = Column(Integer, ForeignKey("presents.id"), nullable=False, index=True)
    gift_type = Column(String(30), nullable=False, default="virtual_pix", index=True)
    guest_name = Column(String(150), nullable=False)
    guest_email = Column(String(180), nullable=True)
    guest_whatsapp = Column(String(40), nullable=True)
    message = Column(Text, nullable=True)
    publish_message = Column(Boolean, nullable=False, default=True)
    amount = Column(Numeric(10, 2), nullable=False)
    status = Column(String(30), nullable=False, default="pendente", index=True)
    mp_payment_id = Column(String(120), nullable=True, index=True)
    mp_status = Column(String(50), nullable=True)
    qr_code = Column(Text, nullable=True)
    qr_code_base64 = Column(Text, nullable=True)
    message_published = Column(Boolean, nullable=False, default=False)
    paid_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    present = relationship("Present", back_populates="orders")


class RSVP(Base):
    """Confirmações de presença dos convidados."""

    __tablename__ = "rsvps"

    id = Column(Integer, primary_key=True, index=True)
    guest_name = Column(String(150), nullable=False)
    whatsapp = Column(String(40), nullable=False)
    attending = Column(Boolean, nullable=False)
    adults_count = Column(Integer, nullable=False, default=1)
    children_count = Column(Integer, nullable=False, default=0)
    companions = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class Message(Base):
    """Mural de recados para Evelyn e Ramon."""

    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    author_name = Column(String(150), nullable=False)
    content = Column(Text, nullable=False)
    source = Column(String(30), nullable=False, default="mural")
    present_title = Column(String(150), nullable=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=True)
    is_visible = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
