# Self-Corrective RAG — Implementation Notes

## Objective
Implement a retrieval pipeline that evaluates retrieved context and attempts query rewriting when the initial retrieval is irrelevant.

## Architecture

1. **Initial retrieval**
   - Retrieve documents using `RerankedSearch`.
   - Pass retrieved results to `grade_relevance()`.

2. **Relevance grading**
   - Evaluate whether retrieved documents are relevant to the user's question.
   - Return:
     - `relevant`: Boolean
     - `score`: 0–1
     - `reason`: Explanation

3. **Conditional query rewriting**
   - If initial results are relevant, continue without rewriting.
   - If irrelevant, use an LLM to rewrite the original query into a better search query.

4. **Fallback retrieval**
   - Retrieve again using the rewritten query.
   - Grade the fallback results.

5. **Answerability gate**
   - `can_answer = True` only if the final relevance grade is relevant.
   - If both attempts are irrelevant, return an insufficient-context response.
   - Never pass irrelevant context to the generation model.

## Important Implementation Decisions

- Used dependency injection for `RerankedSearch`.
- Preserved `tenant_id`, `limit`, and `source` across retrieval attempts.
- Kept query rewriting separate from the retrieval controller.
- Limited the pipeline to a maximum of **two retrieval attempts**.
- Kept retrieved results available for debugging and evaluation.
- Did not integrate the controller into the FastAPI `/ask` endpoint yet. API integration is deferred.

## Testing

File: `tests/test_self_corrective_rag.py`

**7 tests passing.**

Verified:
- Relevant initial retrieval skips query rewriting.
- Irrelevant initial retrieval triggers rewriting.
- Fallback retrieval preserves search parameters.
- Relevant fallback allows answering.
- Irrelevant fallback blocks answering.
- Query rewriting happens only once.
- Maximum retrieval attempts remain two.

## Key Concepts to Remember

- **Self-corrective RAG:** A RAG pipeline that evaluates retrieval quality and takes corrective action when retrieval is poor.
- **Relevance grader:** Evaluates whether retrieved documents contain information useful for answering the query.
- **Query rewriting:** Reformulates a query to improve retrieval.
- **Fallback retrieval:** A second retrieval attempt using the rewritten query.
- **Answerability gate:** Prevents generation when retrieved context is insufficient.

## Pending Work

- [ ] Integrate `SelfCorrectiveRAG` into FastAPI `/ask`.
- [ ] Skip generation when `can_answer` is false.
- [ ] Preserve existing citation handling.
- [ ] Add API integration tests.
- [ ] Evaluate self-corrective retrieval on a larger query dataset.
- [ ] Measure retrieval quality improvement against added latency.

## Main Takeaway

Better retrieval does not automatically mean better answers. A production RAG system should evaluate its retrieved context before generation and refuse to generate when the available evidence is insufficient.