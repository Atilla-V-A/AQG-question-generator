// Review decisions live in Upstash Redis (Vercel Marketplace, free plan):
// one hash with a field per question id, plus a history list of every decision for the research log.
// Without the Redis variables (local preview with dev.mjs) they live in memory and vanish on restart.
const REVIEWS = "aqg:reviews";
const HISTORY = "aqg:history";
const url = process.env.KV_REST_API_URL ?? process.env.UPSTASH_REDIS_REST_URL;
const token = process.env.KV_REST_API_TOKEN ?? process.env.UPSTASH_REDIS_REST_TOKEN;
const memory = { reviews: new Map(), history: [] };

function local() {
  if (url && token) return false;
  if (process.env.VERCEL) throw new Error("Storage is not set up: connect Upstash Redis to this project");
  return true;
}

async function redis(command) {
  const response = await fetch(url, {
    method: "POST", headers: { Authorization: `Bearer ${token}` }, body: JSON.stringify(command) });
  const data = await response.json().catch(() => ({}));
  if (!response.ok || data.error) throw new Error(`Storage error: ${data.error ?? response.status}`);
  return data.result;
}

export async function readReviews() {
  if (local()) return Object.fromEntries(memory.reviews);
  const flat = (await redis(["HGETALL", REVIEWS])) ?? [];  // [field, value, field, value, ...]
  const reviews = {};
  for (let i = 0; i < flat.length; i += 2) reviews[flat[i]] = JSON.parse(flat[i + 1]);
  return reviews;
}

export async function readHistory() {
  if (local()) return memory.history;
  return ((await redis(["LRANGE", HISTORY, "0", "-1"])) ?? []).map(entry => JSON.parse(entry));
}

// review is null when the question goes back to "to review"
export async function writeReview(id, review, event) {
  const field = String(id);
  if (local()) {
    review ? memory.reviews.set(field, review) : memory.reviews.delete(field);
    memory.history.push(event);
    return;
  }
  await redis(review ? ["HSET", REVIEWS, field, JSON.stringify(review)] : ["HDEL", REVIEWS, field]);
  await redis(["RPUSH", HISTORY, JSON.stringify(event)]);
}
