-- Without this, pyodbc can miss an error in a later statement.
SET NOCOUNT ON;

-- The topic or LMS heading a question was generated for, so the reviewed file can be grouped by it.
ALTER TABLE dbo.Questions ADD Topic NVARCHAR(200) NULL;

-- Alembic needs row counts again to record the new version.
SET NOCOUNT OFF;
