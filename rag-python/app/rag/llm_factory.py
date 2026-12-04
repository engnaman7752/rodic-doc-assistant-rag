import math
import re
from langchain_core.messages import HumanMessage, SystemMessage
from ..config import settings

MODEL_PRICING = {
    "gemini-2.5-flash": {"in": 0.15, "out": 0.60},
    "gpt-4o-mini": {"in": 0.15, "out": 0.60},
    "llama-3.3-70b-versatile": {"in": 0.59, "out": 0.79},
    "ollama": {"in": 0.0, "out": 0.0},
    "grounded-extractive": {"in": 0.0, "out": 0.0},
}


def resolve_llm_provider() -> str:
    if settings.llm_provider != "auto":
        return settings.llm_provider
    if settings.gemini_api_key:
        return "gemini"
    if settings.openai_api_key:
        return "openai"
    if settings.groq_api_key:
        return "groq"
    return "extractive"


def estimate_tokens(text: str) -> int:
    return max(1, math.ceil(len(text or "") / 4))


def estimate_cost_usd(model_name: str, tokens_in: int, tokens_out: int) -> float:
    p = MODEL_PRICING.get(model_name, {"in": 0.0, "out": 0.0})
    return round((tokens_in / 1_000_000) * p["in"] + (tokens_out / 1_000_000) * p["out"], 6)


def get_langchain_chat_model():
    """Returns a configured LangChain BaseChatModel or None if running in offline grounded mode."""
    provider = resolve_llm_provider()
    if provider == "gemini" and settings.gemini_api_key:
        from langchain_google_genai import ChatGoogleGenerativeAI

        return (
            ChatGoogleGenerativeAI(
                model=settings.gemini_model,
                google_api_key=settings.gemini_api_key,
                temperature=0.1,
            ),
            settings.gemini_model,
        )
    if provider == "openai" and settings.openai_api_key:
        from langchain_openai import ChatOpenAI

        return (
            ChatOpenAI(
                model=settings.openai_model,
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url,
                temperature=0.1,
            ),
            settings.openai_model,
        )
    if provider == "groq" and settings.groq_api_key:
        from langchain_groq import ChatGroq

        return (
            ChatGroq(
                model=settings.groq_model,
                groq_api_key=settings.groq_api_key,
                temperature=0.1,
            ),
            settings.groq_model,
        )
    if provider == "ollama":
        from langchain_ollama import ChatOllama

        return (
            ChatOllama(
                model=settings.ollama_model,
                base_url=settings.ollama_url,
                temperature=0.1,
            ),
            f"ollama:{settings.ollama_model}",
        )
    return None, "grounded-extractive"


def synthesize_grounded_answer(
    *,
    query: str,
    raw_query: str,
    passages: list[dict],
    amendments: list[dict],
    conflicts: list[dict],
    exact_clause_matches: list[dict],
    is_hindi: bool,
    as_on_date: str | None,
) -> str:
    """Deterministic, strictly-grounded synthesizer used when no external LLM key is active or on fallback."""
    lines: list[str] = []

    if as_on_date:
        lines.append(
            f"📅 **प्रभावी नियम तिथि ({as_on_date} तक लागू दस्तावेज़):**"
            if is_hindi
            else f"📅 **Rules in force as on {as_on_date}:**"
        )
        lines.append("")

    # Variant D: Equal-rank conflict — show both with dates and do NOT choose between them
    if conflicts:
        c = conflicts[0]
        a, b = c["docA"], c["docB"]
        if is_hindi:
            lines.append("⚠️ **समान रैंक के दो दस्तावेज़ों में अंतर पाया गया (कोई संशोधन नहीं):**")
            lines.append(f"1. **{a['documentTitle']}** (प्रभावी: {a['effectiveDate']}) [{a['documentTitle']}, p. {a['pageNumber']}]:\n> {a['excerpt']}")
            lines.append(f"2. **{b['documentTitle']}** (प्रभावी: {b['effectiveDate']}) [{b['documentTitle']}, p. {b['pageNumber']}]:\n> {b['excerpt']}")
            lines.append(f"दोनों दस्तावेज़ समान रैंक (`{a['docType']}`) के हैं और एक-दूसरे को संशोधित नहीं करते, इसलिए दोनों को तिथियों सहित दिखाया गया है।")
        else:
            lines.append("⚠️ **Conflicting equal-rank documents found (neither amends the other):**")
            lines.append("")
            lines.append(f"- **Option A — {a['documentTitle']}** (Issue: {a['issueDate']}, Effective: {a['effectiveDate']}) [{a['documentTitle']}, p. {a['pageNumber']}]:")
            lines.append(f"  > {a['excerpt']}")
            lines.append(f"- **Option B — {b['documentTitle']}** (Issue: {b['issueDate']}, Effective: {b['effectiveDate']}) [{b['documentTitle']}, p. {b['pageNumber']}]:")
            lines.append(f"  > {b['excerpt']}")
            lines.append("")
            lines.append(f"Because both documents share the same hierarchy rank (`{a['docType']}`) and neither formally amends the other, both positions are shown above with their dates without choosing between them.")
        return "\n".join(lines)

    # Latest Amended Rule Wins
    if amendments:
        am = amendments[0]
        orig = next(
            (p for p in passages if p.get("docType") != "circular" and (p.get("clauseNumber") or "").upper() == am["amendsClause"]),
            None,
        )
        if is_hindi:
            lines.append(f"✅ **नवीनतम संशोधित नियम (परिपत्र {am['effectiveDate']} से लागू):**")
            lines.append(f"**संशोधित प्रावधान:** {am['content']} [{am['documentTitle']}, p. {am['pageNumber']}]")
            if orig:
                lines.append("")
                lines.append(f"**क्या बदला (मूल क्लॉज {am['amendsClause']}):** पहले का नियम: \"{orig['content']}\" [{orig['documentTitle']}, p. {orig['pageNumber']}]")
            if am.get("amendmentSummary"):
                lines.append("")
                lines.append(f"**परिवर्तन सारांश:** {am['amendmentSummary']} [{am['documentTitle']}, p. {am['pageNumber']}]")
        else:
            lines.append(f"✅ **Latest Amended Rule (Effective {am['effectiveDate']}):**")
            lines.append(f"{am['content']} [{am['documentTitle']}, p. {am['pageNumber']}]")
            if orig:
                lines.append("")
                lines.append(f"**What Changed (vs. Original Clause {am['amendsClause']}):**")
                lines.append(f"- **Earlier rule:** {orig['content']} [{orig['documentTitle']}, p. {orig['pageNumber']}]")
                lines.append(f"- **Amended by {am['documentTitle']}:** {am.get('amendmentSummary') or am['content']} [{am['documentTitle']}, p. {am['pageNumber']}]")
        return "\n".join(lines)

    # Variant A: Exact Clause word-for-word
    if exact_clause_matches:
        primary = exact_clause_matches[0]
        if is_hindi:
            lines.append(f"📜 **क्लॉज {primary.get('clauseNumber') or ''} का शब्दशः पाठ:**")
            lines.append(f"> {primary['content']}")
            lines.append(f"स्रोत: [{primary['documentTitle']}, p. {primary['pageNumber']}]")
        else:
            lines.append(f"📜 **Exact Text of Clause {primary.get('clauseNumber') or ''}:**")
            lines.append("")
            lines.append(f"> {primary['content']}")
            lines.append("")
            lines.append(f"Citation: [{primary['documentTitle']}, p. {primary['pageNumber']}]")
        return "\n".join(lines)

    # Variant B: Table row/column lookup (top 2 passages)
    table_passage = next((p for p in passages[:2] if p.get("chunkType") == "table" and p.get("tableJson")), None)
    if table_passage:
        tbl = table_passage["tableJson"]
        headers = tbl.get("headers", [])
        rows = tbl.get("rows", [])
        caption = tbl.get("caption", "")

        focus_tokens = [t for t in re.sub(r"[^\w+\-\s]", " ", (raw_query or query).lower()).split() if len(t) >= 2]
        full_tokens = [t for t in re.sub(r"[^\w+\-\s]", " ", query.lower()).split() if len(t) >= 2]

        focus_matches = [r for r in rows if any(tok in " ".join(r).lower() for tok in focus_tokens)]
        matched_rows = focus_matches or [r for r in rows if any(tok in " ".join(r).lower() for tok in full_tokens)]
        display_rows = matched_rows or rows[:3]

        lines.append(
            f"📊 **{caption or 'गुणवत्ता तालिका से विवरण'}:** [{table_passage['documentTitle']}, p. {table_passage['pageNumber']}]"
            if is_hindi
            else f"📊 **From {caption or table_passage['documentTitle']}:** [{table_passage['documentTitle']}, p. {table_passage['pageNumber']}]"
        )
        lines.append("")
        lines.append("| " + " | ".join(headers) + " |")
        lines.append("| " + " | ".join("---" for _ in headers) + " |")
        for r in display_rows:
            lines.append("| " + " | ".join(r) + " |")
        lines.append("")
        for r in display_rows:
            pairs = " · ".join(f"**{h}:** {r[i] if i < len(r) else 'N/A'}" for i, h in enumerate(headers))
            lines.append(f"- {pairs} [{table_passage['documentTitle']}, p. {table_passage['pageNumber']}]")
        return "\n".join(lines)

    # Standard grounded passages (including OCR)
    top = passages[:3]
    if is_hindi:
        lines.append("📄 **परियोजना दस्तावेज़ों से प्राप्त उत्तर:**")
        for p in top:
            ocr_tag = " *(OCR स्कैन किया गया पृष्ठ)*" if p.get("isOcr") else ""
            lines.append(f"- {re.sub(r'\s+', ' ', p['content'])} [{p['documentTitle']}, p. {p['pageNumber']}]{ocr_tag}")
    else:
        for p in top:
            ocr_tag = " *(from OCR scanned page)*" if p.get("isOcr") else ""
            lines.append(f"- {re.sub(r'\s+', ' ', p['content'])} [{p['documentTitle']}, p. {p['pageNumber']}]{ocr_tag}")
    return "\n".join(lines)


def build_langchain_messages(
    *,
    query: str,
    passages: list[dict],
    history: list[dict],
    is_hindi: bool,
    as_on_date: str | None,
    has_conflicts: bool,
    has_amendments: bool,
    is_exact_clause: bool,
) -> list:
    sys_text = f"""You are the NH-44 Highway Project Document Assistant for Rodic Consultants.
STRICT RULES:
1. Answer ONLY from the provided retrieved passages. Never invent numbers, clauses, dates, or citations.
2. Every factual statement MUST end with an exact citation in the format [Document Title, p. PageNumber], matching the exact Document Title and PageNumber given in the passages.
3. LATEST AMENDED RULE: If a Circular amends a clause (effective <= {as_on_date or 'today'}), apply the Circular's amended rule, cite BOTH the original clause and the Circular, and explicitly explain what changed.
4. VARIANT A (EXACT CLAUSE): {'The user named a specific clause. Quote that clause word-for-word before summarizing.' if is_exact_clause else 'Quote clause numbers accurately.'}
5. VARIANT B (TABLES): If a passage contains a Markdown table, answer from the exact matching row and column and include that Markdown table row in your answer.
6. VARIANT D (CONFLICTS): {'Two equal-rank documents disagree and neither amends the other. Present BOTH documents with their dates side-by-side and explicitly state you do not choose between them.' if has_conflicts else 'If two equal-rank documents disagree without an amendment, show both with their dates and do not choose between them.'}
7. {'The user asked in Hindi. Respond clearly in Hindi (Devanagari) while keeping [Document Title, p. X] citations exact.' if is_hindi else 'Respond clearly and concisely in English for site engineers.'}
{'8. Note: An active amendment was detected in the retrieved passages — highlight the latest rule clearly.' if has_amendments else ''}"""

    hist_str = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in (history or [])[-4:])
    passage_blocks = []
    for idx, p in enumerate(passages, 1):
        extra = ""
        if p.get("clauseNumber"):
            extra += f"\nClause: {p['clauseNumber']}"
        if p.get("isOcr"):
            extra += "\nSource: OCR Scanned Page"
        if p.get("amendsClause"):
            extra += f"\nAmends: {p.get('amendsDocTitle')} Clause {p['amendsClause']}"
        passage_blocks.append(
            f"[Passage {idx}]\nDocument Title: {p['documentTitle']}\nPage: {p['pageNumber']}\n"
            f"Type: {p['docType']} (Rank {p['docRank']}, Issue: {p['issueDate']}, Effective: {p['effectiveDate']}, Scope: {p['packageScope']}){extra}\n"
            f"Content:\n{p['content']}"
        )

    usr_text = (
        (f"Recent Conversation:\n{hist_str}\n\n" if hist_str else "")
        + (f"As-On Effective Date Filter: {as_on_date}\n\n" if as_on_date else "")
        + "Retrieved Project Passages:\n"
        + "\n\n---\n\n".join(passage_blocks)
        + f"\n\nEngineer Question: {query}"
    )

    return [SystemMessage(content=sys_text), HumanMessage(content=usr_text)]
