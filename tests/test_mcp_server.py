import unittest
from nbrain_zatca_mcp.server import (
    calculate_saudi_vat,
    decode_zatca_tlv,
    encode_zatca_tlv,
    handle_rpc_message,
    validate_saudi_vat_number,
)


class TestNBrainZatcaMcp(unittest.TestCase):
    def test_arabic_utf8_roundtrip(self):
        enc = encode_zatca_tlv(
            seller_name="منظومة إن برين للبرمجيات NBrain",
            vat_number="310122393500003",
            timestamp="2026-12-05T19:30:00Z",
            total_with_vat="1150.00",
            vat_amount="150.00",
        )
        dec = decode_zatca_tlv(enc["base64"])
        self.assertTrue(dec["valid_phase1_structure"])
        self.assertTrue(dec["valid_saudi_vat_number"])
        self.assertEqual(dec["phase"], "phase_1")
        self.assertEqual(dec["fields"]["seller_name"], "منظومة إن برين للبرمجيات NBrain")

    def test_decimal_vat_precision(self):
        res = calculate_saudi_vat("33.33", "15")
        self.assertEqual(res["vat_amount"], "5.00")
        self.assertEqual(res["total_with_vat"], "38.33")

    def test_invalid_vat_rejected(self):
        self.assertFalse(validate_saudi_vat_number("123456789012345")["valid"])
        with self.assertRaises(ValueError):
            encode_zatca_tlv("Test", "12345", "2026-12-05T00:00:00Z", "115.00", "15.00")

    def test_jsonrpc_lifecycle(self):
        init = handle_rpc_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(init["result"]["serverInfo"]["name"], "nbrain-zatca-mcp")
        listed = handle_rpc_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        self.assertEqual(len(listed["result"]["tools"]), 4)
        called = handle_rpc_message({
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "calculate_saudi_vat", "arguments": {"subtotal": "200.00"}},
        })
        self.assertFalse(called["result"]["isError"])
        self.assertEqual(called["result"]["structuredContent"]["total_with_vat"], "230.00")


if __name__ == "__main__":
    unittest.main()


def test_uae_trn_and_mcp_annotations():
    from nbrain_zatca_mcp.server import handle_rpc_message
    tools = handle_rpc_message({"jsonrpc": "2.0", "id": 10, "method": "tools/list"})["result"]["tools"]
    assert len(tools) == 5
    for t in tools:
        assert t["annotations"]["readOnlyHint"] is True
        assert t["annotations"]["destructiveHint"] is False
    res = handle_rpc_message({
        "jsonrpc": "2.0", "id": 11, "method": "tools/call",
        "params": {"name": "validate_uae_trn_and_vat", "arguments": {"trn": "100452981700003", "subtotal_aed": "1000.00"}}
    })["result"]["structuredContent"]
    assert res["valid_uae_fta_trn"] is True
    assert res["peppol_endpoint_id"] == "0235:1004529817"
    assert res["total_with_vat_aed"] == "1050.00"
