from app.rag.graph import run_rag_pipeline


def test_variant_a_exact_clause_word_for_word(rag_db):
    res = run_rag_pipeline(
        query="What does clause 13.3 say?",
        user_role="engineer",
        allowed_packages=["PKG-1"],
        db_path=rag_db,
    )
    assert res["notFound"] is False
    assert "MoRTH Standard Data Book" in res["answer"]
    assert "INR 25 Lakhs" in res["answer"]
    assert any("Contract Conditions" in c["documentTitle"] for c in res["citations"])


def test_variant_b_table_qa_and_followup(rag_db):
    q1 = "What is the test frequency and acceptance criteria for WMM in Table 1.1?"
    r1 = run_rag_pipeline(
        query=q1,
        user_role="engineer",
        allowed_packages=["PKG-1"],
        db_path=rag_db,
    )
    assert r1["notFound"] is False
    assert "1 test per 1000 sq.m" in r1["answer"]

    r2 = run_rag_pipeline(
        query="and for DBM?",
        user_role="engineer",
        allowed_packages=["PKG-1"],
        history=[{"role": "user", "content": q1}, {"role": "assistant", "content": r1["answer"]}],
        db_path=rag_db,
    )
    assert r2["notFound"] is False
    assert "DBM" in r2["answer"]
    assert "Marshall Stability" in r2["answer"]


def test_no_guessing_guard(rag_db):
    res = run_rag_pipeline(
        query="What is the toll fee in rupees for multi-axle commercial trucks?",
        user_role="engineer",
        allowed_packages=["PKG-1"],
        db_path=rag_db,
    )
    assert res["notFound"] is True
    assert "could not find" in res["answer"].lower()


def test_hindi_query_support(rag_db):
    res = run_rag_pipeline(
        query="सबग्रेड के लिए न्यूनतम सीबीआर और कॉम्पैक्शन नियम क्या है?",
        user_role="engineer",
        allowed_packages=["PKG-1"],
        db_path=rag_db,
    )
    assert res["notFound"] is False
    assert "10%" in res["answer"]
    assert any("Circular-03" in c["documentTitle"] for c in res["citations"])
