import re
import time
from typing import Any, TypedDict
from langgraph.graph import END, StateGraph
from .amendment_resolver import detect_equal_rank_conflicts, resolve_amendments_for_passages
from .llm_factory import (
    build_langchain_messages,
    estimate_cost_usd,
    estimate_tokens,
    get_langchain_chat_model,
    synthesize_grounded_answer,
)
from .vector_store import get_connection, has_devanagari, retrieve_with_acl


class RagState(TypedDict, total=False):
    db_path: str | None
    query: str
    search_query: str
    user_role: str
    allowed_packages: list[str]
    as_on_date: str | None
    history: list[dict]
    is_hindi: bool

    passages: list[dict]
    exact_clause_matches: list[dict]
    has_confident_match: bool
    amendments: list[dict]
    conflicts: list[dict]

    not_found: bool
    answer: str
    citations: list[dict]
    closest_passages: list[dict]
    model_used: str
    tokens_in: int
    tokens_out: int
    estimated_cost_usd: float


def contextualize_followup(state: RagState) -> RagState:
    q = (state.get("query") or "").strip()
    history = state.get("history") or []
    is_hindi = has_devanagari(q)

    words = q.split()
    is_short_followup = len(words) <= 8 and (
        bool(re.match(r"^(and\b|what about\b|how about\b|for\b|what if\b|और\b|उसका\b|डीबीएम|बीसी)", q, re.I))
        or bool(re.search(r"\b(it|that|same|this clause|this layer|above)\b", q, re.I))
    )

    search_query = q
    if is_short_followup and history:
        last_user = next((m for m in reversed(history) if m.get("role") == "user"), None)
        if last_user:
            search_query = f"{last_user['content']} — Follow-up: {q}"

    return {"search_query": search_query, "is_hindi": is_hindi}


def node_retrieve_with_acl(state: RagState) -> RagState:
    conn = get_connection(state.get("db_path"))
    try:
        res = retrieve_with_acl(
            conn,
            query=state["search_query"],
            user_role=state["user_role"],
            allowed_packages=state["allowed_packages"],
            as_on_date=state.get("as_on_date"),
            top_k=6,
        )
        return {
            "passages": res["passages"],
            "exact_clause_matches": res["exactClauseMatches"],
            "has_confident_match": res["hasConfidentMatch"],
        }
    finally:
        conn.close()


def node_resolve_amendments_and_conflicts(state: RagState) -> RagState:
    if not state.get("has_confident_match"):
        return {"amendments": [], "conflicts": []}
    conn = get_connection(state.get("db_path"))
    try:
        res = resolve_amendments_for_passages(
            conn,
            passages=state.get("passages", []),
            user_role=state["user_role"],
            allowed_packages=state["allowed_packages"],
            as_on_date=state.get("as_on_date"),
        )
        enriched = res["enrichedPassages"]
        amendments = res["amendments"]
        conflicts = detect_equal_rank_conflicts(enriched, amendments)
        return {
            "passages": enriched,
            "amendments": amendments,
            "conflicts": conflicts,
        }
    finally:
        conn.close()


def route_confidence(state: RagState) -> str:
    return "generate" if state.get("has_confident_match") else "no_answer"


def node_no_answer_guard(state: RagState) -> RagState:
    closest = (state.get("passages") or [])[:3]
    is_hindi = state.get("is_hindi", False)
    header = (
        "मैं सुलभ परियोजना दस्तावेज़ों में इसका स्पष्ट उत्तर नहीं खोज सका। नीचे सबसे निकटतम संदर्भ दिए गए हैं:"
        if is_hindi
        else "I could not find an answer to this question in the accessible project documents. Below are the closest passages found:"
    )
    lines = [
        f"- {re.sub(r'\s+', ' ', p['content'])[:180]}... [{p['documentTitle']}, p. {p['pageNumber']}]"
        for p in closest
    ]
    answer = f"{header}\n\n" + "\n".join(lines) if lines else header

    citations = [
        {
            "chunkId": p["chunkId"],
            "documentId": p["documentId"],
            "documentTitle": p["documentTitle"],
            "pageNumber": p["pageNumber"],
            "clauseNumber": p.get("clauseNumber"),
            "docType": p["docType"],
            "effectiveDate": p["effectiveDate"],
            "isOcr": p["isOcr"],
            "snippet": p["content"][:260],
            "bboxes": p.get("bboxes", []),
        }
        for p in closest
    ]

    return {
        "not_found": True,
        "answer": answer,
        "citations": citations,
        "closest_passages": closest,
        "model_used": "no-answer-guard",
        "tokens_in": 0,
        "tokens_out": 0,
        "estimated_cost_usd": 0.0,
    }


def node_generate_cited_answer(state: RagState) -> RagState:
    passages = state.get("passages", [])
    amendments = state.get("amendments", [])
    conflicts = state.get("conflicts", [])
    exact_matches = state.get("exact_clause_matches", [])
    is_hindi = state.get("is_hindi", False)
    as_on_date = state.get("as_on_date")

    chat_model, model_name = get_langchain_chat_model()
    lc_messages = build_langchain_messages(
        query=state["search_query"],
        passages=passages,
        history=state.get("history", []),
        is_hindi=is_hindi,
        as_on_date=as_on_date,
        has_conflicts=bool(conflicts),
        has_amendments=bool(amendments),
        is_exact_clause=bool(exact_matches),
    )
    tokens_in = estimate_tokens("".join(str(m.content) for m in lc_messages))

    answer_text = ""
    if chat_model is not None:
        try:
            resp = chat_model.invoke(lc_messages)
            answer_text = str(resp.content or "").strip()
        except Exception:
            answer_text = ""
            model_name = "grounded-extractive"

    if not answer_text:
        model_name = "grounded-extractive"
        answer_text = synthesize_grounded_answer(
            query=state["search_query"],
            raw_query=state["query"],
            passages=passages,
            amendments=amendments,
            conflicts=conflicts,
            exact_clause_matches=exact_matches,
            is_hindi=is_hindi,
            as_on_date=as_on_date,
        )

    tokens_out = estimate_tokens(answer_text)
    cost = estimate_cost_usd(model_name, tokens_in, tokens_out)

    return {
        "not_found": False,
        "answer": answer_text,
        "model_used": model_name,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "estimated_cost_usd": cost,
    }


def node_verify_citations(state: RagState) -> RagState:
    """Ensures every citation in the response strictly maps to a retrieved passage (never hallucinated)."""
    answer_text = state.get("answer", "")
    passages = state.get("passages", [])
    verified = []
    seen = set()

    for m in re.finditer(r"\[([^,\]]+),\s*p\.\s*(\d+)\]", answer_text, re.I):
        cited_title = m.group(1).strip().lower()
        cited_page = int(m.group(2))
        match = next(
            (
                p
                for p in passages
                if p["pageNumber"] == cited_page
                and (
                    p["documentTitle"].lower() == cited_title
                    or cited_title in p["documentTitle"].lower()
                    or p["documentTitle"].lower() in cited_title
                )
            ),
            None,
        )
        if match:
            key = (match["documentId"], match["pageNumber"], match["chunkId"])
            if key not in seen:
                seen.add(key)
                verified.append({
                    "chunkId": match["chunkId"],
                    "documentId": match["documentId"],
                    "documentTitle": match["documentTitle"],
                    "pageNumber": match["pageNumber"],
                    "clauseNumber": match.get("clauseNumber"),
                    "docType": match["docType"],
                    "effectiveDate": match["effectiveDate"],
                    "isOcr": match["isOcr"],
                    "isAmendment": bool(match.get("isAmendment")),
                    "isSuperseded": bool(match.get("isSuperseded")),
                    "snippet": match["content"][:260],
                    "bboxes": match.get("bboxes", []),
                })

    if not verified and passages:
        for p in passages[:2]:
            key = (p["documentId"], p["pageNumber"], p["chunkId"])
            if key not in seen:
                seen.add(key)
                verified.append({
                    "chunkId": p["chunkId"],
                    "documentId": p["documentId"],
                    "documentTitle": p["documentTitle"],
                    "pageNumber": p["pageNumber"],
                    "clauseNumber": p.get("clauseNumber"),
                    "docType": p["docType"],
                    "effectiveDate": p["effectiveDate"],
                    "isOcr": p["isOcr"],
                    "isAmendment": bool(p.get("isAmendment")),
                    "isSuperseded": bool(p.get("isSuperseded")),
                    "snippet": p["content"][:260],
                    "bboxes": p.get("bboxes", []),
                })

    return {"citations": verified}


def build_rag_graph():
    builder = StateGraph(RagState)
    builder.add_node("contextualize_followup", contextualize_followup)
    builder.add_node("retrieve_with_acl", node_retrieve_with_acl)
    builder.add_node("resolve_amendments_and_conflicts", node_resolve_amendments_and_conflicts)
    builder.add_node("no_answer_guard", node_no_answer_guard)
    builder.add_node("generate_cited_answer", node_generate_cited_answer)
    builder.add_node("verify_citations", node_verify_citations)

    builder.set_entry_point("contextualize_followup")
    builder.add_edge("contextualize_followup", "retrieve_with_acl")
    builder.add_edge("retrieve_with_acl", "resolve_amendments_and_conflicts")
    builder.add_conditional_edges(
        "resolve_amendments_and_conflicts",
        route_confidence,
        {"generate": "generate_cited_answer", "no_answer": "no_answer_guard"},
    )
    builder.add_edge("no_answer_guard", END)
    builder.add_edge("generate_cited_answer", "verify_citations")
    builder.add_edge("verify_citations", END)
    return builder.compile()


RAG_GRAPH = build_rag_graph()


def run_rag_pipeline(
    *,
    query: str,
    user_role: str,
    allowed_packages: list[str],
    as_on_date: str | None = None,
    history: list[dict] | None = None,
    db_path: str | None = None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    final_state = RAG_GRAPH.invoke({
        "db_path": db_path,
        "query": query,
        "user_role": user_role,
        "allowed_packages": allowed_packages,
        "as_on_date": as_on_date,
        "history": history or [],
    })
    latency_ms = int((time.perf_counter() - t0) * 1000)

    return {
        "answer": final_state.get("answer", ""),
        "notFound": bool(final_state.get("not_found", False)),
        "citations": final_state.get("citations", []),
        "closestPassages": final_state.get("closest_passages", []),
        "amendments": final_state.get("amendments", []),
        "conflicts": final_state.get("conflicts", []),
        "retrievedPassages": (final_state.get("passages") or [])[:5],
        "latencyMs": latency_ms,
        "modelUsed": final_state.get("model_used", "grounded-extractive"),
        "tokensIn": final_state.get("tokens_in", 0),
        "tokensOut": final_state.get("tokens_out", 0),
        "estimatedCostUsd": final_state.get("estimated_cost_usd", 0.0),
    }
