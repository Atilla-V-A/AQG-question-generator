-- Without this, pyodbc can miss an error in the second statement.
SET NOCOUNT ON;

-- Switch off the old templates; saved questions may still point to them.
UPDATE dbo.QuestionTemplates
SET IsActive = 0
WHERE Name IN (N'placeholder_mcq', N'placeholder_scenario');

-- Add the improved versions.
INSERT INTO dbo.QuestionTemplates (Name, QuestionType, ExampleQuestion, ExampleAnswer, ExampleOptions, Instructions)
VALUES
(
    N'placeholder_mcq_v2',
    'mcq',
    N'A client must be able to retry a payment request without charging the customer twice. Which property must the payment operation have?',
    N'Idempotence',
    N'["Idempotence", "Atomicity", "Durability", "Isolation"]',
    N'Exactly one correct option. All four options must be the same kind of thing (for example all patterns, all tactics or all quality attributes) and similar in length. Prefer wrong options that the context names; otherwise use real concepts from the same field. A student who only half understands the topic should find each wrong option tempting, but it must clearly fail the question. Do not put a key word from the question only in the correct option. Never use "all of the above" or "none of the above".'
),
(
    N'placeholder_scenario_v2',
    'scenario',
    N'A hospital''s patient portal reads the billing system''s database tables directly. Each time the billing team changes a table, the portal breaks. The hospital wants both teams to release independently. What should the architect change, and why does this solve the problem?',
    N'The portal should get billing data only through an interface that the billing team publishes. The portal then no longer depends on the billing tables, so the billing team can change them without breaking the portal.',
    NULL,
    N'Describe a realistic situation in 2-4 sentences with a concrete problem, then ask for one decision and the reason for it. Do not ask for trade-offs. The answer must be 2-3 sentences, name a concept from the context, and give only reasons that the context states.'
);

-- Alembic needs row counts again to record the new version.
SET NOCOUNT OFF;
