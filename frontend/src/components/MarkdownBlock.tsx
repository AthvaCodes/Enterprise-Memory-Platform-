import React from 'react';

interface MarkdownBlockProps {
  content: string;
}

function renderInline(text: string): React.ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return (
        <strong key={idx} className="font-semibold text-slate-900">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return (
        <code key={idx} className="px-1.5 py-0.5 rounded bg-slate-100 text-indigo-700 text-[12px] font-mono">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

export const MarkdownBlock: React.FC<MarkdownBlockProps> = ({ content }) => {
  const lines = (content || '').split('\n');

  return (
    <div className="space-y-2 text-sm text-slate-700 leading-relaxed">
      {lines.map((raw, i) => {
        const line = raw.trim();
        if (!line) return <div key={i} className="h-1" />;
        if (line.startsWith('### ')) {
          return (
            <h3 key={i} className="text-base font-semibold text-slate-900 pt-1">
              {renderInline(line.slice(4))}
            </h3>
          );
        }
        if (line.startsWith('#### ')) {
          return (
            <h4 key={i} className="text-xs font-semibold uppercase tracking-wider text-slate-500 pt-2">
              {renderInline(line.slice(5))}
            </h4>
          );
        }
        if (line.startsWith('# ')) {
          return (
            <h2 key={i} className="text-lg font-semibold text-slate-900 pt-1">
              {renderInline(line.slice(2))}
            </h2>
          );
        }
        if (line.startsWith('## ')) {
          return (
            <h3 key={i} className="text-sm font-semibold text-slate-900 pt-2">
              {renderInline(line.slice(3))}
            </h3>
          );
        }
        if (line.startsWith('> ')) {
          return (
            <div
              key={i}
              className="px-3.5 py-2 rounded-lg bg-amber-50/80 border-l-2 border-amber-400 text-xs text-amber-900"
            >
              {renderInline(line.slice(2))}
            </div>
          );
        }
        if (line.startsWith('- ') || line.startsWith('* ')) {
          return (
            <div key={i} className="flex items-start gap-2 pl-1">
              <span className="mt-2 w-1.5 h-1.5 rounded-full bg-slate-400 shrink-0" />
              <span>{renderInline(line.slice(2))}</span>
            </div>
          );
        }
        if (line.startsWith('_') && line.endsWith('_') && line.length > 2) {
          return (
            <p key={i} className="text-xs italic text-slate-500">
              {line.slice(1, -1)}
            </p>
          );
        }
        return <p key={i}>{renderInline(line)}</p>;
      })}
    </div>
  );
};
