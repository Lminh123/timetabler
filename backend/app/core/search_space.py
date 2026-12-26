import math
from typing import Dict
from app.core.data_model import ProblemInstance


def analyze_search_space(inst: ProblemInstance) -> Dict:
    L = len(inst.classes)
    S = len(inst.timeslots)
    P = len(inst.rooms)

    if L == 0 or S == 0 or P == 0:
        return {"feasible": False, "reason": "Thiếu dữ liệu lớp, ca hoặc phòng."}

    log_n0 = L * math.log10(S * P)

    log_n1 = 0.0
    for c in inst.classes.values():
        valid_rooms = sum(1 for r in inst.rooms.values() if c.size <= r.capacity)
        if valid_rooms == 0:
            return {
                "feasible": False,
                "reason": f"Lớp {c.id} (sĩ số {c.size}) không có phòng nào chứa đủ.",
            }
        valid_slots = sum(
            1 for sid in inst.timeslots if sid not in c.unavailable_slots
        )
        if valid_slots == 0:
            return {
                "feasible": False,
                "reason": f"Lớp {c.id} không còn ca học khả dụng.",
            }
        log_n1 += math.log10(valid_slots * valid_rooms)

    # Ước lượng N2 (không trùng cặp ca-phòng, bỏ qua sức chứa)
    total_sp = S * P
    log_n2 = (
        sum(math.log10(total_sp - i) for i in range(L))
        if L <= total_sp
        else None
    )

    adj = inst.build_conflict_graph()
    num_edges = sum(len(nbrs) for nbrs in adj.values()) // 2
    max_edges = L * (L - 1) // 2
    density = num_edges / max_edges if max_edges > 0 else 0.0
    max_degree = max((len(nbrs) for nbrs in adj.values()), default=0)

    return {
        "feasible": True,
        "L": L,
        "S": S,
        "P": P,
        "log10_N0": round(log_n0, 2),
        "log10_N1_capacity_and_busy": round(log_n1, 2),
        "log10_N2_distinct_slot_room": round(log_n2, 2) if log_n2 is not None else None,
        "conflict_edges": num_edges,
        "graph_density": round(density, 4),
        "max_degree": max_degree,
    }