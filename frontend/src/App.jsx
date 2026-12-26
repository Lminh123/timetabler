import { useEffect, useMemo, useState } from "react";
import "./App.css";

const API_BASE = "http://127.0.0.1:8000";
const DAY_LABELS = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "CN"];

const PALETTE = [
  { bg: "#e0f2fe", border: "#0284c7", text: "#0c4a6e" },
  { bg: "#dcfce7", border: "#16a34a", text: "#14532d" },
  { bg: "#fef3c7", border: "#d97706", text: "#78350f" },
  { bg: "#ede9fe", border: "#7c3aed", text: "#4c1d95" },
  { bg: "#fce7f3", border: "#db2777", text: "#831843" },
  { bg: "#ffedd5", border: "#ea580c", text: "#7c2d12" },
  { bg: "#ccfbf1", border: "#0d9488", text: "#134e4a" },
  { bg: "#e0e7ff", border: "#4f46e5", text: "#312e81" },
  { bg: "#fae8ff", border: "#c026d3", text: "#701a75" },
  { bg: "#ecfccb", border: "#65a30d", text: "#365314" },
];

function getCourseStyle(courseId) {
  let hash = 0;
  for (let i = 0; i < courseId.length; i += 1) {
    hash = (hash * 31 + courseId.charCodeAt(i)) >>> 0;
  }
  const c = PALETTE[hash % PALETTE.length];
  return {
    backgroundColor: c.bg,
    borderLeftColor: c.border,
    color: c.text,
  };
}

function getDayLabel(dayIndex) {
  return DAY_LABELS[dayIndex] ?? `Ngày ${dayIndex + 1}`;
}

function escapeCsv(val) {
  const s = String(val ?? "");
  if (s.includes(",") || s.includes('"') || s.includes("\n")) {
    return `"${s.replaceAll('"', '""')}"`;
  }
  return s;
}

export default function App() {
  const [apiOnline, setApiOnline] = useState(null);
  const [datasets, setDatasets] = useState([]);
  const [inputMode, setInputMode] = useState("dataset"); // "dataset" | "upload"
  const [selectedDataset, setSelectedDataset] = useState("comp01.ctt");
  const [uploadedFile, setUploadedFile] = useState(null);

  const [solver, setSolver] = useState("sa");
  const [timeLimit, setTimeLimit] = useState(10);
  const [seed, setSeed] = useState(42);

  const [loading, setLoading] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  const [displayTab, setDisplayTab] = useState("grid"); // "grid" | "list"
  const [viewMode, setViewMode] = useState("all"); // "all" | "room" | "teacher" | "curriculum"
  const [filterValue, setFilterValue] = useState("");
  const [searchText, setSearchText] = useState("");

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/api/datasets`)
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((data) => {
        if (!active) return;
        const list = Array.isArray(data.datasets) ? data.datasets : [];
        setDatasets(list);
        if (list.length > 0 && !list.includes("comp01.ctt")) {
          setSelectedDataset(list[0]);
        }
        setApiOnline(true);
      })
      .catch(() => {
        if (!active) return;
        setApiOnline(false);
        setError(
          `Không kết nối được backend tại ${API_BASE}. Hãy kiểm tra cửa sổ PowerShell chạy lệnh uvicorn.`
        );
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!loading) return undefined;
    const started = performance.now();
    setElapsed(0);
    const timer = setInterval(() => {
      setElapsed((performance.now() - started) / 1000);
    }, 100);
    return () => clearInterval(timer);
  }, [loading]);

  const filterOptions = useMemo(() => {
    if (!result?.events) {
      return { rooms: [], teachers: [], curricula: [] };
    }
    const rooms = (result.rooms ?? []).map((r) => r.id);
    const teachers = [...new Set(result.events.map((e) => e.teacher))].sort();
    const curricula = [
      ...new Set(result.events.flatMap((e) => e.curricula ?? [])),
    ].sort();
    return { rooms, teachers, curricula };
  }, [result]);

  useEffect(() => {
    if (viewMode === "room") {
      setFilterValue((prev) =>
        filterOptions.rooms.includes(prev) ? prev : filterOptions.rooms[0] ?? ""
      );
    } else if (viewMode === "teacher") {
      setFilterValue((prev) =>
        filterOptions.teachers.includes(prev)
          ? prev
          : filterOptions.teachers[0] ?? ""
      );
    } else if (viewMode === "curriculum") {
      setFilterValue((prev) =>
        filterOptions.curricula.includes(prev)
          ? prev
          : filterOptions.curricula[0] ?? ""
      );
    } else {
      setFilterValue("");
    }
  }, [viewMode, filterOptions]);

  const filteredEvents = useMemo(() => {
    if (!result?.events) return [];
    const q = searchText.trim().toLowerCase();
    return result.events.filter((e) => {
      if (viewMode === "room" && filterValue && e.room_id !== filterValue) {
        return false;
      }
      if (viewMode === "teacher" && filterValue && e.teacher !== filterValue) {
        return false;
      }
      if (
        viewMode === "curriculum" &&
        filterValue &&
        !(e.curricula ?? []).includes(filterValue)
      ) {
        return false;
      }
      if (q) {
        const hay = [
          e.course_id,
          e.teacher,
          e.room_id,
          ...(e.curricula ?? []),
        ]
          .join(" ")
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [result, viewMode, filterValue, searchText]);

  const gridMap = useMemo(() => {
    const map = new Map();
    for (const ev of filteredEvents) {
      const key = `${ev.day}-${ev.period}`;
      if (!map.has(key)) map.set(key, []);
      map.get(key).push(ev);
    }
    return map;
  }, [filteredEvents]);

  async function handleSolve(e) {
    e.preventDefault();
    setError("");

    const validTime = Math.min(600, Math.max(1, Number(timeLimit) || 10));
    const parsedSeed = Number(seed);
    const validSeed = Number.isFinite(parsedSeed) ? Math.trunc(parsedSeed) : 42;

    if (inputMode === "upload" && !uploadedFile) {
      setError("Vui lòng chọn một file .ctt trước khi chạy.");
      return;
    }
    if (inputMode === "dataset" && !selectedDataset) {
      setError("Không tìm thấy bộ dữ liệu .ctt để chạy.");
      return;
    }

    setLoading(true);
    try {
      let res;
      if (inputMode === "dataset") {
        res = await fetch(`${API_BASE}/api/solve/cbctt`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            dataset: selectedDataset,
            solver,
            time_limit: validTime,
            seed: validSeed,
          }),
        });
      } else {
        const formData = new FormData();
        formData.append("file", uploadedFile);
        formData.append("solver", solver);
        formData.append("time_limit", String(validTime));
        formData.append("seed", String(validSeed));
        res = await fetch(`${API_BASE}/api/solve/upload`, {
          method: "POST",
          body: formData,
        });
      }

      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || `Lỗi HTTP ${res.status}`);
      }
      setApiOnline(true);
      setResult(data);
    } catch (err) {
      setError(err.message || "Có lỗi xảy ra khi gọi API xếp lịch.");
    } finally {
      setLoading(false);
    }
  }

  function handleExportCsv() {
    if (!result || filteredEvents.length === 0) return;
    const header = [
      "Ngay",
      "Ca",
      "Ma_mon",
      "Giang_vien",
      "Phong",
      "Si_so",
      "Suc_chua",
      "Vuot_suc_chua",
      "CTDT",
    ];
    const rows = filteredEvents.map((ev) => [
      getDayLabel(ev.day),
      `Ca ${ev.period + 1}`,
      ev.course_id,
      ev.teacher,
      ev.room_id,
      ev.num_students,
      ev.room_capacity,
      ev.overflow,
      (ev.curricula ?? []).join("; "),
    ]);
    const csv =
      "\uFEFF" +
      [header, ...rows].map((row) => row.map(escapeCsv).join(",")).join("\r\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `tkb_${result.dataset}_${result.solver}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  const days = result?.meta?.days ?? 0;
  const periods = result?.meta?.periods_per_day ?? 0;
  const evalData = result?.evaluation;
  const info = result?.solver_info;

  const activeFilterList =
    viewMode === "room"
      ? filterOptions.rooms
      : viewMode === "teacher"
        ? filterOptions.teachers
        : viewMode === "curriculum"
          ? filterOptions.curricula
          : [];

  return (
    <div className="page">
      <header className="topbar">
        <div>
          <h1>Xếp Thời Khóa Biểu Đại Học Tự Động</h1>
          <p className="subtitle">
            Chuẩn ITC 2007 Track 3 (CB-CTT) · Simulated Annealing (Kempe Chain) &amp; OR-Tools CP-SAT
          </p>
        </div>
        <div
          className={`status-badge ${
            apiOnline === true
              ? "online"
              : apiOnline === false
                ? "offline"
                : ""
          }`}
        >
          <span className="status-dot" />
          {apiOnline === true
            ? `Backend online (${datasets.length} bộ .ctt)`
            : apiOnline === false
              ? "Mất kết nối backend"
              : "Đang kiểm tra API..."}
        </div>
      </header>

      <section className="card">
        <div className="mode-tabs">
          <button
            type="button"
            className={`mode-tab ${inputMode === "dataset" ? "active" : ""}`}
            onClick={() => setInputMode("dataset")}
          >
            Chọn bộ ITC 2007
          </button>
          <button
            type="button"
            className={`mode-tab ${inputMode === "upload" ? "active" : ""}`}
            onClick={() => setInputMode("upload")}
          >
            Tải file .ctt lên
          </button>
        </div>

        <form onSubmit={handleSolve} className="control-grid">
          {inputMode === "dataset" ? (
            <div className="field">
              <label htmlFor="dataset-select">Bộ dữ liệu</label>
              <select
                id="dataset-select"
                value={selectedDataset}
                onChange={(e) => setSelectedDataset(e.target.value)}
                disabled={datasets.length === 0 || loading}
              >
                {datasets.length === 0 ? (
                  <option value="">Chưa có dữ liệu</option>
                ) : (
                  datasets.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))
                )}
              </select>
            </div>
          ) : (
            <div className="field">
              <label htmlFor="file-upload">Chọn file .ctt từ máy</label>
              <input
                id="file-upload"
                type="file"
                accept=".ctt"
                disabled={loading}
                onChange={(e) => setUploadedFile(e.target.files?.[0] ?? null)}
              />
            </div>
          )}

          <div className="field">
            <label htmlFor="solver-select">Thuật toán</label>
            <select
              id="solver-select"
              value={solver}
              onChange={(e) => setSolver(e.target.value)}
              disabled={loading}
            >
              <option value="sa">Simulated Annealing (T6 — Kempe Chain)</option>
              <option value="cpsat">OR-Tools CP-SAT (T5 — Đối chứng)</option>
            </select>
          </div>

          <div className="field">
            <label htmlFor="time-input">Giới hạn (giây)</label>
            <input
              id="time-input"
              type="number"
              min={1}
              max={600}
              value={timeLimit}
              onChange={(e) => setTimeLimit(e.target.value)}
              disabled={loading}
            />
          </div>

          <div className="field">
            <label htmlFor="seed-input">Seed</label>
            <input
              id="seed-input"
              type="number"
              value={seed}
              onChange={(e) => setSeed(e.target.value)}
              disabled={loading}
            />
          </div>

          <button type="submit" className="btn-primary" disabled={loading}>
            {loading ? `Đang xếp (${elapsed.toFixed(1)}s)...` : "Chạy xếp lịch"}
          </button>
        </form>
      </section>

      {error && <div className="alert alert-error">{error}</div>}

      {result && !evalData && (
        <div className="alert alert-warn">
          Không tìm được nghiệm hợp lệ trong thời gian cho phép. Trạng thái:{" "}
          <strong>{info?.status ?? "UNKNOWN"}</strong>
          {info?.reason ? ` — ${info.reason}` : ""}
        </div>
      )}

      {result && evalData && (
        <>
          <section className="metrics-grid">
            <div className="metric-card">
              <div className="metric-label">Bộ dữ liệu / Thuật toán</div>
              <div className="metric-value" style={{ fontSize: "1.15rem" }}>
                {result.dataset}
              </div>
              <div className="metric-sub">
                {result.solver === "sa"
                  ? "Simulated Annealing (T6)"
                  : "OR-Tools CP-SAT (T5)"}
                <br />
                {result.meta.num_courses} môn · {result.meta.num_rooms} phòng ·{" "}
                {result.meta.days}×{result.meta.periods_per_day} ca ·{" "}
                {result.meta.num_curricula} CTĐT
              </div>
            </div>

            <div className="metric-card">
              <div className="metric-label">Vi phạm ràng buộc cứng</div>
              <div
                className={`metric-value ${
                  evalData.hard_violations === 0 ? "ok" : "bad"
                }`}
              >
                {evalData.hard_violations}
              </div>
              <div className="metric-sub">
                Trạng thái: <strong>{info?.status}</strong>
                {evalData.hard_violations === 0
                  ? " — Lịch hợp lệ"
                  : " — Có xung đột cứng"}
              </div>
            </div>

            <div className="metric-card">
              <div className="metric-label">Tổng điểm phạt mềm</div>
              <div className="metric-value">{evalData.total_soft_penalty}</div>
              <div className="penalty-breakdown">
                <span className="chip">
                  Sức chứa: {evalData.room_capacity}
                </span>
                <span className="chip">
                  Ngày tối thiểu: {evalData.min_working_days}
                </span>
                <span className="chip">
                  Độ gọn CTĐT: {evalData.curriculum_compactness}
                </span>
                <span className="chip">
                  Đổi phòng: {evalData.room_stability}
                </span>
              </div>
            </div>

            <div className="metric-card">
              <div className="metric-label">Hiệu năng chạy</div>
              <div className="metric-value">
                {info?.wall_time_s != null ? `${info.wall_time_s}s` : "—"}
              </div>
              <div className="metric-sub">
                Nghiệm khả thi đầu tiên:{" "}
                <strong>
                  {info?.first_feasible_s != null
                    ? `${info.first_feasible_s}s`
                    : "—"}
                </strong>
                <br />
                {result.solver === "sa" ? (
                  <>
                    Vòng lặp: {info?.iterations?.toLocaleString("vi-VN")} (ban đầu{" "}
                    {info?.initial_soft})
                  </>
                ) : (
                  <>
                    UB: {info?.UB ?? "—"} · LB: {info?.LB ?? "—"}
                  </>
                )}
              </div>
            </div>
          </section>

          <section className="card">
            <div className="toolbar">
              <div className="toolbar-left">
                <div className="mode-tabs" style={{ marginBottom: 0 }}>
                  <button
                    type="button"
                    className={`mode-tab ${displayTab === "grid" ? "active" : ""}`}
                    onClick={() => setDisplayTab("grid")}
                  >
                    Bảng thời khóa biểu
                  </button>
                  <button
                    type="button"
                    className={`mode-tab ${displayTab === "list" ? "active" : ""}`}
                    onClick={() => setDisplayTab("list")}
                  >
                    Danh sách ({filteredEvents.length})
                  </button>
                </div>

                <select
                  value={viewMode}
                  onChange={(e) => setViewMode(e.target.value)}
                >
                  <option value="all">Xem: Tất cả</option>
                  <option value="room">Lọc theo Phòng</option>
                  <option value="teacher">Lọc theo Giảng viên</option>
                  <option value="curriculum">Lọc theo CTĐT</option>
                </select>

                {viewMode !== "all" && (
                  <select
                    value={filterValue}
                    onChange={(e) => setFilterValue(e.target.value)}
                  >
                    {activeFilterList.map((item) => (
                      <option key={item} value={item}>
                        {item}
                      </option>
                    ))}
                  </select>
                )}
              </div>

              <div className="toolbar-right">
                <input
                  type="search"
                  placeholder="Tìm mã môn, GV, phòng..."
                  value={searchText}
                  onChange={(e) => setSearchText(e.target.value)}
                />
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={handleExportCsv}
                  disabled={filteredEvents.length === 0}
                >
                  Xuất CSV
                </button>
              </div>
            </div>

            {displayTab === "grid" ? (
              <div className="timetable-wrap">
                <table className="timetable">
                  <thead>
                    <tr>
                      <th className="period-col">Ca</th>
                      {Array.from({ length: days }, (_, d) => (
                        <th key={d}>{getDayLabel(d)}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {Array.from({ length: periods }, (_, p) => (
                      <tr key={p}>
                        <td className="period-col">Ca {p + 1}</td>
                        {Array.from({ length: days }, (_, d) => {
                          const cellEvents = gridMap.get(`${d}-${p}`) ?? [];
                          return (
                            <td key={d}>
                              <div className="cell-stack">
                                {cellEvents.length === 0 ? (
                                  <div className="cell-empty">—</div>
                                ) : (
                                  cellEvents.map((ev, idx) => (
                                    <div
                                      key={`${ev.course_id}-${ev.room_id}-${idx}`}
                                      className="event-card"
                                      style={getCourseStyle(ev.course_id)}
                                    >
                                      <div className="event-title">
                                        <span>{ev.course_id}</span>
                                        <span>{ev.room_id}</span>
                                      </div>
                                      <div className="event-meta">
                                        {ev.teacher} · {ev.num_students}/
                                        {ev.room_capacity} SV
                                      </div>
                                      {ev.overflow > 0 && (
                                        <span className="overflow-pill">
                                          Vượt {ev.overflow} chỗ
                                        </span>
                                      )}
                                    </div>
                                  ))
                                )}
                              </div>
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Ngày</th>
                      <th>Ca</th>
                      <th>Mã môn</th>
                      <th>Giảng viên</th>
                      <th>Phòng</th>
                      <th>Sĩ số / Sức chứa</th>
                      <th>CTĐT</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredEvents.length === 0 ? (
                      <tr>
                        <td colSpan={7} className="empty-state">
                          Không có buổi học nào khớp bộ lọc.
                        </td>
                      </tr>
                    ) : (
                      filteredEvents.map((ev, idx) => (
                        <tr
                          key={`${ev.course_id}-${ev.day}-${ev.period}-${ev.room_id}-${idx}`}
                        >
                          <td>{getDayLabel(ev.day)}</td>
                          <td>Ca {ev.period + 1}</td>
                          <td>
                            <strong>{ev.course_id}</strong>
                          </td>
                          <td>{ev.teacher}</td>
                          <td>{ev.room_id}</td>
                          <td>
                            {ev.num_students} / {ev.room_capacity}
                            {ev.overflow > 0 && (
                              <span
                                className="overflow-pill"
                                style={{ marginLeft: 8, marginTop: 0 }}
                              >
                                +{ev.overflow}
                              </span>
                            )}
                          </td>
                          <td>{(ev.curricula ?? []).join(", ") || "—"}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}

      {!result && !loading && !error && (
        <section className="card empty-state">
          <h2>Sẵn sàng xếp lịch</h2>
          <p>
            Chọn bộ dữ liệu (ví dụ <strong>comp01.ctt</strong>), chọn thuật toán rồi bấm{" "}
            <strong>Chạy xếp lịch</strong> để xem bảng thời khóa biểu theo ngày, ca và phòng.
          </p>
        </section>
      )}
    </div>
  );
}