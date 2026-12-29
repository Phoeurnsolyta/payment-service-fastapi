from dataclasses import dataclass
from decimal import Decimal
import io
import time
import qrcode
from app.khqr.tlv import crc16_ccitt_false, khqr_md5, tlv

CURRENCY = {
    "USD": "840",
    "KHR": "116",
}

@dataclass(frozen=True)
class GeneratedKHQR:
    qr_string: str
    md5: str
    created_at_ms: int
    expires_at_ms: int

def format_khqr_amount(amount: Decimal, currency: str) -> str:
    curr = currency.upper()
    if curr == "KHR":
        return str(int(amount.quantize(Decimal("1"))))
    if curr == "USD":
        return f"{amount.quantize(Decimal('0.01')):.2f}"
    raise ValueError(f"Unsupported KHQR currency: {currency}")


def generate_dynamic_khqr(
    *,
    account_id: str,
    amount: Decimal,
    currency: str,
    bill_number: str,
    merchant_name: str,
    merchant_city: str,
    expire_seconds: int = 300,
    mcc: str = "5999",
) -> GeneratedKHQR:
    curr = currency.upper()
    if curr not in CURRENCY:
        raise ValueError("KHQR supports only USD or KHR")
    if amount <= 0:
        raise ValueError("Dynamic KHQR amount must be greater than 0")

    if not account_id or not account_id.strip():
        raise ValueError("BAKONG_ACCOUNT_ID is not configured")
    if not bill_number or not bill_number.strip():
        raise ValueError("bill_number is required")

    now_ms = int(time.time() * 1000)
    exp_ms = now_ms + (expire_seconds * 1000)
    merchant_account_info = tlv("29", tlv("00", account_id.strip()))
    additional_data = tlv("62", tlv("01", bill_number.strip()[:25]))
    timestamp_data = tlv("99", tlv("00", str(now_ms)) + tlv("01", str(exp_ms)))

    body = (
        tlv("00", "01")
        + tlv("01", "12")
        + merchant_account_info
        + tlv("52", mcc)
        + tlv("53", CURRENCY[curr])
        + tlv("54", format_khqr_amount(amount, curr))
        + tlv("58", "KH")
        + tlv("59", merchant_name[:25])
        + tlv("60", merchant_city[:15])
        + additional_data
        + timestamp_data
        + "6304"
    )

    qr_string = body + crc16_ccitt_false(body)
    return GeneratedKHQR(
        qr_string=qr_string,
        md5=khqr_md5(qr_string),
        created_at_ms=now_ms,
        expires_at_ms=exp_ms,
    )


def render_qr_png_bytes(qr_string: str) -> bytes:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(qr_string)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()