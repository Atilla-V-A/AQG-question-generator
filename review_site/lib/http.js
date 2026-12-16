// Every API answer is JSON and never cached, so reviewers always see the latest decisions.
export const json = (body, status = 200) =>
  Response.json(body, { status, headers: { "Cache-Control": "no-store" } });
