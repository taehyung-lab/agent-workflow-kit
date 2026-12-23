"""개별 판정과 보고서가 같은 과제 원문으로 채점 누락을 확인한다."""
import re


def check(rubric, scores):
    keys = re.findall(r"^([A-Z]+[0-9]+)\.", rubric, re.M)
    if not keys or len(keys) != len(set(keys)):
        raise ValueError("과제 판정 번호가 없거나 겹칩니다")
    if not isinstance(scores, dict):
        raise ValueError("채점 형식 오류")
    invalid = [k for k in keys if not isinstance(scores.get(k), dict) or type(scores[k].get("ok")) is not bool]
    if invalid or set(scores) != set(keys):
        raise ValueError(f"판정 누락·형식 오류 {invalid}, 초과 {sorted(set(scores) - set(keys))}")
    return keys
