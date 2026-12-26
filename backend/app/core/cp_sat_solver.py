import time
from typing import Dict, List, Optional, Tuple

from ortools.sat.python import cp_model

from app.core.parser_itc import CBCTTInstance, CBCTTSchedule


class _FirstSolutionTimer(cp_model.CpSolverSolutionCallback):
    def __init__(self, start_time: float):
        super().__init__()
        self._start_time = start_time
        self.first_feasible_time: Optional[float] = None
        self.solutions_found = 0

    def on_solution_callback(self) -> None:
        self.solutions_found += 1
        if self.first_feasible_time is None:
            self.first_feasible_time = time.perf_counter() - self._start_time


def solve_cbctt_cpsat(
    inst: CBCTTInstance,
    time_limit_seconds: float = 60.0,
    num_workers: int = 4,
    random_seed: int = 42,
) -> Tuple[Optional[CBCTTSchedule], Dict]:
    """Giai CB-CTT bang OR-Tools CP-SAT voi bien x[c, p, r] in {0, 1}."""
    model = cp_model.CpModel()
    all_periods = list(range(inst.total_periods))
    room_ids = list(inst.rooms.keys())

    # Tap ca kha dung cho tung mon (loai tru Unavailability)
    available_periods: Dict[str, List[int]] = {}
    for cid in inst.courses:
        avail = []
        for p in all_periods:
            d, dp = inst.period_to_day_slot(p)
            if (cid, d, dp) not in inst.unavailability:
                avail.append(p)
        available_periods[cid] = avail

    # Kiem tra nhanh dieu kien can: so ca kha dung >= so buoi cua mon
    for cid, c in inst.courses.items():
        if len(available_periods[cid]) < c.num_lectures:
            return None, {
                "status": "INFEASIBLE",
                "reason": f"Mon {cid} can {c.num_lectures} buoi nhung chi con {len(available_periods[cid])} ca.",
            }

    # Bien quyet dinh x[c, p, r] va bien phu lecture_at[c, p]
    x: Dict[Tuple[str, int, str], cp_model.IntVar] = {}
    lecture_at: Dict[Tuple[str, int], cp_model.IntVar] = {}

    for cid in inst.courses:
        for p in available_periods[cid]:
            la = model.new_bool_var(f"la_{cid}_{p}")
            lecture_at[(cid, p)] = la
            r_vars = []
            for rid in room_ids:
                var = model.new_bool_var(f"x_{cid}_{p}_{rid}")
                x[(cid, p, rid)] = var
                r_vars.append(var)
            model.add(sum(r_vars) == la)

    # H1: Du so buoi cho moi mon, moi ca toi da 1 buoi cung mon
    for cid, c in inst.courses.items():
        model.add(
            sum(lecture_at[(cid, p)] for p in available_periods[cid]) == c.num_lectures
        )

    # H2: Khong trung phong trong cung 1 ca
    for p in all_periods:
        for rid in room_ids:
            terms = [x[(cid, p, rid)] for cid in inst.courses if (cid, p, rid) in x]
            if len(terms) > 1:
                model.add(sum(terms) <= 1)

    # H3a: Khong trung giang vien trong cung 1 ca
    teacher_courses: Dict[str, List[str]] = {}
    for cid, c in inst.courses.items():
        teacher_courses.setdefault(c.teacher, []).append(cid)

    for teacher, c_list in teacher_courses.items():
        if len(c_list) < 2:
            continue
        for p in all_periods:
            terms = [lecture_at[(cid, p)] for cid in c_list if (cid, p) in lecture_at]
            if len(terms) > 1:
                model.add(sum(terms) <= 1)

    # H3b: Khong trung chuong trinh dao tao trong cung 1 ca
    for qid, c_list in inst.curricula.items():
        if len(c_list) < 2:
            continue
        for p in all_periods:
            terms = [lecture_at[(cid, p)] for cid in c_list if (cid, p) in lecture_at]
            if len(terms) > 1:
                model.add(sum(terms) <= 1)

    # === HAM MUC TIEU RANG BUOC MEM ===
    penalty_terms: List = []

    # S1: RoomCapacity (trong so 1)
    for (cid, p, rid), var in x.items():
        overflow = inst.courses[cid].num_students - inst.rooms[rid].capacity
        if overflow > 0:
            penalty_terms.append(overflow * var)

    # S2: MinWorkingDays (trong so 5)
    for cid, c in inst.courses.items():
        if c.min_working_days <= 0 or c.num_lectures <= 0:
            continue
        used_days = []
        for d in range(inst.days):
            day_vars = [
                lecture_at[(cid, inst.period_index(d, dp))]
                for dp in range(inst.periods_per_day)
                if (cid, inst.period_index(d, dp)) in lecture_at
            ]
            if day_vars:
                ud = model.new_bool_var(f"ud_{cid}_{d}")
                model.add(ud <= sum(day_vars))
                used_days.append(ud)
        shortfall = model.new_int_var(0, c.min_working_days, f"mwd_{cid}")
        model.add(shortfall >= c.min_working_days - sum(used_days))
        penalty_terms.append(5 * shortfall)

    # S3: CurriculumCompactness (trong so 2)
    for qid, c_list in inst.curricula.items():
        q_at: Dict[Tuple[int, int], cp_model.IntVar] = {}
        for d in range(inst.days):
            for dp in range(inst.periods_per_day):
                p = inst.period_index(d, dp)
                terms = [
                    lecture_at[(cid, p)] for cid in c_list if (cid, p) in lecture_at
                ]
                if not terms:
                    continue
                if len(terms) == 1:
                    q_at[(d, dp)] = terms[0]
                else:
                    v = model.new_bool_var(f"q_{qid}_{d}_{dp}")
                    model.add(sum(terms) == v)
                    q_at[(d, dp)] = v

        for (d, dp), cur_var in q_at.items():
            adj_terms = []
            if (d, dp - 1) in q_at:
                adj_terms.append(q_at[(d, dp - 1)])
            if (d, dp + 1) in q_at:
                adj_terms.append(q_at[(d, dp + 1)])
            iso = model.new_bool_var(f"iso_{qid}_{d}_{dp}")
            if adj_terms:
                model.add(cur_var - sum(adj_terms) <= iso)
            else:
                model.add(cur_var <= iso)
            penalty_terms.append(2 * iso)

    # S4: RoomStability (trong so 1)
    for cid, c in inst.courses.items():
        if c.num_lectures <= 1:
            continue
        used_rooms = []
        for rid in room_ids:
            rvars = [
                x[(cid, p, rid)]
                for p in available_periods[cid]
                if (cid, p, rid) in x
            ]
            if rvars:
                ur = model.new_bool_var(f"ur_{cid}_{rid}")
                for rv in rvars:
                    model.add(rv <= ur)
                used_rooms.append(ur)
        extra_rooms = model.new_int_var(0, max(0, len(used_rooms) - 1), f"rs_{cid}")
        model.add(extra_rooms >= sum(used_rooms) - 1)
        penalty_terms.append(extra_rooms)

    model.minimize(sum(penalty_terms) if penalty_terms else 0)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(time_limit_seconds)
    solver.parameters.num_search_workers = num_workers
    solver.parameters.random_seed = random_seed

    start = time.perf_counter()
    cb = _FirstSolutionTimer(start)
    status = solver.solve(model, cb)

    found = status in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    info = {
        "status": solver.status_name(status),
        "wall_time_s": round(solver.wall_time, 3),
        "first_feasible_s": round(
            cb.first_feasible_time
            if cb.first_feasible_time is not None
            else (solver.wall_time if found else -1.0),
            3,
        ),
        "solutions_found": cb.solutions_found,
        "UB": int(round(solver.objective_value)) if found else None,
        "LB": round(solver.best_objective_bound, 2),
    }

    if not found:
        return None, info

    schedule: CBCTTSchedule = {cid: [] for cid in inst.courses}
    for (cid, p, rid), var in x.items():
        if solver.value(var) == 1:
            d, dp = inst.period_to_day_slot(p)
            schedule[cid].append((d, dp, rid))
    for cid in schedule:
        schedule[cid].sort()

    return schedule, info