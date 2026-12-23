"""과제 폴더의 CHECKS 를 끝난 프로젝트에 실행한다: python3 -I oracle.py <과제> <프로젝트>"""
import json, runpy, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

task, project = sys.argv[1], sys.argv[2]
path = Path(__file__).resolve().parent / "tasks" / task / "oracle.py"
sys.argv = [str(path), project]


def judge(row):
    name, kind, check = row
    try:
        passed = bool(check())
    except Exception:  # 명령이 없거나 출력이 깨지면 그 항목은 실패다
        passed = False
    return {"name": name, "kind": kind, "passed": passed}


# 항목마다 자기 자료 파일을 쓰므로 함께 돌려도 서로 영향을 주지 않는다.
with ThreadPoolExecutor(4) as pool:
    print(json.dumps(list(pool.map(judge, runpy.run_path(str(path))["CHECKS"])), ensure_ascii=False))
