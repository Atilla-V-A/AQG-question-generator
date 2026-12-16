-- Without this, pyodbc can miss an error in a later statement.
SET NOCOUNT ON;

-- 1. The course slides join the book as a source; questions can be asked from one kind only.
ALTER TABLE dbo.Documents ADD Kind VARCHAR(10) NOT NULL CONSTRAINT DF_Documents_Kind DEFAULT 'book';
EXEC(N'ALTER TABLE dbo.Documents ADD CONSTRAINT CK_Documents_Kind CHECK (Kind IN (''book'', ''slides''))');

-- 2. A reviewer can approve a question with corrections. The question as generated is kept
--    (JSON: question, options, answer), so the research can compare it with the corrected one.
-- 3. AQG rewrites a rejected question as a new question that points back to it.
ALTER TABLE dbo.Questions ADD OriginalVersion NVARCHAR(MAX) NULL, EditedAt DATETIME2(0) NULL, RevisionOf INT NULL;
EXEC(N'ALTER TABLE dbo.Questions ADD
    CONSTRAINT CK_Questions_OriginalVersionJson CHECK (OriginalVersion IS NULL OR ISJSON(OriginalVersion) = 1),
    CONSTRAINT FK_Questions_RevisionOf FOREIGN KEY (RevisionOf) REFERENCES dbo.Questions(Id)');

-- 4. Templates get a style: "standard" asks about a concept directly, "scenario" describes a
--    situation and asks which tactic or pattern fits (the professor's request of 13 Dec).
ALTER TABLE dbo.QuestionTemplates ADD Style VARCHAR(10) NOT NULL CONSTRAINT DF_QuestionTemplates_Style DEFAULT 'standard';
EXEC(N'ALTER TABLE dbo.QuestionTemplates ADD CONSTRAINT CK_QuestionTemplates_Style CHECK (Style IN (''standard'', ''scenario''))');

-- MCQ template v4: the professor's review rules (no answer words in the question, short answer,
-- close wrong options of the same family, no category word on the options).
UPDATE dbo.QuestionTemplates SET IsActive = 0 WHERE Name = 'placeholder_mcq_v3';
EXEC(N'INSERT INTO dbo.QuestionTemplates (Name, QuestionType, Style, ExampleQuestion, ExampleAnswer, ExampleOptions, Instructions)
VALUES (''mcq_v4'', ''mcq'', ''standard'',
    ''A client must be able to retry a payment request without charging the customer twice. Which property must the payment operation have?'',
    ''Idempotence'',
    ''["Idempotence", "Commutativity", "Atomicity", "Durability", "Isolation"]'',
    ''Exactly one correct option and four wrong options. Describe the concept in the question by what it does or when it is used, in other words than its name: never put a key word of the correct answer in the question. The correct option is the concept''''s short name only, never longer or more detailed than the wrong options. All five options are the same kind of thing (all tactics, all patterns or all quality attributes) and similar in length and grammar. Every wrong option is a close alternative from the same family that a student who half understands the topic could choose; prefer ones the context names. Two options must never repeat the same wording or differ by only one or two words. Do not add the category word (such as tactic) to an option. Do not make an option wrong with words such as always, never, all, any or only. Never use "all of the above" or "none of the above".'')');

-- Scenario MCQ: the professor's own example from his review of question #47.
EXEC(N'INSERT INTO dbo.QuestionTemplates (Name, QuestionType, Style, ExampleQuestion, ExampleAnswer, ExampleOptions, Instructions)
VALUES (''mcq_scenario_v1'', ''mcq'', ''scenario'',
    ''A temperature sensor in an industrial monitoring system sends 1,000 readings per second, even though the temperature changes slowly. Processing every reading creates a backlog and causes unpredictable response times. The system could still monitor the temperature accurately with fewer readings. Which performance tactic should be applied to maintain predictable latency in this scenario?'',
    ''Reduce sampling frequency'',
    ''["Reduce sampling frequency", "Introduce concurrency", "Increase resources", "Prioritize events", "Bound queue sizes"]'',
    ''Describe a concrete system and its problem or need in 2-4 sentences, then ask which tactic or pattern should be applied. The situation must not name the correct answer or use its key words: the student must recognize the concept from what the situation needs. All five options are the same kind of concept (all tactics or all patterns), similar in length; the correct option is the concept''''s short name. Every wrong option is a close alternative that a student who half understands the topic could choose. Never use "all of the above" or "none of the above".'')');

-- Alembic needs row counts again to record the new version.
SET NOCOUNT OFF;
