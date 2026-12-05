"""Zero-dependency Model Context Protocol (MCP) stdio server for Saudi ZATCA Phase 1 & 2.

Built by NBrain (https://nbra.in) & Eng. Nadeem Mohamed Badr El-Din (https://nadeembadr.com).
"""
from __future__ import annotations

import base64
import json
import re
import sys
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

TAG_NAMES: dict[int, str] = {
    1: "seller_name",
    2: "vat_number",
    3: "timestamp",
    4: "total_with_vat",
    5: "vat_amount",
    6: "xml_invoice_hash",
    7: "ecdsa_signature",
    8: "ecdsa_public_key",
    9: "zatca_csid_stamp",
}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "decode_zatca_tlv",
        "description": "Decode and validate a Saudi ZATCA Phase 1 (Tags 1-5) or Phase 2 (Tags 1-9) Base64 TLV QR payload.",
        "annotations": {
            "title": "Decode Saudi ZATCA TLV QR",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "string", "description": "Base64-encoded ZATCA TLV QR string"}
            },
            "required": ["payload"],
        },
    },
    {
        "name": "encode_zatca_tlv",
        "description": "Encode Saudi ZATCA Phase 1 invoice fields into a compliant UTF-8 Base64 TLV QR string.",
        "annotations": {
            "title": "Encode Saudi ZATCA Phase 1 TLV QR",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "seller_name": {"type": "string", "description": "Seller name (Arabic or English UTF-8)"},
                "vat_number": {"type": "string", "description": "15-digit Saudi VAT number (3XXXXXXXXXXXXX3)"},
                "timestamp": {"type": "string", "description": "ISO-8601 timestamp (e.g. 2026-12-05T19:30:00Z)"},
                "total_with_vat": {"type": "string", "description": "Invoice total including VAT (2 decimals)"},
                "vat_amount": {"type": "string", "description": "VAT amount (2 decimals)"},
            },
            "required": ["seller_name", "vat_number", "timestamp", "total_with_vat", "vat_amount"],
        },
    },
    {
        "name": "validate_saudi_vat_number",
        "description": "Validate whether a string conforms to Saudi ZATCA 15-digit VAT registration format (3XXXXXXXXXXXXX3).",
        "annotations": {
            "title": "Validate Saudi 15-Digit VAT Number",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {"vat_number": {"type": "string"}},
            "required": ["vat_number"],
        },
    },
    {
        "name": "calculate_saudi_vat",
        "description": "Compute exact Saudi 15% VAT (or Bahrain 10%, Egypt 14%, UAE/Oman 5%) using Decimal ROUND_HALF_UP arithmetic.",
        "annotations": {
            "title": "Calculate GCC & Egypt VAT (Decimal Safe)",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtotal": {"type": "string", "description": "Subtotal excluding VAT, e.g. '1000.00'"},
                "vat_rate": {"type": "string", "description": "VAT percentage, default '15'"},
            },
            "required": ["subtotal"],
        },
    },
    {
        "name": "validate_uae_trn_and_vat",
        "description": "Validate a 15-digit UAE FTA TRN (100XXXXXXXXXXXX), derive the 10-digit Peppol PINT-AE TIN (scheme 0235), and compute exact 5% AED VAT.",
        "annotations": {
            "title": "Validate UAE FTA TRN & PINT-AE VAT",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "trn": {"type": "string", "description": "15-digit UAE FTA TRN starting with 100"},
                "subtotal_aed": {"type": "string", "description": "Optional net invoice amount in AED"},
            },
            "required": ["trn"],
        },
    },
]


def validate_saudi_vat_number(vat_number: str) -> dict[str, Any]:
    val = str(vat_number or "").strip()
    is_valid = bool(re.fullmatch(r"3\d{13}3", val))
    reason = (
        "Valid 15-digit Saudi ZATCA VAT registration number."
        if is_valid
        else "Must be exactly 15 digits starting and ending with '3'."
    )
    return {"vat_number": val, "valid": is_valid, "reason": reason}


def decode_zatca_tlv(payload: str) -> dict[str, Any]:
    clean = re.sub(r"\s+", "", str(payload or ""))
    if not clean or len(clean) > 8192:
        raise ValueError("Payload must be a non-empty Base64 string under 8192 characters.")
    raw = base64.b64decode(clean, validate=True)
    idx = 0
    fields: dict[str, Any] = {}
    tags_seen: list[int] = []
    while idx < len(raw):
        if idx + 2 > len(raw):
            raise ValueError(f"Truncated TLV header at byte {idx}.")
        tag = raw[idx]
        length = raw[idx + 1]
        idx += 2
        if idx + length > len(raw):
            raise ValueError(f"Tag {tag} declares {length} bytes but only {len(raw) - idx} bytes remain.")
        val_bytes = raw[idx : idx + length]
        idx += length
        tags_seen.append(tag)
        key = TAG_NAMES.get(tag, f"tag_{tag}")
        fields[key] = val_bytes.hex().upper() if tag >= 6 else val_bytes.decode("utf-8", errors="strict")
    tag_set = set(tags_seen)
    has_p1 = all(t in tag_set for t in (1, 2, 3, 4, 5))
    has_p2 = any(t in tag_set for t in (6, 7, 8, 9))
    vat_check = validate_saudi_vat_number(str(fields.get("vat_number", "")))
    return {
        "valid_phase1_structure": has_p1,
        "valid_saudi_vat_number": vat_check["valid"],
        "phase": "phase_2" if has_p2 else ("phase_1" if has_p1 else "incomplete"),
        "byte_length": len(raw),
        "tags": tags_seen,
        "fields": fields,
    }


def encode_zatca_tlv(
    seller_name: str,
    vat_number: str,
    timestamp: str,
    total_with_vat: str,
    vat_amount: str,
) -> dict[str, Any]:
    ordered = [
        (1, str(seller_name or "").strip()),
        (2, str(vat_number or "").strip()),
        (3, str(timestamp or "").strip()),
        (4, str(total_with_vat or "").strip()),
        (5, str(vat_amount or "").strip()),
    ]
    if any(not v for _, v in ordered):
        raise ValueError("All 5 Phase 1 fields are required.")
    if not validate_saudi_vat_number(ordered[1][1])["valid"]:
        raise ValueError("vat_number must be a 15-digit Saudi VAT number starting and ending with 3.")
    buf = bytearray()
    for tag, val in ordered:
        val_bytes = val.encode("utf-8")
        if len(val_bytes) > 255:
            raise ValueError(f"Tag {tag} exceeds single-byte TLV limit (255 UTF-8 bytes).")
        buf.append(tag)
        buf.append(len(val_bytes))
        buf.extend(val_bytes)
    return {
        "base64": base64.b64encode(bytes(buf)).decode("ascii"),
        "hex": bytes(buf).hex().upper(),
        "byte_length": len(buf),
    }


def calculate_saudi_vat(subtotal: str, vat_rate: str = "15") -> dict[str, Any]:
    try:
        sub = Decimal(str(subtotal).strip())
        rate = Decimal(str(vat_rate).strip())
    except InvalidOperation as exc:
        raise ValueError("subtotal and vat_rate must be valid decimal strings.") from exc
    if sub < 0 or rate < 0 or rate > 100:
        raise ValueError("subtotal must be >= 0 and vat_rate between 0 and 100.")
    q = Decimal("0.01")
    sub_q = sub.quantize(q, rounding=ROUND_HALF_UP)
    vat_q = (sub_q * rate / Decimal("100")).quantize(q, rounding=ROUND_HALF_UP)
    tot_q = (sub_q + vat_q).quantize(q, rounding=ROUND_HALF_UP)
    return {
        "subtotal": f"{sub_q:.2f}",
        "vat_rate_percent": str(rate),
        "vat_amount": f"{vat_q:.2f}",
        "total_with_vat": f"{tot_q:.2f}",
        "currency": "SAR",
    }


def validate_uae_trn_and_vat(trn: str, subtotal_aed: str = "") -> dict[str, Any]:
    clean = re.sub(r"\s+", "", str(trn or ""))
    valid_trn = bool(re.fullmatch(r"100\d{12}", clean))
    tin = clean[:10] if len(clean) >= 10 else ""
    out: dict[str, Any] = {
        "trn": clean,
        "valid_uae_fta_trn": valid_trn,
        "peppol_tin": tin if valid_trn else None,
        "peppol_endpoint_id": f"0235:{tin}" if valid_trn else None,
        "pint_ae_customization_id": "urn:peppol:pint:billing-1@ae-1",
        "standard_vat_rate_percent": "5",
        "currency": "AED",
    }
    raw_sub = str(subtotal_aed or "").strip()
    if raw_sub:
        try:
            sub = Decimal(raw_sub)
        except InvalidOperation as exc:
            raise ValueError("subtotal_aed must be a valid decimal string.") from exc
        if sub < 0:
            raise ValueError("subtotal_aed must be >= 0.")
        q = Decimal("0.01")
        sub_q = sub.quantize(q, rounding=ROUND_HALF_UP)
        vat_q = (sub_q * Decimal("5") / Decimal("100")).quantize(q, rounding=ROUND_HALF_UP)
        tot_q = (sub_q + vat_q).quantize(q, rounding=ROUND_HALF_UP)
        out["subtotal_aed"] = f"{sub_q:.2f}"
        out["vat_amount_aed"] = f"{vat_q:.2f}"
        out["total_with_vat_aed"] = f"{tot_q:.2f}"
    return out


def handle_rpc_message(req: dict[str, Any]) -> dict[str, Any] | None:
    rpc_id = req.get("id")
    method = str(req.get("method") or "")
    params = req.get("params") if isinstance(req.get("params"), dict) else {}
    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "nbrain-zatca-mcp", "version": "1.1.0"},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rpc_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        name = str(params.get("name") or "")
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            if name == "decode_zatca_tlv":
                out = decode_zatca_tlv(str(args.get("payload") or ""))
            elif name == "encode_zatca_tlv":
                out = encode_zatca_tlv(
                    seller_name=str(args.get("seller_name") or ""),
                    vat_number=str(args.get("vat_number") or ""),
                    timestamp=str(args.get("timestamp") or ""),
                    total_with_vat=str(args.get("total_with_vat") or ""),
                    vat_amount=str(args.get("vat_amount") or ""),
                )
            elif name == "validate_saudi_vat_number":
                out = validate_saudi_vat_number(str(args.get("vat_number") or ""))
            elif name == "calculate_saudi_vat":
                out = calculate_saudi_vat(
                    subtotal=str(args.get("subtotal") or ""),
                    vat_rate=str(args.get("vat_rate") or "15"),
                )
            elif name == "validate_uae_trn_and_vat":
                out = validate_uae_trn_and_vat(
                    trn=str(args.get("trn") or ""),
                    subtotal_aed=str(args.get("subtotal_aed") or ""),
                )
            else:
                return {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": -32601, "message": f"Unknown tool: {name}"}}
            return {
                "jsonrpc": "2.0",
                "id": rpc_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}],
                    "structuredContent": out,
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": rpc_id,
                "result": {"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True},
            }
    return {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main() -> None:
    """Serve newline-delimited JSON-RPC 2.0 MCP messages over stdio."""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            resp = (
                handle_rpc_message(msg)
                if isinstance(msg, dict)
                else {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
            )
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
