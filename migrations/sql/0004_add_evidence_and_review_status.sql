-- Every question must carry its proof and start as unreviewed.
ALTER TABLE dbo.Questions ADD
    Evidence     NVARCHAR(MAX) NOT NULL
        CONSTRAINT CK_Questions_EvidenceNotEmpty CHECK (LEN(LTRIM(RTRIM(Evidence))) > 0),
    ReviewStatus VARCHAR(10)   NOT NULL
        CONSTRAINT DF_Questions_ReviewStatus DEFAULT 'pending'
        CONSTRAINT CK_Questions_ReviewStatus CHECK (ReviewStatus IN ('pending', 'approved', 'rejected'));
