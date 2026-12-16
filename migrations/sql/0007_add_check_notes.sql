-- Without this, pyodbc can miss an error in a later statement.
SET NOCOUNT ON;

-- Warnings from soft rules that a question was kept with; the reviewer decides.
ALTER TABLE dbo.Questions ADD CheckNotes NVARCHAR(1000) NULL;

-- Alembic needs row counts again to record the new version.
SET NOCOUNT OFF;
