// node isolation.mjs  (checks the pinned runtime's own functions, no network)
import assert from "node:assert";
import { filterSlyData, allowedDownstreamSly } from "./site_a/runtime/kernel.js";
import { selectPeerRouter } from "./site_a/runtime/engine.js";
const secret = { secret: "MARKER", ok: "yes" };
assert.deepStrictEqual(filterSlyData(secret, allowedDownstreamSly({}) || []), {});
assert.deepStrictEqual(filterSlyData(secret, allowedDownstreamSly({ allow: { to_downstream: { sly_data: ["ok"] } } })), { ok: "yes" });
assert.deepStrictEqual(selectPeerRouter({ baseUrl: "http://caller/v1", mock: false }), { baseUrl: "http://caller/v1", mock: false });
console.log("isolation checks passed");
