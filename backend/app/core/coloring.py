from typing import Dict, List, Set


def welsh_powell(adj: Dict[str, Set[str]]) -> Dict[str, int]:
    """Tô màu tham lam Welsh-Powell: duyệt theo bậc giảm dần, tô từng màu."""
    order = sorted(adj.keys(), key=lambda v: (-len(adj[v]), v))
    colors: Dict[str, int] = {}
    current_color = 0

    for v in order:
        if v in colors:
            continue
        colors[v] = current_color
        colored_in_round = {v}
        for u in order:
            if u in colors:
                continue
            if not (adj[u] & colored_in_round):
                colors[u] = current_color
                colored_in_round.add(u)
        current_color += 1

    return colors


def dsatur(adj: Dict[str, Set[str]]) -> Dict[str, int]:
    """Tô màu DSATUR: ưu tiên đỉnh có bậc bão hòa (số màu kề phân biệt) lớn nhất."""
    uncolored = set(adj.keys())
    colors: Dict[str, int] = {}
    neighbor_colors: Dict[str, Set[int]] = {v: set() for v in adj}

    while uncolored:
        v = max(
            uncolored,
            key=lambda node: (len(neighbor_colors[node]), len(adj[node]), node),
        )
        used = neighbor_colors[v]
        c = 0
        while c in used:
            c += 1
        colors[v] = c
        uncolored.remove(v)
        for nb in adj[v]:
            if nb in uncolored:
                neighbor_colors[nb].add(c)

    return colors


def find_large_clique(adj: Dict[str, Set[str]]) -> List[str]:
    """Tìm clique lớn theo heuristic tham lam đa điểm xuất phát (cận dưới omega(G))."""
    best: List[str] = []
    seeds = sorted(adj.keys(), key=lambda v: (-len(adj[v]), v))

    for start in seeds:
        clique = [start]
        candidates = set(adj[start])
        while candidates:
            if len(clique) + len(candidates) <= len(best):
                break
            nxt = max(
                candidates,
                key=lambda u: (len(adj[u] & candidates), len(adj[u]), u),
            )
            clique.append(nxt)
            candidates &= adj[nxt]
        if len(clique) > len(best):
            best = clique

    return sorted(best)


def verify_coloring(adj: Dict[str, Set[str]], colors: Dict[str, int]) -> bool:
    if set(colors.keys()) != set(adj.keys()):
        return False
    return all(
        colors[u] != colors[v] for u, nbrs in adj.items() for v in nbrs
    )