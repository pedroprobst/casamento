from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


VALID_CATEGORIES = ("Casa Nova", "Lua de Mel", "Experiências", "Cotas Divertidas")


class PresentBase(BaseModel):
    title: str = Field(..., min_length=2, max_length=150)
    description: str = Field(..., min_length=4, max_length=800)
    category: str = Field(..., min_length=2, max_length=60)
    price: float = Field(..., gt=0, le=100000)
    image_url: str = Field(..., min_length=1, max_length=500)
    is_active: bool = True
    always_available: bool = False

    @field_validator("title", "description", "category", "image_url")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class PresentCreate(PresentBase):
    pass


class PresentUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=150)
    description: Optional[str] = Field(None, min_length=4, max_length=800)
    category: Optional[str] = Field(None, min_length=2, max_length=60)
    price: Optional[float] = Field(None, gt=0, le=100000)
    image_url: Optional[str] = Field(None, min_length=1, max_length=500)
    is_active: Optional[bool] = None
    always_available: Optional[bool] = None
    is_gifted: Optional[bool] = None


class PresentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    category: str
    price: float
    image_url: str
    is_active: bool
    always_available: bool = False
    is_gifted: bool = False
    gifted_by: Optional[str] = None
    gifted_at: Optional[datetime] = None
    purchased_count: int
    created_at: datetime


class GiftChoiceCreate(BaseModel):
    gift_type: Literal["fisico", "virtual_pix"]
    guest_name: str = Field(..., min_length=2, max_length=150)
    guest_email: Optional[str] = Field(None, max_length=180)
    guest_whatsapp: Optional[str] = Field(None, max_length=40)
    message: Optional[str] = Field(None, max_length=1000)
    publish_message: bool = True

    @field_validator("guest_name")
    @classmethod
    def strip_guest_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Informe seu nome completo.")
        return cleaned

    @field_validator("guest_email", "guest_whatsapp", "message")
    @classmethod
    def clean_optional(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class GiftChoiceResponse(BaseModel):
    pedido_id: int
    present_id: int
    present_title: str
    gift_type: str
    amount: float
    status: str
    is_gifted: bool
    message_published: bool
    created_at: datetime


class PixOrderCreate(BaseModel):
    present_id: int = Field(..., gt=0)
    guest_name: str = Field(..., min_length=2, max_length=150)
    guest_email: EmailStr
    guest_whatsapp: str = Field(..., min_length=8, max_length=40)
    message: Optional[str] = Field(None, max_length=1000)
    publish_message: bool = True

    @field_validator("guest_name", "guest_whatsapp")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Campo obrigatório.")
        return cleaned

    @field_validator("message")
    @classmethod
    def clean_message(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class PixOrderResponse(BaseModel):
    pedido_id: int
    present_id: int
    present_title: str
    amount: float
    status: str
    mp_payment_id: Optional[str] = None
    qr_code: str
    qr_code_base64: str
    mock_mode: bool = False
    created_at: datetime


class PixStatusResponse(BaseModel):
    pedido_id: int
    present_id: int
    present_title: str
    amount: float
    status: str
    mp_status: Optional[str] = None
    message_published: bool = False
    paid_at: Optional[datetime] = None


class RSVPCreate(BaseModel):
    guest_name: str = Field(..., min_length=2, max_length=150)
    whatsapp: str = Field(..., min_length=8, max_length=40)
    attending: bool
    adults_count: int = Field(1, ge=0, le=20)
    children_count: int = Field(0, ge=0, le=20)
    companions: Optional[str] = Field(None, max_length=600)
    notes: Optional[str] = Field(None, max_length=800)

    @field_validator("guest_name", "whatsapp")
    @classmethod
    def strip_rsvp_required(cls, value: str) -> str:
        return value.strip()

    @field_validator("companions", "notes")
    @classmethod
    def clean_optional_text(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class RSVPOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    guest_name: str
    whatsapp: str
    attending: bool
    adults_count: int
    children_count: int
    companions: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime


class MessageCreate(BaseModel):
    author_name: str = Field(..., min_length=2, max_length=150)
    content: str = Field(..., min_length=3, max_length=1000)

    @field_validator("author_name", "content")
    @classmethod
    def strip_message_fields(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Campo obrigatório.")
        return cleaned


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    author_name: str
    content: str
    source: str
    present_title: Optional[str] = None
    is_visible: bool
    created_at: datetime


class AdminLoginRequest(BaseModel):
    password: str = Field(..., min_length=1)


class AdminLoginResponse(BaseModel):
    token: str
    expires_in: int


class OrderAdminOut(BaseModel):
    id: int
    present_id: int
    present_title: str
    gift_type: str = "virtual_pix"
    guest_name: str
    guest_email: Optional[str] = None
    guest_whatsapp: Optional[str] = None
    message: Optional[str] = None
    publish_message: bool
    amount: float
    status: str
    mp_payment_id: Optional[str] = None
    paid_at: Optional[datetime] = None
    created_at: datetime
