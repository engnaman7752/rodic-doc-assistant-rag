from app.rag.graph import run_rag_pipeline
from app.rag.vector_store import get_connection, retrieve_with_acl


def test_sql_acl_blocks_pkg2_from_pkg1_engineer(rag_db):
    conn = get_connection(rag_db)
    try:
        ret = retrieve_with_acl(
            conn,
            query="ROB girder launch Ch 27+800 150 lux",
            user_role="engineer",
            allowed_packages=["PKG-1"],
        )
        assert not any(p["packageScope"] == "PKG-2" for p in ret["passages"])
    finally:
        conn.close()

    res = run_rag_pipeline(
        query="What is the ROB girder launch illumination requirement at Ch 27+800?",
        user_role="engineer",
        allowed_packages=["PKG-1"],
        db_path=rag_db,
    )
    assert res["notFound"] is True
    assert not any("PKG-2" in c["documentTitle"] for c in res["citations"])


def test_head_office_sees_all_packages(rag_db):
    conn = get_connection(rag_db)
    try:
        r1 = retrieve_with_acl(conn, "11kV line shifting Ch 08+450", "head_office", ["all"])
        r2 = retrieve_with_acl(conn, "ROB girder launch Ch 27+800", "head_office", ["all"])
        assert any(p["packageScope"] == "PKG-1" for p in r1["passages"])
        assert any(p["packageScope"] == "PKG-2" for p in r2["passages"])
    finally:
        conn.close()
