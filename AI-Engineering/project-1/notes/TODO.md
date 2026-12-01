# RAG Engineering — Remaining Roadmap

## 1. Structured Data RAG
- [ ] CSV ingestion and processing
- [ ] Excel / XLSX ingestion
- [ ] Schema and column understanding
- [ ] Structured data representation and indexing
- [ ] Natural Language to SQL (Text-to-SQL)
- [ ] SQL generation, validation and execution
- [ ] SQL safety and query restrictions
- [ ] Structured + unstructured hybrid retrieval
- [ ] Evaluate structured-data retrieval

## 2. Universal Document Ingestion
- [ ] PDF ingestion and parsing
- [ ] Scanned PDF support and OCR
- [ ] DOCX / DOC ingestion
- [ ] PPTX ingestion
- [ ] CSV / XLSX ingestion
- [ ] HTML ingestion
- [ ] Markdown / TXT ingestion
- [ ] Image ingestion and OCR
- [ ] File-type detection
- [ ] Parser selection and fallback handling
- [ ] Unified ingestion interface
- [ ] Metadata normalization
- [ ] Malformed and unsupported file handling
- [ ] Test ingestion across supported formats

## 3. Agentic RAG
- [ ] Understand Agentic RAG architecture
- [ ] Agent-based retrieval and tool selection
- [ ] Query planning and decomposition
- [ ] Multi-step retrieval
- [ ] Iterative retrieval and reasoning
- [ ] Tool calling for retrieval
- [ ] Retrieval feedback loops
- [ ] Agent stopping conditions and iteration limits
- [ ] Evaluate Agentic RAG against standard RAG
- [ ] Compare quality, latency and cost

## 4. GraphRAG
- [ ] Knowledge graph fundamentals
- [ ] Entity extraction
- [ ] Relationship extraction
- [ ] Entity resolution and deduplication
- [ ] Knowledge graph construction
- [ ] Graph database fundamentals
- [ ] Graph-based retrieval
- [ ] Local graph search
- [ ] Global graph search
- [ ] Community detection and summaries
- [ ] Combine graph and vector retrieval
- [ ] Evaluate GraphRAG against hybrid RAG

## 5. Choosing a RAG Pattern
- [ ] Naive RAG
- [ ] Advanced RAG
- [ ] Modular RAG
- [ ] Hybrid RAG
- [ ] Multi-query RAG
- [ ] Adaptive RAG
- [ ] Corrective / Self-Corrective RAG
- [ ] Agentic RAG
- [ ] GraphRAG
- [ ] Understand trade-offs between patterns
- [ ] Choose patterns based on use case and data characteristics
- [ ] Compare latency, cost, complexity and answer quality
- [ ] Document a RAG architecture decision framework

## 6. Final Evaluation and Production Closure
- [ ] Expand the evaluation dataset
- [ ] Validate relevance grader and evaluation labels
- [ ] Evaluate structured and unstructured retrieval
- [ ] Evaluate mixed-format document collections
- [ ] Compare retrieval strategies
- [ ] Measure answer quality, latency and cost
- [ ] Add end-to-end integration tests
- [ ] Integrate Self-Corrective RAG into FastAPI /ask
- [ ] Ensure generation is blocked when context is insufficient
- [ ] Preserve citations and source attribution
- [ ] Finalize architecture documentation
- [ ] Document limitations and future improvements

---

## Completion Criteria

RAG Engineering is considered complete when:

- [ ] The system supports multiple document formats through a unified ingestion pipeline.
- [ ] It can answer questions over structured and unstructured data.
- [ ] It supports standard, hybrid, adaptive, self-corrective, agentic and graph-based retrieval concepts.
- [ ] I understand when to choose each RAG pattern.
- [ ] Retrieval and answer quality have been evaluated.
- [ ] The API handles insufficient context safely.
- [ ] Architecture, trade-offs and evaluation results are documented.

**Next milestone after RAG completion: AI Agents (Day 57 onward).**

## 7. Official Roadmap Gap Closure — Days 25–56

### Document Lifecycle and Parsing
- [ ] Duplicate document detection
- [ ] Updated document/version handling
- [ ] Document deletion across indexes and storage
- [ ] Layout-aware parsing with Docling or Unstructured
- [ ] Compare basic parsing vs layout-aware parsing
- [ ] Compare parsing quality on tables, multi-column pages and scanned documents

### Retrieval Improvements
- [ ] Context expansion: search small, send big
- [ ] Contextual chunk descriptions
- [ ] Query-derived metadata filtering
- [ ] HyDE implementation and evaluation
- [ ] Query decomposition for multi-part questions
- [ ] Direct-answer vs retrieval routing
- [ ] Multi-hop retrieval
- [ ] Self-RAG: evaluate generated answer support
- [ ] Embedding model comparison: quality, speed, cost and language support

### Structured Data Reliability
- [ ] SQL error detection and correction
- [ ] Bounded SQL retries
- [ ] Empty and suspicious result handling
- [ ] Show generated SQL and supporting figures to users

### Evaluation Maturity
- [ ] Analyze 20–30 real pipeline answers
- [ ] Categorize common failure types
- [ ] Golden dataset with questions, expected answers and supporting passages
- [ ] Human-validate LLM judge against at least 20 answers
- [ ] Measure Precision@K and Recall@K
- [ ] Evaluate retrieval independently
- [ ] Evaluate generation independently
- [ ] Evaluate complete RAG pipeline
- [ ] Track citation correctness and answer relevance
- [ ] Store prompts, model versions, settings and evaluation results
- [ ] Automated regression test command
- [ ] Prevent quality regressions against baseline

### Security Completion
- [ ] Map application threats using OWASP Top 10 for LLM Applications
- [ ] Test direct and indirect prompt injection
- [ ] Validate model outputs before displaying or acting on them
- [ ] Measure attack success rate and data leakage
- [ ] Add successful attacks to regression tests
- [ ] Test permission leakage through cache, memory and citations
- [ ] Review model provider data retention policies
- [ ] Understand relevant India DPDP requirements

### Final Roadmap Verification
- [ ] Verify all 26 official Module 4 units
- [ ] Verify implementation, evaluation and understanding separately
- [ ] Document final architecture and design decisions
- [ ] Document quality, latency, cost and security trade-offs
- [ ] Complete end-to-end RAG demonstration

## Execution Rules — Avoid Overengineering

Every task belongs to one of three levels:

- **P1 — IMPLEMENT:** Build it properly, test it, and integrate it where appropriate.
- **P2 — SMALL EXPERIMENT:** Understand the concept and build a minimal proof of concept. Do not productionize it.
- **P3 — THEORY / SKIM:** Understand what it does, when to use it, and its trade-offs. No implementation required.

### Priority by Section

| Existing section | Priority | Expected depth |
|---|---|---|
| 1. Structured Data RAG | P1 | One working, safe Text-to-SQL implementation |
| 2. Universal Document Ingestion | P1 | Common formats + unified interface; OCR/layout parsing can be P2 |
| 3. Agentic RAG | P1/P2 | Understand architecture and build one bounded agentic workflow |
| 4. GraphRAG | P2/P3 | Understand architecture; small experiment only |
| 5. Choosing a RAG Pattern | P2/P3 | Understand trade-offs and document when to use each pattern |
| 6. Final Evaluation and Production Closure | P1 | Complete evaluation, integration tests, security checks and documentation |

### Scope Boundaries

- Do not implement every RAG pattern independently.
- Do not build a complete GraphRAG system.
- Do not experiment with multiple frameworks just to reproduce the same pipeline.
- Do not rewrite the existing framework-free RAG implementation using LangChain or LlamaIndex.
- Do not spend excessive time on vector database internals or similarity mathematics.
- Prefer one working implementation over several unfinished experiments.
- Reuse existing implementations and tests instead of rebuilding completed work.

### Definition of Done

A task is complete when its intended learning outcome is demonstrated.

- P1: Working implementation + tests/evaluation.
- P2: Small working experiment + notes on trade-offs.
- P3: Clear conceptual understanding + concise notes.

**Important:** The goal is not to finish every checkbox at maximum depth. The goal is to finish RAG with a reliable, evaluated project and move on to AI Agents and Production Engineering.