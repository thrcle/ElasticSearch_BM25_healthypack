# app_streamlit.py
import os
import html
import traceback
from typing import List, Dict, Any, Optional

import streamlit as st
from elasticsearch import Elasticsearch, ConnectionError, TransportError

# ---- 기본 설정 (환경변수로 덮어쓰기 가능) ----
ES_HOST_DEFAULT = os.getenv("ES_HOST", "http://localhost:9200")
INDEX_DEFAULT = os.getenv("INDEX_NAME", "product_docs")

def get_client(host: str) -> Elasticsearch:
    """세션에 재사용 가능한 ES 클라이언트를 보관(캐시 데코레이터 없이 Py3.9 호환)"""
    if "es_host" not in st.session_state:
        st.session_state["es_host"] = None
    if "es_client" not in st.session_state:
        st.session_state["es_client"] = None

    if st.session_state["es_host"] != host or st.session_state["es_client"] is None:
        st.session_state["es_client"] = Elasticsearch(host, request_timeout=60)
        st.session_state["es_host"] = host
    return st.session_state["es_client"]

def do_search(
    es: Elasticsearch,
    index: str,
    query: str,
    top_k: int = 5,
    category: Optional[str] = None,
    explain: bool = False
) -> Dict[str, Any]:
    must = [{
        "multi_match": {
            "query": query,
            "fields": ["title^5", "title_norm^6", "body_clean^3", "body", "tags^3", "actives^4", "claims^2"],
            "fuzziness": "AUTO"
        }
    }]
    if category:
        must.append({"term": {"category": category}})

    body = {
        "size": top_k,
        "query": {"bool": {"must": must}},
        "highlight": {"fields": {"body_clean": {}, "body": {}, "title": {}}},
        "_source": ["title","url","category","published_at","tags","actives","claims"]
    }
    return es.search(index=index, body=body, explain=explain)

def render_hit(hit: Dict[str, Any]) -> None:
    src = hit.get("_source", {})
    title = src.get("title") or "(no title)"
    url = src.get("url")
    category = src.get("category", "-")
    score = hit.get("_score", 0.0)
    pub = src.get("published_at")

    # 제목 + 링크
    if url:
        st.markdown(f"### [{html.escape(title)}]({html.escape(url)})")
    else:
        st.markdown(f"### {html.escape(title)}")

    meta = f"**score**: {score:.3f} · **category**: {category}"
    if pub:
        meta += f" · **published_at**: {html.escape(str(pub))}"
    st.caption(meta)

    # 하이라이트 스니펫
    hl = hit.get("highlight", {})
    snippets = hl.get("body_clean") or hl.get("body") or hl.get("title") or []
    snippet = snippets[0] if snippets else ""
    if snippet:
        st.markdown(f"<div style='font-size:0.95rem;line-height:1.5'>{snippet}</div>", unsafe_allow_html=True)

    with st.expander("원문(_source) 보기"):
        st.json(src)

def main() -> None:
    st.set_page_config(page_title="ES 검색 UI (Streamlit)", page_icon="🔎", layout="wide")
    st.title("🔎 상품/건기식/도시락 검색 데모")

    # Sidebar
    with st.sidebar:
        st.header("설정")
        host = st.text_input("Elasticsearch 호스트", ES_HOST_DEFAULT)
        index = st.text_input("인덱스(alias) 이름", INDEX_DEFAULT)
        top_k = st.slider("Top K", 1, 20, 5)
        category = st.text_input("카테고리 필터(선택)", value="")
        explain = st.checkbox("explain(점수 분해) 사용", value=False)
        st.caption("💡 explain은 느릴 수 있어요(디버깅용).")

    # ES 연결
    try:
        es = get_client(host)
        if not es.ping():
            st.error("Elasticsearch에 연결되지 않았습니다. 호스트 확인 필요.")
            return
    except Exception as e:
        st.error(f"ES 연결 실패: {e}")
        st.code(traceback.format_exc())
        return

    # 검색
    query = st.text_input("검색어를 입력하세요", placeholder="예) 저당 고단백 300kcal")
    if st.button("검색") or query:
        if not query.strip():
            st.warning("검색어를 입력하세요.")
            return
        try:
            resp = do_search(es, index, query.strip(), top_k, category.strip() or None, explain)
            took = resp.get("took")
            total = resp.get("hits", {}).get("total", {}).get("value", 0)
            st.write(f"**{total}건** · took **{took}ms**")

            hits = resp.get("hits", {}).get("hits", [])
            for i, h in enumerate(hits, 1):
                st.divider()
                st.markdown(f"**#{i}**")
                render_hit(h)
                if explain:
                    with st.expander("explain 보기"):
                        st.json(h.get("_explanation", {}))

        except (ConnectionError, TransportError) as e:
            st.error(f"검색 중 오류: {e}")
            st.code(traceback.format_exc())

if __name__ == "__main__":
    main()
