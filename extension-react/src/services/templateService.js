/**
 * Template Management Service for NoteCraft AI.
 *
 * Connects:
 * - Backend FastAPI endpoints (/templates/*) for DOCX validation, storage, inspection, and export
 * - Cloud Firestore (users/{uid}/templates/{templateId}) for persistent per-user metadata sync
 * - Firebase Storage (users/{uid}/templates/{fileName}) when configured & allowed
 * - chrome.storage.local for active template state shared with content.jsx during recording/finalize
 */

import {
  collection,
  deleteDoc,
  doc,
  getDocs,
  serverTimestamp,
  setDoc,
  updateDoc,
} from 'firebase/firestore';
import { ref, uploadBytes, getDownloadURL, deleteObject } from 'firebase/storage';
import { BACKEND_URL } from '../../config.js';
import { auth, db, storage } from '../firebase';
import { getDefaultTemplatesByCategory } from '../data/defaultTemplates';

const STORAGE_KEY_ACTIVE = 'nc_active_templates';
const STORAGE_KEY_CATEGORY = 'nc_note_category';

/**
 * Retrieves a fresh Firebase ID token for the currently authenticated user.
 * Never falls back to untrusted client-provided user IDs.
 */
export async function getFirebaseIdToken(forceRefresh = false) {
  const user = auth?.currentUser;
  if (!user) return null;
  try {
    return await user.getIdToken(forceRefresh);
  } catch (err) {
    console.warn('[templateService] Failed to obtain Firebase ID token:', err.message);
    return null;
  }
}

export async function getAuthHeaders(extra = {}) {
  const token = await getFirebaseIdToken();
  return {
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...extra,
  };
}

/**
 * Fetch system default templates for a category ('class_notes' | 'webinar_notes').
 * Falls back cleanly to the bundled catalog if the backend is temporarily unreachable.
 */
export async function fetchDefaultTemplates(category) {
  try {
    const res = await fetch(`${BACKEND_URL}/templates/defaults?category=${encodeURIComponent(category)}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    if (Array.isArray(data.templates) && data.templates.length > 0) {
      return data.templates;
    }
  } catch (err) {
    console.warn('[templateService] Falling back to bundled defaults:', err.message);
  }
  return getDefaultTemplatesByCategory(category);
}

/**
 * Fetch user's saved templates (uploaded + customized) for a specific category.
 * Merges Firestore records with backend records so templates remain visible even
 * across reloads or ephemeral backend restarts.
 */
export async function fetchUserTemplates(uid, category) {
  if (!uid) return [];
  const byId = new Map();

  // 1. Load from backend API using verified Firebase ID token
  try {
    const headers = await getAuthHeaders();
    const res = await fetch(`${BACKEND_URL}/templates?category=${encodeURIComponent(category)}`, {
      headers,
    });
    if (res.ok) {
      const data = await res.json();
      for (const tpl of data.templates || []) {
        byId.set(tpl.templateId, tpl);
      }
    }
  } catch (err) {
    console.warn('[templateService] Backend template list unavailable:', err.message);
  }

  // 2. Merge from Firestore users/{uid}/templates
  try {
    const snap = await getDocs(collection(db, 'users', uid, 'templates'));
    for (const d of snap.docs) {
      const item = d.data();
      if (item.category === category && !byId.has(item.templateId)) {
        byId.set(item.templateId, item);
      } else if (item.category === category && byId.has(item.templateId)) {
        const merged = { ...item, ...byId.get(item.templateId) };
        if (item.fileUrl && !merged.fileUrl) merged.fileUrl = item.fileUrl;
        byId.set(item.templateId, merged);
      }
    }
  } catch (err) {
    console.warn('[templateService] Firestore template read skipped:', err.message);
  }

  return Array.from(byId.values()).sort((a, b) => {
    const ta = new Date(a.updatedAt?.seconds ? a.updatedAt.seconds * 1000 : a.updatedAt || 0).getTime();
    const tb = new Date(b.updatedAt?.seconds ? b.updatedAt.seconds * 1000 : b.updatedAt || 0).getTime();
    return tb - ta;
  });
}

/**
 * Persist template metadata in Firestore under users/{uid}/templates/{templateId}.
 */
async function syncTemplateToFirestore(uid, template) {
  if (!uid || !template?.templateId) return;
  try {
    const refDoc = doc(db, 'users', uid, 'templates', template.templateId);
    await setDoc(refDoc, {
      templateId: template.templateId,
      templateName: template.templateName,
      description: template.description || '',
      originalFilename: template.originalFilename || null,
      category: template.category,
      templateType: template.templateType,
      baseTemplateId: template.baseTemplateId || null,
      fileUrl: template.fileUrl || null,
      storagePath: template.storagePath || null,
      fileSize: template.fileSize || null,
      previewMetadata: template.previewMetadata || null,
      customizationSettings: template.customizationSettings || null,
      isActive: Boolean(template.isActive),
      createdAt: template.createdAt || new Date().toISOString(),
      updatedAt: new Date().toISOString(),
      syncedAt: serverTimestamp(),
    }, { merge: true });
  } catch (err) {
    console.warn('[templateService] Firestore metadata sync warning:', err.message);
  }
}

/**
 * Upload a custom .docx template to the backend (validates OOXML, extracts preview metadata)
 * and optionally backs up to Firebase Storage + syncs metadata to Firestore.
 */
export async function uploadCustomTemplate(uid, category, templateName, file) {
  if (!uid) throw new Error('Please sign in to upload a template.');
  if (!file) throw new Error('Please select a .docx file.');
  if (!file.name.toLowerCase().endsWith('.docx')) {
    throw new Error('Only .docx template files are supported.');
  }
  if (file.size > 10 * 1024 * 1024) {
    throw new Error('File size must be under 10 MB.');
  }

  const formData = new FormData();
  formData.append('file', file);
  formData.append('category', category);
  formData.append('template_name', templateName || file.name.replace(/\.docx$/i, ''));

  const headers = await getAuthHeaders();
  const res = await fetch(`${BACKEND_URL}/templates/upload`, {
    method: 'POST',
    headers,
    body: formData,
  });

  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    throw new Error(errBody.detail || `Upload failed (HTTP ${res.status})`);
  }

  const data = await res.json();
  const record = data.template;

  // Optional persistent backup to Firebase Storage (fails silently if bucket rules not deployed yet)
  try {
    const storagePath = `users/${uid}/templates/${record.templateId}.docx`;
    const storageRef = ref(storage, storagePath);
    await uploadBytes(storageRef, file, {
      contentType: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    });
    const fileUrl = await getDownloadURL(storageRef);
    record.fileUrl = fileUrl;
    record.firebaseStoragePath = storagePath;
  } catch (storageErr) {
    console.warn('[templateService] Firebase Storage backup unavailable (using backend storage):', storageErr.message);
  }

  await syncTemplateToFirestore(uid, record);
  return record;
}

/**
 * Save a customized copy of a system default template under the user's account.
 */
export async function saveCustomizedTemplate(uid, { category, templateName, baseTemplateId, customizationSettings, description }) {
  if (!uid) throw new Error('Please sign in to save a customized template.');

  let record = null;
  try {
    const headers = await getAuthHeaders({ 'Content-Type': 'application/json' });
    const res = await fetch(`${BACKEND_URL}/templates/custom`, {
      method: 'POST',
      headers,
      body: JSON.stringify({
        category,
        templateName,
        baseTemplateId,
        customizationSettings,
        description: description || 'Customized template',
      }),
    });
    if (!res.ok) {
      const errBody = await res.json().catch(() => ({}));
      throw new Error(errBody.detail || `Save failed (HTTP ${res.status})`);
    }
    const data = await res.json();
    record = data.template;
  } catch (err) {
    // Allow saving directly to Firestore if backend is offline
    console.warn('[templateService] Backend save failed, persisting in Firestore:', err.message);
    const id = `cust_${Date.now().toString(36)}`;
    record = {
      templateId: id,
      templateName: templateName || 'Customized Template',
      description: description || 'Customized template',
      category,
      templateType: 'default_customized',
      baseTemplateId,
      customizationSettings,
      isActive: false,
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
    };
  }

  await syncTemplateToFirestore(uid, record);
  return record;
}

/**
 * Rename or update customization settings of a user-owned template.
 */
export async function updateUserTemplate(uid, templateId, updates) {
  if (!uid || !templateId) throw new Error('Invalid template update request.');

  let updated = null;
  try {
    const headers = await getAuthHeaders({ 'Content-Type': 'application/json' });
    const res = await fetch(`${BACKEND_URL}/templates/${encodeURIComponent(templateId)}`, {
      method: 'PUT',
      headers,
      body: JSON.stringify(updates),
    });
    if (res.ok) {
      const data = await res.json();
      updated = data.template;
    }
  } catch (err) {
    console.warn('[templateService] Backend update unavailable:', err.message);
  }

  try {
    const docRef = doc(db, 'users', uid, 'templates', templateId);
    const fsPayload = { updatedAt: new Date().toISOString() };
    if (updates.templateName !== undefined) fsPayload.templateName = updates.templateName;
    if (updates.customizationSettings !== undefined) fsPayload.customizationSettings = updates.customizationSettings;
    if (updates.description !== undefined) fsPayload.description = updates.description;
    if (updates.isActive !== undefined) fsPayload.isActive = updates.isActive;
    await updateDoc(docRef, fsPayload).catch(() => setDoc(docRef, { templateId, ...fsPayload }, { merge: true }));
  } catch (err) {
    console.warn('[templateService] Firestore update warning:', err.message);
  }

  return updated || { templateId, ...updates };
}

/**
 * Delete a user-owned template (never deletes system defaults).
 */
export async function deleteUserTemplate(uid, template) {
  if (!uid || !template?.templateId) return;
  const templateId = template.templateId;

  // 1. Delete from backend
  try {
    const headers = await getAuthHeaders();
    await fetch(`${BACKEND_URL}/templates/${encodeURIComponent(templateId)}`, {
      method: 'DELETE',
      headers,
    });
  } catch (err) {
    console.warn('[templateService] Backend delete warning:', err.message);
  }

  // 2. Delete from Firebase Storage if backed up there
  if (template.firebaseStoragePath) {
    try {
      await deleteObject(ref(storage, template.firebaseStoragePath));
    } catch (_) {
      // ignore missing file
    }
  }

  // 3. Delete from Firestore
  try {
    await deleteDoc(doc(db, 'users', uid, 'templates', templateId));
  } catch (err) {
    console.warn('[templateService] Firestore delete warning:', err.message);
  }

  // 4. Clear active template reference if this template was active
  const activeMap = await getActiveTemplatesMap(uid);
  if (activeMap[template.category]?.templateId === templateId) {
    await clearActiveTemplate(template.category, uid);
  }
}

/**
 * Persist active template selection per user & category in chrome.storage.local (and notify backend).
 */
export async function getActiveTemplatesMap(uid = null) {
  let raw = {};
  if (typeof chrome !== 'undefined' && chrome?.storage?.local) {
    raw = await new Promise((resolve) => {
      chrome.storage.local.get([STORAGE_KEY_ACTIVE], (res) => {
        resolve(res?.[STORAGE_KEY_ACTIVE] || {});
      });
    });
  } else {
    try {
      raw = JSON.parse(localStorage.getItem(STORAGE_KEY_ACTIVE) || '{}');
    } catch {
      raw = {};
    }
  }
  if (!uid) return raw;
  // Return strictly the authenticated user's own active template map
  return (raw && typeof raw[uid] === 'object' && !raw[uid]?.templateId) ? raw[uid] : {};
}

export async function setActiveTemplateSelection(uid, category, template) {
  if (!uid) throw new Error('User must be signed in to select a template.');

  let allUsersMap = {};
  if (typeof chrome !== 'undefined' && chrome?.storage?.local) {
    allUsersMap = await new Promise((resolve) => {
      chrome.storage.local.get([STORAGE_KEY_ACTIVE], (res) => {
        resolve(res?.[STORAGE_KEY_ACTIVE] || {});
      });
    });
  } else {
    try {
      allUsersMap = JSON.parse(localStorage.getItem(STORAGE_KEY_ACTIVE) || '{}');
    } catch {
      allUsersMap = {};
    }
  }

  const userMap = (allUsersMap[uid] && typeof allUsersMap[uid] === 'object' && !allUsersMap[uid]?.templateId)
    ? { ...allUsersMap[uid] }
    : {};

  userMap[category] = template
    ? {
        templateId: template.templateId,
        templateName: template.templateName,
        templateType: template.templateType || (template.isSystemDefault ? 'default' : 'default_customized'),
        category,
        customizationSettings: template.customizationSettings || null,
        previewAccent: template.previewAccent || template.customizationSettings?.design?.accentColor || '#6366f1',
      }
    : null;

  allUsersMap[uid] = userMap;

  if (typeof chrome !== 'undefined' && chrome?.storage?.local) {
    chrome.storage.local.set({ [STORAGE_KEY_ACTIVE]: allUsersMap, [STORAGE_KEY_CATEGORY]: category });
  } else {
    localStorage.setItem(STORAGE_KEY_ACTIVE, JSON.stringify(allUsersMap));
    localStorage.setItem(STORAGE_KEY_CATEGORY, category);
  }

  if (template?.templateId) {
    getAuthHeaders({ 'Content-Type': 'application/json' }).then((headers) => {
      fetch(`${BACKEND_URL}/templates/${encodeURIComponent(template.templateId)}/apply`, {
        method: 'POST',
        headers,
        body: JSON.stringify({ category }),
      }).catch(() => {});
    });
  }

  return userMap[category];
}

export async function clearActiveTemplate(category, uid = null) {
  if (!uid) return;
  let allUsersMap = {};
  if (typeof chrome !== 'undefined' && chrome?.storage?.local) {
    allUsersMap = await new Promise((resolve) => {
      chrome.storage.local.get([STORAGE_KEY_ACTIVE], (res) => {
        resolve(res?.[STORAGE_KEY_ACTIVE] || {});
      });
    });
  } else {
    try {
      allUsersMap = JSON.parse(localStorage.getItem(STORAGE_KEY_ACTIVE) || '{}');
    } catch {
      allUsersMap = {};
    }
  }
  if (allUsersMap[uid]) {
    const nextUserMap = { ...allUsersMap[uid] };
    delete nextUserMap[category];
    allUsersMap[uid] = nextUserMap;
    if (typeof chrome !== 'undefined' && chrome?.storage?.local) {
      chrome.storage.local.set({ [STORAGE_KEY_ACTIVE]: allUsersMap });
    } else {
      localStorage.setItem(STORAGE_KEY_ACTIVE, JSON.stringify(allUsersMap));
    }
  }
}

export async function getSavedNoteCategory() {
  if (typeof chrome !== 'undefined' && chrome?.storage?.local) {
    return new Promise((resolve) => {
      chrome.storage.local.get([STORAGE_KEY_CATEGORY], (res) => {
        resolve(res?.[STORAGE_KEY_CATEGORY] || 'class_notes');
      });
    });
  }
  return localStorage.getItem(STORAGE_KEY_CATEGORY) || 'class_notes';
}

export function setSavedNoteCategory(category) {
  if (typeof chrome !== 'undefined' && chrome?.storage?.local) {
    chrome.storage.local.set({ [STORAGE_KEY_CATEGORY]: category });
  } else {
    localStorage.setItem(STORAGE_KEY_CATEGORY, category);
  }
}
