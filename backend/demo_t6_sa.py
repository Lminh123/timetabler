import sys
from pathlib import Path

from app.core.local_search import solve_cbctt_sa
from app.core.parser_itc import evaluate_cbctt, parse_ctt_file


def main():
    ctt_path = Path(sys.argv[1]) if len(sys.argv) >= 2 else Path("tests/itc2007/comp01.ctt")
    time_limit = float(sys.argv[2]) if len(sys.argv) >= 3 else 30.0
    seed = int(sys.argv[3]) if len(sys.argv) >= 4 else 42

    inst = parse_ctt_file(ctt_path)
    print(f"=== DA DOC {inst.name} ===")
    print(
        f"  Mon: {len(inst.courses)} | Phong: {len(inst.rooms)} | "
        f"Ca: {inst.days} x {inst.periods_per_day} = {inst.total_periods} | "
        f"CTDT: {len(inst.curricula)} | Ca ban: {len(inst.unavailability)}"
    )

    schedule, info = solve_cbctt_sa(
        inst,
        time_limit_seconds=time_limit,
        random_seed=seed,
        verify_delta_first_n=200,
    )
    print("\n=== T6: SIMULATED ANNEALING (KEMPE CHAIN + DOI PHONG) ===")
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


if __name__ == "__main__":
    main()