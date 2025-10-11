import os
from elasticsearch import Elasticsearch

# 환경 변수에서 호스트와 인덱스명을 읽어옴
# 환경 변수에 값이 없으면 기본값 사용
ES_HOST = os.getenv("ES_HOST", "http://localhost:9200")
# INDEX = os.getenv("INDEX_NAME", "korean_docs_v2")
INDEX = os.getenv("INDEX_NAME", "product_docs")            # 색인 이름 (index name)

# Elasticsearch 클라이언트 객체 생성
# request_timeout: 요청이 지연될 때 허용 대기 시간 (초 단위)
es = Elasticsearch(ES_HOST, request_timeout=60)

# -----------------------------------------------------
# 인덱스 설정 (Settings + Mappings) analysis pipeline
# -----------------------------------------------------

settings = {
    "settings": {
        "analysis": {
            "filter": {
                # 품사 필터 (POS Filter)
                # 조사(J), 어미(E), 감탄사(IC), 접사(X*) 등 불필요한 품사 제거
                "nori_posfilter": {
                    "type": "nori_part_of_speech",
                    "stoptags": [
                        "E", "IC", "J", "MAG", "MAJ", "MM",
                        "SP", "SSC", "SSO", "SC", "SE",
                        "XPN", "XSA", "XSN", "XSV"
                    ]
                },
                # 형태소의 표준 읽기형 변환 (예: “먹었어요” → “먹다”)
                "nori_readingform": {"type": "nori_readingform"},

                # 동의어 필터 정의 (Synonym Graph)
                # 의미가 동일한 단어를 하나로 처리
                "my_synonyms": {
                    "type": "synonym_graph",
                    "lenient": True,  # 토큰 분할이 발생해도 오류 없이 처리
                    "synonyms": [
                        "도시락, 도시락세트",
                        "샐러드, 샐러드팩",
                        "건강기능식품, 영양제, 보충제",
                        "녹즙, 착즙",
                        "단백질바, 프로틴바",
                        "귀리, 오트밀, 오트"
                    ]
                }
            },
            "tokenizer": {
                # Nori 형태소 분석기 설정
                # decompound_mode: 복합명사 분리 방식 ('none'은 분리하지 않음)
                # user_dictionary: 사용자 정의 단어 등록 파일 경로
                "nori_tok": {
                    "type": "nori_tokenizer",
                    "decompound_mode": "none",
                    "user_dictionary": "analysis/userdict_ko.txt"
                }
            },
            "analyzer": {
                # 인덱싱(저장)용 분석기
                # 형태소 표준화 및 불필요한 품사 제거 중심
                "ko_index_analyzer": {
                    "type": "custom",
                    "tokenizer": "nori_tok",
                    "filter": [
                        "lowercase",        # 대소문자 통일
                        "nori_readingform", # 표준 어간 변환
                        "nori_posfilter"    # 불필요 품사 제거
                    ]
                },
                # 검색(search)용 분석기
                # 인덱스 분석기와 동일하지만, 동의어 필터를 추가 적용
                "ko_search_analyzer": {
                    "type": "custom",
                    "tokenizer": "nori_tok",
                    "filter": [
                        "lowercase",
                        "nori_readingform",
                        "my_synonyms",
                        "nori_posfilter"
                    ]
                }
            }
        }
    },
    "mappings": {
        "properties": {
            # 제목 필드
            "title": {
                "type": "text",
                "analyzer": "ko_index_analyzer",
                "search_analyzer": "ko_search_analyzer"
            },
            # 본문 필드
            "body": {
                "type": "text",
                "analyzer": "ko_index_analyzer",
                "search_analyzer": "ko_search_analyzer"
            },
            # 카테고리, URL은 정확한 일치 검색만 필요하므로 keyword 타입 사용
            "category": {"type": "keyword"},
            "url": {"type": "keyword"},
            "desc": {   
                    "type": "text",
                    "analyzer": "ko_index_analyzer",
                    "search_analyzer": "ko_search_analyzer"
                    },
            # 날짜 필드 (ISO 형식 또는 epoch millis 지원)
            "published_at": {
                "type": "date",
                "format": "strict_date_optional_time||epoch_millis"
            }
        }
    }
}

# -----------------------------------------------------
# 인덱스 생성 실행부
# -----------------------------------------------------

def main():
    # 동일한 인덱스가 존재하면 삭제 후 재생성
    if es.indices.exists(index=INDEX):
        print(f"Deleting existing index `{INDEX}`...")
        es.indices.delete(index=INDEX)

    # 커스텀 분석기와 동의어 설정을 적용하여 새 인덱스 생성
    es.indices.create(index=INDEX, body=settings)
    print(f"Index `{INDEX}` created with custom analyzers and synonyms.")


if __name__ == "__main__":
    main()
