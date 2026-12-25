-- Without this, pyodbc can miss an error in a later statement.
SET NOCOUNT ON;

-- A rejected question that the reviewer corrected in a comment is saved as a new question to review
-- (16 Dec: five of the twelve rejections came with the corrected wording). Source 'reviewer' marks
-- these, so questions whose text no model wrote can be told apart in later analysis.
ALTER TABLE dbo.Questions DROP CONSTRAINT CK_Questions_Source;
ALTER TABLE dbo.Questions ADD CONSTRAINT CK_Questions_Source CHECK (Source IN ('bank', 'on_demand', 'reviewer'));

-- Alembic needs row counts again to record the new version.
SET NOCOUNT OFF;
