CREATE TABLE dbo.Documents (
    Id          INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Documents PRIMARY KEY,
    Title       NVARCHAR(400)     NOT NULL,
    FileName    NVARCHAR(400)     NOT NULL,
    FileHash    CHAR(64)          NOT NULL CONSTRAINT UQ_Documents_FileHash UNIQUE,
    PageCount   INT               NOT NULL,
    CreatedAt   DATETIME2(0)      NOT NULL CONSTRAINT DF_Documents_CreatedAt DEFAULT SYSUTCDATETIME()
);

CREATE TABLE dbo.Chunks (
    Id          INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Chunks PRIMARY KEY,
    DocumentId  INT               NOT NULL CONSTRAINT FK_Chunks_Documents
                                  REFERENCES dbo.Documents(Id) ON DELETE CASCADE,
    ChunkIndex  INT               NOT NULL,
    SectionPath NVARCHAR(1000)    NULL,
    PageStart   INT               NOT NULL,
    PageEnd     INT               NOT NULL,
    Content     NVARCHAR(MAX)     NOT NULL,
    TokenCount  INT               NOT NULL,
    Embedding   VECTOR(1024)      NULL,
    CreatedAt   DATETIME2(0)      NOT NULL CONSTRAINT DF_Chunks_CreatedAt DEFAULT SYSUTCDATETIME(),
    CONSTRAINT UQ_Chunks_Document_Index UNIQUE (DocumentId, ChunkIndex),
    CONSTRAINT CK_Chunks_Pages CHECK (PageEnd >= PageStart)
);

CREATE TABLE dbo.QuestionTemplates (
    Id              INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_QuestionTemplates PRIMARY KEY,
    Name            NVARCHAR(200)     NOT NULL CONSTRAINT UQ_QuestionTemplates_Name UNIQUE,
    QuestionType    VARCHAR(20)       NOT NULL,
    ExampleQuestion NVARCHAR(MAX)     NOT NULL,
    ExampleAnswer   NVARCHAR(MAX)     NOT NULL,
    ExampleOptions  NVARCHAR(MAX)     NULL,
    Instructions    NVARCHAR(MAX)     NULL,
    IsActive        BIT               NOT NULL CONSTRAINT DF_QuestionTemplates_IsActive DEFAULT 1,
    CreatedAt       DATETIME2(0)      NOT NULL CONSTRAINT DF_QuestionTemplates_CreatedAt DEFAULT SYSUTCDATETIME(),
    CONSTRAINT CK_QuestionTemplates_Type CHECK (QuestionType IN ('open_ended', 'mcq', 'true_false', 'scenario')),
    CONSTRAINT CK_QuestionTemplates_OptionsJson CHECK (ExampleOptions IS NULL OR ISJSON(ExampleOptions) = 1),
    CONSTRAINT CK_QuestionTemplates_McqHasOptions CHECK (QuestionType <> 'mcq' OR ExampleOptions IS NOT NULL)
);

CREATE TABLE dbo.Questions (
    Id                INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Questions PRIMARY KEY,
    ChunkId           INT               NOT NULL CONSTRAINT FK_Questions_Chunks
                                        REFERENCES dbo.Chunks(Id) ON DELETE CASCADE,
    TemplateId        INT               NULL CONSTRAINT FK_Questions_QuestionTemplates
                                        REFERENCES dbo.QuestionTemplates(Id),
    QuestionType      VARCHAR(20)       NOT NULL,
    QuestionText      NVARCHAR(MAX)     NOT NULL,
    Answer            NVARCHAR(MAX)     NOT NULL,
    Options           NVARCHAR(MAX)     NULL,
    Explanation       NVARCHAR(MAX)     NULL,
    Difficulty        VARCHAR(10)       NULL,
    BloomLevel        VARCHAR(12)       NULL,
    Source            VARCHAR(10)       NOT NULL,
    GroundednessScore FLOAT             NULL,
    ModelName         NVARCHAR(100)     NOT NULL,
    Embedding         VECTOR(1024)      NULL,
    CreatedAt         DATETIME2(0)      NOT NULL CONSTRAINT DF_Questions_CreatedAt DEFAULT SYSUTCDATETIME(),
    CONSTRAINT CK_Questions_Type CHECK (QuestionType IN ('open_ended', 'mcq', 'true_false', 'scenario')),
    CONSTRAINT CK_Questions_OptionsJson CHECK (Options IS NULL OR ISJSON(Options) = 1),
    CONSTRAINT CK_Questions_McqHasOptions CHECK (QuestionType <> 'mcq' OR Options IS NOT NULL),
    CONSTRAINT CK_Questions_TrueFalseAnswer CHECK (QuestionType <> 'true_false' OR Answer IN ('True', 'False')),
    CONSTRAINT CK_Questions_Difficulty CHECK (Difficulty IS NULL OR Difficulty IN ('easy', 'medium', 'hard')),
    CONSTRAINT CK_Questions_BloomLevel CHECK (BloomLevel IS NULL OR BloomLevel IN
        ('remember', 'understand', 'apply', 'analyze', 'evaluate', 'create')),
    CONSTRAINT CK_Questions_Source CHECK (Source IN ('bank', 'on_demand'))
);

CREATE INDEX IX_Questions_ChunkId ON dbo.Questions (ChunkId);
CREATE INDEX IX_Questions_Type_Difficulty ON dbo.Questions (QuestionType, Difficulty);
