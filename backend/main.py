from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional, List, Any, Dict
from datetime import datetime
import sqlite3
import json
import uuid
import os
import shutil
from pathlib import Path

app = FastAPI(title="FormCraft API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_PATH = "formcraft.db"
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

# --- DB Setup ---
def get_db():
    conn = sqlite3.connect(DB_PATH) 
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS forms (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        description TEXT,
        fields TEXT NOT NULL,
        settings TEXT NOT NULL,
        status TEXT DEFAULT 'draft',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        published_at TEXT,
        expires_at TEXT,
        response_limit INTEGER,
        password TEXT,
        theme TEXT DEFAULT 'light',
        custom_css TEXT,
        confirmation_message TEXT DEFAULT 'Thank you for your response!',
        notify_email TEXT,
        allow_multiple_submissions INTEGER DEFAULT 1,
        show_progress_bar INTEGER DEFAULT 1,
        shuffle_fields INTEGER DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS responses (
        id TEXT PRIMARY KEY,
        form_id TEXT NOT NULL,
        data TEXT NOT NULL,
        submitted_at TEXT NOT NULL,
        ip_address TEXT,
        user_agent TEXT,
        FOREIGN KEY (form_id) REFERENCES forms(id)
    );

    CREATE TABLE IF NOT EXISTS file_uploads (
        id TEXT PRIMARY KEY,
        response_id TEXT,
        form_id TEXT,
        field_id TEXT,
        filename TEXT,
        original_name TEXT,
        file_size INTEGER,
        mime_type TEXT,
        uploaded_at TEXT
    );
    """)
    conn.commit()
    conn.close()

init_db()

# --- Models ---
#user input 
class FormField(BaseModel):
    id: str
    type: str  # text, email, number, textarea, select, checkbox, radio, date, time, file, rating, phone, url, signature
    label: str
    placeholder: Optional[str] = ""
    required: bool = False
    options: Optional[List[str]] = []
    validation: Optional[Dict] = {}
    description: Optional[str] = ""
    conditional: Optional[Dict] = None  # {field_id, operator, value}
    min_value: Optional[Any] = None
    max_value: Optional[Any] = None
    accept_types: Optional[str] = ""  # for file fields
    max_file_size: Optional[int] = None

class FormSettings(BaseModel):
    theme: str = "light"
    accent_color: str = "#2563eb"
    custom_css: Optional[str] = ""
    confirmation_message: str = "Thank you for your response!"
    notify_email: Optional[str] = ""
    allow_multiple_submissions: bool = True
    show_progress_bar: bool = True
    shuffle_fields: bool = False
    password: Optional[str] = ""
    response_limit: Optional[int] = None
    expires_at: Optional[str] = None

class CreateFormRequest(BaseModel):
    title: str
    description: Optional[str] = ""
    fields: List[dict]
    settings: FormSettings

class UpdateFormRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    fields: Optional[List[dict]] = None
    settings: Optional[FormSettings] = None

class PublishFormRequest(BaseModel):
    expires_at: Optional[str] = None
    response_limit: Optional[int] = None

# --- Helpers ---
def row_to_dict(row):
    return dict(row)

def parse_form(row):
    d = row_to_dict(row)
    d["fields"] = json.loads(d["fields"])
    d["settings"] = json.loads(d["settings"])
    return d

# --- FORM ROUTES ---

@app.post("/api/forms")
def create_form(req: CreateFormRequest):
    conn = get_db()
    form_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    settings_dict = req.settings.dict()
    conn.execute("""
        INSERT INTO forms (id, title, description, fields, settings, status, created_at, updated_at,
            expires_at, response_limit, password, theme, confirmation_message, notify_email,
            allow_multiple_submissions, show_progress_bar, shuffle_fields)
        VALUES (?, ?, ?, ?, ?, 'draft', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        form_id, req.title, req.description,
        json.dumps(req.fields), json.dumps(settings_dict),
        now, now,
        settings_dict.get("expires_at"),
        settings_dict.get("response_limit"),
        settings_dict.get("password"),
        settings_dict.get("theme", "light"),
        settings_dict.get("confirmation_message", "Thank you!"),
        settings_dict.get("notify_email"),
        int(settings_dict.get("allow_multiple_submissions", True)),
        int(settings_dict.get("show_progress_bar", True)),
        int(settings_dict.get("shuffle_fields", False)),
    ))
    conn.commit()
    conn.close()
    return {"id": form_id, "message": "Form created successfully"}

@app.get("/api/forms")
def list_forms(status: Optional[str] = None):
    conn = get_db()
    if status:
        rows = conn.execute("SELECT * FROM forms WHERE status=? ORDER BY created_at DESC", (status,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM forms ORDER BY created_at DESC").fetchall()
    forms = []
    for row in rows:
        f = parse_form(row)
        # Add response count
        count = conn.execute("SELECT COUNT(*) as c FROM responses WHERE form_id=?", (f["id"],)).fetchone()
        f["response_count"] = count["c"]
        forms.append(f)
    conn.close()
    return forms
#Single form 
@app.get("/api/forms/{form_id}")
def get_form(form_id: str):
    conn = get_db()
    row = conn.execute("SELECT * FROM forms WHERE id=?", (form_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Form not found")
    return parse_form(row)

@app.put("/api/forms/{form_id}")
def update_form(form_id: str, req: UpdateFormRequest):
    conn = get_db()
    row = conn.execute("SELECT * FROM forms WHERE id=?", (form_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Form not found")
    now = datetime.utcnow().isoformat()
    updates = {"updated_at": now}
    if req.title is not None:
        updates["title"] = req.title
    if req.description is not None:
        updates["description"] = req.description
    if req.fields is not None:
        updates["fields"] = json.dumps(req.fields)
    if req.settings is not None:
        updates["settings"] = json.dumps(req.settings.dict())
    set_clause = ", ".join([f"{k}=?" for k in updates])
    values = list(updates.values()) + [form_id]
    conn.execute(f"UPDATE forms SET {set_clause} WHERE id=?", values)
    conn.commit()
    conn.close()
    return {"message": "Form updated"}

@app.post("/api/forms/{form_id}/publish")
def publish_form(form_id: str, req: PublishFormRequest = PublishFormRequest()):
    conn = get_db()
    row = conn.execute("SELECT * FROM forms WHERE id=?", (form_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Form not found")
    now = datetime.utcnow().isoformat()
    conn.execute("""
        UPDATE forms SET status='published', published_at=?, updated_at=?, expires_at=?, response_limit=?
        WHERE id=?
    """, (now, now, req.expires_at, req.response_limit, form_id))
    conn.commit()
    conn.close()
    return {"message": "Form published", "share_url": f"/f/{form_id}"}
#SIngle from in draft
@app.post("/api/forms/{form_id}/unpublish")
def unpublish_form(form_id: str):
    conn = get_db()
    conn.execute("UPDATE forms SET status='draft', updated_at=? WHERE id=?",
                 (datetime.utcnow().isoformat(), form_id))
    conn.commit()
    conn.close()
    return {"message": "Form unpublished"}

@app.post("/api/forms/{form_id}/close")
def close_form(form_id: str):
    conn = get_db()
    conn.execute("UPDATE forms SET status='closed', updated_at=? WHERE id=?",
                 (datetime.utcnow().isoformat(), form_id))
    conn.commit()
    conn.close()
    return {"message": "Form closed"}

@app.delete("/api/forms/{form_id}")
def delete_form(form_id: str):
    conn = get_db()
    conn.execute("DELETE FROM responses WHERE form_id=?", (form_id,))
    conn.execute("DELETE FROM forms WHERE id=?", (form_id,))
    conn.commit()
    conn.close()
    return {"message": "Form deleted"}

@app.post("/api/forms/{form_id}/duplicate")
def duplicate_form(form_id: str):
    conn = get_db()
    row = conn.execute("SELECT * FROM forms WHERE id=?", (form_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Form not found")
    f = row_to_dict(row)
    new_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    conn.execute("""
        INSERT INTO forms (id, title, description, fields, settings, status, created_at, updated_at,
            expires_at, response_limit, password, theme, confirmation_message, notify_email,
            allow_multiple_submissions, show_progress_bar, shuffle_fields)
        VALUES (?, ?, ?, ?, ?, 'draft', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        new_id, f["title"] + " (Copy)", f["description"], f["fields"], f["settings"],
        now, now, f["expires_at"], f["response_limit"], f["password"],
        f["theme"], f["confirmation_message"], f["notify_email"],
        f["allow_multiple_submissions"], f["show_progress_bar"], f["shuffle_fields"]
    ))
    conn.commit()
    conn.close()
    return {"id": new_id, "message": "Form duplicated"}

# --- PUBLIC FORM SUBMIT ---

@app.get("/api/public/forms/{form_id}")
def get_public_form(form_id: str, password: Optional[str] = None):
    conn = get_db()
    row = conn.execute("SELECT * FROM forms WHERE id=?", (form_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Form not found")
    f = parse_form(row)
    if f["status"] != "published":
        raise HTTPException(status_code=403, detail="Form is not published")
    # Check expiry
    if f.get("expires_at"):
        if datetime.utcnow().isoformat() > f["expires_at"]:
            raise HTTPException(status_code=410, detail="Form has expired")
    # Check password
    if f["settings"].get("password"):
        if password != f["settings"]["password"]:
            raise HTTPException(status_code=401, detail="Password required")
    # Remove password from response
    f["settings"].pop("password", None)
    return f

@app.post("/api/public/forms/{form_id}/submit")
async def submit_form(form_id: str, data: dict):
    conn = get_db()
    row = conn.execute("SELECT * FROM forms WHERE id=?", (form_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Form not found")
    f = parse_form(row)
    if f["status"] != "published":
        conn.close()
        raise HTTPException(status_code=403, detail="Form is not accepting submissions")
    # Check response limit
    if f.get("response_limit"):
        count = conn.execute("SELECT COUNT(*) as c FROM responses WHERE form_id=?", (form_id,)).fetchone()
        if count["c"] >= f["response_limit"]:
            conn.close()
            raise HTTPException(status_code=429, detail="Response limit reached")
    response_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    conn.execute("""
        INSERT INTO responses (id, form_id, data, submitted_at)
        VALUES (?, ?, ?, ?)
    """, (response_id, form_id, json.dumps(data), now))
    conn.commit()
    conn.close()
    return {
        "message": f.get("confirmation_message", "Thank you for your response!"),
        "response_id": response_id
    }

@app.post("/api/public/forms/{form_id}/upload")
async def upload_file(form_id: str, file: UploadFile = File(...), field_id: str = Form(...)):
    file_id = str(uuid.uuid4())
    ext = Path(file.filename).suffix
    save_path = UPLOAD_DIR / f"{file_id}{ext}"
    with open(save_path, "wb") as f:
        shutil.copyfileobj(file.file, f)
    size = save_path.stat().st_size
    conn = get_db()
    conn.execute("""
        INSERT INTO file_uploads (id, form_id, field_id, filename, original_name, file_size, mime_type, uploaded_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (file_id, form_id, field_id, str(save_path), file.filename, size, file.content_type, datetime.utcnow().isoformat()))
    conn.commit()
    conn.close()
    return {"file_id": file_id, "filename": file.filename, "size": size}

# --- RESPONSES ---
#User Responses
@app.get("/api/forms/{form_id}/responses")
def get_responses(form_id: str):
    conn = get_db()
    rows = conn.execute("SELECT * FROM responses WHERE form_id=? ORDER BY submitted_at DESC", (form_id,)).fetchall()
    conn.close()
    results = []
    for row in rows:
        r = row_to_dict(row)
        r["data"] = json.loads(r["data"])
        results.append(r)
    return results

@app.delete("/api/forms/{form_id}/responses/{response_id}")
def delete_response(form_id: str, response_id: str):
    conn = get_db()
    conn.execute("DELETE FROM responses WHERE id=? AND form_id=?", (response_id, form_id))
    conn.commit()
    conn.close()
    return {"message": "Response deleted"}
 
#Form Status 
@app.get("/api/forms/{form_id}/stats")
def get_form_stats(form_id: str):
    conn = get_db()
    row = conn.execute("SELECT * FROM forms WHERE id=?", (form_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Form not found")
    f = parse_form(row)
    total = conn.execute("SELECT COUNT(*) as c FROM responses WHERE form_id=?", (form_id,)).fetchone()["c"]
    # Responses per day (last 30 days)
    daily = conn.execute("""
        SELECT DATE(submitted_at) as day, COUNT(*) as count
        FROM responses WHERE form_id=?
        GROUP BY DATE(submitted_at)
        ORDER BY day DESC LIMIT 30
    """, (form_id,)).fetchall()
    conn.close()
    return {
        "total_responses": total,
        "daily_responses": [dict(r) for r in daily],
        "response_limit": f.get("response_limit"),
        "expires_at": f.get("expires_at"),
        "status": f["status"],
        "published_at": f.get("published_at"),
    }

# --- ADMIN SUMMARY ---
@app.get("/api/admin/summary")
def admin_summary():
    conn = get_db()
    total_forms = conn.execute("SELECT COUNT(*) as c FROM forms").fetchone()["c"]
    published = conn.execute("SELECT COUNT(*) as c FROM forms WHERE status='published'").fetchone()["c"]
    drafts = conn.execute("SELECT COUNT(*) as c FROM forms WHERE status='draft'").fetchone()["c"]
    closed = conn.execute("SELECT COUNT(*) as c FROM forms WHERE status='closed'").fetchone()["c"]
    total_responses = conn.execute("SELECT COUNT(*) as c FROM responses").fetchone()["c"]
    recent = conn.execute("""
        SELECT r.submitted_at, f.title, r.id as response_id
        FROM responses r JOIN forms f ON r.form_id=f.id
        ORDER BY r.submitted_at DESC LIMIT 10
    """).fetchall()
    conn.close()
    return {
        "total_forms": total_forms,
        "published": published,
        "drafts": drafts,
        "closed": closed,
        "total_responses": total_responses,
        "recent_responses": [dict(r) for r in recent]
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8087)