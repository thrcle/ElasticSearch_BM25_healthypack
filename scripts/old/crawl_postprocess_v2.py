#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
crawl_postpsocessing_ve.py
---------------------------------
products_v2.jsonl을 입력으로 받아, 검색엔진(Elasticsearch 등) 인덱싱에 적합한
products_v2.1.jsonl로 후처리하는 스크립트.

핵심 기능(왜 필요한가?):
1) HTML/노이즈/이모지 제거: 태그/스크립트/불필요한 개행 및 이모지를 제거해 텍스트 일관성 확보
2) 보일러플레이트 제거: 배송/환불/쿠폰/회원 등 쇼핑몰 운영 문구 삭제 → 검색 품질↑
3) 가격 제거: 12,900원/₩12,900 등 가격은 변동성↑ → 본문에서 제거(캐시/인덱스 오염 방지)
4) 제목/URL 정규화: 제목 특수문자/공백 정리, URL 트래킹 파라미터 제거 → 중복↓
5) 짧은 문서 필터링: 내용 부족 문서 제거 → 인덱스 품질 게이트
6) 중복 제거: url_canon, (domain, title_norm) 기준 중복 축출
7) 속성 추출: 용량/팩(예: 30g, 12개입), 영양성분(kcal, 단백질 등) → 파셋/필터/부스팅에 활용
8) 리포트 생성: 후처리 전/후 품질 지표를 CSV로 저장

기본 경로(프로젝트 루트 기준):
  입력  : data/docs_jsonl/products_v2.jsonl
  출력  : data/docs_jsonl/products_v2.1.jsonl
  리포트: data/docs_jsonl/products_v2.1.clean_report.csv

사용 예:
  pip install pandas bs4 lxml
  python crawl_postpsocessing_ve.py \
    --input  data/docs_jsonl/products_v2.jsonl \
    --output data/docs_jsonl/products_v2.1.jsonl \
    --report data/docs_jsonl/products_v2.1.clean_report.csv \
    --min-body-chars 80

주의:
- 본문에서 가격은 제거하지만, 필요 시 별도 price 필드로 "추출만 하고 제거"하도록 확장 가능.
- 한국어 본문을 전제로 설계되었으나, 다국어 데이터에도 일반적으로 동작.
"""

import argparse
import json
import re
import html
from pathlib import Path
from typing import Optional, Dict, Any, Iterable
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode

import pandas as pd
from bs4 import BeautifulSoup


# ----------------- File I/O -----------------
def load_jsonl(path: Path) -> Iterable[Dict[str, Any]]:
    """JSONL 파일을 안전하게 라인 단위로 파싱.
    - 파싱 실패 라인은 최소 정보만 담아 계속 진행(로버스트 처리).
    """
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except Exception:
                # 흔한 오류(마지막에 ,] 등) 보정 시도
                try:
                    yield json.loads(line.rstrip(",]"))
                except Exception:
                    yield {"__parse_error__": line[:200]}


# ----------------- Text cleaners -----------------
def strip_html(text: Optional[str]) -> Optional[str]:
    """HTML 언이스케이프 후 태그 제거.
    - <script>/<style>/<noscript> 등은 통째로 제거
    - 개행/공백을 정리해 읽기 좋은 순수 텍스트로 변환
    """
    if text is None:
        return None
    text = html.unescape(str(text))
    soup = BeautifulSoup(text, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.extract()
    clean = soup.get_text("\n")
    clean = re.sub(r"[ \t\u200b\u200c\u200d]+", " ", clean)    # 제로폭 문자/탭 제거
    clean = re.sub(r"\n{3,}", "\n\n", clean).strip()           # 과도한 개행 축소
    return clean


def rm_boilerplate(text: Optional[str]) -> Optional[str]:
    """쇼핑몰 운영 문구(배송/환불/쿠폰/회원/네이버결제 등) 라인 제거.
    - 본문이 과도하게 짧아지면 원문 유지(정보 손실 방지).
    """
    if not text:
        return text
    lines = [ln.strip() for ln in text.splitlines()]
    drop_pat = re.compile(
        r"(배송|반품|교환|환불|고객센터|적립금|회원|장바구니|구매 안내|판매자 정보|A/S|쿠폰|리뷰 작성|네이버|스마일페이|카카오페이|무통장입금|현금영수증)"
    )
    kept = []
    for ln in lines:
        if len(ln) < 3:             # 너무 짧은 라인은 보존(문단 구조 유지)
            kept.append(ln)
            continue
        if drop_pat.search(ln):      # 운영성 문구는 제거
            continue
        kept.append(ln)
    out = "\n".join(kept).strip()
    # 보존 전략: 너무 짧아졌다면 원문 반환
    if len(out) < max(80, int(len(text) * 0.2)):
        return text
    return out


def remove_price(text: Optional[str]) -> Optional[str]:
    """가격 패턴(₩12,900 / 12900원 / 1만 2천원 / KRW 12,900 등) 제거.
    - '원재료' 같은 단어는 보호: 숫자 + '원' 조합에만 반응.
    """
    if not text:
        return text
    patterns = [
        r"₩\s*\d{1,3}(?:,\d{3})+(?:\s*~\s*₩?\s*\d{1,3}(?:,\d{3})+)?",  # ₩12,900 or range
        r"\bKRW\s*\d{1,3}(?:,\d{3})+\b",                               # KRW 12,900
        r"\b\d{1,3}(?:,\d{3})+\s*원\b",                                 # 12,900원
        r"\b\d{4,}\s*원\b",                                             # 12900원
        r"\b\d+\s*만\s*\d*\s*천?\s*원\b",                                # 1만 2천원 / 2만원
        r"\b\d+\s*천\s*원\b",                                           # 3천원
    ]
    out = text
    for pat in patterns:
        out = re.sub(pat, " ", out)
    # 잔여 다중 공백 정리
    out = re.sub(r"\s{2,}", " ", out).strip()
    return out


def collapse_newlines_to_space(text: Optional[str]) -> Optional[str]:
    """모든 개행문자(\n)를 공백 하나로 치환해 한 줄 텍스트로 정규화."""
    if text is None:
        return None
    return re.sub(r"\s*\n\s*", " ", str(text)).strip()

def remove_emojis(text: Optional[str]) -> Optional[str]:
    """이모지/이모티콘/플래그, 가 Variation Selector, ZWJ 등을 제거.
    외부 라이브러리 없이 유니코드 범위 기반 정규식으로 필터링한다.
    """
    if text is None:
        return None
    emoji_pattern = re.compile(
        "[\U0001F600-\U0001F64F]"  # emoticons
        "|[\U0001F300-\U0001F5FF]"  # symbols & pictographs
        "|[\U0001F680-\U0001F6FF]"  # transport & map symbols
        "|[\U0001F1E6-\U0001F1FF]"  # flags
        "|[\U00002702-\U000027B0]"  # dingbats
        "|[\U00002600-\U000026FF]"  # misc symbols
        "|[\U0001F900-\U0001F9FF]"  # Supplemental Symbols and Pictographs
        "|[\U0001FA70-\U0001FAFF]"  # Symbols and Pictographs Extended-A
        "|\uFE0E|\uFE0F"            # variation selectors
        "|\u200D"                    # zero width joiner
    , flags=re.UNICODE)
    out = emoji_pattern.sub(" ", str(text))
    out = re.sub(r"\s{2,}", " ", out).strip()
    return out


# ----------------- Normalizers -----------------
def canonical_url(u: Optional[str]) -> Optional[str]:
    """트래킹 파라미터(utm_*, gclid, fbclid 등)와 fragment 제거로 표준 URL 생성."""
    if not u:
        return u
    try:
        p = urlparse(u)
        qs = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
              if not re.match(r"^(utm_|ref|fbclid|gclid|_from)$", k)]
        new_q = urlencode(qs, doseq=True)
        return urlunparse((p.scheme, p.netloc, p.path, p.params, new_q, ""))
    except Exception:
        return u


def normalize_title(t: Optional[str]) -> Optional[str]:
    """제목 공백/특수문자 정리 → 자동완성/정렬 안정화."""
    if not t:
        return t
    t = html.unescape(str(t))
    t = re.sub(r"\s+", " ", t)
    t = t.strip(" [](){}|")
    t = re.sub(r"[~!@#^_=+*]{2,}", " ", t)  # 반복 특수문자 축소
    return t.strip()


# ----------------- Feature extractors -----------------
def extract_weight_pack(text: Optional[str]) -> Optional[str]:
    """용량/팩 단위 추출 (예: 30g, 1.2kg, 200ml, 12개입 등) — 상위 3개까지."""
    if not text:
        return None
    m = re.findall(r"(\d+(?:\.\d+)?\s?(?:g|kg|ml|L|리터|팩|포|개|입|정|캡슐))", text, flags=re.I)
    if not m:
        return None
    uniq = []
    for x in m:
        if x not in uniq:
            uniq.append(x)
        if len(uniq) >= 3:
            break
    return ", ".join(uniq)


def extract_nutrition(text: Optional[str]) -> Optional[Dict[str, float]]:
    """영양성분 추출: kcal, 단백질/지방/탄수화물/당류(g), 나트륨(mg)."""
    if not text:
        return None
    kcal = re.search(r"(\d{2,4})\s?kcal", text, flags=re.I)
    prot = re.search(r"(단백질|protein)\s*[:：]?\s*(\d+(?:\.\d+)?)\s?g", text, flags=re.I)
    fat  = re.search(r"(지방|fat)\s*[:：]?\s*(\d+(?:\.\d+)?)\s?g", text, flags=re.I)
    carb = re.search(r"(탄수화물|carb)\s*[:：]?\s*(\d+(?:\.\d+)?)\s?g", text, flags=re.I)
    sugar= re.search(r"(당류|sugar)\s*[:：]?\s*(\d+(?:\.\d+)?)\s?g", text, flags=re.I)
    na   = re.search(r"(나트륨|sodium)\s*[:：]?\s*(\d+(?:\.\d+)?)\s?mg", text, flags=re.I)
    out: Dict[str, float] = {}
    if kcal: out["kcal"] = int(kcal.group(1))
    if prot: out["protein_g"] = float(prot.group(2))
    if fat:  out["fat_g"] = float(fat.group(2))
    if carb: out["carb_g"] = float(carb.group(2))
    if sugar:out["sugar_g"] = float(sugar.group(2))
    if na:   out["sodium_mg"] = float(na.group(2))
    return out or None


# ----------------- Main -----------------
def main():
    parser = argparse.ArgumentParser(description="Post-process products_v2.jsonl -> products_v2.1.jsonl")
    parser.add_argument("--input", "-i",  default="data/docs_jsonl/products_v2.jsonl",  help="입력 JSONL 경로")
    parser.add_argument("--output","-o",  default="data/docs_jsonl/products_v2.1.jsonl", help="출력 JSONL 경로")
    parser.add_argument("--report","-r",  default="data/docs_jsonl/products_v2.1.clean_report.csv", help="리포트 CSV 경로")
    parser.add_argument("--min-body-chars", type=int, default=80, help="정리 후 본문 최소 길이(짧으면 제거)")
    args = parser.parse_args()

    in_path  = Path(args.input)
    out_path = Path(args.output)
    rep_path = Path(args.report)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # 1) 원본 로드
    rows = list(load_jsonl(in_path))
    if not rows:
        raise SystemExit(f"No rows loaded from {in_path}")
    df = pd.DataFrame(rows)

    # 2) 정제/정규화 파이프라인
    #    - HTML → 텍스트 → 보일러플레이트 제거 → 가격 제거 → 개행을 공백으로
    df["title_norm"] = (df["title"].apply(normalize_title).apply(remove_emojis) if "title" in df.columns else None)
    if "body" in df.columns:
        df["body_clean"] = (
            df["body"]
            .apply(strip_html)
            .apply(rm_boilerplate)
            .apply(remove_price)
            .apply(remove_emojis)
            .apply(collapse_newlines_to_space)
        )
    else:
        df["body_clean"] = None
    df["url_canon"] = df["url"].apply(canonical_url) if "url" in df.columns else None

    # 3) 품질 필터 (필수 게이트)
    #    - 제목이 비어있지 않고, 본문이 최소 길이를 충족하는 문서만 통과
    mask_keep = (
        df["title_norm"].notna()
        & df["title_norm"].astype(str).str.len().gt(0)
        & (~df["body_clean"].apply(lambda x: (not x) or len(str(x).strip()) < args.min_body_chars))
    )
    df_keep = df[mask_keep].copy()

    # 4) 중복 제거
    #    - 1차: url_canon 기준 (완전 동일 URL 제거)
    #    - 2차: (domain, title_norm) 기준 (같은 도메인 내 동일 상품 제목 중복 제거)
    def domain(u: Optional[str]) -> str:
        try:
            return urlparse(u).netloc
        except Exception:
            return ""
    df_keep["domain"] = df_keep["url_canon"].map(domain)
    df_keep = (
        df_keep.sort_values(by=["url_canon", "title_norm"])
        .drop_duplicates(subset=["url_canon"], keep="first")
        .sort_values(by=["domain", "title_norm"])
        .drop_duplicates(subset=["domain", "title_norm"], keep="first")
    )

    # 5) 속성 추출(파셋/필터용)
    df_keep["weight_pack"] = df_keep["body_clean"].apply(extract_weight_pack)
    df_keep["nutrition"]   = df_keep["body_clean"].apply(extract_nutrition)

    # 6) 저장 스키마 (필요한 필드만 저장)
    keep_cols = [c for c in [
        "title","title_norm","body_clean","url","url_canon","category","tags","weight_pack","nutrition"
    ] if c in df_keep.columns]

    with open(out_path, "w", encoding="utf-8") as f:
        for _, row in df_keep[keep_cols].iterrows():
            rec: Dict[str, Any] = {}
            for k, v in row.items():
                # pandas/타입 이슈 방지
                if isinstance(v, pd.Series):
                    continue
                if isinstance(v, pd.Timestamp):
                    v = v.isoformat()
                rec[k] = v
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # 7) 리포트 생성(후처리 품질 지표)
    df_keep["body_len_chars"] = df_keep["body_clean"].str.len()
    df_keep["body_len_words"] = df_keep["body_clean"].str.split().map(len)
    report = pd.DataFrame({
        "metric": [
            "rows_original","rows_after_filter","drop_ratio",
            "mean_body_chars","median_body_chars",
            "mean_body_words","median_body_words",
            "with_weight_pack_ratio","with_nutrition_ratio"
        ],
        "value": [
            len(df), len(df_keep), 1 - len(df_keep)/max(len(df),1),
            float(df_keep["body_len_chars"].mean()) if len(df_keep) else 0,
            float(df_keep["body_len_chars"].median()) if len(df_keep) else 0,
            float(df_keep["body_len_words"].mean()) if len(df_keep) else 0,
            float(df_keep["body_len_words"].median()) if len(df_keep) else 0,
            float(df_keep["weight_pack"].notna().mean()) if len(df_keep) else 0,
            float(df_keep["nutrition"].notna().mean()) if len(df_keep) else 0,
        ]
    })
    rep_path.parent.mkdir(parents=True, exist_ok=True)
    report.to_csv(rep_path, index=False)

    # 8) 완료 로그
    print("=== Done ===")
    print(f"Input:  {in_path}")
    print(f"Output: {out_path}")
    print(f"Report: {rep_path}")


if __name__ == "__main__":
    main()
