#!/usr/bin/env python3
"""Higgsfield API로 이미지/영상을 생성하는 스크립트.

사용 예:
  # 텍스트 → 이미지 (Soul)
  python scripts/higgsfield_generate.py image --prompt "smoky korean bbq on a grill, cinematic"

  # 이미지 → 영상 (DoP)
  python scripts/higgsfield_generate.py video --image-url "https://..." --prompt "slow dolly-in, steam rising"

  # 텍스트 → 이미지 → 영상 (한 번에)
  python scripts/higgsfield_generate.py shorts --prompt "sizzling pork belly closeup, warm light"

환경변수:
  HF_API_KEY_ID / HF_API_KEY_SECRET  (필수)
"""

import argparse
import json
import os
import random
import sys
import time
import urllib.request

BASE = "https://platform.higgsfield.ai"
TERMINAL = {"completed", "failed", "nsfw", "canceled"}

KEY_ID = os.environ.get("HF_API_KEY_ID", "")
KEY_SECRET = os.environ.get("HF_API_KEY_SECRET", "")


def _req(url: str, method: str = "GET", body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header("Authorization", f"Key {KEY_ID}:{KEY_SECRET}")
    r.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(r, timeout=60) as resp:
        return json.loads(resp.read().decode())


def submit_and_wait(endpoint: str, body: dict, timeout_s: int = 900) -> dict:
    print(f"[submit] POST {endpoint}")
    res = _req(f"{BASE}{endpoint}", "POST", body)
    request_id = res.get("request_id")
    status_url = res.get("status_url") or f"{BASE}/requests/{request_id}/status"
    print(f"[submit] request_id={request_id}")

    delay, start = 2.0, time.time()
    while True:
        if time.time() - start > timeout_s:
            raise TimeoutError(f"generation timed out after {timeout_s}s")
        res = _req(status_url)
        status = res.get("status")
        print(f"[poll] status={status}")
        if status in TERMINAL:
            if status != "completed":
                raise RuntimeError(f"generation ended with status={status}, error={res.get('error')}")
            return res
        time.sleep(delay + random.uniform(0, 0.5))
        delay = min(delay * 1.5, 10.0)


def download(url: str, path: str) -> str:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    urllib.request.urlretrieve(url, path)
    print(f"[saved] {path}")
    return path


def gen_image(prompt: str, out: str, model: str = "higgsfield-ai/soul/standard") -> tuple[str, str]:
    res = submit_and_wait(f"/{model}", {"prompt": prompt})
    url = res["images"][0]["url"]
    return url, download(url, out)


def gen_video(image_url: str, prompt: str, out: str, model: str = "higgsfield-ai/dop/standard") -> str:
    res = submit_and_wait(f"/{model}", {"image_url": image_url, "prompt": prompt})
    return download(res["video"]["url"], out)


def main() -> int:
    if not KEY_ID or not KEY_SECRET:
        print("ERROR: HF_API_KEY_ID / HF_API_KEY_SECRET 환경변수가 필요합니다.", file=sys.stderr)
        return 1

    p = argparse.ArgumentParser(description="Higgsfield generator")
    sub = p.add_subparsers(dest="cmd", required=True)

    pi = sub.add_parser("image", help="텍스트 → 이미지")
    pi.add_argument("--prompt", required=True)
    pi.add_argument("--model", default="higgsfield-ai/soul/standard")
    pi.add_argument("--out", default="output/image.jpg")

    pv = sub.add_parser("video", help="이미지 → 영상")
    pv.add_argument("--image-url", required=True)
    pv.add_argument("--prompt", required=True)
    pv.add_argument("--model", default="higgsfield-ai/dop/standard")
    pv.add_argument("--out", default="output/video.mp4")

    ps = sub.add_parser("shorts", help="텍스트 → 이미지 → 영상")
    ps.add_argument("--prompt", required=True)
    ps.add_argument("--motion-prompt", default=None, help="영상 모션 프롬프트(생략 시 --prompt 재사용)")
    ps.add_argument("--image-model", default="higgsfield-ai/soul/standard")
    ps.add_argument("--video-model", default="higgsfield-ai/dop/standard")
    ps.add_argument("--out", default="output/shorts.mp4")

    a = p.parse_args()

    if a.cmd == "image":
        gen_image(a.prompt, a.out, a.model)
    elif a.cmd == "video":
        gen_video(a.image_url, a.prompt, a.out, a.model)
    elif a.cmd == "shorts":
        img_url, _ = gen_image(a.prompt, "output/frame.jpg", a.image_model)
        gen_video(img_url, a.motion_prompt or a.prompt, a.out, a.video_model)
    print("[done]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
