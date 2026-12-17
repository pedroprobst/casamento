import base64
import hashlib
import hmac
import io
import logging
import os
import struct
import uuid
import zlib
from typing import Any, Optional

logger = logging.getLogger(__name__)


def is_mock_mode() -> bool:
    return os.getenv("PIX_MOCK_MODE", "true").strip().lower() in {"1", "true", "yes", "sim"}


def _crc16_ccitt(payload: str) -> str:
    """Calcula CRC-16/CCITT-FALSE exigido pelo padrão EMV BR Code do Pix."""
    crc = 0xFFFF
    for ch in payload.encode("utf-8"):
        crc ^= ch << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def _tlv(tag: str, value: str) -> str:
    return f"{tag}{len(value):02d}{value}"


def _build_mock_brcode(order_id: int, amount: float) -> str:
    """Gera um código Pix Copia e Cola no formato EMV para ambiente de testes."""
    txid = f"CASALEVRAM{order_id:06d}"[:25]
    merchant_account = _tlv("00", "br.gov.bcb.pix") + _tlv("01", "pix-teste@evelyneramon.com.br")
    additional_data = _tlv("05", txid)
    amount_str = f"{amount:.2f}"

    payload_no_crc = (
        _tlv("00", "01")
        + _tlv("26", merchant_account)
        + _tlv("52", "0000")
        + _tlv("53", "986")
        + _tlv("54", amount_str)
        + _tlv("58", "BR")
        + _tlv("59", "EVELYN E RAMON")
        + _tlv("60", "SAO PAULO")
        + _tlv("62", additional_data)
        + "6304"
    )
    return payload_no_crc + _crc16_ccitt(payload_no_crc)


def _fallback_png_base64(size: int = 200) -> str:
    """Gera um PNG válido simples caso a biblioteca qrcode/Pillow não esteja instalada."""
    width = size
    height = size
    rows = []
    for y in range(height):
        row = bytearray([0])  # filtro None
        for x in range(width):
            border = x < 12 or y < 12 or x >= width - 12 or y >= height - 12
            finder_tl = 20 <= x < 64 and 20 <= y < 64 and (
                x < 28 or x >= 56 or y < 28 or y >= 56 or (34 <= x < 50 and 34 <= y < 50)
            )
            finder_tr = width - 64 <= x < width - 20 and 20 <= y < 64 and (
                x < width - 56 or x >= width - 28 or y < 28 or y >= 56 or (width - 50 <= x < width - 34 and 34 <= y < 50)
            )
            finder_bl = 20 <= x < 64 and height - 64 <= y < height - 20 and (
                x < 28 or x >= 56 or y < height - 56 or y >= height - 28 or (34 <= x < 50 and height - 50 <= y < height - 34)
            )
            pattern = (not border) and (((x // 8 + y // 8) % 2 == 0) and x > 24 and y > 24 and x < width - 24 and y < height - 24)
            is_dark = finder_tl or finder_tr or finder_bl or pattern
            row.append(44 if is_dark else 250)
        rows.append(bytes(row))

    raw = b"".join(rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 0, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    return base64.b64encode(png).decode("ascii")


def _generate_qr_base64(qr_text: str) -> str:
    try:
        import qrcode

        qr = qrcode.QRCode(version=None, box_size=8, border=2)
        qr.add_data(qr_text)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#2C3028", back_color="#FAF8F4")
        buffer = io.BytesIO()
        # pyrefly: ignore[unexpected-keyword]
        img.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("ascii")
    except Exception as exc:
        logger.warning("Fallback PNG usado para QR Code mock (%s)", exc)
        return _fallback_png_base64()


def _split_name(full_name: str) -> tuple[str, str]:
    parts = [p for p in full_name.strip().split() if p]
    if not parts:
        return "Convidado", "Casamento"
    if len(parts) == 1:
        return parts[0], "Convidado"
    return parts[0], " ".join(parts[1:])


class PixServiceError(Exception):
    """Erro controlado na integração Pix."""


def create_pix_payment(
    *,
    order_id: int,
    amount: float,
    description: str,
    payer_name: str,
    payer_email: str,
) -> dict[str, Any]:
    """Cria uma cobrança Pix via Mercado Pago (ou simulada se PIX_MOCK_MODE=true)."""
    if is_mock_mode():
        qr_code = _build_mock_brcode(order_id=order_id, amount=amount)
        qr_base64 = _generate_qr_base64(qr_code)
        return {
            "mp_payment_id": f"MOCK-PIX-{order_id}-{uuid.uuid4().hex[:6].upper()}",
            "mp_status": "pending",
            "qr_code": qr_code,
            "qr_code_base64": qr_base64,
            "mock_mode": True,
        }

    access_token = os.getenv("MP_ACCESS_TOKEN", "").strip()
    if not access_token or access_token.startswith("APP_USR-00000000"):
        raise PixServiceError(
            "MP_ACCESS_TOKEN não configurado. Defina suas credenciais do Mercado Pago ou ative PIX_MOCK_MODE=true."
        )

    try:
        import mercadopago
        from mercadopago.config import RequestOptions
    except ImportError as exc:
        raise PixServiceError("Biblioteca 'mercadopago' não instalada no ambiente.") from exc

    sdk = mercadopago.SDK(access_token)
    first_name, last_name = _split_name(payer_name)

    payment_data: dict[str, Any] = {
        "transaction_amount": round(float(amount), 2),
        "description": description[:255],
        "payment_method_id": "pix",
        "external_reference": str(order_id),
        "payer": {
            "email": payer_email,
            "first_name": first_name[:80],
            "last_name": last_name[:80],
        },
    }

    app_base_url = os.getenv("APP_BASE_URL", "").strip().rstrip("/")
    if app_base_url and "localhost" not in app_base_url and "127.0.0.1" not in app_base_url:
        payment_data["notification_url"] = f"{app_base_url}/api/webhooks/mercadopago"

    request_options = RequestOptions(
        custom_headers={"x-idempotency-key": f"evelyn-ramon-order-{order_id}"}
    )

    result = sdk.payment().create(payment_data, request_options)
    status_code = result.get("status")
    response = result.get("response", {})

    if status_code not in (200, 201):
        detail = response.get("message") or response.get("error") or str(response)
        logger.error("Erro Mercado Pago (%s): %s", status_code, detail)
        raise PixServiceError(f"Falha ao gerar cobrança Pix no Mercado Pago: {detail}")

    tx_data = response.get("point_of_interaction", {}).get("transaction_data", {})
    qr_code = tx_data.get("qr_code", "")
    qr_code_base64 = tx_data.get("qr_code_base64", "")

    if not qr_code or not qr_code_base64:
        raise PixServiceError("Mercado Pago não retornou os dados do QR Code Pix.")

    return {
        "mp_payment_id": str(response.get("id")),
        "mp_status": response.get("status", "pending"),
        "qr_code": qr_code,
        "qr_code_base64": qr_code_base64,
        "mock_mode": False,
    }


def fetch_payment_from_mercadopago(mp_payment_id: str) -> Optional[dict[str, Any]]:
    """Consulta o status autoritativo de um pagamento diretamente na API do Mercado Pago."""
    if is_mock_mode() or mp_payment_id.startswith("MOCK-PIX-"):
        return None

    access_token = os.getenv("MP_ACCESS_TOKEN", "").strip()
    if not access_token:
        return None

    try:
        import mercadopago

        sdk = mercadopago.SDK(access_token)
        result = sdk.payment().get(mp_payment_id)
        if result.get("status") == 200:
            return result.get("response", {})
        logger.warning("Mercado Pago get(%s) retornou %s", mp_payment_id, result.get("status"))
    except Exception as exc:
        logger.exception("Erro ao consultar pagamento %s no Mercado Pago: %s", mp_payment_id, exc)
    return None


def verify_webhook_signature(
    *,
    x_signature: Optional[str],
    x_request_id: Optional[str],
    data_id: Optional[str],
) -> bool:
    """Valida assinatura HMAC-SHA256 enviada pelo Mercado Pago quando MP_WEBHOOK_SECRET está definido."""
    secret = os.getenv("MP_WEBHOOK_SECRET", "").strip()
    if not secret or secret == "seu_segredo_webhook_mercadopago" or is_mock_mode():
        return True

    if not x_signature or not data_id:
        return False

    parts: dict[str, str] = {}
    for item in x_signature.split(","):
        if "=" in item:
            k, v = item.split("=", 1)
            parts[k.strip()] = v.strip()

    ts = parts.get("ts")
    v1 = parts.get("v1")
    if not ts or not v1:
        return False

    manifest_parts = [f"id:{data_id}"]
    if x_request_id:
        manifest_parts.append(f"request-id:{x_request_id}")
    manifest_parts.append(f"ts:{ts}")
    manifest = ";".join(manifest_parts) + ";"

    expected = hmac.new(secret.encode("utf-8"), manifest.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, v1)
