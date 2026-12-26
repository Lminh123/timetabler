import sys
from pathlib import Path

from app.core.cp_sat_solver import solve_cbctt_cpsat
from app.core.parser_itc import evaluate_cbctt, parse_ctt_file

SAMPLE_CTT = """Name: sample_mini
Courses: 4
Rooms: 2
Days: 3
Periods_per_day: 3
Curricula: 2
Constraints: 2

COURSES:
c01 gv1 3 2 45
c02 gv1 2 2 30
c03 gv2 3 2 55
c04 gv3 2 2 25

ROOMS:
rA 50
rB 30

CURRICULA:
q1 2 c01 c03
q2 2 c02 c04

UNAVAILABILITY_CONSTRAINTS:
c01 0 0
c03 2 2

END.
"""


def main():
    if len(sys.argv) >= 2:
        ctt_path = Path(sys.argv[1])
        time_limit = float(sys.argv[2]) if len(sys.argv) >= 3 else 60.0
    else:
        ctt_path = Path("tests/sample_mini.ctt")
        ctt_path.parent.mkdir(parents=True, exist_ok=True)
        if not ctt_path.exists():
            ctt_path.write_text(SAMPLE_CTT, encoding="utf-8")
        time_limit = 15.0

    inst = parse_ctt_file(ctt_path)
    print(f"=== DA DOC {inst.name} ===")
    print(
        f"  Mon: {len(inst.courses)} | Phong: {len(inst.rooms)} | "
        f"Ngay x Ca/ngay: {inst.days} x {inst.periods_per_day} = {inst.total_periods} ca | "
        f"CTDT: {len(inst.curricula)} | Ca ban: {len(inst.unavailability)}"
    )

    schedule, info = solve_cbctt_cpsat(inst, time_limit_seconds=time_limit)
    print("\n=== T5 / N2: KET QUA OR-TOOLS CP-SAT ===")
    for k, v in info.items():
        print(f"  {k}: {v}")

    if schedule is not None:
        report = evaluate_cbctt(inst, schedule)
        print("\n=== KIEM TRA DOC LAP (HARD & SOFT) ===")
        for k, v in report.items():
            if k != "hard_errors":
                print(f"  {k}: {v}")
        if report["hard_errors"]:
            print("  Loi cung:", report["hard_errors"][:5])
        if len(inst.courses) <= 10:
            print("\n=== LICH XEP CHI TIET ===")
            for cid in sorted(schedule):
                print(f"  {cid}: {schedule[cid]}")


if __name__ == "__main__":
    main()