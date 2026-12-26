from typing import Dict, List, Optional, Set, Tuple
from app.core.data_model import ProblemInstance

Assignment = Dict[str, Tuple[str, str]]  # class_id -> (timeslot_id, room_id)


def solve_backtracking(
    inst: ProblemInstance, max_nodes: int = 100_000
) -> Tuple[Optional[Assignment], Dict]:
    if not inst.conflict_adj:
        inst.build_conflict_graph()
    adj = inst.conflict_adj
    class_ids = list(inst.classes.keys())

    # Khởi tạo miền giá trị (ca, phòng) hợp lệ cho từng lớp
    domains: Dict[str, Set[Tuple[str, str]]] = {
        cid: {
            (sid, rid)
            for sid in inst.timeslots
            if sid not in cls.unavailable_slots
            for rid, room in inst.rooms.items()
            if cls.size <= room.capacity
        }
        for cid, cls in inst.classes.items()
    }

    stats = {"nodes_visited": 0, "backtracks": 0, "hit_limit": False}
    if any(not d for d in domains.values()):
        return None, stats

    assignment: Assignment = {}

    def select_unassigned_var() -> str:
        # MRV: miền giá trị nhỏ nhất; hòa thì ưu tiên bậc lớn nhất trên đồ thị xung đột
        unassigned = [cid for cid in class_ids if cid not in assignment]
        return min(
            unassigned,
            key=lambda cid: (
                len(domains[cid]),
                -sum(1 for nb in adj[cid] if nb not in assignment),
                -len(adj[cid]),
                cid,
            ),
        )

    def backtrack() -> bool:
        if len(assignment) == len(class_ids):
            return True
        if stats["nodes_visited"] >= max_nodes:
            stats["hit_limit"] = True
            return False

        stats["nodes_visited"] += 1
        var = select_unassigned_var()

        for slot_id, room_id in sorted(domains[var]):
            assignment[var] = (slot_id, room_id)
            removed: List[Tuple[str, Tuple[str, str]]] = []
            wipeout = False

            # Forward Checking: loại các giá trị mâu thuẫn khỏi lớp chưa gán
            for other in class_ids:
                if other in assignment:
                    continue
                if other in adj[var]:
                    to_remove = [val for val in domains[other] if val[0] == slot_id]
                else:
                    cand = (slot_id, room_id)
                    to_remove = [cand] if cand in domains[other] else []

                for val in to_remove:
                    domains[other].remove(val)
                    removed.append((other, val))

                if not domains[other]:
                    wipeout = True
                    break

            if not wipeout and backtrack():
                return True

            # Hoàn tác miền giá trị khi quay lui
            for other, val in removed:
                domains[other].add(val)
            del assignment[var]
            stats["backtracks"] += 1

            if stats["hit_limit"]:
                return False

        return False

    found = backtrack()
    return (dict(assignment) if found else None), stats


def verify_schedule(inst: ProblemInstance, assignment: Assignment) -> List[str]:
    errors: List[str] = []
    if set(assignment.keys()) != set(inst.classes.keys()):
        errors.append("Thiếu hoặc thừa lớp trong lịch xếp.")

    seen_slot_room: Dict[Tuple[str, str], str] = {}
    for cid, (sid, rid) in assignment.items():
        cls = inst.classes[cid]
        room = inst.rooms[rid]
        if cls.size > room.capacity:
            errors.append(
                f"Lớp {cid} ({cls.size}) vượt sức chứa phòng {rid} ({room.capacity})."
            )
        if sid in cls.unavailable_slots:
            errors.append(f"Lớp {cid} bị xếp vào ca bận {sid}.")
        key = (sid, rid)
        if key in seen_slot_room:
            errors.append(
                f"Trùng phòng {rid} ca {sid} giữa {seen_slot_room[key]} và {cid}."
            )
        seen_slot_room[key] = cid

    if not inst.conflict_adj:
        inst.build_conflict_graph()
    for cid, nbrs in inst.conflict_adj.items():
        for nb in nbrs:
            if (
                cid < nb
                and cid in assignment
                and nb in assignment
                and assignment[cid][0] == assignment[nb][0]
            ):
                errors.append(f"Xung đột ca {assignment[cid][0]} giữa {cid} và {nb}.")
    return errors