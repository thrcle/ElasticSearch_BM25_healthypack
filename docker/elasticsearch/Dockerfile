# syntax=docker/dockerfile:1

# 빌드 시 버전 전달 (docker-compose.yml의 build.args 참고)
ARG ES_VERSION=8.15.3
FROM docker.elastic.co/elasticsearch/elasticsearch:${ES_VERSION}

# 한국어 형태소 분석 플러그인(Nori) 설치
RUN elasticsearch-plugin install --batch analysis-nori

# 커스텀 설정 복사
COPY elasticsearch.yml /usr/share/elasticsearch/config/elasticsearch.yml

# (선택) 분석 파일(동의어/사용자사전)을 컨테이너 내부 경로에 넣고 싶다면 COPY 사용
# COPY ../../config /usr/share/elasticsearch/config/analysis
