"""업종 등록부(config/industries.json) 읽기. 새 대시보드는 그 파일에 한 줄만 추가하면 된다.

python scripts/industries.py        → Actions·PC가 반복 실행할 업종 키(loop=true, config/<key>/companies.json 있는 것)
python scripts/industries.py --all  → 등록된 모든 업종 키
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REG = [e for e in json.loads((ROOT / "config" / "industries.json").read_text("utf-8"))["industries"]
       if e.get("key") and not e["key"].startswith("_")]


def names():
    """업종 키 → 이름(인터넷·게임·엔터)."""
    return {e["key"]: e["name"] for e in REG}


def short_names():
    """업종 키 → 짧은 이름(인터넷·게임). 없으면 이름."""
    return {e["key"]: e.get("short") or e["name"] for e in REG}


def fx_sens():
    return {e["key"]: e.get("fx", 0) for e in REG}


def oil_sens():
    return {e["key"]: e["oil"] for e in REG if e.get("oil")}


def built(key):
    return (ROOT / "config" / key / "companies.json").exists() or key == "cosmetics"


def loop_keys():
    """반복 실행 업종(자동차 이후 공용 루프): 설정이 있는 것만."""
    return [e["key"] for e in REG if e.get("loop") and built(e["key"])]


def all_keys(only_built=True):
    return [e["key"] for e in REG if not only_built or built(e["key"])]


if __name__ == "__main__":
    print(" ".join(all_keys() if "--all" in sys.argv else loop_keys()))
