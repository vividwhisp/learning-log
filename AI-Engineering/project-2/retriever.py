
from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document
from langchain_core.tools import tool
import datasets

retriever = None


def initialize_retriever():
    global retriever

    guest_dataset = datasets.load_dataset(
        "agents-course/unit3-invitees",
        split="train"
    )

    docs = [
        Document(
            page_content="\n".join([
                f"Name: {guest['name']}",
                f"Relation: {guest['relation']}",
                f"Description: {guest['description']}",
                f"Email: {guest['email']}"
            ]),
            metadata={"name": guest["name"]}
        )
        for guest in guest_dataset
    ]

    retriever = BM25Retriever.from_documents(docs)
    retriever.k = 4


@tool("guest_info_retriever")
def guest_info_tool(query: str) -> str:
    """
    Search the gala event's guest dataset.

    Use this for questions about event attendees, invitations,
    guest identities, relationships, descriptions, and contact details.
    The dataset is the authoritative source for gala guest information.
    """

    global retriever

    if retriever is None:
        initialize_retriever()

    results = retriever.invoke(query)

    if not results:
        return "No matching guest information found."

    return "\n\n".join(
        doc.page_content for doc in results
    )
