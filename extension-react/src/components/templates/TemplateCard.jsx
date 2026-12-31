import React from 'react';
import { Eye, Check, Sliders, Trash2, Edit3, FileText } from 'lucide-react';

/**
 * Reusable card for displaying a default, customized, or uploaded template.
 */
const TemplateCard = ({
  template,
  isActive = false,
  onPreview,
  onUse,
  onCustomize,
  onRename,
  onDelete,
}) => {
  const isUploaded = template.templateType === 'uploaded';
  const isCustomized = template.templateType === 'default_customized';
  const settings = template.customizationSettings || {};
  const accent =
    template.previewAccent ||
    settings.design?.accentColor ||
    settings.design?.headingColor ||
    '#6366f1';
  const bg = settings.design?.backgroundColor || template.previewBg || '#ffffff';
  const headingColor = settings.design?.headingColor || accent;
  const visibleSections = (settings.structure?.sections || []).filter((s) => s.visible !== false).slice(0, 4);
  const categoryLabel = template.category === 'webinar_notes' ? 'Webinar Notes' : 'Class Notes';

  return (
    <div className={`nc-tpl-card ${isActive ? 'active' : ''}`}>
      {/* Mini Document Thumbnail */}
      <div
        className="nc-tpl-thumb"
        style={{ backgroundColor: bg, borderTop: `4px solid ${accent}` }}
        onClick={() => onPreview(template)}
        title="Click to preview"
      >
        {isUploaded ? (
          <div className="nc-tpl-thumb-upload">
            <FileText size={26} style={{ color: accent }} />
            <span>DOCX</span>
            {template.previewMetadata?.pageSize && (
              <small>{template.previewMetadata.pageSize} • {template.previewMetadata.orientation}</small>
            )}
          </div>
        ) : (
          <div className="nc-tpl-thumb-doc">
            <div className="nc-tpl-thumb-title" style={{ backgroundColor: headingColor }} />
            <div className="nc-tpl-thumb-sub" style={{ backgroundColor: `${accent}55` }} />
            <div className="nc-tpl-thumb-table" style={{ borderColor: `${accent}44` }}>
              <div style={{ backgroundColor: `${accent}22` }} />
              <div />
            </div>
            {settings.structure?.layoutVariant === 'cornell' ? (
              <div className="nc-tpl-thumb-cornell">
                <div className="nc-tpl-thumb-cue" style={{ backgroundColor: `${accent}22` }} />
                <div className="nc-tpl-thumb-lines">
                  <span />
                  <span />
                  <span />
                </div>
              </div>
            ) : (
              <div className="nc-tpl-thumb-sections">
                {(visibleSections.length ? visibleSections : [1, 2, 3]).map((_, idx) => (
                  <div key={idx} className="nc-tpl-thumb-sec">
                    <div className="nc-tpl-thumb-h" style={{ backgroundColor: headingColor }} />
                    <div className="nc-tpl-thumb-line" />
                    <div className="nc-tpl-thumb-line short" />
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
        {isActive && (
          <div className="nc-tpl-active-pill">
            <Check size={10} /> Active
          </div>
        )}
      </div>

      {/* Info */}
      <div className="nc-tpl-card-body">
        <div className="nc-tpl-card-badges">
          <span className="nc-tpl-badge-cat">{categoryLabel}</span>
          {isUploaded && <span className="nc-tpl-badge-type uploaded">Uploaded</span>}
          {isCustomized && <span className="nc-tpl-badge-type custom">Customized</span>}
        </div>
        <h4 className="nc-tpl-card-title" title={template.templateName}>
          {template.templateName}
        </h4>
        <p className="nc-tpl-card-desc">
          {template.description ||
            (isUploaded
              ? `${template.originalFilename || 'Custom .docx template'}`
              : 'Ready-to-use structured template.')}
        </p>

        {/* Actions */}
        <div className="nc-tpl-card-actions">
          <button type="button" className="nc-tpl-btn-sm" onClick={() => onPreview(template)}>
            <Eye size={12} /> Preview
          </button>
          <button
            type="button"
            className={`nc-tpl-btn-sm ${isActive ? 'selected' : 'primary'}`}
            onClick={() => onUse(template)}
          >
            <Check size={12} /> {isActive ? 'Selected' : 'Use'}
          </button>
          {!isUploaded && onCustomize && (
            <button type="button" className="nc-tpl-btn-sm" onClick={() => onCustomize(template)} title="Customize Template">
              <Sliders size={12} /> {isCustomized ? 'Edit' : 'Customize'}
            </button>
          )}
          {(isUploaded || isCustomized) && onRename && (
            <button type="button" className="nc-tpl-btn-icon" onClick={() => onRename(template)} title="Rename">
              <Edit3 size={12} />
            </button>
          )}
          {(isUploaded || isCustomized) && onDelete && (
            <button type="button" className="nc-tpl-btn-icon danger" onClick={() => onDelete(template)} title="Delete">
              <Trash2 size={12} />
            </button>
          )}
        </div>
      </div>
    </div>
  );
};

export default TemplateCard;
