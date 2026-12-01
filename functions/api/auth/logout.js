/** POST /api/auth/logout -> ends this session. */
import { json, sameOrigin, cookieValue, sha256, sessionCookie } from "../../_lib/auth.js";

export async function onRequestPost({ request, env }) {
  if (!sameOrigin(request)) return json({ error: "forbidden" }, 403);
  const tok = cookieValue(request);
  if (tok && env.DB) await env.DB.prepare("DELETE FROM sessions WHERE token_hash = ?").bind(await sha256(tok)).run();
  return json({ status: "ok" }, 200, { "Set-Cookie": sessionCookie("", 0) });
}
