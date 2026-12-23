"""複審 R4 的紅燈測試。期望值皆由複審報告與官方單價手算，不取自程式輸出。"""
import re

from conftest import ROOT


# ---------- R4：README 容器埠需與 Dockerfile 一致 ----------

def test_r4_readme_docker_port_matches_dockerfile():
    docker = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    exposed = re.search(r"^EXPOSE\s+(\d+)", docker, re.MULTILINE).group(1)
    serve_port = re.search(r'"--port",\s*"(\d+)"', docker).group(1)
    assert exposed == serve_port
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    maps = re.findall(r"docker run[^`]*?-p\s+(?:[\d.]+:)?(\d+):(\d+)", readme, re.DOTALL)
    assert maps, "README 必須有 docker run -p 對應"
    assert all(container == serve_port for _, container in maps)
    assert "127.0.0.1:8766:" in readme
