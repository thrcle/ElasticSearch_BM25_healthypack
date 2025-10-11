# app_streamlit.py
# -------------------------------------------------------------
# 네이버 쇼핑 JSONL(products_v3.1.jsonl) 기반 미니 검색엔진 UI
# - 검색(BM25), 정렬(관련도/가격/날짜), 필터(브랜드/몰/카테고리/가격대)
# - 페이지네이션
# - 카드 그리드(이미지/제목/가격/브랜드/몰/카테고리)
# - ✅ NEW: BM25 점수 표시/정규화 토글, 디버그 표(Top-N 스코어)
# -------------------------------------------------------------

import os
import math
import re
import json
import time
import numpy as np
import pandas as pd
import streamlit as st
from pathlib import Path
from dateutil import parser as dtparse
from collections import Counter, defaultdict

# -------------------------------------------------------------
# 설정
# -------------------------------------------------------------
# JSONL_PATH = os.getenv("JSONL_PATH", "data/docs_jsonl/products_v3.1.jsonl")
JSONL_PATH = os.getenv("JSONL_PATH", "data/docs_jsonl/products_v3.1_desc.jsonl")
APP_TITLE = "🌱 건강을 고르다, 맛을 담다."
PAGE_SIZE_DEFAULT = 24

st.set_page_config(page_title=APP_TITLE, layout="wide")
st.markdown(
    """
    <style>
      /* 카드 스타일 */
      .card {
        border:1px solid #eaeaea;
        border-radius:16px;
        padding:12px;
        height:100%;
        display:flex;
        flex-direction:column;
        background-color:#fff;
        box-shadow:0 2px 6px rgba(0,0,0,0.05);
        transition: all 0.2s ease-in-out;
      }
      .card:hover {
        transform: translateY(-3px);
        box-shadow:0 6px 12px rgba(0,0,0,0.1);
      }

      .img-box {
        width:100%;
        height:220px;
        overflow:hidden;
        border-radius:12px;
        margin-bottom:8px;
      }
      .img-box img {
        width:100%;
        height:100%;
        object-fit:cover;
        transition: transform 0.25s ease;
      }
      .img-box:hover img {
        transform:scale(1.05);
      }

      .title a {text-decoration:none; color:#111; font-weight:600;}
      .meta {color:#666; font-size:0.9rem;}
      .price {font-weight:700; font-size:1.05rem; margin-top:4px;}
      .badge {
        display:inline-block;
        padding:3px 8px;
        margin:4px 4px 0 0;
        border-radius:999px;
        background:#f5f5f5;
        font-size:0.8rem;
        color:#333;
      }
      .grid {
        display:grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap:18px;
      }
      @media (max-width: 1400px) {.grid {grid-template-columns: repeat(3, minmax(0, 1fr));}}
      @media (max-width: 992px) {.grid {grid-template-columns: repeat(2, minmax(0, 1fr));}}
      @media (max-width: 680px) {.grid {grid-template-columns: repeat(1, minmax(0, 1fr));}}
      .hit {background:linear-gradient(transparent 60%, #fff59d 60%);}
    </style>
    """,
    unsafe_allow_html=True,
)

# -------------------------------------------------------------
# 유틸
# -------------------------------------------------------------
def load_jsonl(path: str) -> pd.DataFrame:
    rows = []
    p = Path(path)
    if not p.exists():
        st.error(f"JSONL not found: {p}")
        st.stop()
    with p.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
    df = pd.DataFrame(rows)
    # 타입 보정
    if "published_at" in df.columns:
        df["published_at_dt"] = pd.to_datetime(df["published_at"], errors="coerce", utc=True)
    if "lprice" in df.columns:
        df["lprice_num"] = pd.to_numeric(df["lprice"], errors="coerce")
    else:
        df["lprice_num"] = np.nan
    for c in ["title","url","image","brand","mallName","category1","category2","category3","category4"]:
        if c not in df.columns:
            df[c] = None
    if "category_path" not in df.columns:
        df["category_path"] = df[["category1","category2","category3","category4"]].values.tolist()
    return df

def tokenize_ko(s: str) -> list:
    # 간단 토크나이저(공백/특수문자 기준)
    if not isinstance(s, str):
        return []
    s = s.lower()
    s = re.sub(r"[^\w가-힣]+", " ", s)
    toks = [t for t in s.split() if len(t) >= 1]
    return toks

# 간단 BM25 구현
class BM25Index:
    def __init__(self, docs_tokens, k1=1.5, b=0.75):
        self.k1 = k1
        self.b = b
        self.docs_tokens = docs_tokens
        self.doc_lens = np.array([len(tks) for tks in docs_tokens], dtype=float)
        self.avgdl = self.doc_lens.mean() if len(self.doc_lens) else 0.0

        self.df = Counter()
        for tks in docs_tokens:
            for t in set(tks):
                self.df[t] += 1

        self.N = len(docs_tokens)
        self.idf = {t: math.log(1 + (self.N - df + 0.5) / (df + 0.5)) for t, df in self.df.items()}

    def score(self, q_tokens, idx):
        score = 0.0
        if self.doc_lens[idx] == 0:
            return 0.0
        dl = self.doc_lens[idx]
        counts = Counter(self.docs_tokens[idx])
        for qt in q_tokens:
            if qt not in self.idf:
                continue
            tf = counts.get(qt, 0)
            if tf == 0:
                continue
            idf = self.idf[qt]
            denom = tf + self.k1 * (1 - self.b + self.b * (dl / (self.avgdl if self.avgdl>0 else 1.0)))
            score += idf * ((tf * (self.k1 + 1)) / denom)
        return score

    def search(self, q: str, topk=200):
        q_tokens = tokenize_ko(q)
        if not q_tokens:
            return []
        scores = [(i, self.score(q_tokens, i)) for i in range(self.N)]
        scores.sort(key=lambda x: x[1], reverse=True)
        return scores[:topk]

@st.cache_data(show_spinner=False)
def build_index(df: pd.DataFrame):
    titles = df["title"].fillna("").astype(str).tolist()
    tokenized = [tokenize_ko(t) for t in titles]
    bm25 = BM25Index(tokenized)
    return bm25

def highlight(text: str, query: str) -> str:
    if not isinstance(text, str) or not query:
        return text or ""
    toks = set(tokenize_ko(query))
    def repl(m):
        w = m.group(0)
        w_s = re.sub(r"[^\w가-힣]+","",w).lower()
        return f"<span class='hit'>{w}</span>" if w_s in toks and w_s else w
    pattern = r"\b[\w가-힣]+\b"
    return re.sub(pattern, repl, text, flags=re.IGNORECASE)

def format_price(p):
    if pd.isna(p):
        return "-"
    try:
        return f"₩{int(p):,}"
    except Exception:
        return "-"

# -------------------------------------------------------------
# 데이터 로드 & 인덱스
# -------------------------------------------------------------
with st.spinner("데이터 로딩 중..."):
    df_full = load_jsonl(JSONL_PATH)
bm25 = build_index(df_full)

# -------------------------------------------------------------
# 사이드바: 필터 + ✅ NEW: 점수 표시 옵션
# -------------------------------------------------------------
with st.sidebar:
    st.header("필터")
    brands = sorted([b for b in df_full["brand"].dropna().unique().tolist() if b])
    malls  = sorted([m for m in df_full["mallName"].dropna().unique().tolist() if m])
    cat1s  = sorted([c for c in df_full["category1"].dropna().unique().tolist() if c])

    sel_brands = st.multiselect("브랜드", options=brands)
    sel_malls  = st.multiselect("쇼핑몰", options=malls)
    sel_cat1   = st.multiselect("대분류", options=cat1s)

    pmin = int(df_full["lprice_num"].min(skipna=True) or 0)
    pmax = int(df_full["lprice_num"].max(skipna=True) or 0)
    if pmax <= 0: pmax = 200000
    price_range = st.slider("가격대(최저가 기준)", min_value=0, max_value=max(1000, pmax),
                            value=(0, max(1000, pmax)))

    sort_by = st.selectbox("정렬", ["관련도", "최신순", "가격↑", "가격↓"])
    page_size = st.selectbox("페이지 크기", [12, 24, 48, 96], index=[12,24,48,96].index(PAGE_SIZE_DEFAULT))

    st.divider()
    st.subheader("검색 스코어 표기")
    show_scores = st.checkbox("BM25 점수 표시", value=True)             # ✅ NEW
    normalize_scores = st.checkbox("정규화(0–100)로 보기", value=False)   # ✅ NEW
    debug_panel = st.checkbox("디버그 표(Top-N 스코어) 표시", value=False) # ✅ NEW

# -------------------------------------------------------------
# 상단 검색바
# -------------------------------------------------------------
st.title(APP_TITLE)
q = st.text_input("관심 키워드로 나에게 딱 맞는 건강 식단을 빠르게 찾아보세요. (제품을 클릭시 상세페이지로 이동합니다.)", value="", placeholder="예) 고단백, 저당 간편식 ...")
st.caption(f"데이터: {Path(JSONL_PATH).name} · 총 문서 {len(df_full):,}건")

# -------------------------------------------------------------
# 검색/필터 적용
# -------------------------------------------------------------
def apply_filters(df: pd.DataFrame):
    df2 = df.copy()
    if sel_brands:
        df2 = df2[df2["brand"].isin(sel_brands)]
    if sel_malls:
        df2 = df2[df2["mallName"].isin(sel_malls)]
    if sel_cat1:
        df2 = df2[df2["category1"].isin(sel_cat1)]
    lo, hi = price_range
    df2 = df2[(df2["lprice_num"].fillna(0) >= lo) & (df2["lprice_num"].fillna(0) <= hi)]
    return df2

raw_hits = []  # ✅ NEW: 디버그 패널용 원시 스코어 캐시

if q.strip():
    hits = bm25.search(q, topk=max(1000, PAGE_SIZE_DEFAULT*5))
    raw_hits = hits[:]  # ✅ NEW
    hit_idx = [i for i, s in hits if s > 0]
    scores = {i: s for i, s in hits}
    df = df_full.iloc[hit_idx].copy() if hit_idx else df_full.iloc[0:0].copy()
    df["__score"] = df.index.map(scores).fillna(0.0)
else:
    df = df_full.copy()
    df["__score"] = 0.0

# 필터
df = apply_filters(df)

# ✅ NEW: 점수 정규화 뷰 컬럼(__score_view)
if q.strip() and not df.empty:
    max_s = float(df["__score"].max())
    if normalize_scores and max_s > 0:
        df["__score_view"] = (df["__score"] / max_s) * 100.0
    else:
        df["__score_view"] = df["__score"].astype(float)
else:
    df["__score_view"] = 0.0

# 정렬
if sort_by == "관련도":
    df = df.sort_values(["__score","published_at_dt"], ascending=[False, False], na_position="last")
elif sort_by == "최신순":
    df = df.sort_values("published_at_dt", ascending=False, na_position="last")
elif sort_by == "가격↑":
    df = df.sort_values("lprice_num", ascending=True, na_position="last")
elif sort_by == "가격↓":
    df = df.sort_values("lprice_num", ascending=False, na_position="last")

total = len(df)

# -------------------------------------------------------------
# 페이지네이션
# -------------------------------------------------------------
query_params = st.query_params
page = int(query_params.get("page", ["1"])[0])
max_page = max(1, math.ceil(total / page_size))
page = max(1, min(page, max_page))
start = (page-1)*page_size
end = start + page_size

st.write(f"검색 결과: **{total:,}건** · 페이지 {page}/{max_page}")

col_prev, col_pages, col_next = st.columns([1,6,1])
with col_prev:
    if st.button("◀ 이전", disabled=(page <= 1)):
        st.query_params["page"] = str(max(1, page-1))
        st.rerun()
with col_pages:
    st.write("")
with col_next:
    if st.button("다음 ▶", disabled=(page >= max_page)):
        st.query_params["page"] = str(min(max_page, page+1))
        st.rerun()

# -------------------------------------------------------------
# 카드 그리드 렌더
# -------------------------------------------------------------
def render_card(row, q, show_scores: bool, normalize_scores: bool):
    title = row.get("title") or ""
    url   = row.get("url") or "#"
    img   = row.get("image")
    price = row.get("lprice_num")
    brand = row.get("brand")
    mall  = row.get("mallName")
    cats  = [c for c in [row.get("category1"),row.get("category2"),row.get("category3"),row.get("category4")] if c]
    score_view = float(row.get("__score_view", 0.0))

    title_html = highlight(title, q) if q else (title or "")
    price_txt = format_price(price)

    st.markdown("<div class='card'>", unsafe_allow_html=True)
    if img:
        st.markdown(f"<div class='img-box'><a href='{url}' target='_blank'><img src='{img}'/></a></div>", unsafe_allow_html=True)
    st.markdown(f"<div class='title'><a href='{url}' target='_blank'>{title_html}</a></div>", unsafe_allow_html=True)
    st.markdown(f"<div class='price'>{price_txt}</div>", unsafe_allow_html=True)

    meta_bits = []
    if brand: meta_bits.append(brand)
    if mall:  meta_bits.append(mall)

    # ✅ NEW: BM25 점수 표기 (정규화 옵션 반영)
    if show_scores and q:
        if normalize_scores:
            meta_bits.append(f"BM25 {score_view:0.1f}/100")
        else:
            meta_bits.append(f"BM25 {score_view:0.2f}")

    if meta_bits:
        st.markdown(f"<div class='meta'>{' · '.join(meta_bits)}</div>", unsafe_allow_html=True)

    # 카테고리 배지
    if cats:
        st.markdown("".join([f"<span class='badge'>{c}</span>" for c in cats]), unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)

# 현재 페이지 슬라이스
df_page = df.iloc[start:end].copy()

# 그리드 출력
st.markdown("<div class='grid'>", unsafe_allow_html=True)
for _, row in df_page.iterrows():
    with st.container():
        render_card(row, q, show_scores=show_scores, normalize_scores=normalize_scores)
st.markdown("</div>", unsafe_allow_html=True)

# -------------------------------------------------------------
# ✅ NEW: 디버그 패널 (Top-N 스코어 테이블)
# -------------------------------------------------------------
if debug_panel and q.strip():
    with st.expander("디버그: Top-N BM25 스코어 (필터/정렬 적용 전 원시 검색 결과)", expanded=False):
        # raw_hits: [(idx, score), ...]  상위 50개만
        topn = min(50, len(raw_hits))
        if topn > 0:
            rows = []
            for i, (idx, sc) in enumerate(raw_hits[:topn], start=1):
                r = df_full.iloc[idx]
                rows.append({
                    "rank": i,
                    "title": r.get("title"),
                    "BM25_raw": float(sc),
                    "brand": r.get("brand"),
                    "mall": r.get("mallName"),
                    "price": r.get("lprice_num"),
                    "url": r.get("url")
                })
            dbg_df = pd.DataFrame(rows)
            st.dataframe(dbg_df, use_container_width=True, hide_index=True)
        else:
            st.info("스코어가 없습니다. (질의 토큰 미존재 또는 전처리 이슈)")
