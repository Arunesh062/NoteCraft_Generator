"""
Firebase Admin SDK Service for NoteCraft AI Backend.

Provides:
1. Real Firebase ID token verification (replaces untrusted X-User-Id headers).
2. Persistent Firebase Storage upload/download/delete for uploaded .docx templates
   so custom templates survive ephemeral container restarts (e.g., Render free tier).

Configuration (set in environment variables — never commit secrets):
- FIREBASE_SERVICE_ACCOUNT_JSON : Raw JSON string of the Firebase service account key
- FIREBASE_CREDENTIALS_PATH     : Optional file path to service account JSON
- GOOGLE_APPLICATION_CREDENTIALS: Standard Google ADC file path
- FIREBASE_STORAGE_BUCKET       : Optional bucket name (e.g. project-id.firebasestorage.app)
- FIREBASE_PROJECT_ID           : Optional project ID override
"""

import json
import os
import threading
from typing import Optional

from fastapi import HTTPException

try:
    import firebase_admin
    from firebase_admin import auth as fb_auth
    from firebase_admin import credentials as fb_credentials
    from firebase_admin import firestore as fb_firestore
    from firebase_admin import storage as fb_storage
    _HAS_FIREBASE_SDK = True
except ImportError:
    firebase_admin = None
    fb_auth = None
    fb_credentials = None
    fb_firestore = None
    fb_storage = None
    _HAS_FIREBASE_SDK = False

_init_lock = threading.Lock()
_initialized = False
_init_error: Optional[str] = None
_bucket_name: Optional[str] = None


def _ensure_initialized() -> bool:
    """
    Lazily initializes Firebase Admin SDK once per process.
    Returns True if initialized and ready to verify tokens.
    """
    global _initialized, _init_error, _bucket_name

    if _initialized:
        return True

    with _init_lock:
        if _initialized:
            return True

        if not _HAS_FIREBASE_SDK:
            _init_error = "firebase-admin package is not installed on the server."
            return False

        # Reuse existing app if already initialized elsewhere
        if firebase_admin._apps:
            _bucket_name = (os.getenv("FIREBASE_STORAGE_BUCKET") or "").strip() or None
            _initialized = True
            _init_error = None
            return True

        raw_json = (os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON") or "").strip()
        cred_path = (
            os.getenv("FIREBASE_CREDENTIALS_PATH")
            or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
            or ""
        ).strip()
        configured_bucket = (os.getenv("FIREBASE_STORAGE_BUCKET") or "").strip()
        configured_project = (os.getenv("FIREBASE_PROJECT_ID") or "").strip()

        cred = None
        project_id = configured_project or None

        try:
            if raw_json:
                service_account_info = json.loads(raw_json)
                if not isinstance(service_account_info, dict):
                    raise ValueError("FIREBASE_SERVICE_ACCOUNT_JSON must be a JSON object.")
                cred = fb_credentials.Certificate(service_account_info)
                project_id = project_id or service_account_info.get("project_id")
            elif cred_path and os.path.exists(cred_path):
                with open(cred_path, "r", encoding="utf-8") as f:
                    info = json.load(f)
                cred = fb_credentials.Certificate(info)
                project_id = project_id or info.get("project_id")
            else:
                _init_error = (
                    "Firebase Admin credentials are not configured. "
                    "Set FIREBASE_SERVICE_ACCOUNT_JSON or FIREBASE_CREDENTIALS_PATH."
                )
                return False

            bucket = configured_bucket or (f"{project_id}.firebasestorage.app" if project_id else None)
            options = {}
            if project_id:
                options["projectId"] = project_id
            if bucket:
                options["storageBucket"] = bucket

            firebase_admin.initialize_app(cred, options=options or None)
            _bucket_name = bucket
            _initialized = True
            _init_error = None
            print(f"[FIREBASE_ADMIN] Initialized successfully (project={project_id}, bucket={bucket})")
            return True
        except Exception as e:
            _init_error = f"Firebase Admin initialization failed: {str(e)}"
            print(f"[FIREBASE_ADMIN] {_init_error}")
            return False


def is_firebase_configured() -> bool:
    return _ensure_initialized()


def is_storage_configured() -> bool:
    return _ensure_initialized() and bool(_bucket_name)


def get_init_status() -> dict:
    ready = _ensure_initialized()
    return {
        "sdk_installed": _HAS_FIREBASE_SDK,
        "auth_configured": ready,
        "storage_configured": bool(ready and _bucket_name),
        "error": None if ready else _init_error,
    }


def extract_bearer_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization or not isinstance(authorization, str):
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


def verify_id_token(authorization: Optional[str]) -> dict:
    """
    Strictly verifies a Firebase ID token from the Authorization: Bearer <token> header.
    Raises HTTP 401 for missing/invalid/expired tokens.
    Raises HTTP 503 if Firebase Admin is not configured on the server.
    """
    token = extract_bearer_token(authorization)
    if not token:
        raise HTTPException(
            status_code=401,
            detail="Missing or malformed Authorization header. Expected 'Bearer <Firebase ID token>'.",
        )

    if not _ensure_initialized():
        raise HTTPException(
            status_code=503,
            detail=_init_error or "Firebase authentication service is not configured on the server.",
        )

    try:
        decoded = fb_auth.verify_id_token(token, check_revoked=False)
        uid = decoded.get("uid") or decoded.get("user_id")
        if not uid:
            raise HTTPException(status_code=401, detail="Invalid Firebase ID token: missing uid claim.")
        return {
            "uid": uid,
            "email": decoded.get("email"),
            "email_verified": bool(decoded.get("email_verified", False)),
        }
    except HTTPException:
        raise
    except Exception as e:
        err_name = type(e).__name__
        if "ExpiredIdToken" in err_name:
            raise HTTPException(status_code=401, detail="Firebase ID token has expired. Please refresh your session.")
        if "RevokedIdToken" in err_name:
            raise HTTPException(status_code=401, detail="Firebase ID token has been revoked. Please sign in again.")
        raise HTTPException(status_code=401, detail="Invalid Firebase ID token.")


def verify_id_token_optional(authorization: Optional[str]) -> Optional[dict]:
    """
    Verifies a Firebase ID token if an Authorization header is provided.
    Returns None when no header is present (used for backward-compatible
    endpoints like MOM Mode /finalize or system default /export-docx).
    Raises HTTP 401/503 if a header IS provided but invalid.
    """
    if not authorization or not authorization.strip():
        return None
    return verify_id_token(authorization)


# ── Firebase Storage Persistence for Uploaded .DOCX Templates ──
def _storage_blob_path(uid: str, template_id: str) -> str:
    return f"users/{uid}/templates/{template_id}.docx"


def upload_template_bytes(uid: str, template_id: str, content: bytes) -> Optional[str]:
    """
    Uploads a .docx template binary to Firebase Storage so it persists across
    Render container restarts. Returns the storage path on success, or None if
    Storage is not configured.
    """
    if not is_storage_configured():
        return None
    try:
        bucket = fb_storage.bucket(_bucket_name)
        blob_path = _storage_blob_path(uid, template_id)
        blob = bucket.blob(blob_path)
        blob.upload_from_string(
            content,
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        return blob_path
    except Exception as e:
        print(f"[FIREBASE_STORAGE] Upload failed for {uid}/{template_id}: {e}")
        return None


def download_template_bytes(uid: str, template_id: str) -> Optional[bytes]:
    """
    Downloads a user's .docx template binary from Firebase Storage.
    Used to automatically restore templates missing from local disk after restart.
    """
    if not is_storage_configured():
        return None
    try:
        bucket = fb_storage.bucket(_bucket_name)
        blob = bucket.blob(_storage_blob_path(uid, template_id))
        if not blob.exists():
            return None
        return blob.download_as_bytes()
    except Exception as e:
        print(f"[FIREBASE_STORAGE] Download failed for {uid}/{template_id}: {e}")
        return None


def delete_template_blob(uid: str, template_id: str) -> bool:
    """
    Deletes a user's .docx template binary from Firebase Storage if present.
    """
    if not is_storage_configured():
        return False
    try:
        bucket = fb_storage.bucket(_bucket_name)
        blob = bucket.blob(_storage_blob_path(uid, template_id))
        if blob.exists():
            blob.delete()
            return True
        return False
    except Exception as e:
        print(f"[FIREBASE_STORAGE] Delete failed for {uid}/{template_id}: {e}")
        return False


# ── Firestore Persistence for Template Metadata (Survives Render Restarts) ──
def _firestore_client():
    if not _ensure_initialized() or fb_firestore is None:
        return None
    try:
        return fb_firestore.client()
    except Exception as e:
        print(f"[FIREBASE_FIRESTORE] Client error: {e}")
        return None


def save_template_metadata(uid: str, record: dict) -> bool:
    db = _firestore_client()
    if not db or not uid or not record or not record.get("templateId"):
        return False
    try:
        doc_ref = (
            db.collection("users")
            .document(uid)
            .collection("templates")
            .document(record["templateId"])
        )
        doc_ref.set(record, merge=True)
        return True
    except Exception as e:
        print(f"[FIREBASE_FIRESTORE] Save metadata failed for {uid}/{record.get('templateId')}: {e}")
        return False


def list_template_metadata(uid: str, category: Optional[str] = None) -> Optional[list]:
    db = _firestore_client()
    if not db or not uid:
        return None
    try:
        col = db.collection("users").document(uid).collection("templates")
        docs = col.stream()
        results = []
        for snap in docs:
            data = snap.to_dict() or {}
            if not data.get("templateId"):
                data["templateId"] = snap.id
            if category and data.get("category") != category:
                continue
            results.append(data)
        return results
    except Exception as e:
        print(f"[FIREBASE_FIRESTORE] List metadata failed for {uid}: {e}")
        return None


def get_template_metadata(uid: str, template_id: str) -> Optional[dict]:
    db = _firestore_client()
    if not db or not uid or not template_id:
        return None
    try:
        snap = (
            db.collection("users")
            .document(uid)
            .collection("templates")
            .document(template_id)
            .get()
        )
        if not snap.exists:
            return None
        data = snap.to_dict() or {}
        if not data.get("templateId"):
            data["templateId"] = snap.id
        return data
    except Exception as e:
        print(f"[FIREBASE_FIRESTORE] Get metadata failed for {uid}/{template_id}: {e}")
        return None


def delete_template_metadata(uid: str, template_id: str) -> bool:
    db = _firestore_client()
    if not db or not uid or not template_id:
        return False
    try:
        doc_ref = (
            db.collection("users")
            .document(uid)
            .collection("templates")
            .document(template_id)
        )
        snap = doc_ref.get()
        if not snap.exists:
            return False
        doc_ref.delete()
        return True
    except Exception as e:
        print(f"[FIREBASE_FIRESTORE] Delete metadata failed for {uid}/{template_id}: {e}")
        return False
