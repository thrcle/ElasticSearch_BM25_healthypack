# -*- coding: utf-8 -*-
"""
네이버 '검색 > 쇼핑' Open API 래퍼.
- 입력: query (예: '키토도시락')
- 출력: [{title, url}] 리스트
환경변수:
  NAVER_CLIENT_ID, NAVER_CLIENT_SECRET
문서: https://developers.naver.com/docs/serviceapi/search/shopping/shopping.md
"""
import os
import re
import html
import logging
from typing import List, Dict
import requests

from dotenv import load_dotenv


env_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'env'))
# print(env_path)
load_dotenv(env_path)

# 4️⃣ 환경변수 읽기
CLIENT_ID = os.getenv("NAVER_CLIENT_ID")
CLIENT_SECRET = os.getenv("NAVER_CLIENT_SECRET")

API_URL = "https://openapi.naver.com/v1/search/shop.json"

# CLIENT_ID = os.getenv("NAVER_CLIENT_ID")
# CLIENT_SECRET = os.getenv("NAVER_CLIENT_SECRET")

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

TAG_RE = re.compile(r"<[^>]+>")  # <b>태그 제거용

def _clean_title(raw: str) -> str:
    # HTML 엔티티 → 문자, 강조태그 등 제거
    s = html.unescape(raw or "")
    s = TAG_RE.sub("", s)
    return s.strip()

def naver_shopping_search(query: str, display: int = 20, start: int = 1, sort: str = "sim") -> List[Dict[str, str]]:
    if not CLIENT_ID or not CLIENT_SECRET:
        raise RuntimeError("NAVER_CLIENT_ID / NAVER_CLIENT_SECRET 환경변수를 설정하세요.")
    headers = {
        "X-Naver-Client-Id": CLIENT_ID,
        "X-Naver-Client-Secret": CLIENT_SECRET,
    }
    params = {
        "query": query,
        "display": max(1, min(display, 100)),  # API 제약 내 안전 범위
        "start": max(1, start),
        "sort": sort,  # sim(유사도), date(날짜), asc/desc(가격)
    }
    resp = requests.get(API_URL, headers=headers, params=params, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    items = data.get("items", [])
    results = []
    for it in items:
        results.append({
            "title": _clean_title(it.get("title", "")),
            "url": it.get("link", ""),
        })
    return results

if __name__ == "__main__":


    # quick test
    for r in naver_shopping_search("키토도시락", display=10):
        print(r["title"], "-", r["url"])
