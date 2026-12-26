import csv
from pathlib import Path

from app.core.cp_sat_solver import solve_cbctt_cpsat
from app.core.local_search import solve_cbctt_sa
from app.core.parser_itc import evaluate_cbctt, parse_ctt_file

DATA_DIR = Path("tests/itc2007")
OUT_CSV = Path("results/so_sanh_sa_cpsat.csv")
TIME_LIMIT = 5  # Đổi thành 10 hoặc 30 nếu muốn chạy kỹ hơn

OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
files = sorted(DATA_DIR.glob("comp*.ctt"))

print(f"Tìm thấy {len(files)} bộ .ctt, chạy mỗi lượt {TIME_LIMIT}s...")

with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as f:
    writer = csv.writer(f)
    writer.writerow([
        "file", "so_mon", "so_phong", "thuat_toan",
        "trang_thai", "vi_pham_cung", "diem_mem",
        "tg_nghiem_dau_s", "tong_tg_s",
    ])

    for path in files:
        inst = parse_ctt_file(path)

        for name, solver in [("SA", solve_cbctt_sa), ("CP-SAT", solve_cbctt_cpsat)]:
            schedule, info = solver(inst, time_limit_seconds=TIME_LIMIT, random_seed=42)

            if schedule is not None:
                ev = evaluate_cbctt(inst, schedule)
                hard = ev["hard_violations"]
                soft = ev["total_soft_penalty"]
            else:
                hard, soft = "-", "-"

            ff = info.get("first_feasible_s", "-")
            if ff == -1.0:
                ff = "-"

            writer.writerow([
                path.name,
                len(inst.courses),
                len(inst.rooms),
                name,
                info.get("status", "UNKNOWN"),
                hard,
                soft,
                ff,
                info.get("wall_time_s", "-"),
            ])
            f.flush()
            print(f"{path.name:10s} | {name:6s} | hard={hard} | soft={soft} | ff={ff}s")

print(f"\nXong! Mở file bằng Excel: {OUT_CSV}")