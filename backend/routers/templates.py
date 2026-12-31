"""
Template Management API Router for NoteCraft AI.

Endpoints:
- GET    /templates/defaults
- POST   /templates/upload
- POST   /templates/custom
- GET    /templates
- GET    /templates/{template_id}
- PUT    /templates/{template_id}
- DELETE /templates/{template_id}
- POST   /templates/{template_id}/preview
- POST   /templates/{template_id}/apply
- GET    /templates/{template_id}/download
"""

import io
import os
from typing import Optional

from fastapi import APIRouter, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from services.default_templates import get_default_template, get_default_templates
from services.firebase_admin_service import verify_id_token
from services.template_renderer import inspect_docx_template
from services.template_store import (
    ALLOWED_CATEGORIES,
    delete_user_template,
    get_uploaded_template_path,
    get_user_template,
    list_user_templates,
    save_customized_template,
    save_uploaded_template,
    set_active_template,
    update_user_template,
    validate_docx_bytes,
)

router = APIRouter(prefix="/templates", tags=["Templates"])

OUTPUTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "outputs"))
os.makedirs(OUTPUTS_DIR, exist_ok=True)


def _require_verified_uid(authorization: Optional[str]) -> str:
    """Strictly verifies Firebase ID token and returns the authenticated uid."""
    user = verify_id_token(authorization)
    return user["uid"]


# ── Pydantic Request Models ────────────────────────────────────
class CustomTemplateCreateRequest(BaseModel):
    templateName: str
    category: str
    baseTemplateId: str
    customizationSettings: dict
    description: Optional[str] = ""


class TemplateUpdateRequest(BaseModel):
    templateName: Optional[str] = None
    customizationSettings: Optional[dict] = None
    description: Optional[str] = None
    isActive: Optional[bool] = None
    resetToDefault: Optional[bool] = False


class TemplateApplyRequest(BaseModel):
    category: Optional[str] = None


class TemplatePreviewRequest(BaseModel):
    notesData: Optional[dict] = None
    customizationSettings: Optional[dict] = None
    category: Optional[str] = None


# ── GET /templates/defaults ────────────────────────────────────
@router.get("/defaults")
async def get_defaults(category: Optional[str] = Query(default=None)):
    if category and category not in ALLOWED_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid category. Allowed: 'class_notes', 'webinar_notes'")
    templates = get_default_templates(category=category)
    return {"templates": templates, "count": len(templates)}


# ── POST /templates/upload ─────────────────────────────────────
@router.post("/upload")
async def upload_template(
    file: UploadFile = File(...),
    category: str = Form(...),
    template_name: str = Form(default=""),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
):
    uid = _require_verified_uid(authorization)
    if category not in ALLOWED_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid category. Allowed: 'class_notes', 'webinar_notes'")

    content = await file.read()
    is_valid, err_msg = validate_docx_bytes(file.filename or "", content)
    if not is_valid:
        raise HTTPException(status_code=400, detail=err_msg)

    # Inspect in-memory first so invalid/corrupt DOCX files never touch storage
    try:
        metadata = inspect_docx_template(io.BytesIO(content))
        record = save_uploaded_template(
            user_id=uid,
            category=category,
            template_name=template_name,
            original_filename=file.filename or "template.docx",
            content=content,
            preview_metadata=metadata,
        )
        return {"template": record}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to process uploaded template: {str(e)}")


# ── POST /templates/custom ─────────────────────────────────────
@router.post("/custom")
async def create_custom_template(
    payload: CustomTemplateCreateRequest,
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
):
    uid = _require_verified_uid(authorization)
    if payload.category not in ALLOWED_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid category. Allowed: 'class_notes', 'webinar_notes'")
    try:
        record = save_customized_template(
            user_id=uid,
            category=payload.category,
            template_name=payload.templateName,
            base_template_id=payload.baseTemplateId,
            customization_settings=payload.customizationSettings,
            description=payload.description or "",
        )
        return {"template": record}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ── GET /templates ─────────────────────────────────────────────
@router.get("")
async def list_templates(
    category: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
):
    uid = _require_verified_uid(authorization)
    if category and category not in ALLOWED_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid category. Allowed: 'class_notes', 'webinar_notes'")
    items = list_user_templates(uid, category=category)
    return {"templates": items, "count": len(items)}


# ── GET /templates/{template_id} ───────────────────────────────
@router.get("/{template_id}")
async def get_template(
    template_id: str,
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
):
    # Check system defaults first (accessible to all users)
    default_tpl = get_default_template(template_id)
    if default_tpl:
        return {"template": default_tpl}

    uid = _require_verified_uid(authorization)
    record = get_user_template(uid, template_id)
    if not record:
        raise HTTPException(status_code=404, detail="Template not found")
    return {"template": record}


# ── PUT /templates/{template_id} ───────────────────────────────
@router.put("/{template_id}")
async def update_template(
    template_id: str,
    payload: TemplateUpdateRequest,
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
):
    if get_default_template(template_id):
        raise HTTPException(status_code=403, detail="System default templates cannot be modified directly. Save a customized copy instead.")

    uid = _require_verified_uid(authorization)
    existing = get_user_template(uid, template_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Template not found")

    settings_to_save = payload.customizationSettings
    if payload.resetToDefault and existing.get("baseTemplateId"):
        base = get_default_template(existing["baseTemplateId"])
        if base:
            settings_to_save = base["customizationSettings"]

    updated = update_user_template(
        uid,
        template_id,
        template_name=payload.templateName,
        customization_settings=settings_to_save,
        is_active=payload.isActive,
        description=payload.description,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Template not found")
    return {"template": updated}


# ── DELETE /templates/{template_id} ────────────────────────────
@router.delete("/{template_id}")
async def delete_template(
    template_id: str,
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
):
    if get_default_template(template_id):
        raise HTTPException(status_code=403, detail="System default templates cannot be deleted.")

    uid = _require_verified_uid(authorization)
    deleted = delete_user_template(uid, template_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Template not found")
    return {"deleted": True, "templateId": template_id}


# ── POST /templates/{template_id}/apply ────────────────────────
@router.post("/{template_id}/apply")
async def apply_template(
    template_id: str,
    payload: TemplateApplyRequest = TemplateApplyRequest(),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
):
    uid = _require_verified_uid(authorization)
    default_tpl = get_default_template(template_id)
    if default_tpl:
        category = payload.category or default_tpl["category"]
        set_active_template(uid, "__none__", category)
        return {"activeTemplate": {**default_tpl, "isActive": True}}

    record = get_user_template(uid, template_id)
    if not record:
        raise HTTPException(status_code=404, detail="Template not found")
    category = payload.category or record["category"]
    updated = set_active_template(uid, template_id, category)
    return {"activeTemplate": updated}


# ── POST /templates/{template_id}/preview ──────────────────────
@router.post("/{template_id}/preview")
async def preview_template(
    template_id: str,
    payload: TemplatePreviewRequest = TemplatePreviewRequest(),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
):
    default_tpl = get_default_template(template_id)
    if default_tpl:
        return {
            "templateType": "default",
            "template": default_tpl,
            "previewSettings": payload.customizationSettings or default_tpl["customizationSettings"],
        }

    uid = _require_verified_uid(authorization)
    record = get_user_template(uid, template_id)
    if not record:
        raise HTTPException(status_code=404, detail="Template not found")

    if record.get("templateType") == "uploaded":
        file_path = get_uploaded_template_path(uid, template_id)
        metadata = record.get("previewMetadata") or {}
        if file_path and not metadata:
            metadata = inspect_docx_template(file_path)
        return {
            "templateType": "uploaded",
            "template": record,
            "previewMetadata": metadata,
        }

    return {
        "templateType": "default_customized",
        "template": record,
        "previewSettings": payload.customizationSettings or record.get("customizationSettings"),
    }


# ── GET /templates/{template_id}/download ──────────────────────
@router.get("/{template_id}/download")
async def download_uploaded_template(
    template_id: str,
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
):
    uid = _require_verified_uid(authorization)
    record = get_user_template(uid, template_id)
    file_path = get_uploaded_template_path(uid, template_id)
    if not file_path:
        raise HTTPException(status_code=404, detail="Uploaded template not found")

    filename = (record or {}).get("originalFilename") or f"{template_id}.docx"
    return FileResponse(
        path=file_path,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
