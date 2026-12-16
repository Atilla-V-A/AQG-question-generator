import questions from "../lib/questions.js";
import { json } from "../lib/http.js";
import { writeReview } from "../lib/store.js";

// The same rules as PATCH /questions/{id} in the local app.
const STATUSES = ["approved", "rejected", "pending"];
const REASONS = ["weak_options", "similar_options", "two_correct", "not_proven", "unclear", "wrong_topic",
                 "wrong_level", "duplicate", "trivial", "other"];
const LEVELS = ["very_easy", "easy", "medium", "hard", "very_hard"];
const IDS = new Set(questions.map(q => q.id));
const text = value => (typeof value === "string" ? value.trim() : "");

function problem(body) {
  if (!body || !IDS.has(body.id)) return "Unknown question";
  if (!STATUSES.includes(body.status)) return "Status must be approved, rejected or pending";
  if (text(body.comment).length > 1000) return "The comment is longer than 1000 characters";
  if (body.status === "rejected" && !REASONS.includes(body.reason)) return "Choose why you reject it";
  if (body.status === "rejected" && body.reason === "other" && !text(body.comment)) return "Write a comment for “Other”";
  if (body.difficulty && !LEVELS.includes(body.difficulty)) return "Unknown difficulty";
  return null;
}

// POST /api/review {id, status, reason, difficulty, comment}: saves one decision.
export async function POST(request) {
  const body = await request.json().catch(() => null);
  const error = problem(body);
  if (error) return json({ detail: error }, 400);
  const reviewedAt = new Date().toISOString();
  const review = body.status === "pending" ? null : {
    status: body.status,
    reason: body.status === "rejected" ? body.reason : null,
    difficulty: body.difficulty || null,  // only when the reviewer changed the level
    comment: text(body.comment) || null,
    reviewedAt,
  };
  try {
    await writeReview(body.id, review, { id: body.id, status: body.status, ...review, reviewedAt });
  } catch (storageError) {
    return json({ detail: storageError.message }, 503);
  }
  return json({ id: body.id, review });
}
