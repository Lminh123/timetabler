from dataclasses import dataclass, field
from typing import Dict, Set


@dataclass
class Room:
    id: str
    capacity: int


@dataclass
class Timeslot:
    id: str
    day: int
    period: int
    is_evening: bool = False


@dataclass
class CourseClass:
    id: str
    lecturer_id: str
    size: int
    student_groups: Set[str] = field(default_factory=set)
    unavailable_slots: Set[str] = field(default_factory=set)


@dataclass
class ProblemInstance:
    classes: Dict[str, CourseClass]
    rooms: Dict[str, Room]
    timeslots: Dict[str, Timeslot]
    conflict_adj: Dict[str, Set[str]] = field(default_factory=dict)

    def build_conflict_graph(self) -> Dict[str, Set[str]]:
        class_ids = list(self.classes.keys())
        self.conflict_adj = {cid: set() for cid in class_ids}
        for i in range(len(class_ids)):
            c1 = self.classes[class_ids[i]]
            for j in range(i + 1, len(class_ids)):
                c2 = self.classes[class_ids[j]]
                if (c1.lecturer_id == c2.lecturer_id) or (
                    c1.student_groups & c2.student_groups
                ):
                    self.conflict_adj[c1.id].add(c2.id)
                    self.conflict_adj[c2.id].add(c1.id)
        return self.conflict_adj