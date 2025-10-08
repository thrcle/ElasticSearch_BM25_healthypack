#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
건강식품/도시락/이너뷰티 사이트 수집기 (v2, 백오프/완화 품질게이트 적용)
- URL_FILE 환경변수로 외부 URL 목록 파일을 넣을 수 있음(한 줄당 1개 URL).
- OUT_JSONL 환경변수로 출력 경로 지정 가능(기본: data/docs_jsonl/products_v2.jsonl).
"""

import os, time, json, logging, re
from pathlib import Path
from datetime import datetime
from typing import Optional, Tuple, List

import trafilatura
from trafilatura.settings import use_config
from bs4 import BeautifulSoup

# -----------------------------------------------------
# 설정 & 로깅
# -----------------------------------------------------
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

URL_FILE = os.getenv("URL_FILE", "")
OUT_PATH = os.getenv("OUT_JSONL", "data/docs_jsonl/products_v2.jsonl")

# Trafilatura 설정 (User-Agent/Timeout)
_cfg = use_config()
_cfg.set("DEFAULT", "USER_AGENT", "Mozilla/5.0 (compatible; HealthCrawler/1.0)")
_cfg.set("DEFAULT", "TIMEOUT", "12")


# -----------------------------------------------------
# URL 목록 로드 (환경변수 파일 > 기본 내장 리스트)
# -----------------------------------------------------
def load_urls() -> List[str]:
    if URL_FILE and Path(URL_FILE).exists():
        logging.info(f"Load URLs from file: {URL_FILE}")
        return [u.strip() for u in Path(URL_FILE).read_text(encoding="utf-8").splitlines() if u.strip()]

    # 기본 URL 목록 (그룹 혼합, 중복 제거는 생략)
    return [
        # 건강 도시락 / 식단관리 / 간편식
        "https://dm.pulmuone.com/?utm_source=google_sa&utm_medium=cpc&utm_campaign=conversion_new_prod_kcal&utm_term=%EB%94%94%EC%9E%90%EC%9D%B8%EB%B0%80&utm_content=kcal_main&gad_source=1&gad_campaignid=19890972145&gbraid=0AAAAADcZ3PVsEJ84r9kvEjDUHwnRmWoaw&gclid=Cj0KCQjwrojHBhDdARIsAJdEJ_chU5l6GkKMNgsrejBH5j2_o6hg6-SrO6soSHEjdJA7iTm6lXgQapIaAi6WEALw_wcB"
        # "https://www.dm.pulmuone.com/",              # 풀무원 디자인밀
        "https://formefood.com/",                     # 포르미
        "https://pocketdosirak.com/",                 # 포켓도시락
        "https://teamketo.shop/",                     # 팀키토
        "https://www.greating.co.kr/",                # 그리팅몰
        "https://blog.hyosung.com/2841",              # 효성 블로그(사례)
        "https://www.frientrip.me/brand/bodylab/",    # 바디랩
        # "https://smartstore.naver.com/maeilcaremeal", # 매일케어밀
        "https://www.yoyomeal.co.kr/",                # 요요밀
        "https://eatsslim.co.kr/",                    # 잇슬림
        "https://healthylab.co.kr/",                  # 헬씨랩
        "https://www.lunchlab.me/",                   # 런치랩
        "https://www.dosikitchen.co.kr/",             # 도시주방
        # "https://www.mealbox25.com/",                 # 밀박스25
        "https://mall.ourhome.co.kr/mall/product/list.do?cateMainId=91&cateSubId=300&AF=DA287&utm_source=google&utm_medium=performax&utm_campaign=BAT_google_performax_onthego_mall&utm_content=onthego_asset&utm_term=performance_max&gad_source=1&gad_campaignid=21998273688&gbraid=0AAAAA98EkojoHGXiBtOFZx2-UZ8SZTAXH&gclid=Cj0KCQjwrojHBhDdARIsAJdEJ_f0OR1czx3UuLONYn249u86dmG8e3nVpqpMvi5Eu3frsE9rtgAXFjkaAm3wEALw_wcB" # 아워홈 
        "https://fooding.io/",                        # 오피스푸딩
        "https://www.microsalts.com/",                # 맛있저염
        "https://www.healthymade.co.kr/",             # 헬씨메이드
        "https://www.eatmate.co.kr/",                 # 잇메이트
        "https://www.frainmeal.com/",                 # 프레인밀
        "https://www.lifelogmeal.com/",               # 라이프로그밀
        "https://www.smartmeal.co.kr/",               # 스마트밀

        # 건강기능식품 / 영양제 / 보조식품
        "https://www.hurumshop.com/",
        "https://vitaminshop.co.kr/",
        "https://kr.atomy.com/category?dispCtgNo=2412002654",
        "https://morenature.co.kr/",
        "https://www.ople.com/",
        "https://www.ople.com/osite/health_sub.html",
        "https://www.lgcaremall.com/product/list/10235",
        "https://chosunhnb.com/category/%EA%B1%B4%EA%B0%95%EA%B8%B0%EB%8A%A5%EC%8B%9D%ED%92%88/868/",
        "https://ckdhcmall.co.kr/",
        "https://ckdmall.co.kr/category/61/",
        "https://wellife.co.kr/",
        "https://amway.co.kr/shop/nutrition",
        "https://hanpoom.com/collections/417929199840",
        "https://dodramgift.com/",
        "https://www.ilhwa.co.kr/product/health",
        "https://www.boryung.co.kr/brand/health",
        "https://www.chunhocare.com/",
        "https://www.metree.co.kr/",
        "https://www.nutrione.co.kr/",
        "https://www.naturemade.co.kr/",
        "https://www.gnc.co.kr/",
        "https://www.natureremic.co.kr/",
        "https://www.ggsan.com/",
        "https://www.msgood4u.com/",
        "https://www.cjthemarket.com/pc/brand/condition",

        # x이너뷰티 / 여성건강
        "https://www.esthermall.co.kr/",
        "https://www.drnuellmall.com/",
        "https://www.innerb.co.kr/",
        "https://www.lacto-fit.com/",
        "https://www.femimain.com/",
        "https://www.bb-lab.co.kr/",
        "https://www.theordinary.co.kr/",
        "https://www.vivabiome.com/",
        "https://www.womensbest.co.kr/",
        # "https://smartstore.naver.com/drbeautycare",
        "https://www.naturallove.co.kr/",
        "https://www.rosede.com/",
        "https://www.missha.com/category/innerbeauty",
        "https://www.avidibeauty.com/",
        "https://www.drlean.co.kr/",
        "https://www.bodykey.co.kr/"
    ]


# -----------------------------------------------------
# JSON-LD(Product) 추출
# -----------------------------------------------------
def extract_product_jsonld(html: str) -> Optional[dict]:
    try:
        soup = BeautifulSoup(html, "lxml")
        for tag in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(tag.string or "")
            except Exception:
                continue
            candidates = data if isinstance(data, list) else [data]
            for obj in candidates:
                types = obj.get("@type")
                is_product = (
                    (isinstance(types, str) and types.lower() == "product") or
                    (isinstance(types, list) and any(isinstance(t, str) and t.lower() == "product" for t in types))
                )
                if not is_product:
                    continue
                out = {
                    "name": obj.get("name"),
                    "description": obj.get("description"),
                    "brand": (obj.get("brand") or {}).get("name") if isinstance(obj.get("brand"), dict) else obj.get("brand"),
                    "sku": obj.get("sku"),
                    "price": None
                }
                offers = obj.get("offers")
                if isinstance(offers, dict):
                    out["price"] = offers.get("price") or (offers.get("priceSpecification") or {}).get("price")
                return out
    except Exception:
        pass
    return None


# -----------------------------------------------------
# 보일러플레이트 제거(완화)
# -----------------------------------------------------
_BOILERPLATE_PATTERNS = [
    r"\b장바구니\b", r"\b로그인\b", r"\b회원가입\b", r"\b고객센터\b",
    r"\b주문조회\b", r"\b마이페이지\b", r"TOP", r"BOTTOM",
    r"\b본문\s*바로가기\b", r"\b전체상품목록\b",
]
def clean_text(raw: str) -> str:
    if not raw:
        return ""
    lines = [ln.strip() for ln in raw.splitlines()]
    lines = [ln for ln in lines if len(ln) >= 2 and not re.fullmatch(r"[-–—•·]+", ln)]
    bp = re.compile("|".join(_BOILERPLATE_PATTERNS))
    lines = [ln for ln in lines if not bp.search(ln)]
    seen, uniq = set(), []
    for ln in lines:
        if ln not in seen:
            seen.add(ln); uniq.append(ln)
    text = "\n".join(uniq)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text


# -----------------------------------------------------
# 품질 게이트(3단계)
# -----------------------------------------------------
def passes_quality_gate(text: str, *, mode: str = "normal") -> Tuple[bool, str]:
    if not text:
        return False, "empty"
    L = len(text)
    # 한글/영문/숫자/일부 문장부호 허용, 그 외 기호 비율 체크(너무 빡세면 한글 페이지 손실 큼)
    symbol_ratio = len(re.findall(r"[^\w\s\uAC00-\uD7A3\u3131-\u318E.,!?~:/\-]", text)) / max(1, L)

    if mode == "normal":
        if L < 200:
            return False, f"too_short({L})"
        if symbol_ratio > 0.18:
            return False, f"symbol_ratio_high({symbol_ratio:.2f})"
    elif mode == "relaxed":
        if L < 120:
            return False, f"too_short_relaxed({L})"
        if symbol_ratio > 0.28:
            return False, f"symbol_ratio_high_relaxed({symbol_ratio:.2f})"
    else:  # minimal
        if L < 40:
            return False, f"too_short_minimal({L})"

    return True, ""


# -----------------------------------------------------
# 추출 유틸 (trafilatura/BS 백오프)
# -----------------------------------------------------
def extract_best_body(downloaded: str) -> str:
    body = trafilatura.extract(
        downloaded,
        include_comments=False,
        include_tables=False,
        favor_references=True,
    ) or ""
    if len(body) < 80:
        body = trafilatura.extract(downloaded, no_fallback=False) or body
    return body

def bs_fallback(downloaded: str) -> str:
    soup = BeautifulSoup(downloaded, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    raw = soup.get_text("\n", strip=True)
    raw = re.sub(r"\n{3,}", "\n\n", raw)
    return raw

def choose_title_from(u: str, product_meta: Optional[dict], extracted: str) -> str:
    if product_meta and product_meta.get("name"):
        return product_meta["name"]
    try:
        meta = trafilatura.extract_metadata(extracted) if extracted else None
        if meta and getattr(meta, "title", None):
            return meta.title
    except Exception:
        pass
    seg = u.rstrip("/").split("/")[-1]
    return seg or u


# -----------------------------------------------------
# 메인
# -----------------------------------------------------
def main():
    urls = load_urls()
    out = Path(OUT_PATH)
    out.parent.mkdir(parents=True, exist_ok=True)

    saved, skipped = 0, 0
    with out.open("w", encoding="utf-8") as f:
        for u in urls:
            try:
                downloaded = trafilatura.fetch_url(u, config=_cfg)
                if not downloaded:
                    logging.warning(f"Fetch failed: {u}")
                    skipped += 1
                    continue

                product_meta = extract_product_jsonld(downloaded)
                extracted = extract_best_body(downloaded)
                cleaned = clean_text(extracted)
                base_title = choose_title_from(u, product_meta, extracted)

                # 후보 본문 구성 (우선순위: JSON-LD desc > cleaned > raw > BS)
                candidates = []
                if product_meta and product_meta.get("description"):
                    candidates.append(("jsonld", product_meta["description"]))
                if cleaned:
                    candidates.append(("cleaned", cleaned))
                if extracted and extracted != cleaned:
                    candidates.append(("raw", extracted))
                bs_text = bs_fallback(downloaded)
                if bs_text and bs_text not in (extracted, cleaned):
                    candidates.append(("bs", bs_text))

                final_body, used_mode, last_reason = None, None, None

                # 1) normal
                for tag, body in candidates:
                    ok, why = passes_quality_gate(body, mode="normal")
                    if ok:
                        final_body, used_mode = body, f"{tag}/normal"
                        break
                    last_reason = why

                # 2) relaxed
                if final_body is None:
                    for tag, body in candidates:
                        ok, why = passes_quality_gate(body, mode="relaxed")
                        if ok:
                            final_body, used_mode = body, f"{tag}/relaxed"
                            break
                        last_reason = why

                # 3) minimal
                if final_body is None:
                    for tag, body in candidates:
                        ok, why = passes_quality_gate(body, mode="minimal")
                        if ok:
                            final_body, used_mode = body, f"{tag}/minimal"
                            break
                        last_reason = why

                if final_body is None:
                    logging.warning(f"Quality gate failed: {u} (reason={last_reason})")
                    skipped += 1
                    continue

                item = {
                    "title": base_title or "",
                    "url": u,
                    "category": "상품",
                    "published_at": datetime.utcnow().isoformat(),
                    "body": final_body,
                    "extraction_mode": used_mode,
                }
                f.write(json.dumps(item, ensure_ascii=False) + "\n")
                logging.info(f"OK: {u} [{used_mode}]")
                saved += 1

                time.sleep(0.2)  # 예의상 딜레이

            except Exception as e:
                logging.error(f"Error processing {u}: {e}")
                skipped += 1

    logging.info(f"Saved {saved} docs -> {out} | skipped={skipped} | total={len(urls)}")


if __name__ == "__main__":
    main()
