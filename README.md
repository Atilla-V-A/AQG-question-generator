# AQG: Automatic Question Generation

AQG writes exam questions from a course's own material, a textbook and its lecture slides, and keeps
a question only when the source proves its answer. Each question is saved with the sentences it was
taken from, so a reviewer can check it without opening the book.

It was built for a university software architecture course, on *Software Architecture in Practice*
(4th ed.) and the course's slides. Everything runs on one computer: the models are local and the
source material never leaves the machine.

## What it produces

Multiple-choice (five options), true/false, open-ended and scenario questions, at five difficulty
levels. A scenario question describes a system and asks which tactic or pattern fits it. Every
saved question records:

- the evidence: the exact sentences that prove the answer, with their section and page (or slide);
- warnings: anything the checks found doubtful but not wrong, for the reviewer to judge;
- its review: approved or rejected, with a reason and comment, and the original text if the
  reviewer corrected it.

## How a question is made

1. **Ingest.** The book is split into chunks of about 600 tokens along its sections. Slides are
   grouped whole, about 350 tokens per chunk, with the deck and slide title as the section.
2. **Embed and search.** Chunks are embedded with `qwen3-embedding:0.6b` and stored in a SQL
   Server 2025 `VECTOR(1024)` column. A topic is matched by cosine distance. If no chunk is close
   enough, the request is refused instead of answered from nowhere. Chunks from the topic's own
   chapter are tried first.
3. **Draft.** `qwen3:8b` writes a question from one chunk, following few-shot templates stored in
   the database. The chunk is given as numbered sentences, and the model must name the sentences
   that prove its answer.
4. **Prove.** A second call splits the answer into claims and checks each one against the cited
   sentences only. A claim that is not stated there rejects the draft. A fast check runs first,
   and the slower thinking mode only if it passes.
5. **Wrong options.** For multiple choice, the model proposes eight wrong options from the chunk
   and nearby chunks of the same chapter. Each is checked on its own, and four are kept, close in
   length to the answer. Then a reader without the key answers the question again. If it picks
   another option as correct, that option is replaced.
6. **Retry or keep.** A draft that fails is retried up to three times, each time a little bolder
   (temperature 0.4, 0.6, 0.8), and the model is told what was wrong. On the last try, problems of
   style are kept as warnings rather than rejections.
7. **Review.** Questions wait as `pending` until a person approves or rejects them.

### What rejects a draft, and what only warns

**Rejects (correctness):**
- an answer the evidence does not prove
- two options that are the same
- "all of the above"
- a question that refers to "the text" or "the chapter"
- an answer longer than six words
- an answer another question of the topic already uses
- a question that repeats an earlier one

**Warns (judgement):**
- the question uses the answer's own words
- only the correct option shares a word with the question
- the correct option is the longest
- the second reader chose differently
- a possible repeat of a saved question

These checks are strict on the first two tries.

The line is drawn there on purpose. In reviews the warnings predicted rejection well, but not well
enough to decide on their own, so the reviewer makes the final call.

## Learning from the reviewer

- **Rejected questions guide new ones.** The rejected questions of a topic, with the reviewer's
  reason and comment, are shown to the model as examples of what to avoid.
- **Turkish comments.** Comments written in Turkish are translated for the model. A checked
  English version can be stored, because the 8B model sometimes reversed a comment's meaning.
- **Revision.** `revise` rewrites a rejected question with its reason and comment. The new
  question points to the old one (`RevisionOf`) and is drafted from the topic's own chapter.
- **Corrections.** A reviewer's corrections ("option X should be Y") are applied to the saved
  question. The generated version is kept in `OriginalVersion`.

## Results so far

| Review round | Questions | Approved |
|---|---|---|
| 1: course topics, from the book | 50 | 33 (66%) |
| 2: rewrites of round 1's rejected questions | 17 | 11 |
| 2: Applied Patterns, from the slides only | 42 | 36 |

- **Corrections.** About a quarter of the approved questions needed a small correction before
  approval, usually one wrong option replaced or the answer shortened.
- **Warnings.** Without a warning, 88% of questions were approved in round 1 and 87% in round 2.
  With one, the rates were 44% and 65%.
- **The most telling warning was "the question uses the answer's words".** In round 2 the reviewer
  either rejected the question or removed exactly those words in 8 of the 13 questions it
  flagged.

## Known limits

- **Thin sources run out.** Some patterns have one to three slides. After three or four questions
  on them, new drafts either repeat earlier ones or fail the checks.
- **A small model is a lenient judge.** A plain "does this answer fit?" check with the 8B model
  accepted every answer, and was removed. The claim check and the second reader catch more, but
  two correct options still get through sometimes.
- **Word-based checks.** The giveaway checks compare words. They miss a hint that is paraphrased
  and sometimes flag a harmless shared word.
- **Figures and tables are not used.**
- **Slow on a laptop.** A question takes a minute or more, because every draft goes through
  several more model calls.
- **No login.** The API has no authentication. Keep it on your own machine.

## Repository layout

```
app/
  ingest/            PDF and slide loading, chunking, saving documents
  embed.py           embeddings for chunks that have none
  retrieval.py       vector search (book, slides or both)
  generation/        prompts, drafting, checks, templates, saving
  batch.py           long runs from a JSON plan
  main.py, api.py    FastAPI app; app/static/ is the local review page
  review_*.py        review store, text review form, review website build and pull
  question_edit.py   reviewer corrections and checked English comments
migrations/          Alembic; the schema itself is in migrations/sql/*.sql
review_site/         hosted review website (static pages and Vercel functions)
```

The source PDFs, generated questions, raw run logs and review data are not in the repository.
They quote copyrighted material and stay on the machine that runs AQG.

## Setup

| | macOS | Windows |
|---|---|---|
| uv | `brew install uv` | `winget install --id=astral-sh.uv -e` |
| ODBC Driver 18 | `brew tap microsoft/mssql-release https://github.com/Microsoft/homebrew-mssql-release`<br>`brew trust --formula microsoft/mssql-release/msodbcsql18`<br>`HOMEBREW_ACCEPT_EULA=Y brew install msodbcsql18` | Install "ODBC Driver 18 for SQL Server" from Microsoft's download page |
| Docker | Docker Desktop | Docker Desktop (or a native SQL Server 2025 install) |
| Ollama | ollama.com | ollama.com |

```bash
cp .env.example .env          # set MSSQL_SA_PASSWORD (Windows: copy .env.example .env)
uv sync
ollama pull qwen3-embedding:0.6b
ollama pull qwen3:8b
docker compose up -d          # SQL Server 2025; data stays in a Docker volume
uv run uvicorn app.main:app --reload --reload-dir app --reload-dir migrations --port 8000
```

On startup the app creates the `Aqg` database and applies the migrations (`AUTO_MIGRATE=false`
turns this off). The review page is at http://localhost:8000 and the API docs at
http://localhost:8000/docs.

Windows notes:
- **Docker.** Docker Desktop needs WSL2.
- **Native SQL Server 2025.** If you use it instead of Docker, enable TCP/IP on port 1433 in SQL
  Server Configuration Manager. Also choose Mixed Mode authentication, with the `sa` password from
  `.env`.

Never run `docker compose down -v`: `-v` deletes the database volume.

## Usage

### Load the sources

```bash
uv run python -m app.ingest "path/to/book.pdf" --pages 16-478 --dry-run   # inspect the chunks
uv run python -m app.ingest "path/to/book.pdf" --pages 16-478             # save them
uv run python -m app.ingest --slides path/to/decks/*.pdf                  # one document per deck
uv run python -m app.embed                                                # safe to rerun
uv run python -m app.retrieval "containers versus virtual machines"       # try a search
```

`--pages` takes PDF page numbers. Use a licensed copy of the book.

### Generate

```bash
uv run python -m app.generation "containers and virtual machines" --type mcq --difficulty easy -n 3 --save
```

- **Types:** `mcq`, `true_false`, `open_ended`, `scenario`.
- **Difficulty:** `very_easy` to `very_hard`, or `mix`, which rotates through all five.
- **Saving:** `--save` stores the questions as `pending`.

Long runs take a JSON plan and print each question as it is saved:

```bash
uv run python -m app.batch generate plan.json
uv run python -m app.batch revise plan.json      # [{"id": 26}, {"id": 47, "style": "scenario"}]
```

A generate job looks like this:

```json
{"topic": "broker pattern", "label": "Applied Patterns: Broker", "count": 5,
 "source": "slides", "style": "scenario", "per_chunk": 3}
```

- **`source`:** `book` or `slides`. Leave it out to use both.
- **`style`:** `standard` or `scenario`.
- **`per_chunk`:** lets one chunk give several questions.
- **`mention`, `exclude`, `focus`, `name`:** keep a run on one pattern. See `app/batch.py`.

### Review

| Endpoint | What it does |
|---|---|
| `POST /questions/generate` | Starts a background job and returns its id |
| `GET /jobs/{id}` | The job's progress (kept in memory until restart) |
| `GET /questions` | Questions with evidence; only `approved` unless `status` is set |
| `PATCH /questions/{id}` | Approve or reject (a rejection needs a reason), or correct the difficulty |

Every decision is copied to `review.ReviewedQuestions` and to
`reports/reviewed/reviewed_questions.txt`. Reviewers who cannot reach the machine have two
options.

**A text form:**
```bash
uv run python -m app.review_form export reports/reviewed/review_form.txt
uv run python -m app.review_form import <filled-in form> --dry-run
uv run python -m app.review_form import <filled-in form>
```

**A website (`review_site/`).** It is hosted on Vercel, and the decisions are stored in Upstash
Redis. It has no login, so share its address only with the reviewers. It also has a page that
lists the approved questions.
```bash
uv run python -m app.review_site build            # pending and approved questions -> review_site/lib/
cd review_site && npx vercel deploy --prod
node review_site/dev.mjs                          # or preview on http://localhost:3000
uv run python -m app.review_site pull --dry-run   # decisions made on the site
uv run python -m app.review_site pull             # save them
```
`pull` reads `REVIEW_SITE_URL` from `.env`.

**Corrections and translations** are applied from a JSON file:
```bash
uv run python -m app.question_edit corrections.json --dry-run
# [{"id": 33, "old": "an option", "new": "the corrected option"},
#  {"id": 35, "field": "question", "old": "words", "new": "other words"},
#  {"id": 26, "comment_en": "checked English version of the comment"}]
```

### Migrations

```bash
uv run alembic upgrade head
uv run alembic downgrade -1
uv run alembic current
```

Never edit a migration that has already run; add a new one.

## Stack

Python 3.13, FastAPI, LangChain, SQLAlchemy with pyodbc, Alembic, uv; SQL Server 2025; Ollama
with Qwen3 models. The review website is plain HTML with Vercel functions and Upstash Redis.

## License

MIT, see [LICENSE](LICENSE). The license covers the code only. It does not cover the book, the
slides, or questions generated from them.
