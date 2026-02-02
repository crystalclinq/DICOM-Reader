import os
import re
import json
import uuid
import zipfile
import hashlib
from io import BytesIO
from datetime import datetime, timedelta, date
from typing import Dict, Any, List, Optional, Tuple

import streamlit as st
from PIL import Image, ImageDraw

# =========================================================
# GLOBAL SWITCHES
# =========================================================
DEMO_MODE = True  # Demo-safe mode: disables persistence actions (create/edit) but keeps UI
APP_TITLE = "DICOM Portal — Imaging EDC Drilldown"

DATABASES_ROOT = "databases"
SAFE_CHARS = re.compile(r"[^a-zA-Z0-9 _.-]")

# =========================================================
# STREAMLIT CONFIG
# =========================================================
st.set_page_config(page_title=APP_TITLE, layout="wide")

MAIN_PAGES = [("EDC", "EDC"), ("ADMIN", "Admin Portal")]

EDC_PAGES = [
    ("EDC: Studies", "Studies"),
    ("EDC: Sites", "Sites"),
    ("EDC: Subjects", "Subjects"),
    ("EDC: Visits", "Visits"),
    ("EDC: Viewer", "Viewer"),
]

ADMIN_MODES = [("BUILD", "Build New"), ("EDIT", "Edit Existing")]

EDIT_PAGES = [
    ("EDIT_STUDIES", "Studies"),
    ("EDIT_SCHEDULES", "Schedules"),
    ("EDIT_SITES", "Sites"),
    ("EDIT_SUBJECTS", "Subjects"),
    ("EDIT_EVENTS", "Events"),
]

# =========================================================
# STYLES
# =========================================================
def inject_styles():
    st.markdown(
        """
        <style>
          :root{
            --bg0:#f5f5f7;
            --ink:#0b0f14;
            --muted:#6b7280;
            --line: rgba(15,23,42,0.10);
            --shadow: 0 12px 30px rgba(0,0,0,0.08);
            --shadowHover: 0 18px 52px rgba(0,0,0,0.12);
            --radius:18px;

            /* requested true blue */
            --trueBlue:#278EF5;
            --trueBlue2:#4aa2ff;

            --pillIdleBg: rgba(39,142,245,0.12);
            --pillIdleBorder: rgba(39,142,245,0.22);

            --pillActiveBg1: #278EF5;
            --pillActiveBg2: #4aa2ff;

            --primaryBg1: #278EF5;
            --primaryBg2: #4aa2ff;
          }

          html, body { background: var(--bg0) !important; }
          .stApp{
            background:
              radial-gradient(1000px 500px at 22% -10%, rgba(39,142,245,0.14), transparent 60%),
              radial-gradient(900px 460px at 90% 0%, rgba(74,162,255,0.11), transparent 55%),
              linear-gradient(180deg, var(--bg0), #eef0f3) !important;
            color: var(--ink) !important;
          }
          section.main > div { padding-top: 0.9rem !important; padding-left: 1.0rem !important; padding-right: 1.0rem !important; }

          [data-testid="stSidebar"]{
            background: rgba(255,255,255,0.90) !important;
            border-right: 1px solid var(--line) !important;
            backdrop-filter: blur(14px) !important;
            overflow: visible !important;
          }
          [data-testid="stSidebar"][aria-expanded="true"]{
            min-width: 320px !important;
            max-width: 320px !important;
            width: 320px !important;
          }
          [data-testid="stSidebar"] > div {
            padding-top: 0.35rem !important;
            padding-left: 0.70rem !important;
            padding-right: 0.70rem !important;
          }
          [data-testid="stSidebar"] hr { margin: 0.32rem 0 !important; }

          .topwrap{
            position: sticky;
            top: 0;
            z-index: 999;
            padding: 12px 0 10px 0;
            backdrop-filter: blur(16px);
            background: linear-gradient(180deg, rgba(245,245,247,0.92), rgba(245,245,247,0.70)) !important;
            border-bottom: 1px solid rgba(15,23,42,0.08) !important;
          }
          .topinner{ max-width: 1120px; margin: 0 auto; padding: 0 6px; }

          h1,h2,h3,h4,h5 { color: var(--ink) !important; letter-spacing:-0.3px !important; }
          .muted { color: var(--muted) !important; font-size: 12px !important; }
          .crumbs { color: rgba(11,15,20,0.55) !important; font-size: 12px !important; margin-top: -6px !important; }

          .pageShell{
            border: 1px solid rgba(15,23,42,0.12) !important;
            border-radius: 22px !important;
            background: linear-gradient(180deg, rgba(255,255,255,0.98), rgba(255,255,255,0.92)) !important;
            box-shadow: 0 22px 70px rgba(0,0,0,0.10) !important;
            padding: 16px 16px !important;
            backdrop-filter: blur(12px) !important;
          }

          /* Streamlit bordered containers become cards */
          div[data-testid="stVerticalBlockBorderWrapper"]{
            border: 1px solid rgba(15,23,42,0.10) !important;
            border-radius: var(--radius) !important;
            background: rgba(255,255,255,0.96) !important;
            box-shadow: var(--shadow) !important;
            padding: 12px 12px !important;
            margin: 6px 0 !important;
          }
          div[data-testid="stVerticalBlockBorderWrapper"]:hover{
            box-shadow: var(--shadowHover) !important;
            border-color: rgba(39,142,245,0.24) !important;
          }

          /* Pills */
          div[data-testid="stButton"] { margin: 0 !important; }
          div[data-testid="stButton"] > button{
            border-radius: 999px !important;
            padding: 6px 12px !important;
            border: 1px solid var(--pillIdleBorder) !important;
            background: var(--pillIdleBg) !important;
            color: rgba(10,22,40,0.92) !important;
            font-weight: 900 !important;
            font-size: 12.5px !important;
            box-shadow: 0 10px 22px rgba(0,0,0,0.08) !important;
            width: 100% !important;
            margin: 1px 0 !important;
            text-align: left !important;
          }
          div[data-testid="stButton"] > button:hover{
            box-shadow: 0 14px 34px rgba(0,0,0,0.12) !important;
            border-color: rgba(39,142,245,0.42) !important;
            background: rgba(39,142,245,0.16) !important;
          }
          .pill-active div[data-testid="stButton"] > button{
            background: linear-gradient(90deg, var(--pillActiveBg1), var(--pillActiveBg2)) !important;
            border-color: rgba(31,111,190,0.55) !important;
            color: #fff !important;
            box-shadow: 0 18px 46px rgba(39,142,245,0.18) !important;
          }

          button[kind="primary"]{
            border-radius: 14px !important;
            font-weight: 900 !important;
            background: linear-gradient(90deg, var(--primaryBg1), var(--primaryBg2)) !important;
            border: 1px solid rgba(31,111,190,0.55) !important;
            color: #fff !important;
            box-shadow: 0 18px 46px rgba(39,142,245,0.16) !important;
            width: auto !important;
          }

          [data-testid="stTextInput"], [data-testid="stTextArea"], [data-testid="stSelectbox"], [data-testid="stMultiSelect"], [data-testid="stDateInput"]{
            padding: 8px 10px !important;
            border-radius: 16px !important;
            background: rgba(255,255,255,0.80) !important;
            border: 1px solid rgba(15,23,42,0.10) !important;
            box-shadow: 0 10px 24px rgba(0,0,0,0.06) !important;
          }
          [data-baseweb="input"] input, textarea{
            background: rgba(255,255,255,0.98) !important;
            border: 1px solid rgba(15,23,42,0.14) !important;
            color: rgba(11,15,20,0.92) !important;
            border-radius: 14px !important;
          }
          [data-baseweb="select"] > div{
            background: rgba(255,255,255,0.98) !important;
            border: 1px solid rgba(15,23,42,0.14) !important;
            border-radius: 14px !important;
          }

          .chip{ display:inline-block; padding:6px 10px; border-radius:999px; font-weight:900; font-size:12px; border:1px solid rgba(15,23,42,0.12); }
          .chip-expected{ background: rgba(39,142,245,0.10) !important; color: rgba(39,142,245,0.98) !important; border-color: rgba(39,142,245,0.18) !important; }
          .chip-uploaded{ background: rgba(34,197,94,0.10) !important; color: rgba(22,163,74,0.98) !important; border-color: rgba(34,197,94,0.18) !important; }
          .chip-overdue{ background: rgba(239,68,68,0.10) !important; color: rgba(220,38,38,0.98) !important; border-color: rgba(239,68,68,0.18) !important; }
          .chip-risk{ background: rgba(245,158,11,0.12) !important; color: rgba(180,83,9,1) !important; border-color: rgba(245,158,11,0.20) !important; }

          .banner-demo{
            border: 1px solid rgba(39,142,245,0.25);
            background: rgba(39,142,245,0.10);
            padding: 10px 12px;
            border-radius: 16px;
            font-weight: 900;
            color: rgba(10,22,40,0.92);
            box-shadow: 0 12px 30px rgba(0,0,0,0.08);
          }
        </style>
        """,
        unsafe_allow_html=True,
    )


inject_styles()

# =========================================================
# QUERY PARAM HELPERS (same-tab nav)
# =========================================================
def _get_qp() -> Dict[str, List[str]]:
    try:
        qp = st.query_params  # type: ignore
        out: Dict[str, List[str]] = {}
        for k in qp.keys():
            v = qp.get_all(k)  # type: ignore
            out[k] = list(v) if isinstance(v, (list, tuple)) else [str(v)]
        return out
    except Exception:
        return st.experimental_get_query_params()


def _set_qp(**kwargs):
    try:
        current = _get_qp()
        for k in list(current.keys()):
            try:
                st.query_params.pop(k)  # type: ignore
            except Exception:
                pass
        for k, v in kwargs.items():
            if v is None:
                continue
            st.query_params[k] = str(v)  # type: ignore
    except Exception:
        clean = {k: str(v) for k, v in kwargs.items() if v is not None}
        st.experimental_set_query_params(**clean)


def qp_get_one(key: str) -> Optional[str]:
    qp = _get_qp()
    if key not in qp or len(qp[key]) == 0:
        return None
    return str(qp[key][0])


# =========================================================
# UTILITIES
# =========================================================
def slugify(name: str) -> str:
    name = (name or "").strip()
    name = SAFE_CHARS.sub("", name)
    name = name.replace("..", ".")
    return name[:80] if name else "Unknown"


def now_stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def load_json(path: str, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path: str, payload):
    ensure_dir(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)


def parse_iso_date(d: str) -> date:
    return datetime.strptime(d, "%Y-%m-%d").date()


def iso(d: date) -> str:
    return d.strftime("%Y-%m-%d")


def sha_int(text: str) -> int:
    h = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return int(h[:8], 16)


# =========================================================
# DB LAYER
# =========================================================
ensure_dir(DATABASES_ROOT)


def list_databases() -> List[str]:
    out = []
    for name in os.listdir(DATABASES_ROOT):
        p = os.path.join(DATABASES_ROOT, name)
        if os.path.isdir(p):
            out.append(name)
    out.sort()
    return out


def db_paths(db_name: str) -> Dict[str, str]:
    base = os.path.join(DATABASES_ROOT, db_name)
    portal = os.path.join(base, "portal_db")
    storage = os.path.join(base, "dicom_storage")
    return {
        "base": base,
        "portal": portal,
        "storage": storage,
        "studies": os.path.join(portal, "studies.json"),
        "schedules": os.path.join(portal, "schedules.json"),
        "sites": os.path.join(portal, "sites.json"),
        "subjects": os.path.join(portal, "subjects.json"),
        "events": os.path.join(portal, "events.json"),
    }


def init_db_if_missing(db_name: str):
    p = db_paths(db_name)
    ensure_dir(p["portal"])
    ensure_dir(p["storage"])
    for f in [p["studies"], p["schedules"], p["sites"], p["subjects"], p["events"]]:
        if not os.path.exists(f):
            save_json(f, [])


def create_new_db(db_name: str):
    db_name = slugify(db_name).replace(" ", "_")
    if not db_name:
        db_name = "DB"
    p = db_paths(db_name)
    ensure_dir(p["portal"])
    ensure_dir(p["storage"])
    save_json(p["studies"], [])
    save_json(p["schedules"], [])
    save_json(p["sites"], [])
    save_json(p["subjects"], [])
    save_json(p["events"], [])
    return db_name


# =========================================================
# SESSION STATE
# =========================================================
if "main_page" not in st.session_state:
    st.session_state.main_page = "EDC"
if "edc_page" not in st.session_state:
    st.session_state.edc_page = "EDC: Studies"
if "active_db" not in st.session_state:
    st.session_state.active_db = "Demo_DB"

if "admin_mode" not in st.session_state:
    st.session_state.admin_mode = "BUILD"
if "edit_page" not in st.session_state:
    st.session_state.edit_page = "EDIT_STUDIES"

for key in ["sel_study_id", "sel_site_id", "sel_subject_id", "sel_event_id"]:
    if key not in st.session_state:
        st.session_state[key] = None

if "demo_event_files" not in st.session_state:
    st.session_state.demo_event_files = {}

if "active_role" not in st.session_state:
    st.session_state.active_role = "Imaging Core"

# Wizard rows state
if "tp_rows" not in st.session_state:
    st.session_state.tp_rows = [
        {"name": "Baseline (V1)", "offset_days": 0, "window_days": 7, "expected_packages": "Brain MRI, MRA Head"},
        {"name": "Week 4 (V2)", "offset_days": 28, "window_days": 10, "expected_packages": "Brain MRI"},
    ]


def reset_from(level: str):
    if level == "study":
        st.session_state.sel_site_id = None
        st.session_state.sel_subject_id = None
        st.session_state.sel_event_id = None
    elif level == "site":
        st.session_state.sel_subject_id = None
        st.session_state.sel_event_id = None
    elif level == "subject":
        st.session_state.sel_event_id = None


# =========================================================
# URL SYNC
# =========================================================
def apply_qp_to_state():
    qp_main = qp_get_one("main")
    qp_edc = qp_get_one("edc")
    qp_db = qp_get_one("db")
    qp_mode = qp_get_one("mode")
    qp_edit = qp_get_one("edit")

    qp_study = qp_get_one("study")
    qp_site = qp_get_one("site")
    qp_subj = qp_get_one("subj")
    qp_event = qp_get_one("event")

    if qp_db:
        st.session_state.active_db = qp_db
    if qp_main in [k for k, _ in MAIN_PAGES]:
        st.session_state.main_page = qp_main
    if qp_edc and qp_edc in [k for k, _ in EDC_PAGES]:
        st.session_state.edc_page = qp_edc
    if qp_mode and qp_mode in [k for k, _ in ADMIN_MODES]:
        st.session_state.admin_mode = qp_mode
    if qp_edit and qp_edit in [k for k, _ in EDIT_PAGES]:
        st.session_state.edit_page = qp_edit
    if qp_study:
        st.session_state.sel_study_id = qp_study
    if qp_site:
        st.session_state.sel_site_id = qp_site
    if qp_subj:
        st.session_state.sel_subject_id = qp_subj
    if qp_event:
        st.session_state.sel_event_id = qp_event


def sync_url():
    _set_qp(
        main=st.session_state.main_page,
        edc=st.session_state.edc_page if st.session_state.main_page == "EDC" else None,
        db=st.session_state.active_db,
        mode=st.session_state.admin_mode if st.session_state.main_page == "ADMIN" else None,
        edit=st.session_state.edit_page if (st.session_state.main_page == "ADMIN" and st.session_state.admin_mode == "EDIT") else None,
        study=st.session_state.sel_study_id,
        site=st.session_state.sel_site_id,
        subj=st.session_state.sel_subject_id,
        event=st.session_state.sel_event_id,
    )


def navigate():
    sync_url()
    st.rerun()


apply_qp_to_state()

# =========================================================
# DB LOAD
# =========================================================
if st.session_state.active_db not in list_databases():
    create_new_db(st.session_state.active_db)

init_db_if_missing(st.session_state.active_db)
P = db_paths(st.session_state.active_db)

studies: List[Dict[str, Any]] = load_json(P["studies"], default=[])
schedules: List[Dict[str, Any]] = load_json(P["schedules"], default=[])
sites: List[Dict[str, Any]] = load_json(P["sites"], default=[])
subjects: List[Dict[str, Any]] = load_json(P["subjects"], default=[])
events: List[Dict[str, Any]] = load_json(P["events"], default=[])


def db_commit():
    save_json(P["studies"], studies)
    save_json(P["schedules"], schedules)
    save_json(P["sites"], sites)
    save_json(P["subjects"], subjects)
    save_json(P["events"], events)


# =========================================================
# LOOKUPS
# =========================================================
def get_study(study_id: str):
    return next((s for s in studies if s["study_id"] == study_id), None)


def get_schedule(schedule_id: str):
    return next((s for s in schedules if s["schedule_id"] == schedule_id), None)


def get_site(site_id: str):
    return next((s for s in sites if s["site_id"] == site_id), None)


def get_subject(subject_id: str):
    return next((s for s in subjects if s["subject_id"] == subject_id), None)


def get_event(event_id: str):
    return next((e for e in events if e["event_id"] == event_id), None)


# =========================================================
# ROLE-BASED UI PREVIEW (UI ONLY)
# =========================================================
def role_allows_admin() -> bool:
    return st.session_state.active_role == "Admin"


def role_allows_upload() -> bool:
    return st.session_state.active_role in ["Admin", "Site Coordinator", "Imaging Core"]


def role_allows_qc() -> bool:
    return st.session_state.active_role in ["Admin", "Imaging Core"]


def role_read_only() -> bool:
    return st.session_state.active_role == "Monitor"


# =========================================================
# SUBJECT AUTO-SEQUENCE
# =========================================================
def extract_subject_number(subject_code: str) -> Optional[int]:
    if not subject_code:
        return None
    m = re.findall(r"(\d+)", subject_code)
    if not m:
        return None
    try:
        return int(m[-1])
    except Exception:
        return None


def next_subject_code_for_site(study_id: str, site_id: str, prefix: str = "SUBJ-", pad: int = 4) -> str:
    nums = []
    for s in subjects:
        if s["study_id"] == study_id and s["site_id"] == site_id:
            n = extract_subject_number(s.get("subject_code", ""))
            if n is not None:
                nums.append(n)
    nxt = (max(nums) + 1) if nums else 1
    return f"{prefix}{str(nxt).zfill(pad)}"


# =========================================================
# EVENTS / STORAGE
# =========================================================
def build_event_key(timepoint_name: str, due_date_iso: str) -> str:
    return slugify(f"{timepoint_name}_{due_date_iso}")


def ensure_event_storage(study_code: str, site_code: str, subject_code: str, event_key: str) -> Tuple[str, str]:
    base = os.path.join(
        P["storage"],
        slugify(study_code),
        slugify(site_code),
        slugify(subject_code),
        "events",
        slugify(event_key),
    )
    uploads_dir = os.path.join(base, "uploads")
    ensure_dir(uploads_dir)
    return base, uploads_dir


def write_uploaded_files(files, out_dir: str) -> List[str]:
    ensure_dir(out_dir)
    saved = []
    for uf in files:
        filename = slugify(uf.name)
        out_path = os.path.join(out_dir, filename)
        with open(out_path, "wb") as f:
            f.write(uf.getbuffer())
        saved.append(filename)
    return saved


def extract_zip_to_folder(zip_bytes: bytes, out_dir: str):
    ensure_dir(out_dir)
    with zipfile.ZipFile(BytesIO(zip_bytes)) as z:
        z.extractall(out_dir)


def upsert_event(event_payload: Dict[str, Any]) -> None:
    existing = next((e for e in events if e["event_id"] == event_payload["event_id"]), None)
    if existing:
        existing.update(event_payload)
    else:
        events.append(event_payload)


def recompute_event_status(event: Dict[str, Any]) -> Dict[str, Any]:
    today = date.today()
    due = parse_iso_date(event["due_date"])
    window = int(event.get("window_days", 0))
    last_allowed = due + timedelta(days=window)

    real_count = 0
    if not DEMO_MODE:
        _, uploads_dir = ensure_event_storage(
            event["study_code"], event["site_code"], event["subject_code"], event["event_key"]
        )
        if os.path.exists(uploads_dir):
            real_count = len([f for f in os.listdir(uploads_dir) if os.path.isfile(os.path.join(uploads_dir, f))])

    demo_list = st.session_state.demo_event_files.get(event["event_id"], [])
    demo_count = len(demo_list) if DEMO_MODE else 0

    file_count = demo_count if DEMO_MODE else real_count
    event["file_count"] = file_count

    if file_count > 0:
        event["status"] = "Uploaded"
        if not event.get("uploaded_at"):
            event["uploaded_at"] = now_stamp()
    else:
        event["status"] = "Overdue" if today > last_allowed else "Expected"

    event["updated_at"] = now_stamp()

    if not DEMO_MODE:
        base, _ = ensure_event_storage(
            event["study_code"], event["site_code"], event["subject_code"], event["event_key"]
        )
        save_json(os.path.join(base, "metadata.json"), event)

    return event


def generate_expected_events_for_subject(subject_id: str) -> int:
    subj = get_subject(subject_id)
    if not subj:
        return 0

    study = get_study(subj["study_id"])
    site = get_site(subj["site_id"])
    sch = get_schedule(subj["schedule_id"])
    if not (study and site and sch):
        return 0

    anchor = parse_iso_date(subj["anchor_date"])
    created = 0

    for tp in sch["timepoints"]:
        tp_name = tp["name"]
        offset_days = int(tp.get("offset_days", 0))
        window_days = int(tp.get("window_days", 0))
        expected_packages = tp.get("expected_packages", [])

        due = anchor + timedelta(days=offset_days)
        due_iso = iso(due)

        event_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{subj['subject_id']}|{tp_name}|{due_iso}"))
        if next((e for e in events if e["event_id"] == event_id), None):
            continue

        event_key = build_event_key(tp_name, due_iso)

        upsert_event(
            {
                "event_id": event_id,
                "study_id": study["study_id"],
                "study_code": study["study_code"],
                "site_id": site["site_id"],
                "site_code": site["site_code"],
                "subject_id": subj["subject_id"],
                "subject_code": subj["subject_code"],
                "schedule_id": sch["schedule_id"],
                "timepoint_name": tp_name,
                "due_date": due_iso,
                "window_days": window_days,
                "expected_packages": expected_packages,
                "status": "Expected",
                "uploaded_at": None,
                "file_count": 0,
                "notes": "",
                "event_key": event_key,
                "created_at": now_stamp(),
                "updated_at": now_stamp(),
            }
        )
        created += 1

    db_commit()
    return created


def regenerate_events_for_study(study_id: str) -> int:
    count = 0
    for subj in [s for s in subjects if s["study_id"] == study_id]:
        count += generate_expected_events_for_subject(subj["subject_id"])
    for ev in events:
        if ev.get("study_id") == study_id:
            recompute_event_status(ev)
    db_commit()
    return count


# =========================================================
# UI HELPERS
# =========================================================
def page_shell_open():
    st.markdown('<div class="pageShell">', unsafe_allow_html=True)


def page_shell_close():
    st.markdown("</div>", unsafe_allow_html=True)


def status_chip(status: str) -> str:
    s = (status or "").lower()
    if s == "uploaded":
        return '<span class="chip chip-uploaded">Uploaded</span>'
    if s == "overdue":
        return '<span class="chip chip-overdue">Overdue</span>'
    return '<span class="chip chip-expected">Expected</span>'


def compliance_chip(kind: str) -> str:
    k = (kind or "").lower()
    if k == "on track":
        return '<span class="chip chip-uploaded">On Track</span>'
    if k == "at risk":
        return '<span class="chip chip-risk">At Risk</span>'
    if k == "overdue":
        return '<span class="chip chip-overdue">Overdue</span>'
    return '<span class="chip chip-expected">—</span>'


def pill_sidebar(label: str, active: bool, key: str) -> bool:
    cls = "pill-active" if active else ""
    st.sidebar.markdown(f"<div class='{cls}'>", unsafe_allow_html=True)
    clicked = st.sidebar.button(label, key=key, use_container_width=True)
    st.sidebar.markdown("</div>", unsafe_allow_html=True)
    return clicked


# =========================================================
# DEMO SEED
# =========================================================
def seed_demo_data_if_empty():
    if studies or schedules or sites or subjects or events:
        return

    study_id = str(uuid.uuid4())
    studies.append(
        {
            "study_id": study_id,
            "study_code": "NEURO-IMG-001",
            "study_name": "Multicenter Neuro Imaging Study",
            "sponsor": "Academic Consortium",
            "indication": "Neurology",
            "description": "Sample imaging EDC dataset (demo).",
            "created_at": now_stamp(),
            "updated_at": now_stamp(),
        }
    )

    schedule_id = str(uuid.uuid4())
    schedules.append(
        {
            "schedule_id": schedule_id,
            "study_id": study_id,
            "schedule_name": "Standard Imaging Schedule v1",
            "anchor_label": "Enrollment Date",
            "timepoints": [
                {"name": "Baseline (V1)", "offset_days": 0, "window_days": 7, "expected_packages": ["Brain MRI", "MRA Head"]},
                {"name": "Week 4 (V2)", "offset_days": 28, "window_days": 10, "expected_packages": ["Brain MRI"]},
                {"name": "Month 3 (V3)", "offset_days": 90, "window_days": 14, "expected_packages": ["Brain MRI", "DTI"]},
            ],
            "created_at": now_stamp(),
            "updated_at": now_stamp(),
        }
    )

    site_ids = []
    for site_code, site_name, city, pi in [
        ("SITE-0001", "Neuro Imaging Center A", "Chicago", "Dr. Nguyen"),
        ("SITE-0002", "Neuro Imaging Center B", "Houston", "Dr. Patel"),
    ]:
        sid = str(uuid.uuid4())
        site_ids.append(sid)
        sites.append(
            {
                "site_id": sid,
                "study_id": study_id,
                "site_code": site_code,
                "site_name": site_name,
                "city": city,
                "pi": pi,
                "created_at": now_stamp(),
                "updated_at": now_stamp(),
            }
        )

    today = date.today()
    subj_specs = [
        (site_ids[0], "SUBJ-0001", iso(today - timedelta(days=12))),
        (site_ids[0], "SUBJ-0002", iso(today - timedelta(days=40))),
        (site_ids[1], "SUBJ-0001", iso(today - timedelta(days=95))),
    ]

    subject_ids = []
    for site_id, subject_code, anchor_date in subj_specs:
        sub_id = str(uuid.uuid4())
        subject_ids.append(sub_id)
        subjects.append(
            {
                "subject_id": sub_id,
                "study_id": study_id,
                "site_id": site_id,
                "schedule_id": schedule_id,
                "subject_code": subject_code,
                "anchor_date": anchor_date,
                "notes": "Sample subject",
                "created_at": now_stamp(),
                "updated_at": now_stamp(),
            }
        )

    for sub_id in subject_ids:
        generate_expected_events_for_subject(sub_id)

    if DEMO_MODE and events:
        first = events[0]
        st.session_state.demo_event_files[first["event_id"]] = [f"IMG{str(i).zfill(4)}.dcm" for i in range(1, 6)]

    for e in events:
        recompute_event_status(e)

    db_commit()


seed_demo_data_if_empty()

for e in events:
    recompute_event_status(e)
db_commit()

# =========================================================
# SIDEBAR NAV
# =========================================================
def sidebar_main_nav():
    total_studies = len(studies)
    overdue = sum(1 for e in events if e.get("status") == "Overdue")

    st.sidebar.markdown("### Navigation")
    st.sidebar.markdown(f"<div class='muted'>Active DB: <b>{st.session_state.active_db}</b></div>", unsafe_allow_html=True)

    if pill_sidebar(f"EDC • {total_studies} studies", st.session_state.main_page == "EDC", "pill_EDC"):
        st.session_state.main_page = "EDC"
        navigate()

    if role_allows_admin():
        if pill_sidebar(f"Admin Portal • {overdue} overdue", st.session_state.main_page == "ADMIN", "pill_ADMIN"):
            st.session_state.main_page = "ADMIN"
            navigate()


def sidebar_context_nav():
    st.sidebar.divider()

    if st.session_state.main_page == "EDC":
        st.sidebar.markdown("### EDC")
        for key, label in EDC_PAGES:
            active = st.session_state.edc_page == key
            if pill_sidebar(label, active, f"sb_edc_{key}"):
                st.session_state.edc_page = key
                navigate()

    elif st.session_state.main_page == "ADMIN":
        st.sidebar.markdown("### Admin Portal")
        st.sidebar.markdown("<div class='muted'>Mode</div>", unsafe_allow_html=True)

        for mode, label in ADMIN_MODES:
            active = st.session_state.admin_mode == mode
            if pill_sidebar(label, active, f"sb_admin_mode_{mode}"):
                st.session_state.admin_mode = mode
                navigate()

        if st.session_state.admin_mode == "EDIT":
            st.sidebar.markdown("<div class='muted'>Edit</div>", unsafe_allow_html=True)
            for key, label in EDIT_PAGES:
                active = st.session_state.edit_page == key
                if pill_sidebar(label, active, f"sb_edit_{key}"):
                    st.session_state.edit_page = key
                    navigate()


def sidebar_db_selector():
    st.sidebar.divider()
    dbs = list_databases() or [st.session_state.active_db]
    sel_db = st.sidebar.selectbox(
        "Switch Active Database",
        options=dbs,
        index=dbs.index(st.session_state.active_db) if st.session_state.active_db in dbs else 0,
        help="In DEMO_MODE, switching is allowed but editing is disabled.",
        key="sb_db_selector",
    )
    if sel_db != st.session_state.active_db:
        st.session_state.active_db = sel_db
        init_db_if_missing(sel_db)
        st.session_state.sel_study_id = None
        st.session_state.sel_site_id = None
        st.session_state.sel_subject_id = None
        st.session_state.sel_event_id = None
        navigate()


def sidebar_footer():
    st.sidebar.divider()
    st.sidebar.markdown("<div class='muted'>Role (UI preview)</div>", unsafe_allow_html=True)
    role = st.sidebar.selectbox(
        " ",
        ["Admin", "Imaging Core", "Site Coordinator", "Monitor"],
        index=["Admin", "Imaging Core", "Site Coordinator", "Monitor"].index(st.session_state.active_role),
        key="sb_role_selector",
    )
    st.session_state.active_role = role

    if DEMO_MODE:
        st.sidebar.markdown("<div class='muted' style='margin-top:8px;'>Demo Mode: <b>ON</b></div>", unsafe_allow_html=True)
    else:
        st.sidebar.markdown("<div class='muted' style='margin-top:8px;'>Demo Mode: <b>OFF</b></div>", unsafe_allow_html=True)


sidebar_main_nav()
sidebar_context_nav()
sidebar_db_selector()
sidebar_footer()

# =========================================================
# TOP HEADER
# =========================================================
def breadcrumbs():
    if st.session_state.main_page != "EDC":
        return
    s = get_study(st.session_state.sel_study_id) if st.session_state.sel_study_id else None
    si = get_site(st.session_state.sel_site_id) if st.session_state.sel_site_id else None
    su = get_subject(st.session_state.sel_subject_id) if st.session_state.sel_subject_id else None
    ev = get_event(st.session_state.sel_event_id) if st.session_state.sel_event_id else None
    crumbs = ["EDC"]
    if s:
        crumbs.append(s["study_code"])
    if si:
        crumbs.append(si["site_code"])
    if su:
        crumbs.append(su["subject_code"])
    if ev:
        crumbs.append(ev["timepoint_name"])
    st.markdown(f"<div class='crumbs'>{'  ›  '.join(crumbs)}</div>", unsafe_allow_html=True)


st.markdown("<div class='topwrap'><div class='topinner'>", unsafe_allow_html=True)
st.markdown(f"## {APP_TITLE}")
st.markdown(
    f"<div class='muted'>UI-first imaging EDC • Active DB: <b>{st.session_state.active_db}</b> • Role: <b>{st.session_state.active_role}</b></div>",
    unsafe_allow_html=True,
)
breadcrumbs()
st.markdown("</div></div>", unsafe_allow_html=True)

if DEMO_MODE:
    st.markdown(
        "<div class='banner-demo'>Demo Environment — Sample Data (Editing Disabled • Uploads Non-Persistent)</div>",
        unsafe_allow_html=True,
    )

# =========================================================
# VIEWER MOCKS
# =========================================================
def list_uploaded_files_for_event(ev: Dict[str, Any]) -> Tuple[str, List[str]]:
    _, uploads_dir = ensure_event_storage(ev["study_code"], ev["site_code"], ev["subject_code"], ev["event_key"])
    if DEMO_MODE:
        files = sorted(st.session_state.demo_event_files.get(ev["event_id"], []))
        return uploads_dir, files

    files = []
    if os.path.exists(uploads_dir):
        files = sorted([f for f in os.listdir(uploads_dir) if os.path.isfile(os.path.join(uploads_dir, f))])
    return uploads_dir, files


def make_mock_slice(event_id: str, slice_idx: int, w: int, h: int, wl: int, ww: int, invert: bool, overlay: str) -> Image.Image:
    seed = sha_int(f"{event_id}|{slice_idx}|{w}x{h}")
    img = Image.new("L", (w, h), color=0)
    px = img.load()

    a = (seed % 97) + 23
    b = ((seed // 3) % 83) + 17
    c = ((seed // 7) % 61) + 9

    lo = max(0, wl - ww // 2)
    hi = min(255, wl + ww // 2)
    denom = max(1, (hi - lo))

    for y in range(h):
        for x in range(w):
            v = (x * a + y * b + (x ^ y) * c) % 256
            v2 = int((v - lo) * 255 / denom)
            v2 = 0 if v2 < 0 else 255 if v2 > 255 else v2
            if invert:
                v2 = 255 - v2
            px[x, y] = v2

    rgb = img.convert("RGB")
    draw = ImageDraw.Draw(rgb)
    draw.rectangle((0, 0, w, 34), fill=(17, 24, 39, 230))
    draw.text((10, 9), overlay, fill=(255, 255, 255))
    return rgb


def mock_uid(prefix: str, seed_text: str) -> str:
    seed = sha_int(seed_text)
    return f"{prefix}.{seed % 1000}.{(seed//7)%10000}.{(seed//13)%100000}.{(seed//29)%1000000}"


# =========================================================
# COMPLIANCE HELPERS
# =========================================================
def subject_compliance(subject_id: str) -> Tuple[str, Dict[str, int]]:
    evs = [e for e in events if e["subject_id"] == subject_id]
    counts = {
        "total": len(evs),
        "uploaded": sum(1 for e in evs if e.get("status") == "Uploaded"),
        "expected": sum(1 for e in evs if e.get("status") == "Expected"),
        "overdue": sum(1 for e in evs if e.get("status") == "Overdue"),
    }
    if counts["overdue"] > 0:
        return "Overdue", counts

    try:
        soon = date.today() + timedelta(days=7)
        if any(parse_iso_date(e["due_date"]) <= soon and e.get("status") == "Expected" for e in evs):
            return "At Risk", counts
    except Exception:
        pass

    return "On Track", counts


def study_summary(study_id: str) -> Dict[str, Any]:
    st_sites = [x for x in sites if x["study_id"] == study_id]
    st_subjects = [x for x in subjects if x["study_id"] == study_id]
    st_events = [x for x in events if x["study_id"] == study_id]
    uploaded = sum(1 for e in st_events if e.get("status") == "Uploaded")
    overdue = sum(1 for e in st_events if e.get("status") == "Overdue")
    expected = sum(1 for e in st_events if e.get("status") == "Expected")

    next_due = "—"
    try:
        future_expected = sorted(
            [parse_iso_date(e["due_date"]) for e in st_events if e.get("status") == "Expected"],
            key=lambda d: d,
        )
        if future_expected:
            next_due = future_expected[0].strftime("%Y-%m-%d")
    except Exception:
        pass

    pct_uploaded = 0.0 if len(st_events) == 0 else uploaded / max(1, len(st_events))
    return {
        "sites": len(st_sites),
        "subjects": len(st_subjects),
        "events": len(st_events),
        "uploaded": uploaded,
        "expected": expected,
        "overdue": overdue,
        "pct_uploaded": pct_uploaded,
        "next_due": next_due,
    }


# =========================================================
# EDC PAGES
# =========================================================
def edc_studies():
    page_shell_open()

    with st.container(border=True):
        st.markdown("### Studies")
        st.markdown("<div class='muted'>Select a study to drill down.</div>", unsafe_allow_html=True)
        q = st.text_input("Search", placeholder="study code, sponsor, name", key="edc_studies_search")

    if not studies:
        with st.container(border=True):
            st.info("No studies found in this database.")
        page_shell_close()
        return

    with st.container(border=True):
        total_sites = len(sites)
        total_subjects = len(subjects)
        total_events = len(events)
        uploaded = sum(1 for e in events if e.get("status") == "Uploaded")
        overdue = sum(1 for e in events if e.get("status") == "Overdue")
        pct = 0 if total_events == 0 else uploaded / max(1, total_events)

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Studies", len(studies))
        c2.metric("Sites", total_sites)
        c3.metric("Subjects", total_subjects)
        c4.metric("Overdue Events", overdue)

        st.progress(pct)
        st.markdown(
            f"<div class='muted'>Uploaded: <b>{uploaded}</b> • Total Events: <b>{total_events}</b> • Upload Completion: <b>{int(pct*100)}%</b></div>",
            unsafe_allow_html=True,
        )

    for s in sorted(studies, key=lambda x: x["study_code"]):
        if q.strip():
            qq = q.lower()
            blob = f"{s.get('study_code','')} {s.get('study_name','')} {s.get('sponsor','')}".lower()
            if qq not in blob:
                continue

        summ = study_summary(s["study_id"])
        with st.container(border=True):
            c1, c2 = st.columns([0.76, 0.24], gap="medium")
            with c1:
                st.markdown(f"**{s['study_code']} — {s['study_name']}**")
                st.markdown(
                    f"<div class='muted'>Sponsor: <b>{s.get('sponsor','—') or '—'}</b> • Indication: <b>{s.get('indication','—') or '—'}</b></div>",
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f"<div class='muted'>Sites: <b>{summ['sites']}</b> • Subjects: <b>{summ['subjects']}</b> • Events: <b>{summ['events']}</b> • Next Due: <b>{summ['next_due']}</b></div>",
                    unsafe_allow_html=True,
                )
                st.progress(min(1.0, float(summ["pct_uploaded"])))
            with c2:
                if st.button("Open →", key=f"study_open_{s['study_id']}", use_container_width=True):
                    st.session_state.sel_study_id = s["study_id"]
                    reset_from("study")
                    st.session_state.edc_page = "EDC: Sites"
                    navigate()

    page_shell_close()


def edc_sites():
    page_shell_open()

    if not st.session_state.sel_study_id:
        with st.container(border=True):
            st.info("Select a Study first.")
        page_shell_close()
        return

    study = get_study(st.session_state.sel_study_id)
    if not study:
        with st.container(border=True):
            st.warning("Study not found.")
        page_shell_close()
        return

    with st.container(border=True):
        st.markdown("### Sites")
        st.markdown(f"<div class='muted'>Study: <b>{study['study_code']}</b></div>", unsafe_allow_html=True)
        q = st.text_input("Search", placeholder="site code, name, city, PI", key="edc_sites_search")

    study_sites = [x for x in sites if x["study_id"] == study["study_id"]]
    if not study_sites:
        with st.container(border=True):
            st.warning("No sites for this study.")
        page_shell_close()
        return

    summ = study_summary(study["study_id"])
    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Sites", summ["sites"])
        c2.metric("Subjects", summ["subjects"])
        c3.metric("Events", summ["events"])
        c4.metric("Overdue", summ["overdue"])
        st.progress(min(1.0, float(summ["pct_uploaded"])))
        st.markdown(
            f"<div class='muted'>Upload Completion: <b>{int(summ['pct_uploaded']*100)}%</b> • Next Due: <b>{summ['next_due']}</b></div>",
            unsafe_allow_html=True,
        )

    for si in sorted(study_sites, key=lambda x: x["site_code"]):
        if q.strip():
            qq = q.lower()
            blob = f"{si.get('site_code','')} {si.get('site_name','')} {si.get('city','')} {si.get('pi','')}".lower()
            if qq not in blob:
                continue

        site_subjects = [x for x in subjects if x["study_id"] == study["study_id"] and x["site_id"] == si["site_id"]]
        site_events = [x for x in events if x["study_id"] == study["study_id"] and x["site_id"] == si["site_id"]]
        overdue = sum(1 for e in site_events if e.get("status") == "Overdue")
        uploaded = sum(1 for e in site_events if e.get("status") == "Uploaded")
        pct = 0 if len(site_events) == 0 else uploaded / max(1, len(site_events))

        with st.container(border=True):
            c1, c2 = st.columns([0.76, 0.24], gap="medium")
            with c1:
                st.markdown(f"**{si['site_code']} — {si['site_name']}**")
                st.markdown(
                    f"<div class='muted'>{si.get('city','—') or '—'} • PI: <b>{si.get('pi','—') or '—'}</b></div>",
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f"<div class='muted'>Subjects: <b>{len(site_subjects)}</b> • Events: <b>{len(site_events)}</b> • Overdue: <b>{overdue}</b></div>",
                    unsafe_allow_html=True,
                )
                st.progress(min(1.0, float(pct)))
            with c2:
                if st.button("Open Site →", key=f"site_open_{si['site_id']}", use_container_width=True):
                    st.session_state.sel_site_id = si["site_id"]
                    reset_from("site")
                    st.session_state.edc_page = "EDC: Subjects"
                    navigate()

    page_shell_close()


def edc_subjects():
    page_shell_open()

    if not (st.session_state.sel_study_id and st.session_state.sel_site_id):
        with st.container(border=True):
            st.info("Select Study → Site first.")
        page_shell_close()
        return

    study = get_study(st.session_state.sel_study_id)
    site = get_site(st.session_state.sel_site_id)
    if not (study and site):
        with st.container(border=True):
            st.warning("Selection not found.")
        page_shell_close()
        return

    with st.container(border=True):
        st.markdown("### Subjects")
        st.markdown(
            f"<div class='muted'>Study: <b>{study['study_code']}</b> • Site: <b>{site['site_code']}</b></div>",
            unsafe_allow_html=True,
        )
        q = st.text_input("Search", placeholder="subject id", key="edc_subjects_search")

    site_subjects = [x for x in subjects if x["study_id"] == study["study_id"] and x["site_id"] == site["site_id"]]
    if not site_subjects:
        with st.container(border=True):
            st.warning("No subjects for this site.")
        page_shell_close()
        return

    with st.container(border=True):
        site_events = [e for e in events if e["study_id"] == study["study_id"] and e["site_id"] == site["site_id"]]
        uploaded = sum(1 for e in site_events if e.get("status") == "Uploaded")
        overdue = sum(1 for e in site_events if e.get("status") == "Overdue")
        pct = 0 if len(site_events) == 0 else uploaded / max(1, len(site_events))
        c1, c2, c3 = st.columns(3)
        c1.metric("Subjects", len(site_subjects))
        c2.metric("Overdue Events", overdue)
        c3.metric("Upload Completion", f"{int(pct*100)}%")
        st.progress(min(1.0, float(pct)))

    for su in sorted(site_subjects, key=lambda x: x["subject_code"]):
        if q.strip() and q.lower() not in su["subject_code"].lower():
            continue

        sch = get_schedule(su["schedule_id"])
        kind, counts = subject_compliance(su["subject_id"])

        with st.container(border=True):
            c1, c2 = st.columns([0.76, 0.24], gap="medium")
            with c1:
                st.markdown(f"**{su['subject_code']}**")
                st.markdown(
                    f"<div class='muted'>Anchor: <b>{su.get('anchor_date','—')}</b> • Schedule: <b>{(sch.get('schedule_name','—') if sch else '—')}</b></div>",
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f"<div class='muted'>Events: <b>{counts['total']}</b> • Uploaded: <b>{counts['uploaded']}</b> • Expected: <b>{counts['expected']}</b> • Overdue: <b>{counts['overdue']}</b></div>",
                    unsafe_allow_html=True,
                )
                st.markdown(compliance_chip(kind), unsafe_allow_html=True)
            with c2:
                if st.button("Open Subject →", key=f"subj_open_{su['subject_id']}", use_container_width=True):
                    st.session_state.sel_subject_id = su["subject_id"]
                    reset_from("subject")
                    st.session_state.edc_page = "EDC: Visits"
                    navigate()

    page_shell_close()


def list_events_for_subject(study_id: str, site_id: str, subject_id: str) -> List[Dict[str, Any]]:
    out = [e for e in events if e["study_id"] == study_id and e["site_id"] == site_id and e["subject_id"] == subject_id]
    out.sort(key=lambda x: (x["due_date"], x["timepoint_name"]))
    return out


def edc_visits():
    page_shell_open()

    if not (st.session_state.sel_study_id and st.session_state.sel_site_id and st.session_state.sel_subject_id):
        with st.container(border=True):
            st.info("Select Study → Site → Subject first.")
        page_shell_close()
        return

    study = get_study(st.session_state.sel_study_id)
    site = get_site(st.session_state.sel_site_id)
    subj = get_subject(st.session_state.sel_subject_id)
    if not (study and site and subj):
        with st.container(border=True):
            st.warning("Selection not found.")
        page_shell_close()
        return

    kind, counts = subject_compliance(subj["subject_id"])

    with st.container(border=True):
        st.markdown("### Imaging Events / Timepoints")
        st.markdown(
            f"<div class='muted'>Study: <b>{study['study_code']}</b> • Site: <b>{site['site_code']}</b> • Subject: <b>{subj['subject_code']}</b></div>",
            unsafe_allow_html=True,
        )

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Events", counts["total"])
        c2.metric("Uploaded", counts["uploaded"])
        c3.metric("Expected", counts["expected"])
        c4.metric("Overdue", counts["overdue"])
        st.markdown(compliance_chip(kind), unsafe_allow_html=True)

        filter_status = st.multiselect(
            "Filter Status",
            ["Expected", "Uploaded", "Overdue"],
            default=["Expected", "Uploaded", "Overdue"],
            key="visits_filter_status",
        )

    evs = list_events_for_subject(study["study_id"], site["site_id"], subj["subject_id"])
    if not evs:
        with st.container(border=True):
            st.warning("No events generated yet.")
        page_shell_close()
        return

    for ev in evs:
        if ev.get("status") not in filter_status:
            continue

        packs = ev.get("expected_packages", []) or []
        packs_display = ", ".join(packs) if packs else "—"

        with st.container(border=True):
            top = st.columns([0.72, 0.28], gap="medium")
            with top[0]:
                st.markdown(f"**{ev['timepoint_name']}**")
                st.markdown(f"<div class='muted'>Expected: <b>{packs_display}</b></div>", unsafe_allow_html=True)
                st.markdown(
                    f"<div class='muted'>Due: <b>{ev['due_date']}</b> • Window: <b>±{ev.get('window_days',0)}d</b> • Files: <b>{ev.get('file_count',0)}</b></div>",
                    unsafe_allow_html=True,
                )
                st.markdown(status_chip(ev.get("status", "Expected")), unsafe_allow_html=True)
            with top[1]:
                if st.button("Open Viewer →", key=f"ev_view_{ev['event_id']}", use_container_width=True):
                    st.session_state.sel_event_id = ev["event_id"]
                    st.session_state.edc_page = "EDC: Viewer"
                    navigate()

    page_shell_close()


def edc_viewer():
    page_shell_open()

    with st.container(border=True):
        st.markdown("### DICOM Viewer (UI Scaffold)")
        st.markdown("<div class='muted'>Mock slices + metadata panel. Parsing happens in imaging backend.</div>", unsafe_allow_html=True)

    if not st.session_state.sel_event_id:
        with st.container(border=True):
            st.info("Select an Event first.")
        page_shell_close()
        return

    ev = get_event(st.session_state.sel_event_id)
    if not ev:
        with st.container(border=True):
            st.warning("Event not found.")
        page_shell_close()
        return

    left, right = st.columns([0.36, 0.64], gap="large")

    with left:
        with st.container(border=True):
            st.markdown(f"**{ev['timepoint_name']}**")
            st.markdown(
                f"<div class='muted'>Study <b>{ev['study_code']}</b> • Site <b>{ev['site_code']}</b> • Subject <b>{ev['subject_code']}</b></div>",
                unsafe_allow_html=True,
            )
            st.markdown(f"<div class='muted'>Due <b>{ev['due_date']}</b></div>", unsafe_allow_html=True)
            st.markdown(status_chip(ev.get("status", "Expected")), unsafe_allow_html=True)

            st.write("")
            st.markdown("**Metadata**")
            meta = {
                "Modality": "MR",
                "Study UID": mock_uid("1.2.840.113619", ev["event_id"]),
                "Series UID": mock_uid("1.2.840.113619.2", ev["event_id"] + "|series"),
                "Acq Date": ev["due_date"],
            }
            for k, v in meta.items():
                st.markdown(f"<div class='muted'>{k}: <b>{v}</b></div>", unsafe_allow_html=True)

            st.write("")
            st.markdown("**Upload / Files**")

            uploads_dir, files = list_uploaded_files_for_event(ev)
            st.markdown(
                f"<div class='muted'>Storage path<br><span style='font-size:11px;'>{uploads_dir}</span></div>",
                unsafe_allow_html=True,
            )

            if role_read_only():
                st.info("Monitor view: Upload disabled (UI preview).")
            else:
                if role_allows_upload():
                    upload_mode = st.selectbox(
                        "Upload type",
                        ["DICOM files (multiple)", "ZIP of folder"],
                        key="viewer_upload_mode",
                    )

                    if DEMO_MODE:
                        st.markdown("<div class='muted'>Uploads are simulated in Demo Mode.</div>", unsafe_allow_html=True)

                    if upload_mode == "DICOM files (multiple)":
                        up_files = st.file_uploader(
                            "Select files",
                            accept_multiple_files=True,
                            type=None,
                            key="viewer_files",
                        )
                        if st.button("Save Uploads", type="primary", use_container_width=True, key="viewer_save_uploads"):
                            if not up_files:
                                st.error("Select one or more files.")
                            else:
                                if DEMO_MODE:
                                    lst = st.session_state.demo_event_files.get(ev["event_id"], [])
                                    lst = list(dict.fromkeys(lst + [slugify(f.name) for f in up_files]))
                                    st.session_state.demo_event_files[ev["event_id"]] = lst
                                else:
                                    write_uploaded_files(up_files, uploads_dir)

                                recompute_event_status(ev)
                                if not DEMO_MODE:
                                    db_commit()
                                st.success("Upload saved ✅")
                                st.rerun()
                    else:
                        zipf = st.file_uploader("Select ZIP", accept_multiple_files=False, type=["zip"], key="viewer_zip")
                        if st.button("Extract ZIP", type="primary", use_container_width=True, key="viewer_extract_zip"):
                            if not zipf:
                                st.error("Select a ZIP file.")
                            else:
                                if DEMO_MODE:
                                    lst = st.session_state.demo_event_files.get(ev["event_id"], [])
                                    lst = list(dict.fromkeys(lst + [f"EXTRACTED_{i:04d}.dcm" for i in range(1, 9)]))
                                    st.session_state.demo_event_files[ev["event_id"]] = lst
                                else:
                                    extract_zip_to_folder(zipf.getvalue(), uploads_dir)

                                recompute_event_status(ev)
                                if not DEMO_MODE:
                                    db_commit()
                                st.success("ZIP processed ✅")
                                st.rerun()

            st.write("")
            uploads_dir, files = list_uploaded_files_for_event(ev)
            if not files:
                st.info("No files uploaded yet.")
            else:
                st.write(files[:30])
                if len(files) > 30:
                    st.markdown(f"<div class='muted'>+ {len(files)-30} more</div>", unsafe_allow_html=True)

            st.write("")
            st.markdown("**QC Notes**")
            if role_allows_qc():
                st.text_area(" ", placeholder="Reviewer notes (demo)", height=110, key=f"qc_{ev['event_id']}")
                cA, cB = st.columns(2)
                cA.button("Mark QC Pass (mock)", key=f"qc_pass_{ev['event_id']}", use_container_width=True)
                cB.button("Request Re-Upload (mock)", key=f"qc_rerun_{ev['event_id']}", use_container_width=True)
            else:
                st.info("QC tools hidden for this role (UI preview).")

    with right:
        with st.container(border=True):
            presets = {
                "Brain": (120, 180),
                "Soft Tissue": (80, 250),
                "Bone": (200, 400),
                "Custom": None,
            }
            r1, r2, r3, r4 = st.columns(4)
            preset = r1.selectbox("Preset", list(presets.keys()), index=0, key="viewer_preset")
            invert = r2.toggle("Invert", value=False, key="viewer_invert")
            zoom = r3.slider("Zoom", min_value=1, max_value=4, value=2, key="viewer_zoom")
            show_thumbs = r4.toggle("Thumbnails", value=True, key="viewer_thumbs")

            if preset != "Custom":
                wl_default, ww_default = presets[preset]  # type: ignore
            else:
                wl_default, ww_default = (120, 180)

            wl = st.slider("WL", min_value=0, max_value=255, value=int(wl_default), key="viewer_wl")
            ww = st.slider("WW", min_value=1, max_value=512, value=int(ww_default), key="viewer_ww")

            slice_count = ev.get("file_count", 0)
            slice_count = 64 if slice_count <= 0 else max(8, min(240, int(slice_count)))
            slice_idx = st.slider("Slice", min_value=1, max_value=slice_count, value=min(5, slice_count), key="viewer_slice")

            w, h = 320 * zoom, 320 * zoom
            overlay = f"{ev['study_code']} | {ev['site_code']} | {ev['subject_code']} | {ev['timepoint_name']} | SL {slice_idx}/{slice_count}"
            img = make_mock_slice(ev["event_id"], slice_idx, w, h, wl=wl, ww=ww, invert=invert, overlay=overlay)
            st.image(img, use_container_width=True)

            if show_thumbs:
                st.write("")
                st.markdown("**Thumbnails**")
                thumb_cols = st.columns(6)
                base_idx = max(1, slice_idx - 3)
                for i in range(6):
                    idx = min(slice_count, base_idx + i)
                    timg = make_mock_slice(ev["event_id"], idx, 120, 120, wl=wl, ww=ww, invert=invert, overlay=f"SL {idx}")
                    with thumb_cols[i]:
                        st.image(timg, use_container_width=True)

    page_shell_close()


# =========================================================
# ADMIN PORTAL
# =========================================================
def admin_metrics():
    overdue = sum(1 for e in events if e.get("status") == "Overdue")
    uploaded = sum(1 for e in events if e.get("status") == "Uploaded")
    expected = sum(1 for e in events if e.get("status") == "Expected")

    with st.container(border=True):
        st.markdown("### Admin Portal")
        st.markdown("<div class='muted'>Build and maintain study structures and imaging schedules.</div>", unsafe_allow_html=True)
        st.markdown(
            f"<div class='muted'>Studies: <b>{len(studies)}</b> • Schedules: <b>{len(schedules)}</b> • Sites: <b>{len(sites)}</b> • Subjects: <b>{len(subjects)}</b> • Events: <b>{len(events)}</b></div>",
            unsafe_allow_html=True,
        )
        st.markdown(
            f"<div class='muted'>Event Status: Uploaded <b>{uploaded}</b> • Expected <b>{expected}</b> • Overdue <b>{overdue}</b></div>",
            unsafe_allow_html=True,
        )


def wizard_completion() -> Tuple[int, int, float, List[bool]]:
    has_db = st.session_state.active_db in list_databases()
    has_study = len(studies) > 0
    has_schedule = len(schedules) > 0
    has_site = len(sites) > 0
    has_subject = len(subjects) > 0
    has_events = len(events) > 0
    checks = [has_db, has_study, has_schedule, has_site, has_subject, has_events]
    done = sum(1 for x in checks if x)
    total = len(checks)
    pct = done / total if total else 0
    return done, total, pct, checks


def admin_build_header():
    with st.container(border=True):
        st.markdown("### Build Walkthrough (Connected Wizard)")
        st.markdown("<div class='muted'>One connected workflow. Sections are sequential; use the progress bar as your guide.</div>", unsafe_allow_html=True)
        done, total, pct, checks = wizard_completion()
        st.progress(pct)
        st.markdown(f"<div class='muted'><b>{done}/{total}</b> completed</div>", unsafe_allow_html=True)

        labels = ["Create Database", "Create Study", "Create Schedule", "Create Sites", "Enroll Subjects", "Generate Events"]
        for i, label in enumerate(labels):
            mark = "✅" if checks[i] else "⬜"
            st.markdown(f"<div class='muted' style='margin:2px 0;'><b>{mark} {i+1}. {label}</b></div>", unsafe_allow_html=True)


def admin_step_db():
    enabled = (not DEMO_MODE)

    with st.container(border=True):
        st.markdown("### 1) Create Database")
        st.markdown("<div class='muted'>Creates a new database under /databases.</div>", unsafe_allow_html=True)

        new_name = st.text_input("New database name", placeholder="e.g., NEURO_Imaging_Q1_2026", disabled=not enabled, key="admin_new_db_name")

        if st.button("Create Database", type="primary", use_container_width=True, disabled=not enabled, key="admin_create_db_btn"):
            if not new_name.strip():
                st.error("Enter a database name.")
            else:
                created = create_new_db(new_name.strip())
                st.session_state.active_db = created
                init_db_if_missing(created)
                st.success(f"Created DB: {created}")
                navigate()

        if DEMO_MODE:
            st.info("Demo Mode: Database creation is disabled.")


def admin_step_study():
    enabled = (not DEMO_MODE)

    with st.container(border=True):
        st.markdown("### 2) Create Study")
        st.markdown("<div class='muted'>Defines the top-level container for sites, subjects, and schedules.</div>", unsafe_allow_html=True)

        c1, c2 = st.columns(2)
        study_code = c1.text_input("Study Code", placeholder="e.g., NEURO-IMG-001", disabled=not enabled, key="admin_study_code")
        study_name = c2.text_input("Study Name", placeholder="e.g., Multicenter Neuro Imaging Study", disabled=not enabled, key="admin_study_name")

        c3, c4 = st.columns(2)
        sponsor = c3.text_input("Sponsor", placeholder="e.g., Academic Consortium", disabled=not enabled, key="admin_study_sponsor")
        indication = c4.text_input("Indication", placeholder="e.g., Neurology", disabled=not enabled, key="admin_study_indication")

        desc = st.text_area("Description", placeholder="Optional", disabled=not enabled, key="admin_study_desc")

        if st.button("Create Study", type="primary", use_container_width=True, disabled=not enabled, key="admin_create_study_btn"):
            if not study_code.strip() or not study_name.strip():
                st.error("Study Code and Study Name are required.")
            else:
                sid = str(uuid.uuid4())
                studies.append(
                    {
                        "study_id": sid,
                        "study_code": slugify(study_code),
                        "study_name": study_name.strip(),
                        "sponsor": sponsor.strip(),
                        "indication": indication.strip(),
                        "description": desc.strip(),
                        "created_at": now_stamp(),
                        "updated_at": now_stamp(),
                    }
                )
                db_commit()
                st.session_state.sel_study_id = sid
                st.success("Study created ✅")
                navigate()

        if DEMO_MODE:
            st.info("Demo Mode: Study creation is disabled.")


def admin_step_schedule():
    enabled = (not DEMO_MODE)

    with st.container(border=True):
        st.markdown("### 3) Create Schedule")
        st.markdown("<div class='muted'>Defines expected imaging timepoints (offset + window) and packages.</div>", unsafe_allow_html=True)

        if not studies:
            st.warning("Create a study first.")
            return

        study_opts = [(s["study_id"], f'{s["study_code"]} — {s["study_name"]}') for s in studies]
        study_map = {k: v for k, v in study_opts}

        default_idx = 0
        if st.session_state.sel_study_id:
            for i, (sid, _) in enumerate(study_opts):
                if sid == st.session_state.sel_study_id:
                    default_idx = i
                    break

        study_id = st.selectbox(
            "Study",
            options=[x[0] for x in study_opts],
            format_func=lambda x: study_map[x],
            index=default_idx,
            disabled=not enabled,
            key="admin_schedule_study_select",
        )

        schedule_name = st.text_input("Schedule Name", placeholder="e.g., Standard Imaging Schedule v1", disabled=not enabled, key="admin_schedule_name")
        anchor_label = st.text_input("Anchor Label", value="Enrollment Date", disabled=not enabled, key="admin_schedule_anchor_label")

        st.markdown("**Timepoints**")
        st.markdown("<div class='muted'>Add timepoints (offset + window) and expected packages.</div>", unsafe_allow_html=True)

        for idx, row in enumerate(st.session_state.tp_rows):
            with st.container(border=True):
                a, b, c = st.columns([0.50, 0.25, 0.25])
                row["name"] = a.text_input("Timepoint Name", value=row["name"], key=f"tp_name_{idx}", disabled=not enabled)
                row["offset_days"] = b.number_input("Offset Days", value=int(row["offset_days"]), step=1, key=f"tp_off_{idx}", disabled=not enabled)
                row["window_days"] = c.number_input("Window Days", value=int(row["window_days"]), step=1, key=f"tp_win_{idx}", disabled=not enabled)
                row["expected_packages"] = st.text_input("Expected Packages (comma-separated)", value=row["expected_packages"], key=f"tp_pkg_{idx}", disabled=not enabled)
                if st.button("Remove", key=f"tp_remove_{idx}", disabled=not enabled):
                    st.session_state.tp_rows.pop(idx)
                    st.rerun()

        cols = st.columns([0.35, 0.35, 0.30])
        if cols[0].button("Add Timepoint", use_container_width=True, disabled=not enabled, key="admin_add_timepoint_btn"):
            st.session_state.tp_rows.append({"name": "New Timepoint", "offset_days": 0, "window_days": 7, "expected_packages": "Brain MRI"})
            st.rerun()

        if cols[1].button("Save Schedule", type="primary", use_container_width=True, disabled=not enabled, key="admin_save_schedule_btn"):
            if not schedule_name.strip():
                st.error("Schedule name is required.")
                return

            timepoints = []
            for r in st.session_state.tp_rows:
                nm = (r.get("name") or "").strip()
                if not nm:
                    continue
                pkgs = [p.strip() for p in (r.get("expected_packages") or "").split(",") if p.strip()]
                timepoints.append(
                    {
                        "name": nm,
                        "offset_days": int(r.get("offset_days", 0)),
                        "window_days": int(r.get("window_days", 0)),
                        "expected_packages": pkgs,
                    }
                )

            if not timepoints:
                st.error("Add at least one timepoint.")
                return

            sch_id = str(uuid.uuid4())
            schedules.append(
                {
                    "schedule_id": sch_id,
                    "study_id": study_id,
                    "schedule_name": schedule_name.strip(),
                    "anchor_label": anchor_label.strip() or "Anchor Date",
                    "timepoints": timepoints,
                    "created_at": now_stamp(),
                    "updated_at": now_stamp(),
                }
            )
            db_commit()
            st.success("Schedule saved ✅")
            navigate()

        if DEMO_MODE:
            st.info("Demo Mode: Schedule creation/editing is disabled.")


def admin_step_sites():
    enabled = (not DEMO_MODE)

    with st.container(border=True):
        st.markdown("### 4) Create Sites")
        st.markdown("<div class='muted'>Add one or more sites under a study.</div>", unsafe_allow_html=True)

        if not studies:
            st.warning("Create a study first.")
            return

        study_opts = [(s["study_id"], f'{s["study_code"]} — {s["study_name"]}') for s in studies]
        study_map = {k: v for k, v in study_opts}

        study_id = st.selectbox(
            "Study",
            options=[x[0] for x in study_opts],
            format_func=lambda x: study_map[x],
            disabled=not enabled,
            key="admin_sites_study_select",
        )

        c1, c2 = st.columns(2)
        site_code = c1.text_input("Site Code", placeholder="e.g., SITE-0001", disabled=not enabled, key="admin_site_code")
        site_name = c2.text_input("Site Name", placeholder="e.g., Neuro Imaging Center A", disabled=not enabled, key="admin_site_name")

        c3, c4 = st.columns(2)
        city = c3.text_input("City", placeholder="e.g., Chicago", disabled=not enabled, key="admin_site_city")
        pi = c4.text_input("PI", placeholder="e.g., Dr. Nguyen", disabled=not enabled, key="admin_site_pi")

        if st.button("Add Site", type="primary", use_container_width=True, disabled=not enabled, key="admin_add_site_btn"):
            if not site_code.strip() or not site_name.strip():
                st.error("Site Code and Site Name are required.")
                return
            sites.append(
                {
                    "site_id": str(uuid.uuid4()),
                    "study_id": study_id,
                    "site_code": slugify(site_code),
                    "site_name": site_name.strip(),
                    "city": city.strip(),
                    "pi": pi.strip(),
                    "created_at": now_stamp(),
                    "updated_at": now_stamp(),
                }
            )
            db_commit()
            st.success("Site added ✅")
            st.rerun()

        st.write("")
        st.markdown("**Existing Sites**")
        for si in sorted([x for x in sites if x["study_id"] == study_id], key=lambda x: x["site_code"]):
            with st.container(border=True):
                st.markdown(f"**{si['site_code']} — {si['site_name']}**")
                st.markdown(f"<div class='muted'>{si.get('city','—') or '—'} • PI: <b>{si.get('pi','—') or '—'}</b></div>", unsafe_allow_html=True)

        if DEMO_MODE:
            st.info("Demo Mode: Site creation is disabled.")


def admin_step_subjects():
    enabled = (not DEMO_MODE)

    with st.container(border=True):
        st.markdown("### 5) Enroll Subjects")
        st.markdown("<div class='muted'>Auto-generates the next Subject ID sequence per site.</div>", unsafe_allow_html=True)

        if not studies or not sites or not schedules:
            st.warning("You need at least one Study, Schedule, and Site created first.")
            return

        study_opts = [(s["study_id"], f'{s["study_code"]} — {s["study_name"]}') for s in studies]
        study_map = {k: v for k, v in study_opts}

        study_id = st.selectbox(
            "Study",
            options=[x[0] for x in study_opts],
            format_func=lambda x: study_map[x],
            disabled=not enabled,
            key="admin_subjects_study_select",
        )

        site_opts = [(si["site_id"], f'{si["site_code"]} — {si["site_name"]}') for si in sites if si["study_id"] == study_id]
        if not site_opts:
            st.warning("No sites for this study.")
            return
        site_map = {k: v for k, v in site_opts}

        site_id = st.selectbox(
            "Site",
            options=[x[0] for x in site_opts],
            format_func=lambda x: site_map[x],
            disabled=not enabled,
            key="admin_subjects_site_select",
        )

        schedule_opts = [(sch["schedule_id"], f'{sch["schedule_name"]} ({len(sch["timepoints"])} timepoints)') for sch in schedules if sch["study_id"] == study_id]
        if not schedule_opts:
            st.warning("No schedules for this study.")
            return
        sch_map = {k: v for k, v in schedule_opts}

        schedule_id = st.selectbox(
            "Schedule",
            options=[x[0] for x in schedule_opts],
            format_func=lambda x: sch_map[x],
            disabled=not enabled,
            key="admin_subjects_schedule_select",
        )

        suggested = next_subject_code_for_site(study_id, site_id)
        subject_code = st.text_input("Subject ID", value=suggested, disabled=not enabled, key="admin_subject_code")
        anchor_date = st.date_input("Anchor Date (Enrollment Date)", value=date.today(), disabled=not enabled, key="admin_subject_anchor_date")
        notes = st.text_area("Notes", placeholder="Optional", disabled=not enabled, key="admin_subject_notes")

        if st.button("Enroll Subject", type="primary", use_container_width=True, disabled=not enabled, key="admin_enroll_subject_btn"):
            if not subject_code.strip():
                st.error("Subject ID is required.")
                return
            for s in subjects:
                if s["study_id"] == study_id and s["site_id"] == site_id and s.get("subject_code") == subject_code.strip():
                    st.error("That subject ID already exists for this site.")
                    return

            sub_id = str(uuid.uuid4())
            subjects.append(
                {
                    "subject_id": sub_id,
                    "study_id": study_id,
                    "site_id": site_id,
                    "schedule_id": schedule_id,
                    "subject_code": subject_code.strip(),
                    "anchor_date": iso(anchor_date),
                    "notes": notes.strip(),
                    "created_at": now_stamp(),
                    "updated_at": now_stamp(),
                }
            )
            db_commit()
            created = generate_expected_events_for_subject(sub_id)
            st.success(f"Subject enrolled ✅ (generated {created} events)")
            st.rerun()

        st.write("")
        st.markdown("**Existing Subjects (Site)**")
        for su in sorted([x for x in subjects if x["study_id"] == study_id and x["site_id"] == site_id], key=lambda x: x["subject_code"]):
            with st.container(border=True):
                st.markdown(f"**{su['subject_code']}**")
                st.markdown(f"<div class='muted'>Anchor: <b>{su.get('anchor_date','—')}</b></div>", unsafe_allow_html=True)

        if DEMO_MODE:
            st.info("Demo Mode: Subject enrollment is disabled.")


def admin_step_generate():
    enabled = (not DEMO_MODE)

    with st.container(border=True):
        st.markdown("### 6) Generate Expected Events")
        st.markdown("<div class='muted'>Use after schedule edits or subject imports to create missing events.</div>", unsafe_allow_html=True)

        if not studies:
            st.warning("No studies available.")
            return

        study_opts = [(s["study_id"], f'{s["study_code"]} — {s["study_name"]}') for s in studies]
        study_map = {k: v for k, v in study_opts}

        study_id = st.selectbox(
            "Study",
            options=[x[0] for x in study_opts],
            format_func=lambda x: study_map[x],
            disabled=not enabled,
            key="admin_generate_study_select",
        )

        if st.button("Generate Missing Events", type="primary", use_container_width=True, disabled=not enabled, key="admin_generate_events_btn"):
            added = regenerate_events_for_study(study_id)
            st.success(f"Generated {added} new events (missing only). ✅")
            st.rerun()

        study_events = [e for e in events if e["study_id"] == study_id]
        uploaded = sum(1 for e in study_events if e.get("status") == "Uploaded")
        overdue = sum(1 for e in study_events if e.get("status") == "Overdue")
        pct = 0 if len(study_events) == 0 else uploaded / max(1, len(study_events))

        with st.container(border=True):
            st.markdown("**Study Event Summary**")
            st.markdown(
                f"<div class='muted'>Total: <b>{len(study_events)}</b> • Uploaded: <b>{uploaded}</b> • Overdue: <b>{overdue}</b></div>",
                unsafe_allow_html=True,
            )
            st.progress(min(1.0, float(pct)))

        if DEMO_MODE:
            st.info("Demo Mode: Event generation is disabled.")


def admin_edit_panel():
    with st.container(border=True):
        st.markdown("### Edit Existing Database")
        st.markdown("<div class='muted'>Select a database + entity type to adjust existing structures.</div>", unsafe_allow_html=True)

        if DEMO_MODE:
            st.warning("Demo Mode: editing is disabled (UI is visible for demo).")

        if st.session_state.edit_page == "EDIT_STUDIES":
            st.markdown("**Studies**")
            for s in studies:
                with st.container(border=True):
                    st.markdown(f"**{s['study_code']} — {s['study_name']}**")
                    st.markdown(f"<div class='muted'>Sponsor: <b>{s.get('sponsor','—')}</b> • Indication: <b>{s.get('indication','—')}</b></div>", unsafe_allow_html=True)

        elif st.session_state.edit_page == "EDIT_SCHEDULES":
            st.markdown("**Schedules**")
            for sch in schedules:
                with st.container(border=True):
                    st.markdown(f"**{sch['schedule_name']}**")
                    st.markdown(f"<div class='muted'>Timepoints: <b>{len(sch.get('timepoints',[]))}</b></div>", unsafe_allow_html=True)

        elif st.session_state.edit_page == "EDIT_SITES":
            st.markdown("**Sites**")
            for si in sites:
                with st.container(border=True):
                    st.markdown(f"**{si['site_code']} — {si['site_name']}**")
                    st.markdown(f"<div class='muted'>{si.get('city','—')} • PI: <b>{si.get('pi','—')}</b></div>", unsafe_allow_html=True)

        elif st.session_state.edit_page == "EDIT_SUBJECTS":
            st.markdown("**Subjects**")
            for su in subjects:
                with st.container(border=True):
                    st.markdown(f"**{su['subject_code']}**")
                    st.markdown(f"<div class='muted'>Anchor: <b>{su.get('anchor_date','—')}</b></div>", unsafe_allow_html=True)

        else:
            st.markdown("**Events**")
            for ev in events[:50]:
                with st.container(border=True):
                    st.markdown(f"**{ev['subject_code']} • {ev['timepoint_name']}**")
                    st.markdown(f"<div class='muted'>Due: <b>{ev['due_date']}</b> • Status: <b>{ev.get('status','—')}</b> • Files: <b>{ev.get('file_count',0)}</b></div>", unsafe_allow_html=True)


def admin_portal():
    page_shell_open()

    if not role_allows_admin():
        with st.container(border=True):
            st.warning("Admin Portal is only visible for Admin role (UI preview).")
        page_shell_close()
        return

    admin_metrics()

    if st.session_state.admin_mode == "BUILD":
        admin_build_header()
        admin_step_db()
        admin_step_study()
        admin_step_schedule()
        admin_step_sites()
        admin_step_subjects()
        admin_step_generate()
    else:
        admin_edit_panel()

    page_shell_close()


# =========================================================
# ROUTING
# =========================================================
if st.session_state.main_page == "EDC":
    if st.session_state.edc_page == "EDC: Studies":
        edc_studies()
    elif st.session_state.edc_page == "EDC: Sites":
        edc_sites()
    elif st.session_state.edc_page == "EDC: Subjects":
        edc_subjects()
    elif st.session_state.edc_page == "EDC: Visits":
        edc_visits()
    elif st.session_state.edc_page == "EDC: Viewer":
        edc_viewer()
    else:
        edc_studies()
else:
    admin_portal()

st.markdown(
    "<div class='muted' style='margin-top:16px;'>Next: real DICOM parsing (pydicom), cloud storage, Azure AD, audit trails, and true role-based permissions.</div>",
    unsafe_allow_html=True,
)
