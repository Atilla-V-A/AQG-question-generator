# AQG: Automatic Question Generation

AQG writes exam questions from a course's own material, a textbook and its lecture slides, and keeps
a question only when the source proves its answer. Each question is saved with the sentences it was
taken from, so a reviewer can check it without opening the book.

It was built for a university software architecture course, on *Software Architecture in Practice*
(4th ed.) and the course's slides. Everything runs on one computer: the models are local and the
source material never leaves the machine.

To run it yourself, follow [Install on your own computer](#install-on-your-own-computer).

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
   Server 2025 `VECTOR(1024)` column. A topic is matched by cosine distance, in every document or
   only in the ones chosen (see [Choose the source](#choose-the-source)). If no chunk is close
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
   length to the answer. For "which pattern fits" questions, a plan can instead give the course's
   patterns, and the model picks the most tempting wrong ones from that list. Then a reader without
   the key answers the question again. If it picks another option as correct, that option is
   replaced.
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
- an answer of the wrong kind: a quality attribute where the question asks for a tactic or pattern
- an answer another question of the topic already uses
- a question that repeats an earlier one

**Warns (judgement):**
- the question uses the answer's own words
- only the correct option shares a word with the question
- the correct option is the longest
- the second reader chose differently
- a possible repeat of a saved question
- nearly the same options (four of five) as another question of the topic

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
  retrieval.py       vector search (book, slides, chosen documents or all)
  sources.py         the loaded documents and their ids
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

## Install on your own computer

These steps take a computer from nothing to a first question. Expect about an hour, most of it
spent on downloads (about 8 GB).

The steps were tested on macOS with Apple Silicon. The Windows commands are given, but they have
not been tried on a Windows computer yet.

**You need:**
- **Memory:** 16 GB. The generation model takes about 6 to 7 GB while it runs, and SQL Server
  needs 2 GB.
- **Disk:** about 10 GB free.
- **Your course material as PDF files:** a book, lecture slides, or both. They are not included.

### Step 1. Install the tools

| Tool | What it is for | macOS | Windows |
|---|---|---|---|
| Homebrew | installs the macOS tools below (and Git) | see brew.sh | not needed |
| Git | downloads AQG | comes with Homebrew | `winget install --id Git.Git -e` |
| uv | Python and its packages | `brew install uv` | `winget install --id=astral-sh.uv -e` |
| Docker Desktop | runs SQL Server | docker.com | docker.com (it needs WSL2) |
| Ollama | runs the models | ollama.com | ollama.com |
| ODBC Driver 18 | lets Python reach SQL Server | `brew tap microsoft/mssql-release https://github.com/Microsoft/homebrew-mssql-release`<br>`brew trust --formula microsoft/mssql-release/msodbcsql18`<br>`HOMEBREW_ACCEPT_EULA=Y brew install msodbcsql18` | "ODBC Driver 18 for SQL Server" from Microsoft's download page |

On a Mac with Apple Silicon (M1 or later), open Docker Desktop, go to Settings > General, and make
sure "Use Rosetta for x86_64/amd64 emulation on Apple Silicon" is on. SQL Server is built only for
Intel processors and runs through Rosetta.

Open Docker Desktop and Ollama once, so that both run in the background. Then check the tools in a
new terminal. Each command should print a version number:

```bash
git --version
uv --version
docker --version
ollama --version
```

To check the ODBC driver on macOS, run `odbcinst -q -d`. It should print
`[ODBC Driver 18 for SQL Server]`. On Windows, open "ODBC Data Sources (64-bit)": the driver should
be listed on the Drivers tab.

### Step 2. Download AQG

```bash
git clone https://github.com/Atilla-V-A/AQG-question-generator.git
cd AQG-question-generator
```

Run every later command in this folder.

### Step 3. Choose a database password

```bash
cp .env.example .env          # Windows: copy .env.example .env
```

Open `.env` in a text editor (macOS: `open -e .env`, Windows: `notepad .env`). Replace
`ChangeMe_123!` with your own password.
- **Rules:** at least 8 characters, with an upper-case letter, a lower-case letter, a digit and a
  symbol. SQL Server refuses a password that breaks them.
- **Symbol:** use `_`, `!`, `-` or `.`. A `$`, a quote or a space can break the setup.
- **Choose it now.** SQL Server keeps the password it first started with. Changing `.env` later
  does not change it.

Git ignores `.env`, so the password stays on your computer.

### Step 4. Start SQL Server

```bash
docker compose up -d
docker compose ps
```

The first start downloads about 2.2 GB. Repeat `docker compose ps` until the status shows
`(healthy)`. This takes up to a minute after the download.

If the status shows `unhealthy` or `Restarting`, run `docker compose logs mssql` to see why. The
usual reason is a password that breaks the rules.

### Step 5. Download the models

```bash
ollama pull qwen3-embedding:0.6b
ollama pull qwen3:8b
ollama list
```

`ollama list` should show both models, of 639 MB and 5.2 GB.

### Step 6. Install the Python packages

```bash
uv sync
```

uv downloads Python 3.13 if the computer does not have it. It puts the packages in a `.venv` folder
inside the project.

### Step 7. Start AQG

```bash
uv run uvicorn app.main:app --port 8000
```

On the first start, AQG creates its database (`Aqg`) and its tables. Wait until the terminal prints
`Application startup complete`. Then open http://localhost:8000: the review page shows no
questions yet. The API documentation is at http://localhost:8000/docs.

Leave this terminal open. Open a second terminal in the same folder for the next steps.

### Step 8. Load your course material

**A book.** First see how the book would be split, then save it:

```bash
uv run python -m app.ingest "path/to/book.pdf" --pages 16-478 --dry-run
uv run python -m app.ingest "path/to/book.pdf" --pages 16-478
```

`--pages` is the range of PDF pages to use, as a PDF viewer numbers them, not as they are printed
on the pages. Leave out the front matter and the index. The first run downloads a small tokenizer
from Hugging Face, so it needs an internet connection. Its warning about "unauthenticated requests
to the HF Hub" is harmless.

**Slides.** Load one deck or several at once:

```bash
uv run python -m app.ingest --slides "path/to/slides/*.pdf"
```

**Then make the material searchable** and check it:

```bash
uv run python -m app.embed
uv run python -m app.sources
```

`app.sources` lists every document with its id. A note after a document means that some of its
parts are not embedded yet. Run `app.embed` again; it continues where it stopped.

**Or add them on the page.** Open "Sources" on http://localhost:8000. Under "Add PDFs", choose
"Slide decks" or "A book". For a book you can also give the pages and a title. Then drop the PDFs
on the dashed box or click it to choose them, and click "Add". The page reads, saves and embeds
each file, shows its progress, and adds it to the tiles when it is ready.

### Step 9. Generate a first question

On http://localhost:8000, enter a topic that your material covers, for example "availability
tactics". Choose the question type, and under "Sources" clear any document you do not want to use.
Then click "Generate questions". A question takes one to three minutes on a laptop.

From the terminal it works the same way:

```bash
uv run python -m app.generation "availability tactics" --type mcq -n 1 --save
```

### Step 10. Review it

The question appears under "Pending" on the same page, with the sentences that prove it. Approve
or reject it there.

### Stopping and starting again

- **To stop:** press Ctrl+C in the terminal that runs AQG. Then run `docker compose stop`. The
  questions stay in the database.
- **To start again:** open Docker Desktop and Ollama. Run `docker compose start`, then the command
  of step 7.
- **Never run `docker compose down -v`.** The `-v` deletes the database with all its questions.

### If something goes wrong

| Message | Cause and fix |
|---|---|
| `Login failed for user 'sa'` | The password in `.env` is not the one SQL Server first started with. Put that password back in `.env`. |
| `Login timeout expired` | SQL Server is not running. Open Docker Desktop, run `docker compose up -d` and wait for `(healthy)`. |
| `Can't open lib 'ODBC Driver 18 for SQL Server'` | The ODBC driver is not installed (step 1). |
| `Failed to connect to Ollama` | Ollama is not running. Open the Ollama app. |
| `model "qwen3:8b" not found` | The model was not downloaded (step 5). |
| `port is already allocated` (from `docker compose up`) | Another SQL Server uses port 1433. Stop it, or change `"1433:1433"` in `docker-compose.yml` to `"1434:1433"` and add `MSSQL_PORT=1434` to `.env`. |
| `No book or slide section is close to ...` | The material does not cover the topic, or it is not embedded yet. Check with `uv run python -m app.sources`. |

**Windows with SQL Server installed natively** instead of in Docker: in SQL Server Configuration
Manager, enable TCP/IP on port 1433. Choose Mixed Mode authentication, with the `sa` password from
`.env`.

**For development**, start AQG with
`uv run uvicorn app.main:app --reload --reload-dir app --reload-dir migrations --port 8000`. It
restarts when the code changes. `AUTO_MIGRATE=false` in `.env` stops AQG from applying migrations
on startup.

## Settings

All settings have defaults. To change one, add a line such as `MIN_TOPIC_SIMILARITY=0.35` to
`.env` and restart AQG.

| Setting | Default | What it changes |
|---|---|---|
| `MSSQL_SA_PASSWORD` | none (required) | The SQL Server password, read by Docker and by AQG |
| `MSSQL_HOST`, `MSSQL_PORT` | `localhost`, `1433` | Where SQL Server runs |
| `MSSQL_DATABASE` | `Aqg` | The database; AQG creates it if it does not exist |
| `MSSQL_DRIVER` | `ODBC Driver 18 for SQL Server` | The ODBC driver's name |
| `AUTO_MIGRATE` | `true` | Whether AQG applies new migrations when it starts |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Where Ollama runs |
| `GENERATION_MODEL` | `qwen3:8b` | The model that writes and checks the questions |
| `EMBEDDING_MODEL` | `qwen3-embedding:0.6b` | The search model. Keep it: the stored chunks were embedded with it, and the column holds 1024 numbers per chunk |
| `MIN_TOPIC_SIMILARITY` | `0.40` | How close a passage must be to the topic (0 to 1). Lower finds more passages, but less relevant ones |
| `GENERATION_TEMPERATURE` | `0.4` | How freely the model writes on the first try; each retry adds 0.2, up to 0.9 |
| `GENERATION_ATTEMPTS` | `3` | Tries per passage. On the last one, problems of style become warnings |
| `CHUNK_MAX_TOKENS`, `CHUNK_OVERLAP_TOKENS` | `600`, `90` | The size and overlap of book chunks, for books loaded afterwards |
| `REVIEW_SITE_URL` | none | The review website's address, used by `review_site pull` |

## Usage

### Load the sources

```bash
uv run python -m app.ingest "path/to/book.pdf" --pages 16-478 --dry-run   # inspect the chunks
uv run python -m app.ingest "path/to/book.pdf" --pages 16-478             # save them
uv run python -m app.ingest --slides "path/to/decks/*.pdf"                # one document per deck
uv run python -m app.embed                                                # safe to rerun
uv run python -m app.sources                                              # the documents and their ids
uv run python -m app.retrieval "containers versus virtual machines"       # try a search
```

`--pages` takes PDF page numbers. Use a licensed copy of the book.

### Choose the source

By default a question can come from any loaded document. It can also be limited to the book, to
the slides, or to chosen documents:

```bash
uv run python -m app.generation "broker pattern" --source slides       # only the slides
uv run python -m app.generation "broker pattern" --documents 16 17     # only these two decks
uv run python -m app.retrieval "broker pattern" --documents 16 17      # see what that search finds
```

- **Ids:** `uv run python -m app.sources` lists them, and `GET /sources` returns them.
- **Review page:** the Sources panel shows every document as a tile, all chosen at first. Clear a
  tile to leave that document out. "All", "Book only", "Slides only" and "Clear" change many tiles
  at once. The line above the tiles says what is chosen ("All except 03.2 Technical Debt"), and the
  browser remembers the choice for the next visit. New PDFs can be added below the tiles (see step 8).
  A document cannot be removed from the page; clear its tile to leave it out.
- **API:** `POST /questions/generate` takes `"source": "book"` or `"slides"`, or
  `"documents": [16, 17]`.
- **Batch plans:** the same two keys, `source` and `documents`.

The question and its evidence always come from the chosen documents. Wrong options can also come
from nearby parts of the same chapter or lecture.

### Generate

```bash
uv run python -m app.generation "containers and virtual machines" --type mcq --difficulty easy -n 3 --save
```

- **Types:** `mcq`, `true_false`, `open_ended`, `scenario`.
- **Difficulty:** `very_easy` to `very_hard`, or `mix`, which rotates through all five.
- **Saving:** `--save` stores the questions as `pending`. Without it, they are only printed.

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
- **`documents`:** the ids of the only documents to use, such as `[16, 17]`.
- **`style`:** `standard` or `scenario`.
- **`per_chunk`:** lets one chunk give several questions.
- **`mention`, `exclude`, `focus`, `name`:** keep a run on one pattern. See `app/batch.py`.
- **`choices`:** a list of names that the wrong options are chosen from, such as the course's patterns.

### Review

**On the page** (http://localhost:8000), the questions are under three tabs: Pending, Approved and
Rejected. Each card shows:
- the question and its options, with the correct one marked;
- the evidence sentences, with their section and page or slide;
- the warnings of the checks, if any.

Approve it, or choose a reason and reject it. A comment is optional, except with the reason
"Other". The difficulty can be corrected on the card before deciding; it is saved with the decision.
"Back to pending" undoes a decision. The
Rejected tab starts with a count of the reasons. "Print / Save as PDF" prints the cards of the
open tab.

**Through the API:**

| Endpoint | What it does |
|---|---|
| `GET /sources` | The loaded documents, with the ids that choose them |
| `POST /sources` | Adds a PDF (form fields `file`, `kind`, and for a book `pages` and `title`); returns a job |
| `POST /questions/generate` | Starts a background job and returns its id |
| `GET /jobs/{id}` | The progress of a generation or of an added PDF (kept in memory until restart) |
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

**A website (`review_site/`).** Reviewers open it in a browser and approve or reject each
question there. The decisions are stored in Upstash Redis until `pull` brings them into the
database. A second page lists the approved questions. The site has no login, so share its address
only with the reviewers.

To set it up once, you need a free Vercel account and Node.js (for `npx`):
1. Run `uv run python -m app.review_site build`. It writes the pending and approved questions to
   `review_site/lib/`. These files quote the book, so git ignores them, but Vercel still uploads
   them.
2. Run `cd review_site && npx vercel deploy --prod`. The first time, it asks you to log in and to
   create a project. It prints the site's address.
3. In the Vercel dashboard, open the project's Storage tab and connect an Upstash Redis store (the
   free plan is enough). This adds `KV_REST_API_URL` and `KV_REST_API_TOKEN` to the project. Until
   then, the site answers "Storage is not set up". Deploy again (step 2).
4. Add the address to `.env`, for example `REVIEW_SITE_URL=https://your-site.vercel.app`.

For each review round:
```bash
uv run python -m app.review_site build            # the questions to review and the approved ones
cd review_site && npx vercel deploy --prod; cd ..
# ... the reviewers decide on the site ...
uv run python -m app.review_site pull --dry-run   # show their decisions
uv run python -m app.review_site pull             # save them in the database
```

To try the site without Vercel, run `node review_site/dev.mjs` and open http://localhost:3000. It
keeps the decisions in memory only.

Vercel may refuse a deploy with `deployment_blocked: The commit author doesn't have access to this
team`. The CLI sends the repository's last commit author, and the Vercel team does not know that
address. Deploy a copy from outside the repository instead. The copy must include the hidden
`.vercel` folder, which links it to the project:
```bash
rsync -a --exclude dev.mjs --exclude '.env*' review_site/ /tmp/aqg-site/
(cd /tmp/aqg-site && npx vercel deploy --prod); rm -rf /tmp/aqg-site
```

**Corrections and translations** are applied from a JSON file:
```bash
uv run python -m app.question_edit corrections.json --dry-run   # show what would change
uv run python -m app.question_edit corrections.json             # apply it
# [{"id": 33, "old": "an option", "new": "the corrected option"},
#  {"id": 35, "field": "question", "old": "words", "new": "other words"},
#  {"id": 26, "comment_en": "checked English version of the comment"}]
```
With `"as_new": true`, a rejected question is not changed. Its corrected version is saved as a new question
to review, which points to the rejected one and has the source `reviewer`.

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
