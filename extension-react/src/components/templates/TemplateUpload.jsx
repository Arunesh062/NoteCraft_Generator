import React, { useState, useRef } from 'react';
import { Upload, FileText, Loader2, Check, Eye, Trash2, Edit3, AlertCircle } from 'lucide-react';

/**
 * Custom .docx template uploader and manager for a specific category.
 */
const TemplateUpload = ({
  category,
  uploadedTemplates = [],
  activeTemplateId = null,
  onUpload,
  onPreview,
  onUse,
  onRename,
  onDelete,
}) => {
  const fileInputRef = useRef(null);
  const [selectedFile, setSelectedFile] = useState(null);
  const [templateName, setTemplateName] = useState('');
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [dragOver, setDragOver] = useState(false);

  const categoryLabel = category === 'webinar_notes' ? 'Webinar Notes' : 'Class Notes';

  const handleFilePick = (file) => {
    setError('');
    setSuccess('');
    if (!file) return;
    if (!file.name.toLowerCase().endsWith('.docx')) {
      setError('Unsupported file type. Please upload a valid .docx document.');
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setError('File is too large. Maximum allowed size is 10 MB.');
      return;
    }
    setSelectedFile(file);
    if (!templateName.trim()) {
      setTemplateName(file.name.replace(/\.docx$/i, ''));
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!selectedFile) {
      setError('Please select a .docx template file first.');
      return;
    }
    setUploading(true);
    setError('');
    setSuccess('');
    try {
      const saved = await onUpload(selectedFile, templateName.trim() || selectedFile.name.replace(/\.docx$/i, ''));
      setSuccess(`"${saved.templateName}" uploaded successfully!`);
      setSelectedFile(null);
      setTemplateName('');
      if (fileInputRef.current) fileInputRef.current.value = '';
    } catch (err) {
      setError(err.message || 'Failed to upload template. Please try again.');
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="nc-tpl-upload-wrap">
      <form className="nc-tpl-upload-form" onSubmit={handleSubmit}>
        <div
          className={`nc-tpl-dropzone ${dragOver ? 'dragover' : ''}`}
          onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            handleFilePick(e.dataTransfer.files?.[0]);
          }}
          onClick={() => fileInputRef.current?.click()}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            style={{ display: 'none' }}
            onChange={(e) => handleFilePick(e.target.files?.[0])}
          />
          <Upload size={22} style={{ color: 'var(--nc-accent)' }} />
          {selectedFile ? (
            <div className="nc-tpl-selected-file">
              <strong>{selectedFile.name}</strong>
              <span>{(selectedFile.size / 1024).toFixed(1)} KB • Ready to upload</span>
            </div>
          ) : (
            <>
              <div className="nc-tpl-drop-title">Drop your .docx template here or click to browse</div>
              <div className="nc-tpl-drop-sub">
                Category: <strong>{categoryLabel}</strong> • Max 10 MB • Preserves margins, headers, footers, fonts, colors & tables
              </div>
            </>
          )}
        </div>

        <div className="nc-tpl-upload-row">
          <input
            type="text"
            className="nc-tpl-input"
            placeholder="Template display name (e.g., University Lab Report)"
            value={templateName}
            onChange={(e) => setTemplateName(e.target.value)}
            maxLength={100}
          />
          <button type="submit" className="nc-btn nc-btn-primary nc-btn-sm" disabled={uploading || !selectedFile}>
            {uploading ? <Loader2 size={14} className="nc-spin" /> : <Upload size={14} />}
            {uploading ? 'Uploading…' : 'Upload Template'}
          </button>
        </div>

        {error && (
          <div className="nc-tpl-alert error">
            <AlertCircle size={13} /> <span>{error}</span>
          </div>
        )}
        {success && (
          <div className="nc-tpl-alert success">
            <Check size={13} /> <span>{success}</span>
          </div>
        )}
      </form>

      {/* Uploaded Templates List */}
      <div className="nc-tpl-list-section">
        <h4 className="nc-tpl-section-heading">My Uploaded {categoryLabel} Templates ({uploadedTemplates.length})</h4>
        {uploadedTemplates.length === 0 ? (
          <div className="nc-tpl-empty-inline">
            No custom .docx templates uploaded for {categoryLabel} yet. Upload one above to reuse it across sessions.
          </div>
        ) : (
          <div className="nc-tpl-uploaded-list">
            {uploadedTemplates.map((tpl) => {
              const isActive = activeTemplateId === tpl.templateId;
              return (
                <div key={tpl.templateId} className={`nc-tpl-uploaded-row ${isActive ? 'active' : ''}`}>
                  <FileText size={16} style={{ color: 'var(--nc-accent)', flexShrink: 0 }} />
                  <div className="nc-tpl-uploaded-meta">
                    <div className="nc-tpl-uploaded-name">
                      {tpl.templateName}
                      {isActive && <span className="nc-tpl-mini-active">Active</span>}
                    </div>
                    <div className="nc-tpl-uploaded-sub">
                      {tpl.originalFilename || 'template.docx'}
                      {tpl.fileSize ? ` • ${(tpl.fileSize / 1024).toFixed(1)} KB` : ''}
                      {tpl.previewMetadata?.pageSize ? ` • ${tpl.previewMetadata.pageSize}` : ''}
                    </div>
                  </div>
                  <div className="nc-tpl-uploaded-actions">
                    <button type="button" className="nc-tpl-btn-sm" onClick={() => onPreview(tpl)} title="Preview">
                      <Eye size={12} /> Preview
                    </button>
                    <button
                      type="button"
                      className={`nc-tpl-btn-sm ${isActive ? 'selected' : 'primary'}`}
                      onClick={() => onUse(tpl)}
                    >
                      <Check size={12} /> {isActive ? 'Active' : 'Use'}
                    </button>
                    <button type="button" className="nc-tpl-btn-icon" onClick={() => onRename(tpl)} title="Rename">
                      <Edit3 size={12} />
                    </button>
                    <button type="button" className="nc-tpl-btn-icon danger" onClick={() => onDelete(tpl)} title="Delete">
                      <Trash2 size={12} />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};

export default TemplateUpload;
