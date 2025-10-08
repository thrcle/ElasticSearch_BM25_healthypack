#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
네이버 쇼핑 OpenAPI 기반 수집기 (crawl_urls_v2.py 대체)
- 기존 출력 구조 유지 + 필드 확장:
  필수 공통: title, url, category, published_at, body, extraction_mode
  확장 필드: image, lprice, hprice, mallName, brand, maker,
            productId, productType, category1~4, category_path
- 출력은 JSON Lines(.jsonl): 한 줄 = 한 상품 JSON
- 환경변수:
  NAVER_CLIENT_ID, NAVER_CLIENT_SECRET
  OUT_JSONL (기본: data/docs_jsonl/products_v2.jsonl)
  QUERIES (쉼표구분: "키토,고단백,...")  없으면 기본 10개 사용
  DISPLAY (1~100, 기본 50)
  SORT (sim|date|asc|dsc, 기본 sim)
"""

import os, re, html, json, time, logging
from pathlib import Path
from datetime import datetime
from typing import List, Dict
import requests
from dotenv import load_dotenv

# -----------------------------
# 설정 & 로깅
# -----------------------------
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)

# -----------------------------
# 환경 변수 로드 (.env는 프로젝트 루트에 있다고 가정)
# -----------------------------
ENV_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "env"))
load_dotenv(ENV_PATH)

CLIENT_ID = os.getenv("NAVER_CLIENT_ID")
CLIENT_SECRET = os.getenv("NAVER_CLIENT_SECRET")

OUT_JSONL = os.getenv("OUT_JSONL", "data/docs_jsonl/products_v3.1.jsonl")
DISPLAY = int(os.getenv("DISPLAY", "50"))
SORT = os.getenv("SORT", "sim")

DEFAULT_QUERIES = [
    "키토도시락", "건강도시락", "다이어트도시락", "간편도시락", "당뇨도시락",
    "식단관리", "저염도시락", "헬스도시락", "단백질도시락", "간편식","저당도시락"
]
QUERIES = [q.strip() for q in os.getenv("QUERIES", "").split(",") if q.strip()] or DEFAULT_QUERIES

API_URL = "https://openapi.naver.com/v1/search/shop.json"
TAG_RE = re.compile(r"<[^>]+>")

# -----------------------------
# 유틸
# -----------------------------
def _headers() -> Dict[str, str]:
    if not CLIENT_ID or not CLIENT_SECRET:
        raise RuntimeError("NAVER_CLIENT_ID / NAVER_CLIENT_SECRET 환경변수를 설정하세요.")
    return {
        "X-Naver-Client-Id": CLIENT_ID,
        "X-Naver-Client-Secret": CLIENT_SECRET,
    }

def _clean_title(raw: str) -> str:
    # 네이버 강조 태그(<b>) 제거 + HTML 엔티티 디코드
    s = html.unescape(raw or "")
    return TAG_RE.sub("", s).strip()

def _search(query: str, display: int, start: int = 1, sort: str = "sim") -> List[Dict[str, str]]:
    params = {
        "query": query,
        "display": max(1, min(display, 100)),
        "start": max(1, start),
        "sort": sort,
    }
    resp = requests.get(API_URL, headers=_headers(), params=params, timeout=10)
    if resp.status_code == 429:
        # 레이트 리밋: 짧게 백오프 후 1회 재시도
        time.sleep(1.2)
        resp = requests.get(API_URL, headers=_headers(), params=params, timeout=10)
    resp.raise_for_status()
    return resp.json().get("items", [])

# -----------------------------
# 메인
# -----------------------------
def main():
    out_path = Path(OUT_JSONL)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    seen_urls = set()
    saved = 0

    with out_path.open("w", encoding="utf-8") as f:
        for q in QUERIES:
            try:
                items = _search(q, display=DISPLAY, sort=SORT)
                log.info(f"'{q}' -> {len(items)} items")

                for it in items:
                    # 필수 공통 필드
                    title = _clean_title(it.get("title", ""))
                    url = it.get("link", "")

                    if not url or url in seen_urls:
                        continue
                    seen_urls.add(url)

                    row = {
                        "title": title,
                        "url": url,
                        "category": "상품",
                        "published_at": datetime.utcnow().isoformat(),
                        "body": "",                      # 본문 비움(구조 유지)
                        "extraction_mode": "naver_api",  # 소스 표기
                        # 확장 필드 (네이버 응답 그대로 보존)
                        "image": it.get("image"),
                        "lprice": it.get("lprice"),
                        "hprice": it.get("hprice"),
                        "mallName": it.get("mallName"),
                        "brand": it.get("brand"),
                        "maker": it.get("maker"),
                        "productId": it.get("productId"),
                        "productType": it.get("productType"),
                        "category1": it.get("category1"),
                        "category2": it.get("category2"),
                        "category3": it.get("category3"),
                        "category4": it.get("category4"),
                        "category_path": [c for c in [
                            it.get("category1"),
                            it.get("category2"),
                            it.get("category3"),
                            it.get("category4"),
                        ] if c],
                    }

                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                    saved += 1

                # 예의상 딜레이
                time.sleep(0.2)

            except Exception as e:
                log.error(f"query '{q}' error: {e}")

    log.info(f"Saved {saved} docs -> {out_path}")

if __name__ == "__main__":
    main()
