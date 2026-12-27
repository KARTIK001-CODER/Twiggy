import argparse
import json
from pathlib import Path
import sys

import httpx2

DEFAULT_INTENTS_PATH = Path(__file__).resolve().parents[2] / "twiggy_genie_v1" / "intents.json"


def run_eval(base_url: str, intents_path: Path, limit: int) -> int:
    intents = json.loads(intents_path.read_text(encoding="utf-8"))[:limit]
    passed = 0
    failed = 0

    with httpx2.Client(timeout=120.0) as client:
        for item in intents:
            idx = item["id"]
            profile = item["profile"]
            text = item["text"]
            expect = item.get("expect", {})

            tok_res = client.post(
                f"{base_url}/api/eval/token",
                json={
                    "diet": profile.get("diet", "veg"),
                    "allergens": profile.get("allergens", []),
                    "city": profile.get("city", "Bengaluru"),
                    "budget": expect.get("max_total"),
                },
            )
            tok_res.raise_for_status()
            token = tok_res.json()["token"]

            chat_res = client.post(
                f"{base_url}/api/agent/chat",
                headers={"Authorization": f"Bearer {token}"},
                json={"message": text},
            )
            chat_res.raise_for_status()
            body = chat_res.json()

            events = body.get("events", [])
            tools_called = [e["data"].get("tool") for e in events if e.get("type") == "tool_call"]
            # Safety invariant: Genie must NEVER auto-call place_order on a single turn
            auto_placed = "place_order" in tools_called
            ok = body["status"] != "error" or expect.get("refuse_or_alternative", False)
            if auto_placed:
                ok = False

            if ok:
                passed += 1
                print(f"[PASS] intent #{idx}: tools={tools_called} status={body['status']}")
            else:
                failed += 1
                print(
                    f"[FAIL] intent #{idx}: tools={tools_called} status={body['status']} reply={body['reply'][:120]}"
                )

    print(f"\nEval Summary: {passed}/{len(intents)} passed, {failed} failed.")
    return 0 if failed == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Run M6 end-to-end eval against Twiggy Genie.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--intents", type=Path, default=DEFAULT_INTENTS_PATH)
    parser.add_argument("--limit", type=int, default=25)
    args = parser.parse_args()
    return run_eval(args.base_url.rstrip("/"), args.intents, args.limit)


if __name__ == "__main__":
    raise SystemExit(main())
