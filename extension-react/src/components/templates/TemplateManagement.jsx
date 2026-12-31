import React, { useState, useEffect } from 'react';
import { X, Upload, Sliders, LayoutGrid, Check, AlertCircle } from 'lucide-react';
import {
  fetchDefaultTemplates,
  fetchUserTemplates,
  uploadCustomTemplate,
  saveCustomizedTemplate,
  updateUserTemplate,
  deleteUserTemplate,
  setActiveTemplateSelection,
} from '../../services/templateService';
import TemplateGallery from './TemplateGallery';
import TemplateUpload from './TemplateUpload';
import TemplatePreview from './TemplatePreview';
import TemplateCustomizer from './TemplateCustomizer';

/**
 * Main Template Management Modal providing the exact 3 options independently
 * for Class Notes and Webinar Notes:
 *   1. Upload Custom Template
 *   2. Customize Default Template
 *   3. View Default Templates
 */
const TemplateManagement = ({
  uid,
  initialCategory = 'class_notes',
  initialSection = 'defaults', // 'upload' | 'customize' | 'defaults'
  activeTemplates = {},
  onActiveTemplateChange,
  onClose,
}) => {
  const [category, setCategory] = useState(initialCategory);
  const [section, setSection] = useState(initialSection);
  const [defaults, setDefaults] = useState([]);
  const [userTemplates, setUserTemplates] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');

  const [previewTarget, setPreviewTarget] = useState(null);
  const [customizeTarget, setCustomizeTarget] = useState(null);
  const [savingCustom, setSavingCustom] = useState(false);

  const [confirmDelete, setConfirmDelete] = useState(null);
  const [renameTarget, setRenameTarget] = useState(null);
  const [renameValue, setRenameValue] = useState('');

  const activeForCategory = activeTemplates?.[category] || null;
  const uploadedTemplates = userTemplates.filter((t) => t.templateType === 'uploaded');
  const customizedTemplates = userTemplates.filter((t) => t.templateType === 'default_customized');

  const showToast = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(''), 2800);
  };

  const loadAll = async (cat) => {
    setLoading(true);
    setError('');
    try {
      const [defs, mine] = await Promise.all([
        fetchDefaultTemplates(cat),
        fetchUserTemplates(uid, cat),
      ]);
      setDefaults(defs);
      setUserTemplates(mine);
    } catch (err) {
      setError('Unable to load templates. Please check your connection and try again.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll(category);
    setCustomizeTarget(null);
  }, [category, uid]);

  const handleUseTemplate = async (tpl) => {
    try {
      const selected = await setActiveTemplateSelection(uid, category, tpl);
      onActiveTemplateChange?.(category, selected);
      setPreviewTarget(null);
      showToast(`Active template set to "${tpl.templateName}"`);
    } catch (err) {
      setError(err.message || 'Could not select template.');
    }
  };

  const handleUpload = async (file, name) => {
    const saved = await uploadCustomTemplate(uid, category, name, file);
    setUserTemplates((prev) => [saved, ...prev]);
    showToast(`Uploaded "${saved.templateName}"`);
    return saved;
  };

  const handleSaveCustom = async ({ name, settings, baseTemplateId, existingId }) => {
    setSavingCustom(true);
    setError('');
    try {
      if (existingId) {
        const updated = await updateUserTemplate(uid, existingId, {
          templateName: name,
          customizationSettings: settings,
        });
        setUserTemplates((prev) =>
          prev.map((t) => (t.templateId === existingId ? { ...t, ...updated, templateName: name, customizationSettings: settings } : t))
        );
        if (activeForCategory?.templateId === existingId) {
          const nextActive = await setActiveTemplateSelection(uid, category, { ...customizeTarget, templateName: name, customizationSettings: settings });
          onActiveTemplateChange?.(category, nextActive);
        }
        showToast(`Updated "${name}"`);
      } else {
        const created = await saveCustomizedTemplate(uid, {
          category,
          templateName: name,
          baseTemplateId,
          customizationSettings: settings,
          description: `Customized from ${customizeTarget?.templateName || 'default template'}`,
        });
        setUserTemplates((prev) => [created, ...prev]);
        showToast(`Saved custom template "${name}"`);
      }
      setCustomizeTarget(null);
      setSection('customize');
    } catch (err) {
      setError(err.message || 'Failed to save customized template.');
    } finally {
      setSavingCustom(false);
    }
  };

  const handleDeleteConfirm = async () => {
    if (!confirmDelete) return;
    try {
      await deleteUserTemplate(uid, confirmDelete);
      setUserTemplates((prev) => prev.filter((t) => t.templateId !== confirmDelete.templateId));
      if (activeForCategory?.templateId === confirmDelete.templateId) {
        onActiveTemplateChange?.(category, null);
      }
      showToast(`Deleted "${confirmDelete.templateName}"`);
    } catch (err) {
      setError(err.message || 'Failed to delete template.');
    } finally {
      setConfirmDelete(null);
    }
  };

  const handleRenameConfirm = async () => {
    if (!renameTarget || !renameValue.trim()) return;
    try {
      await updateUserTemplate(uid, renameTarget.templateId, { templateName: renameValue.trim() });
      setUserTemplates((prev) =>
        prev.map((t) => (t.templateId === renameTarget.templateId ? { ...t, templateName: renameValue.trim() } : t))
      );
      if (activeForCategory?.templateId === renameTarget.templateId) {
        const nextActive = { ...activeForCategory, templateName: renameValue.trim() };
        onActiveTemplateChange?.(category, nextActive);
      }
      showToast('Template renamed');
    } catch (err) {
      setError(err.message || 'Failed to rename template.');
    } finally {
      setRenameTarget(null);
      setRenameValue('');
    }
  };

  const categoryLabel = category === 'webinar_notes' ? 'Webinar Notes' : 'Class Notes';

  return (
    <div className="nc-tpl-modal-overlay" onClick={onClose}>
      <div className="nc-tpl-modal" onClick={(e) => e.stopPropagation()}>
        {/* Header */}
        <div className="nc-tpl-modal-header">
          <div>
            <h2>Template Management</h2>
            <p>Choose, upload, or customize templates for your {categoryLabel}</p>
          </div>
          <div className="nc-tpl-header-right">
            <div className="nc-tpl-cat-pills">
              <button type="button" className={category === 'class_notes' ? 'active' : ''} onClick={() => setCategory('class_notes')}>
                🎓 Class Notes
              </button>
              <button type="button" className={category === 'webinar_notes' ? 'active' : ''} onClick={() => setCategory('webinar_notes')}>
                🎙️ Webinar Notes
              </button>
            </div>
            <button type="button" className="nc-action-btn" onClick={onClose} title="Close">
              <X size={18} />
            </button>
          </div>
        </div>

        {/* Exact 3 Main Template Options */}
        {!customizeTarget && (
          <div className="nc-tpl-main-tabs">
            <button type="button" className={section === 'upload' ? 'active' : ''} onClick={() => setSection('upload')}>
              <Upload size={14} /> Upload Custom Template
            </button>
            <button type="button" className={section === 'customize' ? 'active' : ''} onClick={() => setSection('customize')}>
              <Sliders size={14} /> Customize Default Template
            </button>
            <button type="button" className={section === 'defaults' ? 'active' : ''} onClick={() => setSection('defaults')}>
              <LayoutGrid size={14} /> View Default Templates
            </button>
          </div>
        )}

        {/* Notifications */}
        {toast && (
          <div className="nc-tpl-toast">
            <Check size={13} /> {toast}
          </div>
        )}
        {error && (
          <div className="nc-tpl-alert error" style={{ margin: '8px 18px 0' }}>
            <AlertCircle size={13} /> <span>{error}</span>
          </div>
        )}

        {/* Body */}
        <div className="nc-tpl-modal-body">
          {customizeTarget ? (
            <TemplateCustomizer
              template={customizeTarget}
              saving={savingCustom}
              onSave={handleSaveCustom}
              onCancel={() => setCustomizeTarget(null)}
            />
          ) : section === 'upload' ? (
            <TemplateUpload
              category={category}
              uploadedTemplates={uploadedTemplates}
              activeTemplateId={activeForCategory?.templateId}
              onUpload={handleUpload}
              onPreview={setPreviewTarget}
              onUse={handleUseTemplate}
              onRename={(tpl) => { setRenameTarget(tpl); setRenameValue(tpl.templateName); }}
              onDelete={setConfirmDelete}
            />
          ) : section === 'customize' ? (
            <div className="nc-tpl-customize-hub">
              {customizedTemplates.length > 0 && (
                <div className="nc-tpl-list-section">
                  <h4 className="nc-tpl-section-heading">My Customized {categoryLabel} Templates ({customizedTemplates.length})</h4>
                  <TemplateGallery
                    templates={customizedTemplates}
                    activeTemplateId={activeForCategory?.templateId}
                    onPreview={setPreviewTarget}
                    onUse={handleUseTemplate}
                    onCustomize={(tpl) => setCustomizeTarget(tpl)}
                    onRename={(tpl) => { setRenameTarget(tpl); setRenameValue(tpl.templateName); }}
                    onDelete={setConfirmDelete}
                  />
                </div>
              )}
              <div className="nc-tpl-list-section">
                <h4 className="nc-tpl-section-heading">
                  Select a Default {categoryLabel} Template to Customize
                </h4>
                <TemplateGallery
                  templates={defaults}
                  loading={loading}
                  activeTemplateId={activeForCategory?.templateId}
                  onPreview={setPreviewTarget}
                  onUse={handleUseTemplate}
                  onCustomize={(tpl) => setCustomizeTarget(tpl)}
                />
              </div>
            </div>
          ) : (
            <TemplateGallery
              templates={[...customizedTemplates, ...defaults]}
              loading={loading}
              activeTemplateId={activeForCategory?.templateId}
              onPreview={setPreviewTarget}
              onUse={handleUseTemplate}
              onCustomize={(tpl) => setCustomizeTarget(tpl)}
              onRename={(tpl) => { setRenameTarget(tpl); setRenameValue(tpl.templateName); }}
              onDelete={setConfirmDelete}
            />
          )}
        </div>

        {/* Footer */}
        {!customizeTarget && (
          <div className="nc-tpl-modal-footer">
            <div className="nc-tpl-footer-active">
              Active {categoryLabel}:{' '}
              <strong>{activeForCategory ? activeForCategory.templateName : 'Standard Default Format'}</strong>
            </div>
            <button type="button" className="nc-btn nc-btn-primary nc-btn-sm" style={{ width: 'auto' }} onClick={onClose}>
              <Check size={13} /> Confirm & Done
            </button>
          </div>
        )}
      </div>

      {/* Preview Submodal */}
      {previewTarget && (
        <TemplatePreview
          template={previewTarget}
          onClose={() => setPreviewTarget(null)}
          onUse={handleUseTemplate}
          onCustomize={previewTarget.templateType !== 'uploaded' ? (tpl) => { setPreviewTarget(null); setCustomizeTarget(tpl); } : undefined}
        />
      )}

      {/* Delete Confirmation */}
      {confirmDelete && (
        <div className="nc-tpl-submodal-overlay" onClick={() => setConfirmDelete(null)}>
          <div className="nc-modal-card" onClick={(e) => e.stopPropagation()}>
            <h4 className="nc-modal-title">Delete "{confirmDelete.templateName}"?</h4>
            <p className="nc-modal-desc">This removes your saved template permanently. System default templates are never affected.</p>
            <div className="nc-modal-actions">
              <button type="button" className="nc-btn nc-btn-ghost nc-btn-sm" onClick={() => setConfirmDelete(null)}>Cancel</button>
              <button type="button" className="nc-btn nc-btn-danger nc-btn-sm" onClick={handleDeleteConfirm}>Delete</button>
            </div>
          </div>
        </div>
      )}

      {/* Rename Modal */}
      {renameTarget && (
        <div className="nc-tpl-submodal-overlay" onClick={() => setRenameTarget(null)}>
          <div className="nc-modal-card" onClick={(e) => e.stopPropagation()}>
            <h4 className="nc-modal-title">Rename Template</h4>
            <input
              type="text"
              className="nc-tpl-input"
              style={{ marginTop: 8, marginBottom: 12, width: '100%' }}
              value={renameValue}
              onChange={(e) => setRenameValue(e.target.value)}
              maxLength={100}
              autoFocus
            />
            <div className="nc-modal-actions">
              <button type="button" className="nc-btn nc-btn-ghost nc-btn-sm" onClick={() => setRenameTarget(null)}>Cancel</button>
              <button type="button" className="nc-btn nc-btn-primary nc-btn-sm" onClick={handleRenameConfirm}>Save Name</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default TemplateManagement;
