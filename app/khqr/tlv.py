# # tag
# from binascii import crc_hqx
#
# def tlv(tag: str, value: str):
#     return f"{tag}{len(value):02}{value}"
# print(tlv("01","12"))
#
#
# def crc (qr: str) -> str:
#     return f"{crc_hqx(qr.encode("utf-8"),0xFFFF):04X}"

import hashlib


def tlv(tag: str, value: str) -> str:
    if len(tag) != 2:
        raise ValueError(f"EMVCo tag must be 2 characters, got '{tag}'")
    byte_len = len(value.encode("utf-8"))
    if byte_len > 99:
        raise ValueError(f"TLV value for tag {tag} exceeds 99 bytes ({byte_len})")
    return f"{tag}{byte_len:02d}{value}"


def crc16_ccitt_false(payload: str) -> str:
    crc = 0xFFFF
    for byte in payload.encode("utf-8"):
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def khqr_md5(qr_string: str) -> str:
    return hashlib.md5(qr_string.encode("utf-8")).hexdigest()

