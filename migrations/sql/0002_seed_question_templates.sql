INSERT INTO dbo.QuestionTemplates (Name, QuestionType, ExampleQuestion, ExampleAnswer, ExampleOptions, Instructions)
VALUES
(
    N'placeholder_open_ended',
    'open_ended',
    N'Explain why a circuit breaker helps prevent cascading failures in a distributed system.',
    N'When a downstream service keeps failing, the circuit breaker stops sending it requests after a failure threshold and fails fast instead. Callers no longer block on timeouts, so threads and connections are not exhausted and the failure does not spread upstream. After a cool-down it lets trial requests through to detect recovery.',
    NULL,
    N'Ask for reasoning ("why", "how"), not a definition. The answer must be 2-4 sentences and use only facts from the context.'
),
(
    N'placeholder_mcq',
    'mcq',
    N'Which pattern isolates resources per dependency so that one slow dependency cannot consume all of a service''s threads?',
    N'Bulkhead',
    N'["Bulkhead", "Circuit Breaker", "Retry with exponential backoff", "Strangler Fig"]',
    N'Exactly one correct option. Distractors must be real concepts from the same domain and similar in length to the correct option. Avoid "all of the above".'
),
(
    N'placeholder_true_false',
    'true_false',
    N'In a layered architecture, a layer may call any layer below it, including layers that are not directly beneath it, when the layers are closed.',
    N'False',
    NULL,
    N'The statement must be decidable from the context alone. Make false statements by changing one key detail of a true fact, not by negating the whole sentence.'
),
(
    N'placeholder_scenario',
    'scenario',
    N'An e-commerce team is splitting a monolith into services. During peak sales, the checkout service slows down because it synchronously calls the inventory, pricing and recommendation services. Which architectural changes would you propose, and what trade-offs do they introduce?',
    N'Make the recommendation call asynchronous or optional so checkout does not depend on it, add timeouts and a circuit breaker on remaining synchronous calls, and consider caching pricing data. The trade-offs are eventual consistency for cached prices, more operational complexity, and the need to handle partial responses in the UI.',
    NULL,
    N'Describe a realistic situation in 2-4 sentences, then ask for a decision and its trade-offs. The answer must name concepts that appear in the context.'
);
