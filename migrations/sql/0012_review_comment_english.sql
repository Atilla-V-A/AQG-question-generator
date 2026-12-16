-- Without this, pyodbc can miss an error in a later statement.
SET NOCOUNT ON;

-- Reviewers comment in Turkish, but the generator is prompted in English. Machine translation
-- (qwen3:8b) got 4 of 9 rejection comments wrong on 13 Dec, once turning "should not" into
-- "should", so a checked English version is stored next to the reviewer's own words.
ALTER TABLE dbo.Questions ADD ReviewCommentEn NVARCHAR(1000) NULL;
ALTER TABLE review.ReviewedQuestions ADD ReviewCommentEn NVARCHAR(1000) NULL;

-- Alembic needs row counts again to record the new version.
SET NOCOUNT OFF;
