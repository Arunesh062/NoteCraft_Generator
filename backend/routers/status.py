# from typing import Optional
# from fastapi import APIRouter, Header, HTTPException
# from services.firebase_admin_service import verify_id_token_optional
# from fastapi.responses import FileResponse
# from starlette.background import BackgroundTask
# import os
# from models import StatusResponse
# from session.store import get_session, delete_session

# router = APIRouter()

# OUTPUTS_DIR = os.path.join(os.path.dirname(__file__), "..", "outputs")


# # ── GET /status ────────────────────────────────────────────────
# @router.get("/status", response_model=StatusResponse)
# async def get_status(session_id: str):
#     """
#     Called by popup.js every 2 seconds after End Meeting.
#     Returns current pipeline status and download URLs when ready.
#     """
#     session = get_session(session_id)

#     if not session:
#         raise HTTPException(status_code=404, detail="Session not found")

#     return StatusResponse(
#         session_id = session_id,
#         status     = session.get("status", "processing"),
#         pdf_url    = session.get("pdf_url"),
#         docx_url   = session.get("docx_url"),
#     )


# # ── GET /outputs/{filename} ────────────────────────────────────
# @router.get("/outputs/{filename}")
# async def download_file(filename: str):
#     """
#     Serves the generated PDF or DOCX file for download.
#     Deletes the file AFTER it is fully sent to the user.
#     """
#     file_path = os.path.abspath(
#         os.path.join(OUTPUTS_DIR, filename)
#     )

#     if not os.path.exists(file_path):
#         raise HTTPException(status_code=404, detail="File not found")

#     # Extract session_id from filename (e.g. "test-001.pdf" -> "test-001")
#     session_id = filename.rsplit(".", 1)[0]

#     # Determine media type
#     if filename.endswith(".pdf"):
#         media_type = "application/pdf"
#     elif filename.endswith(".docx"):
#         media_type = (
#             "application/vnd.openxmlformats-officedocument"
#             ".wordprocessingml.document"
#         )
#     else:
#         raise HTTPException(status_code=400, detail="Invalid file type")

#     # ── KEY FIX: use BackgroundTask ────────────────────────────
#     # BackgroundTask runs AFTER the file is fully sent to the user
#     # Previously cleanup ran BEFORE serving — causing the 500 error
#     return FileResponse(
#         path        = file_path,
#         filename    = filename,
#         media_type  = media_type,
#         background  = BackgroundTask(
#             _cleanup_after_download, session_id, file_path
#         ),
#     )


# # ── GET /download/{session_id} ──────────────────────────────────
# @router.get("/download/{session_id}")
# async def download_by_session(session_id: str):
#     """
#     Convenience endpoint for the extension to download by session ID.
#     Retrieves the actual filename from the session store.
#     """
#     session = get_session(session_id)
#     if not session or not session.get("docx_url"):
#         raise HTTPException(status_code=404, detail="Download not ready or session not found")

#     docx_url = session.get("docx_url") # e.g. "/outputs/Meeting_Notes_abc123.docx"
#     filename = os.path.basename(docx_url)
#     file_path = os.path.abspath(os.path.join(OUTPUTS_DIR, filename))

#     if not os.path.exists(file_path):
#         raise HTTPException(status_code=404, detail="File has been deleted or not found")

#     media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    
#     return FileResponse(
#         path=file_path,
#         filename=filename,
#         media_type=media_type,
#         background=BackgroundTask(_cleanup_after_download, session_id, file_path)
#     )


# # ── Cleanup runs AFTER file is fully downloaded ────────────────
# def _cleanup_after_download(session_id: str, file_path: str):
#     """
#     Deletes the served file.
#     If no more output files exist for this session — delete session.
#     """
#     try:
#         if os.path.exists(file_path):
#             os.remove(file_path)
#             print(f"Deleted file: {file_path}")

#         # Check if any other output files remain for this session
#         remaining = [
#             f for f in os.listdir(OUTPUTS_DIR)
#             if f.startswith(session_id)
#         ]

#         if not remaining:
#             delete_session(session_id)
#             print(f"Session {session_id} deleted — all files downloaded")

#     except Exception as e:
#         print(f"Cleanup error: {e}")


#  new code 
import os
import re
import uuid
from typing import Optional
from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import FileResponse

from models import StatusResponse
from services.export import export_documents
from services.firebase_admin_service import verify_id_token, verify_id_token_optional
from session.store import get_output_owner, get_session

router = APIRouter()

OUTPUTS_DIR = os.path.realpath(
    os.path.join(os.path.dirname(__file__), "..", "outputs")
)
os.makedirs(OUTPUTS_DIR, exist_ok=True)

_SAFE_SESSION_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{3,128}$")
_SAFE_FILENAME_RE = re.compile(r"^[a-zA-Z0-9_.\- ]+\.(docx|pdf)$")


def _validate_session_id(session_id: str) -> str:
    if not session_id or not _SAFE_SESSION_ID_RE.fullmatch(session_id.strip()):
        raise HTTPException(status_code=400, detail="Invalid session identifier.")
    return session_id.strip()


def _resolve_safe_output_path(filename: str) -> str:
    if not filename or ".." in filename or "/" in filename or "\\" in filename or "\x00" in filename:
        raise HTTPException(status_code=400, detail="Invalid filename.")
    if not _SAFE_FILENAME_RE.fullmatch(filename):
        raise HTTPException(status_code=400, detail="Invalid file type or filename.")

    candidate = os.path.realpath(os.path.join(OUTPUTS_DIR, filename))
    try:
        if os.path.commonpath([OUTPUTS_DIR, candidate]) != OUTPUTS_DIR:
            raise HTTPException(status_code=400, detail="Invalid file path.")
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid file path.")
    return candidate


# ─────────────────────────────────────────────
# EXPORT DOCX FROM STORED JSON
# ─────────────────────────────────────────────
@router.post("/export-docx")
async def export_docx_from_json(
    payload: dict,
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
):
    notes = payload.get("generated_notes") or payload.get("mom_json") or payload
    if not isinstance(notes, dict):
        raise HTTPException(status_code=400, detail="Invalid notes payload")

    # Never trust client-supplied user_id; verify Firebase ID token if provided
    verified_user = verify_id_token_optional(authorization)
    verified_uid = verified_user["uid"] if verified_user else None

    session_id = str(payload.get("session_id") or payload.get("id") or f"hist_{uuid.uuid4().hex[:8]}")
    template_id = payload.get("template_id")
    template_config = payload.get("template_config")
    note_category = payload.get("note_category")
    try:
        _, docx_url = export_documents(
            notes,
            session_id,
            template_id=template_id,
            template_config=template_config,
            user_id=verified_uid,
            note_category=note_category,
        )
        filename = os.path.basename(docx_url)
        file_path = os.path.abspath(os.path.join(OUTPUTS_DIR, filename))

        if not os.path.exists(file_path):
            raise HTTPException(status_code=500, detail="Failed to generate document")

        return FileResponse(
            path=file_path,
            filename=filename,
            media_type=(
                "application/vnd.openxmlformats-officedocument."
                "wordprocessingml.document"
            ),
        )
    except Exception as e:
        print("Export DOCX error:", e)
        raise HTTPException(status_code=500, detail=f"Failed to generate DOCX: {str(e)}")



# ─────────────────────────────────────────────
# GET STATUS
# ─────────────────────────────────────────────
@router.get("/status", response_model=StatusResponse)
async def get_status(
    session_id: str,
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
):
    sid = _validate_session_id(session_id)
    session = get_session(sid)

    if not session:
        raise HTTPException(
            status_code=404,
            detail="Session not found"
        )

    owner_uid = session.get("user_id")
    if owner_uid:
        user = verify_id_token(authorization)
        if user["uid"] != owner_uid:
            raise HTTPException(status_code=403, detail="Access denied to this session.")

    return StatusResponse(
        session_id=sid,
        status=session.get("status", "processing"),
        stage=session.get("stage", "pending"),
        provider=session.get("provider"),
        error_code=session.get("error_code"),
        message=session.get("message"),
        retryable=session.get("retryable"),
        warnings=session.get("warnings", []),
        pdf_url=session.get("pdf_url"),
        docx_url=session.get("docx_url"),
        notes_data=session.get("mom_json"),
    )


# ─────────────────────────────────────────────
# DIRECT FILE DOWNLOAD (AUTHENTICATED + OWNER CHECKED)
# ─────────────────────────────────────────────
@router.get("/outputs/{filename}")
async def download_file(
    filename: str,
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
):
    user = verify_id_token(authorization)
    file_path = _resolve_safe_output_path(filename)

    owner_uid = get_output_owner(filename)
    if not owner_uid:
        raise HTTPException(status_code=404, detail="File not found")
    if owner_uid != user["uid"]:
        raise HTTPException(status_code=403, detail="Access denied to this document.")

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")

    if filename.endswith(".docx"):
        media_type = (
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        )
    elif filename.endswith(".pdf"):
        media_type = "application/pdf"
    else:
        raise HTTPException(status_code=400, detail="Invalid file type")

    return FileResponse(
        path=file_path,
        filename=os.path.basename(file_path),
        media_type=media_type,
    )


# ─────────────────────────────────────────────
# DOWNLOAD BY SESSION (AUTHENTICATED + OWNER CHECKED)
# ─────────────────────────────────────────────
@router.get("/download/{session_id}")
async def download_by_session(
    session_id: str,
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
):
    user = verify_id_token(authorization)
    sid = _validate_session_id(session_id)
    session = get_session(sid)

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    owner_uid = session.get("user_id")
    if not owner_uid or owner_uid != user["uid"]:
        raise HTTPException(status_code=403, detail="Access denied to this document.")

    docx_url = session.get("docx_url")
    if not docx_url:
        raise HTTPException(status_code=404, detail="DOCX not ready")

    filename = os.path.basename(docx_url)
    file_path = _resolve_safe_output_path(filename)

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Generated file missing")

    size = os.path.getsize(file_path)
    if size < 1000:
        raise HTTPException(status_code=500, detail="Generated DOCX is corrupted or empty")

    return FileResponse(
        path=file_path,
        filename=filename,
        media_type=(
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        ),
    )


# ─────────────────────────────────────────────
# OPTIONAL CLEANUP
# ─────────────────────────────────────────────
def cleanup_file(file_path: str):

    try:

        if os.path.exists(file_path):

            os.remove(file_path)

            print(f"🗑 Deleted: {file_path}")

    except Exception as e:

        print("Cleanup error:", e)
