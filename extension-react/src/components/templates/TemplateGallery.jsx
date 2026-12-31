import React from 'react';
import { Loader2, LayoutGrid } from 'lucide-react';
import TemplateCard from './TemplateCard';

/**
 * Displays the gallery of Default Templates and/or User Customized Templates.
 */
const TemplateGallery = ({
  templates = [],
  activeTemplateId = null,
  loading = false,
  emptyTitle = 'No templates available',
  emptyDesc = 'Select a default template or upload your own .docx template.',
  onPreview,
  onUse,
  onCustomize,
  onRename,
  onDelete,
}) => {
  if (loading) {
    return (
      <div className="nc-tpl-center">
        <Loader2 className="nc-spin" size={22} style={{ color: 'var(--nc-accent)' }} />
        <span>Loading templates…</span>
      </div>
    );
  }

  if (!templates.length) {
    return (
      <div className="nc-tpl-empty">
        <LayoutGrid size={28} style={{ color: 'var(--nc-muted)' }} />
        <h4>{emptyTitle}</h4>
        <p>{emptyDesc}</p>
      </div>
    );
  }

  return (
    <div className="nc-tpl-grid">
      {templates.map((tpl) => (
        <TemplateCard
          key={tpl.templateId}
          template={tpl}
          isActive={activeTemplateId === tpl.templateId}
          onPreview={onPreview}
          onUse={onUse}
          onCustomize={onCustomize}
          onRename={onRename}
          onDelete={onDelete}
        />
      ))}
    </div>
  );
};

export default TemplateGallery;
