"""
Persistent Per-User Template Storage Service for NoteCraft AI.

Stores uploaded .docx files and template metadata under:
    backend/storage/templates/{safe_user_id}/
        index.json
        {template_id}.docx

Security guarantees:
- Strict user_id sanitization (no path traversal)
- File extension & OOXML zip structure validation
- Maximum upload size enforcement (10 MB)
- Users can only access, modify, or delete their own templates
"""

import io
import json
import os
import re
import uuid
import zipfile
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from services.firebase_admin_service import (
    delete_template_blob,
    delete_template_metadata,
    download_template_bytes,
    get_template_metadata,
    list_template_metadata,
    save_template_metadata,
    upload_template_bytes,
)

STORAGE_ROOT = os.path.realpath(
    os.path.join(os.path.dirname(__file__), "..", "storage", "templates")
)
MAX_TEMPLATE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_CATEGORIES = ("class_notes", "webinar_notes")


def _is_within_directory(base_dir: str, target_path: str) -> bool:
    """Canonical path containment check using os.path.commonpath."""
    try:
        base_real = os.path.realpath(base_dir)
        target_real = os.path.realpath(target_path)
        return os.path.commonpath([base_real, target_real]) == base_real
    except ValueError:
        # Cross-drive path on Windows or invalid path
        return False


def _safe_id(raw_id: str) -> str:
    if not raw_id or not isinstance(raw_id, str):
        raise ValueError("Invalid identifier")
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "", raw_id.strip())
    if not cleaned:
        raise ValueError("Invalid identifier")
    return cleaned[:128]


def _user_dir(user_id: str) -> str:
    safe_uid = _safe_id(user_id)
    path = os.path.realpath(os.path.join(STORAGE_ROOT, safe_uid))
    if not _is_within_directory(STORAGE_ROOT, path):
        raise ValueError("Invalid user storage path")
    os.makedirs(path, exist_ok=True)
    return path


def _index_path(user_id: str) -> str:
    return os.path.join(_user_dir(user_id), "index.json")


def _load_index(user_id: str) -> List[dict]:
    path = _index_path(user_id)
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_index(user_id: str, items: List[dict]):
    path = _index_path(user_id)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2)
    os.replace(tmp_path, path)


def validate_docx_bytes(filename: str, content: bytes) -> Tuple[bool, str]:
    if not filename or not filename.lower().endswith(".docx"):
        return False, "Only .docx template files are supported."
    if len(content) == 0:
        return False, "Uploaded file is empty."
    if len(content) > MAX_TEMPLATE_SIZE_BYTES:
        return False, f"File exceeds maximum allowed size of {MAX_TEMPLATE_SIZE_BYTES // (1024 * 1024)} MB."
    try:
        with zipfile.ZipFile(io.BytesIO(content), "r") as zf:
            names = set(zf.namelist())
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                return False, "File is not a valid Word (.docx) document."
    except zipfile.BadZipFile:
        return False, "Uploaded file is corrupted or not a valid .docx archive."
    return True, ""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def save_uploaded_template(
    user_id: str,
    category: str,
    template_name: str,
    original_filename: str,
    content: bytes,
    preview_metadata: dict,
) -> dict:
    if category not in ALLOWED_CATEGORIES:
        raise ValueError("Invalid category. Must be 'class_notes' or 'webinar_notes'.")

    template_id = f"tpl_{uuid.uuid4().hex[:12]}"
    user_folder = _user_dir(user_id)
    file_path = os.path.join(user_folder, f"{template_id}.docx")

    with open(file_path, "wb") as f:
        f.write(content)

    # Persist to Firebase Storage so uploaded templates survive Render restarts
    firebase_storage_path = upload_template_bytes(_safe_id(user_id), template_id, content)

    record = {
        "templateId": template_id,
        "templateName": (template_name or os.path.splitext(original_filename)[0] or "Custom Template").strip()[:100],
        "originalFilename": os.path.basename(original_filename),
        "category": category,
        "templateType": "uploaded",
        "fileSize": len(content),
        "storagePath": firebase_storage_path or f"{_safe_id(user_id)}/{template_id}.docx",
        "firebaseStoragePath": firebase_storage_path,
        "previewMetadata": preview_metadata,
        "customizationSettings": None,
        "isActive": False,
        "createdAt": _now_iso(),
        "updatedAt": _now_iso(),
    }

    items = _load_index(user_id)
    items = [it for it in items if it.get("templateId") != record["templateId"]]
    items.insert(0, record)
    _save_index(user_id, items)
    save_template_metadata(_safe_id(user_id), record)
    return record


def save_customized_template(
    user_id: str,
    category: str,
    template_name: str,
    base_template_id: str,
    customization_settings: dict,
    description: str = "",
) -> dict:
    if category not in ALLOWED_CATEGORIES:
        raise ValueError("Invalid category. Must be 'class_notes' or 'webinar_notes'.")

    template_id = f"cust_{uuid.uuid4().hex[:12]}"
    now = _now_iso()
    record = {
        "templateId": template_id,
        "templateName": (template_name or "Customized Template").strip()[:100],
        "description": description or "Customized from a system default template.",
        "category": category,
        "templateType": "default_customized",
        "baseTemplateId": base_template_id,
        "storagePath": None,
        "previewMetadata": None,
        "customizationSettings": customization_settings,
        "isActive": False,
        "createdAt": now,
        "updatedAt": now,
    }

    items = _load_index(user_id)
    items = [it for it in items if it.get("templateId") != template_id]
    items.insert(0, record)
    _save_index(user_id, items)
    save_template_metadata(_safe_id(user_id), record)
    return record


def _merge_by_id(local_items: List[dict], remote_items: Optional[List[dict]]) -> List[dict]:
    """Deduplicates records strictly by templateId; prefers newer updatedAt."""
    by_id = {}
    for item in (remote_items or []):
        tid = item.get("templateId")
        if tid:
            by_id[tid] = item
    for item in local_items:
        tid = item.get("templateId")
        if not tid:
            continue
        existing = by_id.get(tid)
        if not existing:
            by_id[tid] = item
        else:
            local_ts = str(item.get("updatedAt") or "")
            remote_ts = str(existing.get("updatedAt") or "")
            if local_ts >= remote_ts:
                by_id[tid] = {**existing, **item}
    return sorted(by_id.values(), key=lambda x: str(x.get("updatedAt") or ""), reverse=True)


def list_user_templates(user_id: str, category: Optional[str] = None) -> List[dict]:
    safe_uid = _safe_id(user_id)
    local_items = _load_index(safe_uid)
    remote_items = list_template_metadata(safe_uid, category=category)
    merged = _merge_by_id(local_items, remote_items)
    if remote_items is not None:
        # Refresh local cache from durable Firestore truth (without filtering out other categories)
        all_merged = _merge_by_id(local_items, list_template_metadata(safe_uid))
        _save_index(safe_uid, all_merged)
    if category in ALLOWED_CATEGORIES:
        return [t for t in merged if t.get("category") == category]
    return merged


def get_user_template(user_id: str, template_id: str) -> Optional[dict]:
    safe_uid = _safe_id(user_id)
    safe_tid = _safe_id(template_id)
    for item in _load_index(safe_uid):
        if item.get("templateId") == safe_tid:
            return item
    # Cache miss (e.g., Render restart): recover metadata from Firestore
    remote = get_template_metadata(safe_uid, safe_tid)
    if remote:
        items = _load_index(safe_uid)
        items = [it for it in items if it.get("templateId") != safe_tid]
        items.insert(0, remote)
        _save_index(safe_uid, items)
        return remote
    return None


def get_uploaded_template_path(user_id: str, template_id: str, allow_storage_restore: bool = True) -> Optional[str]:
    safe_uid = _safe_id(user_id)
    safe_tid = _safe_id(template_id)
    user_folder = _user_dir(safe_uid)
    path = os.path.realpath(os.path.join(user_folder, f"{safe_tid}.docx"))
    if not _is_within_directory(user_folder, path):
        return None

    # Local cache hit
    if os.path.exists(path):
        record = get_user_template(safe_uid, safe_tid)
        if record and record.get("templateType") != "uploaded":
            return None
        return path

    # Local cache miss (e.g., Render restart): restore from Firebase Storage
    if allow_storage_restore:
        blob_bytes = download_template_bytes(safe_uid, safe_tid)
        if blob_bytes:
            is_valid, _ = validate_docx_bytes(f"{safe_tid}.docx", blob_bytes)
            if is_valid:
                with open(path, "wb") as f:
                    f.write(blob_bytes)
                return path
    return None


def update_user_template(
    user_id: str,
    template_id: str,
    *,
    template_name: Optional[str] = None,
    customization_settings: Optional[dict] = None,
    is_active: Optional[bool] = None,
    description: Optional[str] = None,
) -> Optional[dict]:
    safe_tid = _safe_id(template_id)
    items = _load_index(user_id)
    target = None
    for item in items:
        if item.get("templateId") == safe_tid:
            target = item
            break
    if not target:
        return None

    if template_name is not None and template_name.strip():
        target["templateName"] = template_name.strip()[:100]
    if customization_settings is not None:
        target["customizationSettings"] = customization_settings
    if description is not None:
        target["description"] = description
    if is_active is not None:
        if is_active:
            target_cat = target.get("category")
            for other in items:
                if other.get("category") == target_cat:
                    other["isActive"] = (other.get("templateId") == safe_tid)
        else:
            target["isActive"] = False

    target["updatedAt"] = _now_iso()
    _save_index(user_id, items)
    save_template_metadata(_safe_id(user_id), target)
    return target


def set_active_template(user_id: str, template_id: str, category: str) -> Optional[dict]:
    safe_uid = _safe_id(user_id)
    safe_tid = _safe_id(template_id)
    items = _merge_by_id(_load_index(safe_uid), list_template_metadata(safe_uid))
    target = None
    for item in items:
        if item.get("category") == category:
            is_match = item.get("templateId") == safe_tid
            if item.get("isActive") != is_match:
                item["isActive"] = is_match
                item["updatedAt"] = _now_iso()
                save_template_metadata(safe_uid, item)
            if is_match:
                target = item
    _save_index(safe_uid, items)
    return target


def delete_user_template(user_id: str, template_id: str) -> bool:
    safe_uid = _safe_id(user_id)
    safe_tid = _safe_id(template_id)
    items = _load_index(safe_uid)
    remaining = []
    deleted = False
    for item in items:
        if item.get("templateId") == safe_tid:
            deleted = True
            if item.get("templateType") == "uploaded":
                file_path = os.path.realpath(os.path.join(_user_dir(safe_uid), f"{safe_tid}.docx"))
                if _is_within_directory(_user_dir(safe_uid), file_path) and os.path.exists(file_path):
                    try:
                        os.remove(file_path)
                    except OSError:
                        pass
                delete_template_blob(safe_uid, safe_tid)
        else:
            remaining.append(item)

    if deleted:
        _save_index(safe_uid, remaining)

    meta_deleted = delete_template_metadata(safe_uid, safe_tid)
    blob_deleted = delete_template_blob(safe_uid, safe_tid)
    return deleted or meta_deleted or blob_deleted
