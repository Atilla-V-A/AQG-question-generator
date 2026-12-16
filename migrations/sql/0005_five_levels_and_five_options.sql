-- Without this, pyodbc can miss an error in a later statement.
SET NOCOUNT ON;

-- Five difficulty levels instead of three.
ALTER TABLE dbo.Questions DROP CONSTRAINT CK_Questions_Difficulty;
ALTER TABLE dbo.Questions ADD CONSTRAINT CK_Questions_Difficulty
    CHECK (Difficulty IS NULL OR Difficulty IN ('very_easy', 'easy', 'medium', 'hard', 'very_hard'));

-- Multiple choice now has five options; saved questions may still point to the old template.
UPDATE dbo.QuestionTemplates SET IsActive = 0 WHERE Name = N'placeholder_mcq_v2';

INSERT INTO dbo.QuestionTemplates (Name, QuestionType, ExampleQuestion, ExampleAnswer, ExampleOptions, Instructions)
VALUES (
    N'placeholder_mcq_v3',
    'mcq',
    N'A client must be able to retry a payment request without charging the customer twice. Which property must the payment operation have?',
    N'Idempotence',
    N'["Idempotence", "Commutativity", "Atomicity", "Durability", "Isolation"]',
    N'Exactly one correct option and four wrong options. All five options must be the same kind of thing (for example all patterns, all tactics or all quality attributes) and similar in length and grammar. Every wrong option must be a real concept that a student who half understands the topic could choose; prefer wrong options that the context names. Two options must never repeat the same wording or differ by only one or two words. Do not put a word from the question only in the correct option. Do not make an option wrong with words such as always, never, all, any or only. Never use "all of the above" or "none of the above".'
);

-- Alembic needs row counts again to record the new version.
SET NOCOUNT OFF;
