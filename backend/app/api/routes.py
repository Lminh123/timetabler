from pathlib import Path
import tempfile
from typing import Any, Dict, List, Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.core.cp_sat_solver import solve_cbctt_cpsat
from app.core.local_search import solve_cbctt_sa
from app.core.parser_itc import (
    CBCTTInstance,
    CBCTTSchedule,
    evaluate_cbctt,
    parse_ctt_file,
)

router = APIRouter(prefix="/api", tags=["timetabler"])

BASE_DIR = Path(__file__).resolve().parents[2]
ITC_DIR = BASE_DIR / "tests" / "itc2007"


class SolveRequest(BaseModel):
    dataset: str = Field(..., examples=["comp01.ctt"])
    solver: Literal["sa", "cpsat"] = "sa"
    time_limit: float = Field(default=10.0, ge=1.0, le=600.0)
    seed: int = 42


def _resolve_dataset(name: str) -> Path:
    clean_name = Path(name).name
    if not clean_name.lower().endswith(".ctt"):
        raise HTTPException(status_code=400, detail="Tên file phải có đuôi .ctt.")
    target = (ITC_DIR / clean_name).resolve()
    if target.parent != ITC_DIR.resolve() or not target.is_file():
        raise HTTPException(
            status_code=404, detail=f"Không tìm thấy bộ dữ liệu: {clean_name}"
        )
    return target


def _build_events(
    inst: CBCTTInstance, schedule: CBCTTSchedule
) -> List[Dict[str, Any]]:
    course_to_curricula: Dict[str, List[str]] = {cid: [] for cid in inst.courses}
    for qid, members in inst.curricula.items():
        for cid in members:
            if cid in course_to_curricula:
                course_to_curricula[cid].append(qid)

    events: List[Dict[str, Any]] = []
    for cid, slots in schedule.items():
        course = inst.courses[cid]
        for day, period, room_id in slots:
            cap = inst.rooms[room_id].capacity
            events.append(
                {
                    "course_id": cid,
                    "teacher": course.teacher,
                    "num_students": course.num_students,
                    "room_id": room_id,
                    "room_capacity": cap,
                    "overflow": max(0, course.num_students - cap),
                    "day": day,
                    "period": period,
                    "curricula": course_to_curricula[cid],
                }
            )
    events.sort(key=lambda e: (e["day"], e["period"], e["room_id"], e["course_id"]))
    return events


def _run_solver(
    inst: CBCTTInstance,
    solver: Literal["sa", "cpsat"],
    time_limit: float,
    seed: int,
) -> Dict[str, Any]:
    if solver == "sa":
        schedule, info = solve_cbctt_sa(
            inst, time_limit_seconds=time_limit, random_seed=seed
        )
    else:
        schedule, info = solve_cbctt_cpsat(
            inst, time_limit_seconds=time_limit, random_seed=seed
        )

    evaluation = evaluate_cbctt(inst, schedule) if schedule is not None else None
    events = _build_events(inst, schedule) if schedule is not None else []

    return {
        "dataset": inst.name,
        "solver": solver,
        "meta": {
            "days": inst.days,
            "periods_per_day": inst.periods_per_day,
            "num_courses": len(inst.courses),
            "num_rooms": len(inst.rooms),
            "num_curricula": len(inst.curricula),
            "num_unavailability": len(inst.unavailability),
        },
        "rooms": [
            {"id": rid, "capacity": r.capacity}
            for rid, r in sorted(inst.rooms.items())
        ],
        "solver_info": info,
        "evaluation": evaluation,
        "events": events,
    }


@router.get("/datasets")
def list_datasets() -> Dict[str, List[str]]:
    if not ITC_DIR.is_dir():
        return {"datasets": []}
    files = sorted(p.name for p in ITC_DIR.glob("*.ctt") if p.is_file())
    return {"datasets": files}


@router.get("/datasets/{dataset_name}/info")
def get_dataset_info(dataset_name: str) -> Dict[str, Any]:
    path = _resolve_dataset(dataset_name)
    inst = parse_ctt_file(path)
    return {
        "file": path.name,
        "name": inst.name,
        "days": inst.days,
        "periods_per_day": inst.periods_per_day,
        "num_courses": len(inst.courses),
        "num_rooms": len(inst.rooms),
        "num_curricula": len(inst.curricula),
        "num_unavailability": len(inst.unavailability),
        "rooms": [
            {"id": rid, "capacity": r.capacity}
            for rid, r in sorted(inst.rooms.items())
        ],
    }


@router.post("/solve/cbctt")
def solve_dataset(req: SolveRequest) -> Dict[str, Any]:
    path = _resolve_dataset(req.dataset)
    inst = parse_ctt_file(path)
    return _run_solver(inst, req.solver, req.time_limit, req.seed)


@router.post("/solve/upload")
def solve_uploaded(
    file: UploadFile = File(...),
    solver: Literal["sa", "cpsat"] = Form("sa"),
    time_limit: float = Form(10.0, ge=1.0, le=600.0),
    seed: int = Form(42),
) -> Dict[str, Any]:
    if not file.filename or not file.filename.lower().endswith(".ctt"):
        raise HTTPException(status_code=400, detail="Chỉ hỗ trợ file định dạng .ctt.")

    raw = file.file.read()
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".ctt", delete=False) as tmp:
            tmp.write(raw)
            tmp_path = Path(tmp.name)
        inst = parse_ctt_file(tmp_path)
    except Exception as exc:
        raise HTTPException(
            status_code=400, detail=f"Không đọc được file .ctt: {exc}"
        ) from exc
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)

    return _run_solver(inst, solver, time_limit, seed)