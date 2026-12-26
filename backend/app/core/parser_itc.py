from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Set, Tuple

from app.core.data_model import CourseClass, ProblemInstance, Room, Timeslot

# course_id -> danh sach cac buoi (day, day_period, room_id)
CBCTTSchedule = Dict[str, List[Tuple[int, int, str]]]


@dataclass
class CBCTTCourse:
    id: str
    teacher: str
    num_lectures: int
    min_working_days: int
    num_students: int


@dataclass
class CBCTTRoom:
    id: str
    capacity: int


@dataclass
class CBCTTInstance:
    name: str
    days: int
    periods_per_day: int
    courses: Dict[str, CBCTTCourse] = field(default_factory=dict)
    rooms: Dict[str, CBCTTRoom] = field(default_factory=dict)
    curricula: Dict[str, List[str]] = field(default_factory=dict)
    unavailability: Set[Tuple[str, int, int]] = field(default_factory=set)

    @property
    def total_periods(self) -> int:
        return self.days * self.periods_per_day

    def period_index(self, day: int, day_period: int) -> int:
        return day * self.periods_per_day + day_period

    def period_to_day_slot(self, p: int) -> Tuple[int, int]:
        return divmod(p, self.periods_per_day)

    def to_problem_instance(self) -> ProblemInstance:
        """Chuyen sang mo hinh 1-buoi-1-lop de dung voi T1/T2/T3."""
        timeslots = {
            f"D{d}_P{dp}": Timeslot(f"D{d}_P{dp}", day=d, period=dp)
            for d in range(self.days)
            for dp in range(self.periods_per_day)
        }
        rooms = {rid: Room(rid, r.capacity) for rid, r in self.rooms.items()}

        course_to_curricula: Dict[str, Set[str]] = {cid: set() for cid in self.courses}
        for qid, members in self.curricula.items():
            for cid in members:
                if cid in course_to_curricula:
                    course_to_curricula[cid].add(qid)

        classes: Dict[str, CourseClass] = {}
        for cid, c in self.courses.items():
            busy = {
                f"D{d}_P{dp}"
                for (uc, d, dp) in self.unavailability
                if uc == cid
            }
            # Gan them nhom ao theo ma mon de cac buoi cung mon khong duoc trung ca
            groups = set(course_to_curricula[cid]) | {f"__course__:{cid}"}
            for k in range(c.num_lectures):
                ev_id = f"{cid}#{k}"
                classes[ev_id] = CourseClass(
                    id=ev_id,
                    lecturer_id=c.teacher,
                    size=c.num_students,
                    student_groups=set(groups),
                    unavailable_slots=set(busy),
                )

        return ProblemInstance(classes=classes, rooms=rooms, timeslots=timeslots)


def parse_ctt_file(file_path: str | Path) -> CBCTTInstance:
    path = Path(file_path)
    lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()

    meta: Dict[str, str] = {}
    courses: Dict[str, CBCTTCourse] = {}
    rooms: Dict[str, CBCTTRoom] = {}
    curricula: Dict[str, List[str]] = {}
    unavailability: Set[Tuple[str, int, int]] = set()

    section: str | None = None
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if line == "END.":
            break
        if line in {
            "COURSES:",
            "ROOMS:",
            "CURRICULA:",
            "UNAVAILABILITY_CONSTRAINTS:",
        }:
            section = line[:-1]
            continue

        if section is None:
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
            continue

        parts = line.split()
        if section == "COURSES":
            cid, teacher, n_lec, min_days, n_stu = parts[:5]
            courses[cid] = CBCTTCourse(
                id=cid,
                teacher=teacher,
                num_lectures=int(n_lec),
                min_working_days=int(min_days),
                num_students=int(n_stu),
            )
        elif section == "ROOMS":
            rid, cap = parts[:2]
            rooms[rid] = CBCTTRoom(id=rid, capacity=int(cap))
        elif section == "CURRICULA":
            qid = parts[0]
            count = int(parts[1])
            members = list(dict.fromkeys(parts[2 : 2 + count]))
            curricula[qid] = members
        elif section == "UNAVAILABILITY_CONSTRAINTS":
            cid, day, dp = parts[:3]
            unavailability.add((cid, int(day), int(dp)))

    return CBCTTInstance(
        name=meta.get("Name", path.stem),
        days=int(meta["Days"]),
        periods_per_day=int(meta["Periods_per_day"]),
        courses=courses,
        rooms=rooms,
        curricula=curricula,
        unavailability=unavailability,
    )


def evaluate_cbctt(inst: CBCTTInstance, schedule: CBCTTSchedule) -> Dict:
    """Kiem tra doc lap toan bo rang buoc cung & tinh ham phat mem chuan ITC 2007 Track 3."""
    hard_errors: List[str] = []

    room_occ: Dict[Tuple[int, int, str], str] = {}
    teacher_occ: Dict[Tuple[str, int, int], str] = {}
    curr_occ: Dict[str, Set[Tuple[int, int]]] = {qid: set() for qid in inst.curricula}
    course_to_curricula: Dict[str, List[str]] = {cid: [] for cid in inst.courses}
    for qid, members in inst.curricula.items():
        for cid in members:
            if cid in course_to_curricula:
                course_to_curricula[cid].append(qid)

    p_room_cap = 0
    p_min_days = 0
    p_room_stab = 0

    for cid, course in inst.courses.items():
        events = schedule.get(cid, [])
        if len(events) != course.num_lectures:
            hard_errors.append(
                f"Mon {cid}: can {course.num_lectures} buoi, duoc xep {len(events)}."
            )

        seen_periods: Set[Tuple[int, int]] = set()
        used_days: Set[int] = set()
        used_rooms: Set[str] = set()

        for d, dp, rid in events:
            if not (0 <= d < inst.days and 0 <= dp < inst.periods_per_day):
                hard_errors.append(f"Mon {cid}: ca ({d}, {dp}) ngoai pham vi.")
                continue
            if rid not in inst.rooms:
                hard_errors.append(f"Mon {cid}: phong {rid} khong ton tai.")
                continue

            if (d, dp) in seen_periods:
                hard_errors.append(f"Mon {cid}: trung ca ({d}, {dp}).")
            seen_periods.add((d, dp))

            if (cid, d, dp) in inst.unavailability:
                hard_errors.append(f"Mon {cid}: xep vao ca ban ({d}, {dp}).")

            r_key = (d, dp, rid)
            if r_key in room_occ:
                hard_errors.append(
                    f"Trung phong {rid} tai ({d}, {dp}): {room_occ[r_key]} & {cid}."
                )
            room_occ[r_key] = cid

            t_key = (course.teacher, d, dp)
            if t_key in teacher_occ:
                hard_errors.append(
                    f"Trung GV {course.teacher} tai ({d}, {dp}): {teacher_occ[t_key]} & {cid}."
                )
            teacher_occ[t_key] = cid

            for qid in course_to_curricula[cid]:
                if (d, dp) in curr_occ[qid]:
                    hard_errors.append(
                        f"Trung chuong trinh {qid} tai ({d}, {dp}) voi mon {cid}."
                    )
                curr_occ[qid].add((d, dp))

            used_days.add(d)
            used_rooms.add(rid)

            overflow = course.num_students - inst.rooms[rid].capacity
            if overflow > 0:
                p_room_cap += overflow

        if len(used_days) < course.min_working_days:
            p_min_days += (course.min_working_days - len(used_days)) * 5
        if len(used_rooms) > 1:
            p_room_stab += len(used_rooms) - 1

    # CurriculumCompactness: buoi don le trong ngay cua moi chuong trinh phat 2
    p_compact = 0
    for qid, slots in curr_occ.items():
        for d, dp in slots:
            if (d, dp - 1) not in slots and (d, dp + 1) not in slots:
                p_compact += 2

    extra_courses = set(schedule.keys()) - set(inst.courses.keys())
    if extra_courses:
        hard_errors.append(f"Co mon khong hop le trong lich: {sorted(extra_courses)}")

    total_soft = p_room_cap + p_min_days + p_compact + p_room_stab
    return {
        "hard_violations": len(hard_errors),
        "hard_errors": hard_errors,
        "room_capacity": p_room_cap,
        "min_working_days": p_min_days,
        "curriculum_compactness": p_compact,
        "room_stability": p_room_stab,
        "total_soft_penalty": total_soft,
    }