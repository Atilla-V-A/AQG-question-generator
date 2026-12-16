import bank from "../lib/bank.js";
import { json } from "../lib/http.js";

// GET /api/bank: the approved questions, as written by `python -m app.review_site build`.
export function GET() {
  return json({ questions: bank });
}
