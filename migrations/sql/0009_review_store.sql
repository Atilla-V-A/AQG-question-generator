-- Without this, pyodbc can miss an error in a later statement.
SET NOCOUNT ON;

-- Reviewed questions get their own schema: the professor asked for a separate store.
-- CREATE SCHEMA must run alone, and the table needs the schema at compile time, hence EXEC.
EXEC(N'CREATE SCHEMA review');

-- One row per reviewed question: a copy taken at the last decision, with an embedding,
-- so the generator can later find similar rejected questions and their reasons.
EXEC(N'CREATE TABLE review.ReviewedQuestions (
    QuestionId    INT            NOT NULL CONSTRAINT PK_ReviewedQuestions PRIMARY KEY
                                 CONSTRAINT FK_ReviewedQuestions_Questions REFERENCES dbo.Questions(Id) ON DELETE CASCADE,
    Topic         NVARCHAR(200)  NULL,
    QuestionType  VARCHAR(20)    NOT NULL,
    QuestionText  NVARCHAR(MAX)  NOT NULL,
    Options       NVARCHAR(MAX)  NULL,
    Answer        NVARCHAR(MAX)  NOT NULL,
    Evidence      NVARCHAR(MAX)  NOT NULL,
    Decision      VARCHAR(10)    NOT NULL CONSTRAINT CK_ReviewedQuestions_Decision CHECK (Decision IN (''approved'', ''rejected'')),
    RejectReason  VARCHAR(20)    NULL,
    ReviewComment NVARCHAR(1000) NULL,
    CheckNotes    NVARCHAR(1000) NULL,
    ReviewedAt    DATETIME2(0)   NOT NULL,
    Embedding     VECTOR(1024)   NULL
)');

-- Alembic needs row counts again to record the new version.
SET NOCOUNT OFF;
