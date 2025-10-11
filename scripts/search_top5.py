import os, sys, logging
from elasticsearch import Elasticsearch

logging.basicConfig(level=logging.INFO)

ES_HOST = os.getenv("ES_HOST", "http://localhost:9200")
INDEX = os.getenv("INDEX_NAME", "product_docs")
# INDEX = os.getenv("INDEX_NAME", "korean_docs")
es = Elasticsearch(ES_HOST, request_timeout=60)

def search_top5(query: str, category: str = None):
    must = [{
        "multi_match": {
            "query": query,
            # ✅ 기존: ["title^3", "body"] → desc 필드 추가 + 가중치 재조정
            "fields": ["title^3", "desc", "body"],
            "fuzziness": "AUTO"
        }
    }]
    if category:
        must.append({"term": {"category": category}})

    resp = es.search(
        index=INDEX,
        size=5,
        explain=True,
        query={"bool": {"must": must}},
        # 기존: highlight={"fields": {"body": {}}}
        # → title/desc/body 모두 하이라이트 되도록 확장
        highlight={"fields": {"title": {}, "desc": {}, "body": {}}}
        #  (선택) 필요 시 _source 필터링 가능: _source=["title","url","category"]
    )

    results = []
    for h in resp["hits"]["hits"]:
        hl = h.get("highlight", {})
        #  기존: body만 사용 → desc, body, title 순으로 fallback
        snippet = next(iter(hl.get("desc", hl.get("body", hl.get("title", [])))), "")
        results.append({
            "score": h["_score"],
            "title": h["_source"].get("title"),
            "url": h["_source"].get("url"),
            "category": h["_source"].get("category"),
            #  기존: body 하이라이트만 출력 → snippet 로직 통합
            "snippet": " ... ".join(snippet[:1]) if isinstance(snippet, list) else snippet
        })
    return results



def main():
    if len(sys.argv) > 1:
        q = sys.argv[1]
        cat = sys.argv[2] if len(sys.argv) > 2 else None
    else:
        q = input("검색어를 입력하세요: ").strip()
        cat = None

    results = search_top5(q, cat)
    for r in results:
        print(f"{r['score']:7.3f} | {r['category']} | {r['title']} | {r['url']}")
        if r["snippet"]:
            print("  ", r["snippet"])


if __name__ == "__main__":
    main()
