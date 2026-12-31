import React from 'react';
import { X, Check, Sliders, FileText, Layout, Type, Palette, Table } from 'lucide-react';
import { SAMPLE_PREVIEW_NOTES } from '../../data/defaultTemplates';

const BULLET_CHARS = {
  disc: '•',
  circle: '◦',
  square: '▪',
  dash: '–',
  arrow: '▸',
};

/**
 * Live document preview modal for default, customized, and uploaded templates.
 */
const TemplatePreview = ({ template, overrideSettings = null, onClose, onUse, onCustomize, inline = false }) => {
  if (!template) return null;

  const isUploaded = template.templateType === 'uploaded';
  const settings = overrideSettings || template.customizationSettings || {};
  const design = settings.design || {};
  const structure = settings.structure || {};
  const formatting = settings.formatting || {};

  const sampleData = SAMPLE_PREVIEW_NOTES[template.category] || SAMPLE_PREVIEW_NOTES.class_notes;
  const bullet = BULLET_CHARS[formatting.bulletStyle || 'disc'] || '•';
  const isCornell = structure.layoutVariant === 'cornell';

  const visibleSections = (structure.sections || [])
    .slice()
    .sort((a, b) => (a.order || 99) - (b.order || 99))
    .filter((s) => s.visible !== false);

  const renderSectionContent = (sid) => {
    const val = sampleData[sid];
    if (!val) return <p className="nc-pv-muted">Content from AI notes will render here when available.</p>;

    if (typeof val === 'string') {
      const isSummary = sid === 'final_summary' && formatting.highlightImportant;
      return (
        <p
          className={isSummary ? 'nc-pv-callout' : ''}
          style={isSummary ? { backgroundColor: design.calloutBg, borderLeftColor: design.accentColor } : undefined}
        >
          {val}
        </p>
      );
    }

    if (sid === 'key_takeaways') {
      const ktStyle = formatting.keyTakeawaysStyle || 'callout';
      return (
        <div className="nc-pv-list">
          {val.map((item, idx) => (
            <div
              key={idx}
              className={ktStyle !== 'list' ? 'nc-pv-callout-item' : 'nc-pv-list-item'}
              style={ktStyle !== 'list' ? { backgroundColor: design.calloutBg, borderLeftColor: design.accentColor, fontWeight: ktStyle === 'highlight' ? 600 : 400 } : undefined}
            >
              <span style={{ color: design.accentColor, marginRight: 5 }}>{bullet}</span>
              {item}
            </div>
          ))}
        </div>
      );
    }

    if (sid === 'detailed_notes') {
      return val.map((item, idx) => (
        <div key={idx} className="nc-pv-subblock">
          <div style={{ color: design.headingColor, fontWeight: 700, marginBottom: 2 }}>
            {idx + 1}. {item.topic_title}
          </div>
          <div>{item.explanation}</div>
          {(item.key_points || []).map((kp, j) => (
            <div key={j} style={{ paddingLeft: 10 }}>
              <span style={{ color: design.accentColor, marginRight: 5 }}>{bullet}</span>
              {kp}
            </div>
          ))}
        </div>
      ));
    }

    if (sid === 'important_concepts') {
      return val.map((c, idx) => (
        <div key={idx} className="nc-pv-list-item">
          <span style={{ color: design.accentColor, marginRight: 5 }}>{bullet}</span>
          <strong style={{ color: design.headingColor }}>{c.term_or_concept}: </strong>
          {c.definition_or_explanation}
        </div>
      ));
    }

    if (sid === 'code_technical_examples') {
      const isDark = formatting.codeStyle === 'dark';
      return val.map((c, idx) => (
        <div key={idx} className="nc-pv-code-wrap">
          <div style={{ color: design.accentColor, fontWeight: 700, fontSize: '0.9em' }}>{c.language_or_context}</div>
          <pre
            className="nc-pv-code"
            style={{
              backgroundColor: isDark ? '#0f172a' : (design.codeBg || '#f1f5f9'),
              color: isDark ? '#f8fafc' : '#0f172a',
              borderLeft: formatting.codeStyle !== 'simple' ? `3px solid ${design.accentColor}` : 'none',
            }}
          >
            {c.code_snippet}
          </pre>
          <div style={{ fontStyle: 'italic', fontSize: '0.88em' }}>{c.explanation}</div>
        </div>
      ));
    }

    if (sid === 'questions_and_answers') {
      return val.map((qa, idx) => (
        <div
          key={idx}
          className={formatting.highlightImportant ? 'nc-pv-qa-box' : 'nc-pv-list-item'}
          style={formatting.highlightImportant ? { backgroundColor: design.calloutBg } : undefined}
        >
          <div><strong style={{ color: design.headingColor }}>Q:</strong> {qa.question}</div>
          <div><strong style={{ color: design.accentColor }}>A:</strong> {qa.answer}</div>
        </div>
      ));
    }

    if (Array.isArray(val)) {
      return val.map((item, idx) => (
        <div key={idx} className="nc-pv-list-item">
          <span style={{ color: design.accentColor, marginRight: 5 }}>
            {sid === 'practice_questions' || sid === 'learning_objectives' ? `${idx + 1}.` : bullet}
          </span>
          {String(item)}
        </div>
      ));
    }

    return null;
  };

  const docSheet = isUploaded ? (
    <div className="nc-pv-uploaded-card">
      <div className="nc-pv-uploaded-head">
        <FileText size={22} />
        <div>
          <h4>{template.templateName}</h4>
          <small>{template.originalFilename || 'Uploaded .docx template'}</small>
        </div>
      </div>

      {template.previewMetadata ? (
        <div className="nc-pv-meta-grid">
          <div className="nc-pv-meta-item">
            <Layout size={13} />
            <span>Page: <strong>{template.previewMetadata.pageSize || 'A4'} ({template.previewMetadata.orientation || 'portrait'})</strong></span>
          </div>
          <div className="nc-pv-meta-item">
            <Type size={13} />
            <span>Font: <strong>{template.previewMetadata.primaryFont || 'Default'} ({template.previewMetadata.primaryFontSize || 11}pt)</strong></span>
          </div>
          <div className="nc-pv-meta-item">
            <Table size={13} />
            <span>Tables: <strong>{template.previewMetadata.tableCount ?? 0}</strong> • Paragraphs: <strong>{template.previewMetadata.paragraphCount ?? 0}</strong></span>
          </div>
          <div className="nc-pv-meta-item">
            <Palette size={13} />
            <span>
              Colors: {(template.previewMetadata.colors || []).length > 0 ? (
                template.previewMetadata.colors.slice(0, 5).map((col) => (
                  <span key={col} className="nc-pv-color-dot" style={{ backgroundColor: col }} title={col} />
                ))
              ) : 'Theme default'}
            </span>
          </div>
        </div>
      ) : (
        <p className="nc-pv-muted">Preview metadata will be extracted from the uploaded DOCX file.</p>
      )}

      {template.previewMetadata?.hasHeader && (
        <div className="nc-pv-info-block">
          <strong>Header:</strong> {template.previewMetadata.headers.join(' | ')}
        </div>
      )}
      {template.previewMetadata?.hasFooter && (
        <div className="nc-pv-info-block">
          <strong>Footer:</strong> {template.previewMetadata.footers.join(' | ')}
        </div>
      )}
      {template.previewMetadata?.placeholders?.length > 0 && (
        <div className="nc-pv-info-block">
          <strong>Detected Placeholders:</strong>{' '}
          {template.previewMetadata.placeholders.map((ph) => (
            <code key={ph} className="nc-pv-tag">{ph}</code>
          ))}
        </div>
      )}
      {template.previewMetadata?.headings?.length > 0 && (
        <div className="nc-pv-info-block">
          <strong>Detected Structure / Headings:</strong>
          <ul className="nc-pv-heading-list">
            {template.previewMetadata.headings.map((h, i) => (
              <li key={i}><span>{h.style}</span> — {h.text}</li>
            ))}
          </ul>
        </div>
      )}
      <p className="nc-pv-note">
        When you export notes with this template, NoteCraft preserves your uploaded document’s margins, page layout, headers/footers, styles, tables, and colors, replaces any <code>{'{{PLACEHOLDER}}'}</code> tags, and inserts structured AI notes cleanly.
      </p>
    </div>
  ) : (
    <div
      className="nc-pv-page"
      style={{
        backgroundColor: design.backgroundColor || '#FFFFFF',
        color: design.fontColor || '#1E293B',
        fontFamily: design.fontFamily || 'Calibri, sans-serif',
        fontSize: `${Math.max(9.5, Math.min(13, (design.fontSize || 10) * 1.05))}px`,
        lineHeight: design.lineSpacing || 1.15,
        padding: `${Math.max(14, (design.margins?.top || 48) * 0.35)}px ${Math.max(16, (design.margins?.left || 50) * 0.38)}px`,
        aspectRatio: design.orientation === 'landscape' ? '1.35 / 1' : undefined,
      }}
    >
      {structure.showHeader && (structure.institutionName || structure.headerText) && (
        <div className="nc-pv-header" style={{ color: design.accentColor }}>
          {[structure.institutionName, structure.headerText].filter(Boolean).join(' | ')}
        </div>
      )}

      {structure.institutionName && (
        <div className="nc-pv-inst" style={{ color: design.accentColor }}>
          {structure.institutionName.toUpperCase()}
        </div>
      )}

      <div className="nc-pv-doc-title" style={{ color: design.headingColor }}>
        {structure.documentTitle || template.templateName}
      </div>
      {structure.subtitle && <div className="nc-pv-doc-subtitle">{structure.subtitle}</div>}
      <div className="nc-pv-divider" style={{ backgroundColor: design.accentColor }} />

      {/* Metadata Table */}
      <table className={`nc-pv-table style-${formatting.tableStyle || 'grid'}`}>
        <tbody>
          <tr>
            <td style={{ backgroundColor: design.tableHeaderBg, color: design.headingColor }}><strong>Title</strong></td>
            <td>{sampleData.session_title}</td>
          </tr>
          <tr>
            <td style={{ backgroundColor: design.tableHeaderBg, color: design.headingColor }}><strong>Date</strong></td>
            <td>{sampleData.date}</td>
          </tr>
          <tr>
            <td style={{ backgroundColor: design.tableHeaderBg, color: design.headingColor }}><strong>Speaker</strong></td>
            <td>{sampleData.speaker_instructor}</td>
          </tr>
        </tbody>
      </table>

      {/* Sections */}
      {isCornell ? (
        <div className="nc-pv-cornell-grid">
          {visibleSections.filter((s) => s.id !== 'final_summary').map((sec) => (
            <React.Fragment key={sec.id}>
              <div className="nc-pv-cornell-cue" style={{ backgroundColor: design.calloutBg, color: design.headingColor }}>
                {sec.label}
              </div>
              <div className="nc-pv-cornell-note">{renderSectionContent(sec.id)}</div>
            </React.Fragment>
          ))}
        </div>
      ) : (
        visibleSections.map((sec, idx) => (
          <div key={sec.id} className="nc-pv-section" style={{ marginBottom: `${Math.max(6, design.paragraphSpacing || 6) + 3}px` }}>
            <div className="nc-pv-sec-hdr" style={{ color: design.headingColor, borderBottomColor: design.accentColor }}>
              {idx + 1}. {sec.label}
            </div>
            {renderSectionContent(sec.id)}
          </div>
        ))
      )}

      {isCornell && visibleSections.some((s) => s.id === 'final_summary') && (
        <div className="nc-pv-section" style={{ marginTop: 8 }}>
          <div className="nc-pv-sec-hdr" style={{ color: design.headingColor, borderBottomColor: design.accentColor }}>
            CORNELL SUMMARY
          </div>
          {renderSectionContent('final_summary')}
        </div>
      )}

      {(structure.showFooter || structure.showPageNumbers) && (
        <div className="nc-pv-footer">
          {structure.showFooter ? structure.footerText : ''}
          {structure.showFooter && structure.showPageNumbers ? '  •  ' : ''}
          {structure.showPageNumbers ? 'Page 1 of 1' : ''}
        </div>
      )}
    </div>
  );

  if (inline) {
    return <div className="nc-pv-inline-wrap">{docSheet}</div>;
  }

  return (
    <div className="nc-tpl-submodal-overlay" onClick={onClose}>
      <div className="nc-tpl-submodal" onClick={(e) => e.stopPropagation()}>
        <div className="nc-tpl-submodal-header">
          <div>
            <h3>Preview: {template.templateName}</h3>
            <small>{template.category === 'webinar_notes' ? 'Webinar Notes' : 'Class Notes'} Template</small>
          </div>
          <button type="button" className="nc-action-btn" onClick={onClose} title="Close">
            <X size={16} />
          </button>
        </div>
        <div className="nc-tpl-submodal-body">{docSheet}</div>
        <div className="nc-tpl-submodal-footer">
          <button type="button" className="nc-btn nc-btn-ghost nc-btn-sm" onClick={onClose}>
            Close
          </button>
          {!isUploaded && onCustomize && (
            <button type="button" className="nc-btn nc-btn-ghost nc-btn-sm" onClick={() => onCustomize(template)}>
              <Sliders size={13} /> Customize
            </button>
          )}
          {onUse && (
            <button type="button" className="nc-btn nc-btn-primary nc-btn-sm" onClick={() => onUse(template)}>
              <Check size={13} /> Use This Template
            </button>
          )}
        </div>
      </div>
    </div>
  );
};

export default TemplatePreview;
