-- Without this, pyodbc can miss an error in a later statement.
SET NOCOUNT ON;

-- Why a reviewer rejected a question, the reviewer's comment, and when the decision was made.
ALTER TABLE dbo.Questions ADD
    RejectReason VARCHAR(20) NULL
        CONSTRAINT CK_Questions_RejectReason CHECK (RejectReason IN (
            'weak_options', 'similar_options', 'two_correct', 'not_proven', 'unclear',
            'wrong_topic', 'wrong_level', 'duplicate', 'trivial', 'other')),
    ReviewComment NVARCHAR(1000) NULL,
    ReviewedAt DATETIME2(0) NULL;

-- New columns can only be used in a later batch, hence EXEC.
-- Rejections from before this change get a reason, so the rule below holds for every row.
EXEC(N'UPDATE dbo.Questions SET RejectReason = ''other'',
       ReviewComment = N''Rejected before reasons were recorded.'' WHERE ReviewStatus = ''rejected''');

-- A rejection must have a reason, and only a rejection may have one.
EXEC(N'ALTER TABLE dbo.Questions ADD CONSTRAINT CK_Questions_ReasonOnlyWhenRejected CHECK (
       (ReviewStatus = ''rejected'' AND RejectReason IS NOT NULL)
       OR (ReviewStatus <> ''rejected'' AND RejectReason IS NULL))');

-- Alembic needs row counts again to record the new version.
SET NOCOUNT OFF;
