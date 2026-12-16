-- Without this, pyodbc can miss an error in a later statement.
SET NOCOUNT ON;

-- Who made the review decision. The professor's team reviews on the website, so several
-- people can review; NULL for decisions made in the local app or the text form.
ALTER TABLE dbo.Questions ADD ReviewedBy NVARCHAR(100) NULL;
ALTER TABLE review.ReviewedQuestions ADD ReviewedBy NVARCHAR(100) NULL;

-- Alembic needs row counts again to record the new version.
SET NOCOUNT OFF;
