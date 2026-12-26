from collections import deque
import math
import random
import time
from typing import Dict, List, Optional, Set, Tuple

from app.core.parser_itc import CBCTTInstance, CBCTTSchedule, evaluate_cbctt


class CBCTTState:
    """Trang thai kha thi cua CB-CTT ho tro cap nhat delta penalty cuc bo."""

    def __init__(
        self,
        inst: CBCTTInstance,
        event_p: List[int],
        event_r: List[int],
    ):
        self.inst = inst
        self.days = inst.days
        self.periods_per_day = inst.periods_per_day
        self.total_periods = inst.total_periods

        self.course_ids = list(inst.courses.keys())
        self.num_courses = len(self.course_ids)
        self.course_idx = {cid: i for i, cid in enumerate(self.course_ids)}

        self.room_ids = list(inst.rooms.keys())
        self.num_rooms = len(self.room_ids)
        self.room_caps = [inst.rooms[r].capacity for r in self.room_ids]

        self.course_students = [
            inst.courses[cid].num_students for cid in self.course_ids
        ]
        self.course_min_days = [
            inst.courses[cid].min_working_days for cid in self.course_ids
        ]
        self.overflow = [
            [max(0, self.course_students[c] - cap) for cap in self.room_caps]
            for c in range(self.num_courses)
        ]

        teacher_ids = list(
            dict.fromkeys(inst.courses[cid].teacher for cid in self.course_ids)
        )
        t_idx = {t: i for i, t in enumerate(teacher_ids)}
        self.course_teacher = [
            t_idx[inst.courses[cid].teacher] for cid in self.course_ids
        ]

        self.num_curricula = len(inst.curricula)
        self.course_curricula: List[List[int]] = [
            [] for _ in range(self.num_courses)
        ]
        for q, members in enumerate(inst.curricula.values()):
            for cid in members:
                if cid in self.course_idx:
                    self.course_curricula[self.course_idx[cid]].append(q)

        self.course_unavailable: List[Set[int]] = [
            set() for _ in range(self.num_courses)
        ]
        for cid, d, dp in inst.unavailability:
            if cid in self.course_idx and 0 <= d < self.days and 0 <= dp < self.periods_per_day:
                self.course_unavailable[self.course_idx[cid]].add(
                    d * self.periods_per_day + dp
                )
        self.course_available: List[List[int]] = [
            [p for p in range(self.total_periods) if p not in self.course_unavailable[c]]
            for c in range(self.num_courses)
        ]

        # Do thi xung dot o muc mon hoc (chua ca chinh no vi cung mon khong trung ca)
        self.course_conflict_adj: List[Set[int]] = [
            {c} for c in range(self.num_courses)
        ]
        for c1 in range(self.num_courses):
            q1 = set(self.course_curricula[c1])
            for c2 in range(c1 + 1, self.num_courses):
                if (
                    self.course_teacher[c1] == self.course_teacher[c2]
                    or bool(q1 & set(self.course_curricula[c2]))
                ):
                    self.course_conflict_adj[c1].add(c2)
                    self.course_conflict_adj[c2].add(c1)

        self.event_course: List[int] = []
        for c, cid in enumerate(self.course_ids):
            for _ in range(inst.courses[cid].num_lectures):
                self.event_course.append(c)
        self.num_events = len(self.event_course)

        self.event_p = event_p[:]
        self.event_r = event_r[:]

        # Cau truc tra cuu nhanh & bo dem rang buoc mem
        self.period_lectures: List[Set[int]] = [
            set() for _ in range(self.total_periods)
        ]
        self.period_room_event: List[List[int]] = [
            [-1] * self.num_rooms for _ in range(self.total_periods)
        ]
        self.course_day_count: List[List[int]] = [
            [0] * self.days for _ in range(self.num_courses)
        ]
        self.course_days_used: List[int] = [0] * self.num_courses
        self.course_room_count: List[List[int]] = [
            [0] * self.num_rooms for _ in range(self.num_courses)
        ]
        self.course_rooms_used: List[int] = [0] * self.num_courses
        self.curr_day_slot_occ: List[List[List[int]]] = [
            [[0] * self.periods_per_day for _ in range(self.days)]
            for _ in range(self.num_curricula)
        ]

        for e in range(self.num_events):
            c = self.event_course[e]
            p = self.event_p[e]
            r = self.event_r[e]
            d, dp = divmod(p, self.periods_per_day)

            self.period_lectures[p].add(e)
            self.period_room_event[p][r] = e

            if self.course_day_count[c][d] == 0:
                self.course_days_used[c] += 1
            self.course_day_count[c][d] += 1

            if self.course_room_count[c][r] == 0:
                self.course_rooms_used[c] += 1
            self.course_room_count[c][r] += 1

            for q in self.course_curricula[c]:
                self.curr_day_slot_occ[q][d][dp] += 1

        self.soft_penalty = self.compute_full_soft_penalty()

    def _is_isolated(self, q: int, d: int, dp: int) -> int:
        row = self.curr_day_slot_occ[q][d]
        if row[dp] == 0:
            return 0
        left = row[dp - 1] if dp > 0 else 0
        right = row[dp + 1] if dp + 1 < self.periods_per_day else 0
        return 2 if (left == 0 and right == 0) else 0

    def compute_full_soft_penalty(self) -> int:
        p_cap = sum(
            self.overflow[self.event_course[e]][self.event_r[e]]
            for e in range(self.num_events)
        )
        p_mwd = sum(
            5 * max(0, self.course_min_days[c] - self.course_days_used[c])
            for c in range(self.num_courses)
        )
        p_rs = sum(
            max(0, self.course_rooms_used[c] - 1)
            for c in range(self.num_courses)
        )
        p_cc = 0
        for q in range(self.num_curricula):
            for d in range(self.days):
                for dp in range(self.periods_per_day):
                    p_cc += self._is_isolated(q, d, dp)
        return p_cap + p_mwd + p_rs + p_cc

    def _apply_raw(self, changes: List[Tuple[int, int, int]]) -> None:
        """Cap nhat 2 pha (go tat ca -> chen tat ca) de tranh ghi de khi swap."""
        for e, _, _ in changes:
            c = self.event_course[e]
            old_p = self.event_p[e]
            old_r = self.event_r[e]
            d1, dp1 = divmod(old_p, self.periods_per_day)

            self.period_lectures[old_p].remove(e)
            self.period_room_event[old_p][old_r] = -1

            self.course_day_count[c][d1] -= 1
            if self.course_day_count[c][d1] == 0:
                self.course_days_used[c] -= 1

            self.course_room_count[c][old_r] -= 1
            if self.course_room_count[c][old_r] == 0:
                self.course_rooms_used[c] -= 1

            for q in self.course_curricula[c]:
                self.curr_day_slot_occ[q][d1][dp1] -= 1

        for e, new_p, new_r in changes:
            c = self.event_course[e]
            d2, dp2 = divmod(new_p, self.periods_per_day)

            self.event_p[e] = new_p
            self.event_r[e] = new_r
            self.period_lectures[new_p].add(e)
            self.period_room_event[new_p][new_r] = e

            if self.course_day_count[c][d2] == 0:
                self.course_days_used[c] += 1
            self.course_day_count[c][d2] += 1

            if self.course_room_count[c][new_r] == 0:
                self.course_rooms_used[c] += 1
            self.course_room_count[c][new_r] += 1

            for q in self.course_curricula[c]:
                self.curr_day_slot_occ[q][d2][dp2] += 1

    def apply_and_delta(
        self,
        changes: List[Tuple[int, int, int]],
        periods_changed: bool,
    ) -> Tuple[int, List[Tuple[int, int, int]]]:
        """Ap dung bien doi va tinh chinh xac delta penalty chi tren phan bi anh huong."""
        rollback: List[Tuple[int, int, int]] = []
        affected_courses: Set[int] = set()
        affected_curr_slots: Set[Tuple[int, int, int]] = set()
        delta_cap = 0

        for e, new_p, new_r in changes:
            c = self.event_course[e]
            old_p = self.event_p[e]
            old_r = self.event_r[e]
            rollback.append((e, old_p, old_r))
            affected_courses.add(c)
            delta_cap += self.overflow[c][new_r] - self.overflow[c][old_r]

            if periods_changed and old_p != new_p:
                for p in (old_p, new_p):
                    d, dp = divmod(p, self.periods_per_day)
                    for q in self.course_curricula[c]:
                        affected_curr_slots.add((q, d, dp))
                        if dp > 0:
                            affected_curr_slots.add((q, d, dp - 1))
                        if dp + 1 < self.periods_per_day:
                            affected_curr_slots.add((q, d, dp + 1))

        old_rs = sum(max(0, self.course_rooms_used[c] - 1) for c in affected_courses)
        if periods_changed:
            old_mwd = sum(
                5 * max(0, self.course_min_days[c] - self.course_days_used[c])
                for c in affected_courses
            )
            old_cc = sum(
                self._is_isolated(q, d, dp) for (q, d, dp) in affected_curr_slots
            )
        else:
            old_mwd = 0
            old_cc = 0

        self._apply_raw(changes)

        new_rs = sum(max(0, self.course_rooms_used[c] - 1) for c in affected_courses)
        if periods_changed:
            new_mwd = sum(
                5 * max(0, self.course_min_days[c] - self.course_days_used[c])
                for c in affected_courses
            )
            new_cc = sum(
                self._is_isolated(q, d, dp) for (q, d, dp) in affected_curr_slots
            )
        else:
            new_mwd = 0
            new_cc = 0

        delta = delta_cap + (new_rs - old_rs) + (new_mwd - old_mwd) + (new_cc - old_cc)
        self.soft_penalty += delta
        return delta, rollback

    def rollback_move(
        self, rollback: List[Tuple[int, int, int]], delta: int
    ) -> None:
        self._apply_raw(rollback)
        self.soft_penalty -= delta

    def propose_room_move(
        self, rng: random.Random
    ) -> Optional[List[Tuple[int, int, int]]]:
        """Doi sang phong trong hoac hoan doi phong voi 1 lop khac cung ca."""
        if self.num_rooms < 2 or self.num_events == 0:
            return None
        e = rng.randrange(self.num_events)
        p = self.event_p[e]
        old_r = self.event_r[e]
        new_r = rng.randrange(self.num_rooms - 1)
        if new_r >= old_r:
            new_r += 1

        other = self.period_room_event[p][new_r]
        if other == -1:
            return [(e, p, new_r)]
        return [(e, p, new_r), (other, p, old_r)]

    def _assign_rooms_for_group(
        self, moving: List[int], free_rooms: Set[int]
    ) -> List[Tuple[int, int]]:
        assigned: List[Tuple[int, int]] = []
        waiting: List[int] = []

        # Uu tien giu phong cu neu phong do dang trong tai ca dich (bao toan RoomStability)
        for u in moving:
            old_r = self.event_r[u]
            if old_r in free_rooms:
                assigned.append((u, old_r))
                free_rooms.remove(old_r)
            else:
                waiting.append(u)

        waiting.sort(key=lambda u: -self.course_students[self.event_course[u]])
        for u in waiting:
            c = self.event_course[u]
            best_r = min(
                free_rooms,
                key=lambda r: (
                    self.overflow[c][r],
                    0 if self.course_room_count[c][r] > 0 else 1,
                    self.room_caps[r],
                ),
            )
            assigned.append((u, best_r))
            free_rooms.remove(best_r)

        return assigned

    def propose_kempe_chain(
        self, rng: random.Random
    ) -> Optional[List[Tuple[int, int, int]]]:
        """Xay dung chuoi Kempe giua 2 ca p1, p2 (bao toan moi rang buoc cung)."""
        if self.num_events == 0 or self.total_periods < 2:
            return None
        seed_e = rng.randrange(self.num_events)
        seed_c = self.event_course[seed_e]
        p1 = self.event_p[seed_e]
        avail = self.course_available[seed_c]
        if len(avail) < 2:
            return None
        p2 = avail[rng.randrange(len(avail))]
        while p2 == p1:
            p2 = avail[rng.randrange(len(avail))]

        chain: Set[int] = {seed_e}
        queue = deque([seed_e])
        while queue:
            u = queue.popleft()
            u_c = self.event_course[u]
            target_p = p2 if self.event_p[u] == p1 else p1
            if target_p in self.course_unavailable[u_c]:
                return None

            u_conflicts = self.course_conflict_adj[u_c]
            for v in self.period_lectures[target_p]:
                if v not in chain and self.event_course[v] in u_conflicts:
                    chain.add(v)
                    queue.append(v)

        c1 = [u for u in chain if self.event_p[u] == p1]
        c2 = [v for v in chain if self.event_p[v] == p2]

        new_cnt_p1 = len(self.period_lectures[p1]) - len(c1) + len(c2)
        new_cnt_p2 = len(self.period_lectures[p2]) - len(c2) + len(c1)
        if new_cnt_p1 > self.num_rooms or new_cnt_p2 > self.num_rooms:
            return None

        occupied_stay_p1 = {
            self.event_r[s] for s in self.period_lectures[p1] if s not in chain
        }
        occupied_stay_p2 = {
            self.event_r[s] for s in self.period_lectures[p2] if s not in chain
        }
        free_p1 = set(range(self.num_rooms)) - occupied_stay_p1
        free_p2 = set(range(self.num_rooms)) - occupied_stay_p2

        changes: List[Tuple[int, int, int]] = []
        for u, r_new in self._assign_rooms_for_group(c1, free_p2):
            changes.append((u, p2, r_new))
        for v, r_new in self._assign_rooms_for_group(c2, free_p1):
            changes.append((v, p1, r_new))
        return changes

    def build_schedule(
        self, ev_p: Optional[List[int]] = None, ev_r: Optional[List[int]] = None
    ) -> CBCTTSchedule:
        p_arr = self.event_p if ev_p is None else ev_p
        r_arr = self.event_r if ev_r is None else ev_r
        schedule: CBCTTSchedule = {cid: [] for cid in self.course_ids}
        for e in range(self.num_events):
            cid = self.course_ids[self.event_course[e]]
            d, dp = divmod(p_arr[e], self.periods_per_day)
            rid = self.room_ids[r_arr[e]]
            schedule[cid].append((d, dp, rid))
        for cid in schedule:
            schedule[cid].sort()
        return schedule


def _find_initial_feasible(
    inst: CBCTTInstance, deadline: float, rng: random.Random
) -> Optional[Tuple[List[int], List[int], int]]:
    """Pha 1: Tim nghiem 0 vi pham cung bang greedy + Tabu search tren tap ca."""
    course_ids = list(inst.courses.keys())
    num_courses = len(course_ids)
    course_idx = {cid: i for i, cid in enumerate(course_ids)}
    room_ids = list(inst.rooms.keys())
    num_rooms = len(room_ids)
    room_caps = [inst.rooms[r].capacity for r in room_ids]
    total_periods = inst.total_periods

    if num_rooms == 0:
        return None

    course_students = [inst.courses[cid].num_students for cid in course_ids]
    teacher_ids = list(
        dict.fromkeys(inst.courses[cid].teacher for cid in course_ids)
    )
    t_idx = {t: i for i, t in enumerate(teacher_ids)}
    num_teachers = len(teacher_ids)
    course_teacher = [t_idx[inst.courses[cid].teacher] for cid in course_ids]

    num_curricula = len(inst.curricula)
    course_curricula: List[List[int]] = [[] for _ in range(num_courses)]
    for q, members in enumerate(inst.curricula.values()):
        for cid in members:
            if cid in course_idx:
                course_curricula[course_idx[cid]].append(q)

    unavailable: List[Set[int]] = [set() for _ in range(num_courses)]
    for cid, d, dp in inst.unavailability:
        if cid in course_idx and 0 <= d < inst.days and 0 <= dp < inst.periods_per_day:
            unavailable[course_idx[cid]].add(d * inst.periods_per_day + dp)

    course_available: List[List[int]] = [
        [p for p in range(total_periods) if p not in unavailable[c]]
        for c in range(num_courses)
    ]
    for c, cid in enumerate(course_ids):
        if len(course_available[c]) < inst.courses[cid].num_lectures:
            return None

    event_course: List[int] = []
    for c, cid in enumerate(course_ids):
        for _ in range(inst.courses[cid].num_lectures):
            event_course.append(c)
    num_events = len(event_course)
    if num_events == 0:
        return [], [], 0

    restarts = 0
    while time.perf_counter() < deadline:
        restarts += 1
        ev_p = [-1] * num_events
        course_occ = [[0] * total_periods for _ in range(num_courses)]
        teacher_occ = [[0] * total_periods for _ in range(num_teachers)]
        curr_occ = [[0] * total_periods for _ in range(num_curricula)]
        period_cnt = [0] * total_periods

        # Sap xep lop kho nhat len truoc (it ca kha dung, nhieu CTDT) + xao tron nhe
        order = list(range(num_events))
        rng.shuffle(order)
        order.sort(
            key=lambda e: (
                len(course_available[event_course[e]]),
                -len(course_curricula[event_course[e]]),
            )
        )

        # Khoi tao tham lam
        for e in order:
            c = event_course[e]
            t = course_teacher[c]
            qs = course_curricula[c]
            best_inc = 10**9
            best_cands: List[int] = []
            for p in course_available[c]:
                inc = (
                    (1 if course_occ[c][p] >= 1 else 0)
                    + (1 if teacher_occ[t][p] >= 1 else 0)
                    + sum(1 for q in qs if curr_occ[q][p] >= 1)
                    + (1 if period_cnt[p] >= num_rooms else 0)
                )
                if inc < best_inc:
                    best_inc = inc
                    best_cands = [p]
                elif inc == best_inc:
                    best_cands.append(p)
            chosen_p = rng.choice(best_cands)
            ev_p[e] = chosen_p
            course_occ[c][chosen_p] += 1
            teacher_occ[t][chosen_p] += 1
            for q in qs:
                curr_occ[q][chosen_p] += 1
            period_cnt[chosen_p] += 1

        def total_hard() -> int:
            return (
                sum(max(0, x - 1) for row in course_occ for x in row)
                + sum(max(0, x - 1) for row in teacher_occ for x in row)
                + sum(max(0, x - 1) for row in curr_occ for x in row)
                + sum(max(0, x - num_rooms) for x in period_cnt)
            )

        hard = total_hard()
        best_hard = hard
        tabu: Dict[Tuple[int, int], int] = {}
        no_improve = 0
        it = 0

        while hard > 0 and no_improve < 3000 and time.perf_counter() < deadline:
            it += 1
            conflicting = [
                e
                for e in range(num_events)
                if (
                    period_cnt[ev_p[e]] > num_rooms
                    or course_occ[event_course[e]][ev_p[e]] > 1
                    or teacher_occ[course_teacher[event_course[e]]][ev_p[e]] > 1
                    or any(
                        curr_occ[q][ev_p[e]] > 1
                        for q in course_curricula[event_course[e]]
                    )
                )
            ]
            e = rng.choice(conflicting)
            c = event_course[e]
            t = course_teacher[c]
            qs = course_curricula[c]
            p1 = ev_p[e]

            dec = (
                (1 if course_occ[c][p1] >= 2 else 0)
                + (1 if teacher_occ[t][p1] >= 2 else 0)
                + sum(1 for q in qs if curr_occ[q][p1] >= 2)
                + (1 if period_cnt[p1] > num_rooms else 0)
            )

            best_non_tabu_delta = 10**9
            best_non_tabu_ps: List[int] = []
            best_any_delta = 10**9
            best_any_ps: List[int] = []

            for p2 in course_available[c]:
                if p2 == p1:
                    continue
                inc = (
                    (1 if course_occ[c][p2] >= 1 else 0)
                    + (1 if teacher_occ[t][p2] >= 1 else 0)
                    + sum(1 for q in qs if curr_occ[q][p2] >= 1)
                    + (1 if period_cnt[p2] >= num_rooms else 0)
                )
                delta = inc - dec
                if delta < best_any_delta:
                    best_any_delta = delta
                    best_any_ps = [p2]
                elif delta == best_any_delta:
                    best_any_ps.append(p2)

                is_tabu = tabu.get((e, p2), -1) > it and (hard + delta >= best_hard)
                if not is_tabu:
                    if delta < best_non_tabu_delta:
                        best_non_tabu_delta = delta
                        best_non_tabu_ps = [p2]
                    elif delta == best_non_tabu_delta:
                        best_non_tabu_ps.append(p2)

            if not best_any_ps:
                continue
            if best_non_tabu_ps:
                chosen_p2 = rng.choice(best_non_tabu_ps)
                chosen_delta = best_non_tabu_delta
            else:
                chosen_p2 = rng.choice(best_any_ps)
                chosen_delta = best_any_delta

            course_occ[c][p1] -= 1
            teacher_occ[t][p1] -= 1
            for q in qs:
                curr_occ[q][p1] -= 1
            period_cnt[p1] -= 1

            ev_p[e] = chosen_p2
            course_occ[c][chosen_p2] += 1
            teacher_occ[t][chosen_p2] += 1
            for q in qs:
                curr_occ[q][chosen_p2] += 1
            period_cnt[chosen_p2] += 1

            tabu[(e, p1)] = it + rng.randint(6, 15)
            hard += chosen_delta
            if hard < best_hard:
                best_hard = hard
                no_improve = 0
            else:
                no_improve += 1

        if hard == 0:
            # Phan phong tham lam giam dan theo si so & suc chua (dinh ly Hall - T4)
            ev_r = [-1] * num_events
            room_order = sorted(range(num_rooms), key=lambda r: -room_caps[r])
            by_period: List[List[int]] = [[] for _ in range(total_periods)]
            for e in range(num_events):
                by_period[ev_p[e]].append(e)
            for p_events in by_period:
                p_events.sort(key=lambda e: -course_students[event_course[e]])
                for idx, e in enumerate(p_events):
                    ev_r[e] = room_order[idx]
            return ev_p, ev_r, restarts

    return None


def solve_cbctt_sa(
    inst: CBCTTInstance,
    time_limit_seconds: float = 30.0,
    t_start: float = 10.0,
    t_end: float = 0.05,
    kempe_prob: float = 0.65,
    random_seed: int = 42,
    verify_delta_first_n: int = 0,
) -> Tuple[Optional[CBCTTSchedule], Dict]:
    """T6: Simulated Annealing voi chuoi Kempe, doi/hoan doi phong va delta penalty."""
    rng = random.Random(random_seed)
    start_time = time.perf_counter()
    deadline = start_time + max(0.5, float(time_limit_seconds))

    init_res = _find_initial_feasible(inst, deadline, rng)
    if init_res is None:
        return None, {
            "status": "NO_FEASIBLE_FOUND",
            "wall_time_s": round(time.perf_counter() - start_time, 3),
        }

    init_p, init_r, phase1_restarts = init_res
    first_feasible_s = time.perf_counter() - start_time
    state = CBCTTState(inst, init_p, init_r)
    initial_soft = state.soft_penalty

    best_soft = state.soft_penalty
    best_p = state.event_p[:]
    best_r = state.event_r[:]

    sa_start = time.perf_counter()
    sa_budget = max(0.1, deadline - sa_start)

    iterations = 0
    kempe_attempts = 0
    kempe_accepted = 0
    room_attempts = 0
    room_accepted = 0
    delta_checks_passed = 0
    delta_checks_failed = 0

    while True:
        if (iterations & 255) == 0:
            now = time.perf_counter()
            if now >= deadline:
                break
            progress = min(1.0, (now - sa_start) / sa_budget)
            temp = t_start * ((t_end / t_start) ** progress)

        iterations += 1
        use_kempe = rng.random() < kempe_prob
        if use_kempe:
            kempe_attempts += 1
            changes = state.propose_kempe_chain(rng)
        else:
            room_attempts += 1
            changes = state.propose_room_move(rng)

        if not changes:
            continue

        do_check = (delta_checks_passed + delta_checks_failed) < verify_delta_first_n
        before_full = (
            evaluate_cbctt(inst, state.build_schedule()) if do_check else None
        )

        delta, rollback = state.apply_and_delta(changes, periods_changed=use_kempe)

        if do_check and before_full is not None:
            after_full = evaluate_cbctt(inst, state.build_schedule())
            expected_delta = (
                after_full["total_soft_penalty"] - before_full["total_soft_penalty"]
            )
            if (
                after_full["hard_violations"] == 0
                and expected_delta == delta
                and after_full["total_soft_penalty"] == state.soft_penalty
            ):
                delta_checks_passed += 1
            else:
                delta_checks_failed += 1

        if delta <= 0 or rng.random() < math.exp(-delta / temp):
            if use_kempe:
                kempe_accepted += 1
            else:
                room_accepted += 1
            if state.soft_penalty < best_soft:
                best_soft = state.soft_penalty
                best_p = state.event_p[:]
                best_r = state.event_r[:]
        else:
            state.rollback_move(rollback, delta)

    best_schedule = state.build_schedule(best_p, best_r)
    info = {
        "status": "FEASIBLE",
        "wall_time_s": round(time.perf_counter() - start_time, 3),
        "first_feasible_s": round(first_feasible_s, 3),
        "phase1_restarts": phase1_restarts,
        "initial_soft": initial_soft,
        "best_soft": best_soft,
        "iterations": iterations,
        "kempe_accepted_of_attempted": f"{kempe_accepted}/{kempe_attempts}",
        "room_accepted_of_attempted": f"{room_accepted}/{room_attempts}",
    }
    if verify_delta_first_n > 0:
        info["delta_check_ok"] = f"{delta_checks_passed}/{verify_delta_first_n}"
        info["delta_check_failed"] = delta_checks_failed
    return best_schedule, info