import React from 'react';
import { Upload, Sliders, LayoutGrid, Eye, FileText, X } from 'lucide-react';

/**
 * Compact active-template selector bar rendered inside New Session
 * when Class / Webinar Notes mode is active.
 */
const ActiveTemplate = ({
  noteCategory,
  onCategoryChange,
  activeTemplate,
  onOpenSection,
  onPreviewActive,
  onClearActive,
}) => {
  const isWebinar = noteCategory === 'webinar_notes';

  return (
    <div className="nc-active-tpl-box">
      {/* Category Toggle: Class Notes vs Webinar Notes */}
      <div className="nc-cat-toggle">
        <button
          type="button"
          className={`nc-cat-btn ${!isWebinar ? 'active' : ''}`}
          onClick={() => onCategoryChange('class_notes')}
        >
          🎓 Class Notes
        </button>
        <button
          type="button"
          className={`nc-cat-btn ${isWebinar ? 'active' : ''}`}
          onClick={() => onCategoryChange('webinar_notes')}
        >
          🎙️ Webinar Notes
        </button>
      </div>

      {/* Currently Selected Template */}
      <div className="nc-active-tpl-current">
        <div className="nc-active-tpl-info">
          <FileText size={13} style={{ color: activeTemplate?.previewAccent || '#6366f1', flexShrink: 0 }} />
          <div>
            <div className="nc-active-tpl-label">Active Template</div>
            <div className="nc-active-tpl-name" title={activeTemplate?.templateName || 'Default Format'}>
              {activeTemplate ? activeTemplate.templateName : 'Standard Default Format'}
            </div>
          </div>
        </div>
        {activeTemplate && (
          <div className="nc-active-tpl-quick">
            <button type="button" onClick={onPreviewActive} title="Preview Template">
              <Eye size={12} />
            </button>
            <button type="button" onClick={onClearActive} title="Reset to standard format">
              <X size={12} />
            </button>
          </div>
        )}
      </div>

      {/* Exactly 3 Main Template Options */}
      <div className="nc-tpl-three-options">
        <button type="button" className="nc-tpl-opt-btn" onClick={() => onOpenSection('upload')}>
          <Upload size={12} />
          <span>Upload Custom Template</span>
        </button>
        <button type="button" className="nc-tpl-opt-btn" onClick={() => onOpenSection('customize')}>
          <Sliders size={12} />
          <span>Customize Default Template</span>
        </button>
        <button type="button" className="nc-tpl-opt-btn" onClick={() => onOpenSection('defaults')}>
          <LayoutGrid size={12} />
          <span>View Default Templates</span>
        </button>
      </div>
    </div>
  );
};

export default ActiveTemplate;
