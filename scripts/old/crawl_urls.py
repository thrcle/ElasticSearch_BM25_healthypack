import os, time, json, logging
from pathlib import Path
from datetime import datetime
import trafilatura

logging.basicConfig(level=logging.INFO)

URL_FILE = os.getenv("URL_FILE", "")
OUT_PATH = os.getenv("OUT_JSONL", "data/docs_jsonl/products.jsonl")

def load_urls():
    if URL_FILE and Path(URL_FILE).exists():
        return [u.strip() for u in Path(URL_FILE).read_text(encoding="utf-8").splitlines() if u.strip()]
    return [
        # 건강 도시락 / 식단관리 / 간편식
        "https://www.dm.pulmuone.com/",              # 풀무원 디자인밀
        "https://formefood.com/",                     # 포르미
        "https://pocketdosirak.com/",                 # 포켓도시락
        "https://teamketo.shop/",                     # 팀키토
        "https://www.greating.co.kr/",                # 그리팅몰
        "https://blog.hyosung.com/2841",              # 효성 블로그(사례)
        "https://www.frientrip.me/brand/bodylab/",    # 바디랩
        "https://smartstore.naver.com/maeilcaremeal", # 매일케어밀
        "https://www.yoyomeal.co.kr/",                # 요요밀
        "https://eatsslim.co.kr/",                    # 잇슬림
        "https://healthylab.co.kr/",                  # 헬씨랩
        "https://www.lunchlab.me/",                   # 런치랩
        "https://www.dosikitchen.co.kr/",             # 도시주방
        "https://www.mealbox25.com/",                 # 밀박스25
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
        "https://smartstore.naver.com/drbeautycare",
        "https://www.naturallove.co.kr/",
        "https://www.rosede.com/",
        "https://www.missha.com/category/innerbeauty",
        "https://www.avidibeauty.com/",
        "https://www.drlean.co.kr/",
        "https://www.bodykey.co.kr/"
    ]


def main():
    urls = load_urls()
    out = Path(OUT_PATH)
    out.parent.mkdir(parents=True, exist_ok=True)

    with out.open("w", encoding="utf-8") as f:
        for u in urls:
            try:
                downloaded = trafilatura.fetch_url(u)
                if not downloaded:
                    logging.warning(f"Fetch failed: {u}")
                    continue
                text = trafilatura.extract(downloaded, include_comments=False, include_tables=False)
                if not text:
                    logging.warning(f"Extract failed: {u}")
                    continue
                item = {
                    "title": u.split("/")[-1],
                    "url": u,
                    "category": "상품",  # 실제로는 분류 로직 추가
                    "published_at": datetime.utcnow().isoformat(),
                    "body": text
                }
                f.write(json.dumps(item, ensure_ascii=False) + "\n")
                logging.info(f"OK: {u}")
                time.sleep(0.2)
            except Exception as e:
                logging.error(f"Error processing {u}: {e}")

    logging.info(f"Saved -> {out}")


if __name__ == "__main__":
    main()
