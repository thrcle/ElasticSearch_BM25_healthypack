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
            "fields": ["title^3", "body"],
            "fuzziness": "AUTO"  # 한국어 오탈자 일부 보완
        }
    }]
    if category:
        must.append({"term": {"category": category}})

    resp = es.search(
        index=INDEX,
        size=5,
        explain=True,
        query={"bool": {"must": must}},
        highlight={"fields": {"body": {}}}
    )
    results = []
    for h in resp["hits"]["hits"]:
        results.append({
            "score": h["_score"],
            "title": h["_source"].get("title"),
            "url": h["_source"].get("url"),
            "category": h["_source"].get("category"),
            "snippet": " ... ".join(h.get("highlight", {}).get("body", [])[:1])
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
