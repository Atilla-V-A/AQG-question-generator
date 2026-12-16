// Local preview without Vercel: `node review_site/dev.mjs`, then open http://localhost:3000
// Decisions are kept in memory only.
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";

const routes = {
  "/api/questions": await import("./api/questions.js"),
  "/api/review": await import("./api/review.js"),
  "/api/bank": await import("./api/bank.js"),
};
const TYPES = { ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8" };
const port = Number(process.env.PORT ?? 3000);

createServer(async (req, res) => {
  const url = new URL(req.url, `http://localhost:${port}`);
  const route = routes[url.pathname];
  if (route) {
    const handler = route[req.method];
    if (!handler) return res.writeHead(405).end();
    const chunks = [];
    for await (const chunk of req) chunks.push(chunk);
    const request = new Request(url, { method: req.method, headers: req.headers,
                                       body: req.method === "GET" ? undefined : Buffer.concat(chunks) });
    const response = await handler(request);
    res.writeHead(response.status, Object.fromEntries(response.headers));
    return res.end(Buffer.from(await response.arrayBuffer()));
  }
  const name = url.pathname === "/" ? "index.html" : url.pathname.slice(1);
  const type = TYPES[name.slice(name.lastIndexOf("."))];
  if (!type || name.includes("/") || name.includes("..")) return res.writeHead(404).end("Not found");
  try {
    res.writeHead(200, { "Content-Type": type }).end(await readFile(new URL(`./public/${name}`, import.meta.url)));
  } catch {
    res.writeHead(404).end("Not found");
  }
}).listen(port, () => console.log(`review site on http://localhost:${port}`));
