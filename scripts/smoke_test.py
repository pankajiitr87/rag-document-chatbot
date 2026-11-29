"""Check a running deployment with the sample PDF and print a results table.

Usage:  python scripts/smoke_test.py https://your-backend.up.railway.app
Needs:  pip install httpx
"""
import pathlib
import sys
import time
import uuid

import httpx

SAMPLE = pathlib.Path(__file__).parent.parent / "samples" / "sample-handbook.pdf"

# (question, expected text in answer or None if it must be refused, expected page)
CASES = [
    ("How many days of paid annual leave do full-time employees get?", "24", 2),
    ("How many unused leave days can be carried forward?", "8", 2),
    ("What is the daily meal allowance for domestic travel?", "800", 3),
    ("When can a new joiner start working remotely?", "3", 4),
    ("What is the company's stock price?", None, None),
    ("Who won the 2011 Cricket World Cup?", None, None),
]


def main(base: str) -> int:
    client = httpx.Client(
        base_url=base.rstrip("/"), headers={"X-Session-Id": str(uuid.uuid4())}, timeout=90
    )
    client.get("/health").raise_for_status()
    with SAMPLE.open("rb") as f:
        response = client.post("/api/documents", files={"file": (SAMPLE.name, f)})
    response.raise_for_status()
    doc_id = response.json()["id"]

    for _ in range(60):
        [doc] = client.get("/api/documents").json()
        if doc["status"] != "processing":
            break
        time.sleep(2)
    if doc["status"] != "ready":
        print("Ingestion failed:", doc["error"] or doc["status"])
        return 1

    failures = 0
    print("| Question | Expected | Got page(s) | Result |\n|---|---|---|---|")
    for question, expected, page in CASES:
        response = client.post("/api/chat", json={"question": question})
        response.raise_for_status()
        body = response.json()
        pages = [s["page"] for s in body["sources"]]
        if expected is None:
            ok, wanted = not body["found"], "refused"
        else:
            ok = body["found"] and expected in body["answer"] and page in pages
            wanted = f"'{expected}', page {page}"
        failures += not ok
        print(f"| {question} | {wanted} | {pages or '-'} | {'PASS' if ok else 'FAIL'} |")
        if not ok:
            print("  answer was:", body["answer"])

    client.delete(f"/api/documents/{doc_id}").raise_for_status()
    print(f"\n{len(CASES) - failures}/{len(CASES)} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
