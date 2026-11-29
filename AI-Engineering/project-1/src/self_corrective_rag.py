import os
from groq import Groq
from src.reranked_search import RerankedSearch
from src.relevance_grader import grade_relevance

def rewrite_query(query: str) -> str:
    client = Groq(api_key=os.environ["GROQ_API_KEY"])

    response = client.chat.completions.create(
        model=os.getenv("GROQ_MODEL","openai/gpt-oss-120b"),
        messages=[
            {
                "role":"system",
                "content":(
                    "Rewrite the user's question as a concise search query "
                    "that is likely to retrieve relevant technical documentation. "
                    "Preserve the original intent. Return only the rewritten query."
                ),
            },
            {"role":"user", "content":query},
        ],
        temperature=0,
        max_completion_tokens=200,

    )

    rewritten = response.choices[0].message.content

    if not rewritten  or not rewritten.strip():
        raise RuntimeError("Query rewriting returned an empty response.")
    return rewritten.strip()

class SelfCorrectiveRAG:
    def __init__(self, searcher=None):
        self.searcher = searcher or RerankedSearch()

    def retrieve_and_grade(self, query, tenant_id, limit=5, source=None):
        if not query.strip():
            raise ValueError("Query cannot be empty")

        results = self.searcher.search(
            query,
            tenant_id=tenant_id,
            limit=limit,
            source=source,
        )

        grade = grade_relevance(
            question=query,
            results=results,
        )

        return {
        "results": results,
        "grade": grade,
            }

    def retrieve_with_fallback(self, query, tenant_id, limit=5, source=None):
        initial = self.retrieve_and_grade(
            query=query,
            tenant_id=tenant_id,
            limit=limit,
            source=source,
        )

        if initial["grade"]["relevant"]:
            return{
                **initial,
                "used_fallback": False,
                "rewritten_query": None,
                "can_answer":True,
            }
        rewritten_query = rewrite_query(query)

        fallback = self.retrieve_and_grade(
            query=rewritten_query,
            tenant_id=tenant_id,
            limit=limit,
            source=source,
        )

        return {
        **fallback,
        "used_fallback": True,
        "rewritten_query": rewritten_query,
        "can_answer": fallback["grade"]["relevant"],
    }