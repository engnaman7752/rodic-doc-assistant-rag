import json
from pathlib import Path
from ..config import BASE_DIR
from ..rag.graph import run_rag_pipeline
from ..rag.vector_store import get_connection, retrieve_with_acl

EVAL_QUESTIONS = [
    {"id": 1, "category": "Contract Clause (Variant A)", "question": "What does clause 13.3 say?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Contract Conditions - FIDIC NH44", "expectedPage": 1},
    {"id": 2, "category": "Contract Clause", "question": "When must Right of Way (ROW) be handed over under Clause 2.3.1?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Contract Conditions - FIDIC NH44", "expectedPage": 1},
    {"id": 3, "category": "Contract Clause", "question": "What is the deadline for Extension of Time (EOT) claims under Clause 8.4.2?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Contract Conditions - FIDIC NH44", "expectedPage": 1},
    {"id": 4, "category": "Contract Clause", "question": "What is the roughometer IRI requirement for the Taking-Over Certificate under Clause 10.1?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Contract Conditions - FIDIC NH44", "expectedPage": 1},
    {"id": 5, "category": "Contract Clause", "question": "What is the CAR insurance coverage requirement under Clause 19.1?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Contract Conditions - FIDIC NH44", "expectedPage": 1},
    {"id": 6, "category": "Contract Clause", "question": "Where does the Dispute Adjudication Board (DAB) sit under Clause 20.1?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Contract Conditions - FIDIC NH44", "expectedPage": 1},
    {"id": 7, "category": "Tech Spec", "question": "What is the maximum compacted layer thickness for Embankment under Clause 301.2?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Technical Specifications - MoRTH Roadworks", "expectedPage": 1},
    {"id": 8, "category": "Tech Spec", "question": "What are the Liquid Limit and Plasticity Index limits for GSB under Clause 401.3?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Technical Specifications - MoRTH Roadworks", "expectedPage": 1},
    {"id": 9, "category": "Tech Spec", "question": "What is the minimum pugmill plant capacity and compaction for WMM under Clause 406.2?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Technical Specifications - MoRTH Roadworks", "expectedPage": 1},
    {"id": 10, "category": "Tech Spec", "question": "What is the minimum Marshall Stability and bitumen content for Bituminous Concrete (BC) under Clause 507.2?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Technical Specifications - MoRTH Roadworks", "expectedPage": 1},
    {"id": 11, "category": "Circular Amendment", "question": "What is the RFI advance notice period for DBM and BC layers?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Circular-01: Amendment to RFI Notice Period (Clause 702.3)", "expectedPage": 1},
    {"id": 12, "category": "Circular Amendment", "question": "How many working days are allowed to certify an IPC under the latest amended rule?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Circular-02: Amendment to IPC Payment Timeline (Clause 14.7)", "expectedPage": 1},
    {"id": 13, "category": "Circular Amendment (Variant C)", "question": "What was the IPC payment timeline under Clause 14.7 as on 2025-04-01?", "role": "engineer", "packages": ["PKG-1"], "asOnDate": "2025-04-01", "expectedDoc": "Contract Conditions - FIDIC NH44", "expectedPage": 1},
    {"id": 14, "category": "Circular Amendment", "question": "What is the latest minimum soaked CBR and MDD compaction for Subgrade under Clause 305.4?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Circular-03: Amendment to Subgrade CBR & Compaction (Clause 305.4)", "expectedPage": 1},
    {"id": 15, "category": "Circular Amendment", "question": "Which bitumen grade is required for mainline DBM and BC courses under Clause 801.4?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Circular-04: Amendment to Bitumen Grade (Clause 801.4)", "expectedPage": 1},
    {"id": 16, "category": "Circular Amendment", "question": "What is the current Contractor Grievance Redressal SLA under Clause 16.2?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Circular-05: Amendment to Grievance Redressal SLA (Clause 16.2)", "expectedPage": 1},
    {"id": 17, "category": "Circular Amendment", "question": "How many calendar days are allowed to rectify critical riding-surface defects during DLP under Clause 4.12.3?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Circular-06: Amendment to Defect Liability Window (Clause 4.12.3)", "expectedPage": 1},
    {"id": 18, "category": "Table QA (Variant B)", "question": "What is the minimum test frequency and acceptance criteria for WMM in Table 1.1?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Quality Control Manual (Tables)", "expectedPage": 1},
    {"id": 19, "category": "Table QA (Variant B)", "question": "What is the Los Angeles Abrasion limit for DBM / BC aggregates in Table 3.1?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Quality Control Manual (Tables)", "expectedPage": 1},
    {"id": 20, "category": "Table QA (Variant B)", "question": "What is the approved thickness of the DBM and BC pavement layers in Table 1.2?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Geotechnical & Pavement Design Report", "expectedPage": 1},
    {"id": 21, "category": "Package MoM (PKG-1)", "question": "What is the reimbursement ceiling for shifting the 11kV line at Ch 08+450?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "MoM-01 (PKG-1): Kickoff & Utility Shifting Decisions", "expectedPage": 1},
    {"id": 22, "category": "Package MoM (PKG-2)", "question": "What illumination level is required for night-time ROB girder launching at Ch 27+800?", "role": "engineer", "packages": ["PKG-2"], "expectedDoc": "MoM-02 (PKG-2): ROB Girder Launch & Quarry Approval", "expectedPage": 1},
    {"id": 23, "category": "Package MoM (PKG-3)", "question": "How many trees are permitted for felling under Stage-II Forest Clearance between Ch 48+200 and 53+600?", "role": "engineer", "packages": ["PKG-3"], "expectedDoc": "MoM-03 (PKG-3): Forest NOC & Box Culvert Widening", "expectedPage": 1},
    {"id": 24, "category": "Equal-Rank Conflict (Variant D)", "question": "What is the maximum haul distance for hot-mix DBM from the plant?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "MoM-07 (All): Monsoon Review — Hot-Mix DBM Haul Limit", "expectedPage": 1},
    {"id": 25, "category": "Scanned OCR (PKG-1)", "question": "What stabilization percentage and geogrid strength are mandated for black cotton soil at Ch 14+600?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Scanned Field Memo - Ch 14+600 (PKG-1)", "expectedPage": 1},
    {"id": 26, "category": "Scanned OCR (Lab Cert)", "question": "What is the validity and error tolerance under Certificate NABL-2025-8841?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Scanned Lab Calibration Certificate NABL-2025-8841", "expectedPage": 1},
    {"id": 27, "category": "Billing & EMP", "question": "What is the compensatory afforestation ratio for trees felled within ROW under EMP-3.2?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Environmental Management Plan (EMP)", "expectedPage": 1},
    {"id": 28, "category": "Hindi Query (Stretch)", "question": "सबग्रेड के लिए न्यूनतम सीबीआर और कॉम्पैक्शन नियम क्या है?", "role": "engineer", "packages": ["PKG-1"], "expectedDoc": "Circular-03: Amendment to Subgrade CBR & Compaction (Clause 305.4)", "expectedPage": 1},
]


def run_evaluation(db_path: str | None = None) -> dict:
    conn = get_connection(db_path)
    top5_hits = 0
    citation_hits = 0
    total_latency = 0
    details = []

    try:
        for item in EVAL_QUESTIONS:
            ret = retrieve_with_acl(
                conn,
                query=item["question"],
                user_role=item["role"],
                allowed_packages=item["packages"],
                as_on_date=item.get("asOnDate"),
                top_k=5,
            )
            in_top5 = any(
                p["documentTitle"] == item["expectedDoc"] and p["pageNumber"] == item["expectedPage"]
                for p in ret["passages"][:5]
            )
            if in_top5:
                top5_hits += 1

            res = run_rag_pipeline(
                query=item["question"],
                user_role=item["role"],
                allowed_packages=item["packages"],
                as_on_date=item.get("asOnDate"),
                db_path=db_path,
            )
            total_latency += res["latencyMs"]
            cited = any(
                c["documentTitle"] == item["expectedDoc"] and c["pageNumber"] == item["expectedPage"]
                for c in res["citations"]
            )
            if cited:
                citation_hits += 1

            details.append({
                "id": item["id"],
                "category": item["category"],
                "question": item["question"],
                "expected": f"{item['expectedDoc']} (p. {item['expectedPage']})",
                "inTop5": in_top5,
                "citedExpected": cited,
                "latencyMs": res["latencyMs"],
                "actualCitations": [f"{c['documentTitle']} (p. {c['pageNumber']})" for c in res["citations"]],
            })
    finally:
        conn.close()

    total = len(EVAL_QUESTIONS)
    report = {
        "totalQuestions": total,
        "top5Hits": top5_hits,
        "top5Recall": round(top5_hits / total, 4),
        "citationHits": citation_hits,
        "citationAccuracy": round(citation_hits / total, 4),
        "avgLatencyMs": round(total_latency / total),
        "details": details,
    }
    out_file = BASE_DIR / "eval_report.json"
    out_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    rep = run_evaluation()
    print(f"Total Questions       : {rep['totalQuestions']}")
    print(f"Top-5 Retrieval Recall: {rep['top5Hits']}/{rep['totalQuestions']} ({rep['top5Recall'] * 100:.1f}%)")
    print(f"Answer Citation Acc.  : {rep['citationHits']}/{rep['totalQuestions']} ({rep['citationAccuracy'] * 100:.1f}%)")
    print(f"Avg Latency           : {rep['avgLatencyMs']} ms")
