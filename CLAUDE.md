프로젝트 지침은 [AGENTS.md](AGENTS.md)에 있다 (Codex도 같은 파일을 읽을 수 있도록 공용화).

@AGENTS.md

## 응답 언어

사용자에게 말할 때는 **항상 한국어(한글)로만** 답한다. 일본어·영어 등 다른 언어로 응답하지 않는다. (코드, 명령어, 파일 경로, 고유명사는 원문 그대로 둬도 된다.)

## Zone 에디션 추가 규칙

이 브랜치(`feature/zone-analysis-tab`)에만 적용된다. 공통 규칙은 [AGENTS.md](AGENTS.md)를 따른다.

- **push 정책(AGENTS.md 리더 규칙 4를 이 브랜치에서 완화)**: 어떤 브랜치에 올리는지가 명확하면 별도 확인 없이 바로 push한다. 워크트리가 여러 개거나 대상 브랜치가 애매하면 먼저 확인한다.
- **main 동기화 때**: zone 버전(`release.ini`의 `tag_prefix = zone-v`, `version`)과 `main_base_commit`을 함께 확인한다. 충돌은 `release.ini`는 zone 값 유지, 로그·QA 문서는 양쪽 보존.
- 버전을 바꾸면 `docs/CHANGELOG.md`에 같은 `zone-vX.Y.Z` 제목을 추가한다.
