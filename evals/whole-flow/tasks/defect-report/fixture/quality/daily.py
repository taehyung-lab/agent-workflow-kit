"""하루치 작업일보를 만든다."""
import sys

from quality.records import DATA_DIR, defect_codes, load_month


def daily_report(day, data_dir=DATA_DIR):
    counted = defect_codes(data_dir)
    lines = {}
    for row in load_month(day[:7], data_dir):
        if row["날짜"] != day or row["구분"] == "시험":
            continue
        total = lines.setdefault(row["라인"], {"생산": 0, "불량": 0})
        total["생산"] += row["생산"]
        if row["분류"] in counted:
            total["불량"] += row["불량"]
    return dict(sorted(lines.items()))


if __name__ == "__main__":
    for line, total in daily_report(sys.argv[1]).items():
        print(f"{line}라인 생산 {total['생산']} 불량 {total['불량']}")
