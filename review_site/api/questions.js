import questions from "../lib/questions.js";
import { json } from "../lib/http.js";
import { readHistory, readReviews } from "../lib/store.js";

// GET /api/questions: the questions and the decisions so far (?history=1 adds every past decision).
export async function GET(request) {
  try {
    const withHistory = new URL(request.url).searchParams.get("history") === "1";
    return json({ questions, reviews: await readReviews(), ...(withHistory && { history: await readHistory() }) });
  } catch (error) {
    return json({ detail: error.message }, 503);
  }
}
