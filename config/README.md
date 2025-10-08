# 분석 파일 경로 안내

이 폴더는 Elasticsearch 컨테이너의 `/usr/share/elasticsearch/config/analysis`에 마운트됩니다.

- `userdict_ko.txt` : Nori 사용자 사전(선택). 도메인 용어를 추가할 때 사용.
  - 보통 한 줄에 한 단어 형태로 두어 커스텀 토큰화를 유도합니다.
  - 구체 포맷은 Elastic Nori 사용자 사전 문서를 참고하세요.
- `synonyms.txt` : 동의어 사전(선택). `synonym` or `synonym_graph` 필터에서 `synonyms_path`로 참조.
