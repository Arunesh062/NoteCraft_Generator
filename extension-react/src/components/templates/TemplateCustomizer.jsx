import React, { useState } from 'react';
import {
  Save,
  X,
  RotateCcw,
  ArrowUp,
  ArrowDown,
  Eye,
  EyeOff,
  Loader2,
  Palette,
  Layout,
  ListChecks,
} from 'lucide-react';
import { cloneSettings, getDefaultTemplateById } from '../../data/defaultTemplates';
import TemplatePreview from './TemplatePreview';

const FONT_OPTIONS = ['Calibri', 'Arial', 'Georgia', 'Times New Roman', 'Verdana', 'Tahoma', 'Trebuchet MS'];

/**
 * Full template customization editor with live side-by-side preview.
 * Never modifies the original system default template.
 */
const TemplateCustomizer = ({ template, onSave, onCancel, saving = false }) => {
  const isEditingCustom = template.templateType === 'default_customized';
  const baseId = isEditingCustom ? template.baseTemplateId : template.templateId;

  const [name, setName] = useState(
    isEditingCustom ? template.templateName : `${template.templateName} (Custom)`
  );
  const [settings, setSettings] = useState(() => cloneSettings(template.customizationSettings));
  const [tab, setTab] = useState('design'); // design | structure | formatting

  const updateDesign = (key, value) => {
    setSettings((prev) => ({
      ...prev,
      design: { ...prev.design, [key]: value },
    }));
  };

  const updateMargin = (side, value) => {
    setSettings((prev) => ({
      ...prev,
      design: {
        ...prev.design,
        margins: { ...prev.design.margins, [side]: Number(value) || 36 },
      },
    }));
  };

  const updateStructure = (key, value) => {
    setSettings((prev) => ({
      ...prev,
      structure: { ...prev.structure, [key]: value },
    }));
  };

  const updateFormatting = (key, value) => {
    setSettings((prev) => ({
      ...prev,
      formatting: { ...prev.formatting, [key]: value },
    }));
  };

  const toggleSection = (sid) => {
    setSettings((prev) => ({
      ...prev,
      structure: {
        ...prev.structure,
        sections: (prev.structure.sections || []).map((s) =>
          s.id === sid ? { ...s, visible: !s.visible } : s
        ),
      },
    }));
  };

  const renameSection = (sid, label) => {
    setSettings((prev) => ({
      ...prev,
      structure: {
        ...prev.structure,
        sections: (prev.structure.sections || []).map((s) =>
          s.id === sid ? { ...s, label } : s
        ),
      },
    }));
  };

  const moveSection = (index, direction) => {
    setSettings((prev) => {
      const list = [...(prev.structure.sections || [])].sort((a, b) => (a.order || 99) - (b.order || 99));
      const target = index + direction;
      if (target < 0 || target >= list.length) return prev;
      [list[index], list[target]] = [list[target], list[index]];
      return {
        ...prev,
        structure: {
          ...prev.structure,
          sections: list.map((s, i) => ({ ...s, order: i + 1 })),
        },
      };
    });
  };

  const handleReset = () => {
    const original = getDefaultTemplateById(baseId);
    if (original) {
      setSettings(cloneSettings(original.customizationSettings));
    }
  };

  const orderedSections = [...(settings.structure.sections || [])].sort(
    (a, b) => (a.order || 99) - (b.order || 99)
  );

  return (
    <div className="nc-cust-wrap">
      {/* Top Bar */}
      <div className="nc-cust-topbar">
        <div className="nc-cust-name-group">
          <label>Template Name</label>
          <input
            type="text"
            className="nc-tpl-input"
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={100}
            placeholder="Custom template name"
          />
        </div>
        <div className="nc-cust-actions">
          <button type="button" className="nc-tpl-btn-sm" onClick={handleReset} title="Reset to original default settings">
            <RotateCcw size={12} /> Reset to Default
          </button>
          <button type="button" className="nc-tpl-btn-sm" onClick={onCancel} disabled={saving}>
            <X size={12} /> Cancel
          </button>
          <button
            type="button"
            className="nc-tpl-btn-sm primary"
            disabled={saving || !name.trim()}
            onClick={() => onSave({ name: name.trim(), settings, baseTemplateId: baseId, existingId: isEditingCustom ? template.templateId : null })}
          >
            {saving ? <Loader2 size={12} className="nc-spin" /> : <Save size={12} />}
            {saving ? 'Saving…' : 'Save Template'}
          </button>
        </div>
      </div>

      {/* Editor + Live Preview Split */}
      <div className="nc-cust-split">
        {/* Left Controls */}
        <div className="nc-cust-controls">
          <div className="nc-cust-tabs">
            <button type="button" className={tab === 'design' ? 'active' : ''} onClick={() => setTab('design')}>
              <Palette size={12} /> Design
            </button>
            <button type="button" className={tab === 'structure' ? 'active' : ''} onClick={() => setTab('structure')}>
              <Layout size={12} /> Structure
            </button>
            <button type="button" className={tab === 'formatting' ? 'active' : ''} onClick={() => setTab('formatting')}>
              <ListChecks size={12} /> Format
            </button>
          </div>

          <div className="nc-cust-fields">
            {tab === 'design' && (
              <>
                <div className="nc-cust-row-2">
                  <label>
                    Font Family
                    <select value={settings.design.fontFamily} onChange={(e) => updateDesign('fontFamily', e.target.value)}>
                      {FONT_OPTIONS.map((f) => <option key={f} value={f}>{f}</option>)}
                    </select>
                  </label>
                  <label>
                    Font Size (pt)
                    <input type="number" min={8} max={14} value={settings.design.fontSize} onChange={(e) => updateDesign('fontSize', Number(e.target.value))} />
                  </label>
                </div>

                <div className="nc-cust-row-3">
                  <label>
                    Text Color
                    <input type="color" value={settings.design.fontColor} onChange={(e) => updateDesign('fontColor', e.target.value)} />
                  </label>
                  <label>
                    Heading
                    <input type="color" value={settings.design.headingColor} onChange={(e) => updateDesign('headingColor', e.target.value)} />
                  </label>
                  <label>
                    Accent
                    <input type="color" value={settings.design.accentColor} onChange={(e) => updateDesign('accentColor', e.target.value)} />
                  </label>
                </div>

                <div className="nc-cust-row-3">
                  <label>
                    Background
                    <input type="color" value={settings.design.backgroundColor} onChange={(e) => updateDesign('backgroundColor', e.target.value)} />
                  </label>
                  <label>
                    Table Header
                    <input type="color" value={settings.design.tableHeaderBg} onChange={(e) => updateDesign('tableHeaderBg', e.target.value)} />
                  </label>
                  <label>
                    Callout Bg
                    <input type="color" value={settings.design.calloutBg} onChange={(e) => updateDesign('calloutBg', e.target.value)} />
                  </label>
                </div>

                <div className="nc-cust-row-2">
                  <label>
                    Page Size
                    <select value={settings.design.pageSize} onChange={(e) => updateDesign('pageSize', e.target.value)}>
                      <option value="A4">A4</option>
                      <option value="Letter">Letter</option>
                      <option value="Legal">Legal</option>
                    </select>
                  </label>
                  <label>
                    Orientation
                    <select value={settings.design.orientation} onChange={(e) => updateDesign('orientation', e.target.value)}>
                      <option value="portrait">Portrait</option>
                      <option value="landscape">Landscape</option>
                    </select>
                  </label>
                </div>

                <div className="nc-cust-row-2">
                  <label>
                    Line Spacing
                    <input type="number" step={0.05} min={1} max={2} value={settings.design.lineSpacing} onChange={(e) => updateDesign('lineSpacing', Number(e.target.value))} />
                  </label>
                  <label>
                    Paragraph Gap (pt)
                    <input type="number" min={0} max={18} value={settings.design.paragraphSpacing} onChange={(e) => updateDesign('paragraphSpacing', Number(e.target.value))} />
                  </label>
                </div>

                <div className="nc-cust-margins-title">Margins (pt)</div>
                <div className="nc-cust-row-4">
                  <label>Top<input type="number" min={18} max={100} value={settings.design.margins?.top ?? 48} onChange={(e) => updateMargin('top', e.target.value)} /></label>
                  <label>Bottom<input type="number" min={18} max={100} value={settings.design.margins?.bottom ?? 48} onChange={(e) => updateMargin('bottom', e.target.value)} /></label>
                  <label>Left<input type="number" min={18} max={100} value={settings.design.margins?.left ?? 50} onChange={(e) => updateMargin('left', e.target.value)} /></label>
                  <label>Right<input type="number" min={18} max={100} value={settings.design.margins?.right ?? 50} onChange={(e) => updateMargin('right', e.target.value)} /></label>
                </div>
              </>
            )}

            {tab === 'structure' && (
              <>
                <label>
                  Document Title
                  <input type="text" value={settings.structure.documentTitle || ''} onChange={(e) => updateStructure('documentTitle', e.target.value)} />
                </label>
                <label>
                  Subtitle
                  <input type="text" value={settings.structure.subtitle || ''} onChange={(e) => updateStructure('subtitle', e.target.value)} />
                </label>
                <label>
                  Institution / Organization Name
                  <input type="text" placeholder="Optional header banner" value={settings.structure.institutionName || ''} onChange={(e) => updateStructure('institutionName', e.target.value)} />
                </label>
                <label>
                  Header Text
                  <input type="text" value={settings.structure.headerText || ''} onChange={(e) => updateStructure('headerText', e.target.value)} />
                </label>
                <label>
                  Footer Text
                  <input type="text" value={settings.structure.footerText || ''} onChange={(e) => updateStructure('footerText', e.target.value)} />
                </label>

                <div className="nc-cust-checks">
                  <label className="nc-cust-check">
                    <input type="checkbox" checked={Boolean(settings.structure.showHeader)} onChange={(e) => updateStructure('showHeader', e.target.checked)} />
                    <span>Show Header</span>
                  </label>
                  <label className="nc-cust-check">
                    <input type="checkbox" checked={Boolean(settings.structure.showFooter)} onChange={(e) => updateStructure('showFooter', e.target.checked)} />
                    <span>Show Footer</span>
                  </label>
                  <label className="nc-cust-check">
                    <input type="checkbox" checked={Boolean(settings.structure.showPageNumbers)} onChange={(e) => updateStructure('showPageNumbers', e.target.checked)} />
                    <span>Page Numbers</span>
                  </label>
                </div>

                <div className="nc-cust-margins-title">Section Order & Visibility</div>
                <div className="nc-cust-sections">
                  {orderedSections.map((sec, idx) => (
                    <div key={sec.id} className={`nc-cust-sec-row ${sec.visible === false ? 'hidden' : ''}`}>
                      <button type="button" className="nc-tpl-btn-icon" onClick={() => toggleSection(sec.id)} title={sec.visible === false ? 'Show section' : 'Hide section'}>
                        {sec.visible === false ? <EyeOff size={12} /> : <Eye size={12} />}
                      </button>
                      <input type="text" value={sec.label} onChange={(e) => renameSection(sec.id, e.target.value)} />
                      <button type="button" className="nc-tpl-btn-icon" disabled={idx === 0} onClick={() => moveSection(idx, -1)} title="Move up">
                        <ArrowUp size={11} />
                      </button>
                      <button type="button" className="nc-tpl-btn-icon" disabled={idx === orderedSections.length - 1} onClick={() => moveSection(idx, 1)} title="Move down">
                        <ArrowDown size={11} />
                      </button>
                    </div>
                  ))}
                </div>
              </>
            )}

            {tab === 'formatting' && (
              <>
                <label>
                  Bullet Style
                  <select value={settings.formatting.bulletStyle} onChange={(e) => updateFormatting('bulletStyle', e.target.value)}>
                    <option value="disc">• Disc</option>
                    <option value="circle">◦ Circle</option>
                    <option value="square">▪ Square</option>
                    <option value="dash">– Dash</option>
                    <option value="arrow">▸ Arrow</option>
                  </select>
                </label>

                <label>
                  Table Style
                  <select value={settings.formatting.tableStyle} onChange={(e) => updateFormatting('tableStyle', e.target.value)}>
                    <option value="grid">Full Grid</option>
                    <option value="striped">Striped Rows</option>
                    <option value="minimal">Minimal Borders</option>
                  </select>
                </label>

                <label>
                  Key Takeaways Style
                  <select value={settings.formatting.keyTakeawaysStyle} onChange={(e) => updateFormatting('keyTakeawaysStyle', e.target.value)}>
                    <option value="callout">Callout Box</option>
                    <option value="highlight">Highlighted Bold</option>
                    <option value="list">Simple Bullet List</option>
                  </select>
                </label>

                <label>
                  Code Snippet Style
                  <select value={settings.formatting.codeStyle} onChange={(e) => updateFormatting('codeStyle', e.target.value)}>
                    <option value="boxed">Light Boxed</option>
                    <option value="dark">Dark Code Theme</option>
                    <option value="simple">Plain Monospace</option>
                  </select>
                </label>

                <label className="nc-cust-check">
                  <input type="checkbox" checked={Boolean(settings.formatting.highlightImportant)} onChange={(e) => updateFormatting('highlightImportant', e.target.checked)} />
                  <span>Highlight important points & Q&A boxes</span>
                </label>
              </>
            )}
          </div>
        </div>

        {/* Right Live Preview */}
        <div className="nc-cust-preview">
          <div className="nc-cust-preview-label">Live Document Preview</div>
          <TemplatePreview template={{ ...template, customizationSettings: settings }} overrideSettings={settings} inline />
        </div>
      </div>
    </div>
  );
};

export default TemplateCustomizer;
