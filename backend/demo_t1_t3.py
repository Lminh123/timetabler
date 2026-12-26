from app.core.data_model import CourseClass, ProblemInstance, Room, Timeslot
from app.core.search_space import analyze_search_space
from app.core.backtracking import solve_backtracking, verify_schedule
from app.core.coloring import dsatur, find_large_clique, verify_coloring, welsh_powell


def build_sample_instance() -> ProblemInstance:
    timeslots = {
        "T2_S1": Timeslot("T2_S1", day=0, period=0),
        "T2_S2": Timeslot("T2_S2", day=0, period=1),
        "T3_S1": Timeslot("T3_S1", day=1, period=0),
        "T3_S2": Timeslot("T3_S2", day=1, period=1),
    }
    rooms = {
        "R101": Room("R101", capacity=30),
        "R102": Room("R102", capacity=50),
        "R201": Room("R201", capacity=80),
    }
    classes = {
        "C01": CourseClass("C01", "GV1", 65, {"K25A"}, unavailable_slots={"T2_S1"}),
        "C02": CourseClass("C02", "GV1", 40, {"K25B"}),
        "C03": CourseClass("C03", "GV2", 45, {"K25A"}),
        "C04": CourseClass("C04", "GV2", 28, {"K25C"}),
        "C05": CourseClass("C05", "GV3", 75, {"K25A"}),
        "C06": CourseClass("C06", "GV3", 35, {"K25B"}),
        "C07": CourseClass("C07", "GV4", 25, {"K25B"}),
        "C08": CourseClass("C08", "GV4", 50, {"K25C"}),
    }
    return ProblemInstance(classes=classes, rooms=rooms, timeslots=timeslots)


if __name__ == "__main__":
    inst = build_sample_instance()

    print("=== T1: PHAN TICH KHONG GIAN TIM KIEM ===")
    for k, v in analyze_search_space(inst).items():
        print(f"  {k}: {v}")

    print("\n=== T2: QUAY LUI (MRV + BAC + FORWARD CHECKING) ===")
    sol, stats = solve_backtracking(inst)
    print("  Thong ke:", stats)
    if sol:
        errors = verify_schedule(inst, sol)
        print("  Hop le:", len(errors) == 0, "| Loi:", errors)
        for cid in sorted(sol):
            sid, rid = sol[cid]
            cls = inst.classes[cid]
            print(
                f"  {cid} ({cls.lecturer_id}, si so {cls.size}, "
                f"{sorted(cls.student_groups)}) -> {sid}, {rid}"
            )
    else:
        print("  Khong tim thay nghiem.")

    print("\n=== T3: TO MAU DO THI & CLIQUE ===")
    adj = inst.build_conflict_graph()
    delta = max(len(nbrs) for nbrs in adj.values())
    clique = find_large_clique(adj)
    wp = welsh_powell(adj)
    ds = dsatur(adj)
    wp_k = len(set(wp.values()))
    ds_k = len(set(ds.values()))

    print(f"  Can duoi clique omega >= {len(clique)}: {clique}")
    print(f"  Can tren Delta + 1 = {delta + 1}")
    print(f"  Welsh-Powell: {wp_k} ca | Hop le: {verify_coloring(adj, wp)} | {wp}")
    print(f"  DSATUR:       {ds_k} ca | Hop le: {verify_coloring(adj, ds)} | {ds}")
    if min(wp_k, ds_k) == len(clique):
        print(f"  => Chung nhan toi uu: chi(G) = {len(clique)} ca!")