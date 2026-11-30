"""Zone 탭 테스트가 `Path("a.png")` 같은 상대경로 이미지를 쓰면 탭의 디바운스
저장(`{stem}.zone.json`)이 cwd(저장소 루트)에 사이드카를 남겨, 이후 테스트가
같은 이름을 불러올 때 이전 상태가 복원되는 테스트 간 오염이 생긴다(BUG-070 조사
중 확인). 해당 테스트만 임시 cwd로 격리한다 — `data/` 상대경로를 쓰는 다른
테스트에는 영향 없음."""
import pytest


@pytest.fixture(autouse=True)
def _isolate_zone_sidecar_cwd(request, tmp_path, monkeypatch):
    name = request.module.__name__
    if name.startswith(("test_zone_", "test_github_issue_23")):
        monkeypatch.chdir(tmp_path)
