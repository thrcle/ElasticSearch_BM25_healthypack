import os, json, logging
from pathlib import Path
from elasticsearch import Elasticsearch
from elasticsearch.helpers import bulk

# ----------------------------------------
# Elasticsearch 대량 색인을 위한 설정 스크립트
# ----------------------------------------

# 로깅 설정 (INFO 수준으로)
logging.basicConfig(level=logging.INFO)

# 환경변수에서 설정값을 불러오거나 기본값 사용
ES_HOST = os.getenv("ES_HOST", "http://localhost:9200")   # Elasticsearch 서버 주소
INDEX = os.getenv("INDEX_NAME", "product_docs")            # 색인 이름 (index name)
# JSONL_PATH = os.getenv("JSONL_PATH", "data/docs_jsonl/products_v3.1.jsonl")  # 입력 데이터 경로 (.jsonl 파일)
JSONL_PATH = os.getenv("JSONL_PATH", "data/docs_jsonl/products_v3.1_desc.jsonl")  # 입력 데이터 경로 (.jsonl 파일)

# Elasticsearch 클라이언트 인스턴스 생성
# request_timeout=60 : 요청이 오래 걸릴 경우 60초까지 대기
es = Elasticsearch(ES_HOST, request_timeout=60)

# ----------------------------------------
# JSONL 파일을 한 줄씩 읽어 bulk 인덱싱용 generator로 변환
# ----------------------------------------
def gen_actions(jsonl_path: Path):
    """
    JSONL 파일을 읽어 Elasticsearch bulk API에 전달 가능한
    액션(action) 딕셔너리를 생성하는 제너레이터 함수.
    각 줄(line)이 하나의 문서(doc)에 해당함.
    """
    with jsonl_path.open("r", encoding="utf-8") as f:
        for line in f:
            # 빈 줄 무시
            if not line.strip():
                continue
            # JSON 문자열 → dict 로 변환
            doc = json.loads(line)

            # Elasticsearch bulk 포맷에 맞게 yield
            yield {
                "_op_type": "index",  # 'index' : 새 문서 삽입 (존재 시 덮어씀)
                "_index": INDEX,       # 색인 이름
                "_source": doc         # 실제 문서 내용
            }

# ----------------------------------------
# main: 파일 확인 및 bulk 인덱싱 수행
# ----------------------------------------
def main():
    # JSONL 경로를 Path 객체로 변환
    p = Path(JSONL_PATH)

    # 파일 존재 여부 확인
    if not p.exists():
        raise FileNotFoundError(f"JSONL not found: {p}")

    # bulk() 함수 실행
    # gen_actions(p) → 문서들을 generator로 전달
    # stats_only=False : 결과를 자세히 받음
    # raise_on_error=False : 오류 발생 시 중단하지 않고 에러 정보 반환
    ok, errors = bulk(es, gen_actions(p), stats_only=False, raise_on_error=False)

    # 결과 로그 출력
    logging.info(f"Indexed: {ok}, Errors: {errors}")

# ----------------------------------------
# 스크립트 직접 실행 시 main() 실행
# ----------------------------------------
if __name__ == "__main__":
    main()
