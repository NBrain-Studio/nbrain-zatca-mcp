/**
 * Cloudflare Worker Edge MCP Server for Saudi ZATCA TLV & UAE PINT-AE TRN Validation.
 * Built by NBrain (https://nbra.in) & Eng. Nadeem Mohamed Badr El-Din (https://nadeembadr.com).
 */
const TAGS = {1:"seller_name",2:"vat_number",3:"timestamp",4:"total_with_vat",5:"vat_amount",6:"xml_invoice_hash",7:"ecdsa_signature",8:"ecdsa_public_key",9:"zatca_csid_stamp"};
const dec = new TextDecoder("utf-8");

function decodeZatca(b64) {
  const bin = atob(String(b64 || "").replace(/\s+/g, ""));
  const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0));
  let i = 0; const fields = {}; const tags = [];
  while (i + 2 <= bytes.length) {
    const t = bytes[i], l = bytes[i + 1]; i += 2;
    if (i + l > bytes.length) throw new Error(`Truncated TLV tag ${t}`);
    const slice = bytes.slice(i, i + l); i += l;
    tags.push(t);
    fields[TAGS[t] || `tag_${t}`] = t >= 6 ? Array.from(slice, (b) => b.toString(16).padStart(2, "0")).join("").toUpperCase() : dec.decode(slice);
  }
  const hasP1 = [1,2,3,4,5].every((t) => tags.includes(t));
  const hasP2 = [6,7,8,9].some((t) => tags.includes(t));
  return { valid_phase1_structure: hasP1, valid_saudi_vat_number: /^3\d{13}3$/.test(fields.vat_number || ""), phase: hasP2 ? "phase_2" : (hasP1 ? "phase_1" : "incomplete"), tags, fields };
}

export default {
  async fetch(request) {
    const hdr = { "Content-Type": "application/json; charset=utf-8", "Access-Control-Allow-Origin": "*" };
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: { ...hdr, "Access-Control-Allow-Methods": "GET, POST, OPTIONS", "Access-Control-Allow-Headers": "Content-Type" } });
    if (request.method === "GET") return new Response(JSON.stringify({ name: "io.github.NBrain-Studio/nbrain-zatca-mcp", runtime: "cloudflare-workers", webTool: "https://nbra.in/tools/zatca-qr-inspector" }), { headers: hdr });
    const req = await request.json();
    if (req.method === "initialize") return new Response(JSON.stringify({ jsonrpc: "2.0", id: req.id, result: { protocolVersion: "2024-11-05", capabilities: { tools: {} }, serverInfo: { name: "nbrain-zatca-mcp-edge", version: "1.1.0" } } }), { headers: hdr });
    if (req.method === "tools/list") return new Response(JSON.stringify({ jsonrpc: "2.0", id: req.id, result: { tools: [{ name: "decode_zatca_tlv", description: "Decode Saudi ZATCA Phase 1/2 Base64 TLV QR", annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false }, inputSchema: { type: "object", properties: { payload: { type: "string" } }, required: ["payload"] } }] } }), { headers: hdr });
    if (req.method === "tools/call" && req.params?.name === "decode_zatca_tlv") {
      const out = decodeZatca(req.params?.arguments?.payload);
      return new Response(JSON.stringify({ jsonrpc: "2.0", id: req.id, result: { content: [{ type: "text", text: JSON.stringify(out) }], structuredContent: out, isError: false } }), { headers: hdr });
    }
    return new Response(JSON.stringify({ jsonrpc: "2.0", id: req.id, error: { code: -32601, message: "Method or tool not found" } }), { headers: hdr });
  },
};
