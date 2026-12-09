import React from 'react';

interface MarkdownBlockProps {
  content: string;
}

function renderInline(text: string): React.ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  const renderUrgency = (value: string, keyPrefix: string) => value.split(/(\b(?:urgent|critical|overdue)\b)/gi).map((segment, i) =>
    /^(urgent|critical|overdue)$/i.test(segment)
      ? <span key={`${keyPrefix}-${i}`} className="font-bold text-rose-700">{segment.toUpperCase()}</span>
      : <React.Fragment key={`${keyPrefix}-${i}`}>{segment}</React.Fragment>
  );
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      const text = part.slice(2, -2);
      return <strong key={idx} className="font-semibold text-slate-900">{renderUrgency(text, `bold-${idx}`)}</strong>;
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return (
        <code key={idx} className="px-1.5 py-0.5 rounded bg-slate-100 text-indigo-700 text-[12px] font-mono">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={idx}>{renderUrgency(part, `plain-${idx}`)}</React.Fragment>;
  });
}

function renderDiagram(source: string, key: string): React.ReactNode {
  const labels = new Map<string, string>();
  const edges: Array<{ from: string; to: string; label?: string }> = [];
  const nodePattern = /([\w-]+)(?:\[([^\]]+)\]|\{([^}]+)\}|\(([^)]+)\))?/g;
  const edgePattern = /([\w-]+)(?:\[([^\]]+)\]|\{([^}]+)\}|\(([^)]+)\))?\s*(?:-->|---|==>)\s*(?:\|([^|]+)\|\s*)?([\w-]+)(?:\[([^\]]+)\]|\{([^}]+)\}|\(([^)]+)\))?/;

  source.split('\n').forEach((line) => {
    const trimmed = line.trim();
    if (!trimmed || /^(flowchart|graph)\s+(TD|TB|LR|RL|BT)\b/i.test(trimmed)) return;
    const edge = edgePattern.exec(trimmed);
    if (edge) {
      const [, from, fromSquare, fromBrace, fromRound, label, to, toSquare, toBrace, toRound] = edge;
      labels.set(from, fromSquare || fromBrace || fromRound || labels.get(from) || from);
      labels.set(to, toSquare || toBrace || toRound || labels.get(to) || to);
      edges.push({ from, to, label });
      return;
    }
    for (const match of trimmed.matchAll(nodePattern)) {
      labels.set(match[1], match[2] || match[3] || match[4] || labels.get(match[1]) || match[1]);
    }
  });

  if (!edges.length) return <pre key={key} className="overflow-x-auto rounded-xl bg-slate-900 p-4 text-xs text-teal-100 font-mono">{source}</pre>;
  return (
    <div key={key} className="my-3 space-y-2 overflow-x-auto rounded-xl border border-indigo-100 bg-indigo-50/40 p-4">
      {edges.map((edge, index) => (
        <div key={`${edge.from}-${edge.to}-${index}`} className="flex min-w-max items-center gap-2">
          <span className="rounded-lg border border-indigo-200 bg-white px-3 py-2 text-xs font-medium text-slate-800">{labels.get(edge.from) || edge.from}</span>
          <span className="text-center text-indigo-500"><span className="block text-[10px] text-slate-500">{edge.label}</span>→</span>
          <span className="rounded-lg border border-indigo-200 bg-white px-3 py-2 text-xs font-medium text-slate-800">{labels.get(edge.to) || edge.to}</span>
        </div>
      ))}
    </div>
  );
}

export const MarkdownBlock: React.FC<MarkdownBlockProps> = ({ content }) => {
  const rawLines = (content || '').split('\n');
  const blocks: React.ReactNode[] = [];
  let listItems: Array<{ text: string; ordered: boolean; indent: boolean }> = [];

  const flushList = (keyPrefix: string) => {
    if (listItems.length === 0) return;
    const isOrdered = listItems[0].ordered;
    const Tag = isOrdered ? 'ol' : 'ul';
    blocks.push(
      <Tag
        key={`list-${keyPrefix}`}
        className={`${
          isOrdered ? 'list-decimal' : 'list-disc'
        } pl-5 space-y-1.5 text-sm text-slate-700 my-2`}
      >
        {listItems.map((item, idx) => (
          <li key={idx} className={item.indent ? 'ml-5 list-[circle] text-xs text-slate-600' : ''}>
            {renderInline(item.text)}
          </li>
        ))}
      </Tag>
    );
    listItems = [];
  };

  for (let i = 0; i < rawLines.length; i++) {
    const raw = rawLines[i];
    const trimmed = raw.trim();
    const isIndented = raw.startsWith('  ') || raw.startsWith('\t');

    if (trimmed.startsWith('```')) {
      flushList(`code-${i}`);
      const code: string[] = [];
      const language = trimmed.slice(3).trim().toLowerCase();
      i++;
      while (i < rawLines.length && !rawLines[i].trim().startsWith('```')) code.push(rawLines[i++]);
      blocks.push(language === 'mermaid' ? renderDiagram(code.join('\n'), `diagram-${i}`) : (
        <pre key={`code-${i}`} className="overflow-x-auto rounded-xl bg-slate-900 p-4 text-xs leading-relaxed text-slate-100 font-mono">{code.join('\n')}</pre>
      ));
      continue;
    }

    if (!trimmed) {
      flushList(`empty-${i}`);
      continue;
    }

    if (trimmed.startsWith('- ') || trimmed.startsWith('* ')) {
      if (listItems.length > 0 && listItems[0].ordered) flushList(`switch-${i}`);
      listItems.push({ text: trimmed.slice(2), ordered: false, indent: isIndented });
      continue;
    }

    const orderedMatch = trimmed.match(/^\d+\.\s+(.+)$/);
    if (orderedMatch) {
      if (listItems.length > 0 && !listItems[0].ordered) flushList(`switch-${i}`);
      listItems.push({ text: orderedMatch[1], ordered: true, indent: isIndented });
      continue;
    }

    flushList(`pre-${i}`);

    if (trimmed.startsWith('# ')) {
      blocks.push(
        <h2 key={i} className="text-lg font-semibold text-slate-900 pb-2 border-b border-slate-100 mt-1">
          {renderInline(trimmed.slice(2))}
        </h2>
      );
    } else if (trimmed.startsWith('## ')) {
      blocks.push(
        <h3 key={i} className="text-sm font-semibold text-slate-900 pt-3 pb-1 border-b border-slate-100">
          {renderInline(trimmed.slice(3))}
        </h3>
      );
    } else if (trimmed.startsWith('### ')) {
      blocks.push(
        <h4 key={i} className="text-sm font-semibold text-slate-800 pt-2">
          {renderInline(trimmed.slice(4))}
        </h4>
      );
    } else if (trimmed.startsWith('#### ')) {
      blocks.push(
        <h5 key={i} className="text-xs font-semibold uppercase tracking-wider text-indigo-700 pt-3 pb-0.5">
          {renderInline(trimmed.slice(5))}
        </h5>
      );
    } else if (trimmed.startsWith('> ')) {
      blocks.push(
        <div
          key={i}
          className="px-3.5 py-2.5 rounded-xl bg-amber-50/80 border-l-2 border-amber-400 text-xs text-amber-900 my-2"
        >
          {renderInline(trimmed.slice(2))}
        </div>
      );
    } else if (trimmed.startsWith('_') && trimmed.endsWith('_') && trimmed.length > 2) {
      blocks.push(
        <p key={i} className="text-xs italic text-slate-500">
          {trimmed.slice(1, -1)}
        </p>
      );
    } else {
      blocks.push(
        <p key={i} className="text-sm text-slate-700 leading-relaxed">
          {renderInline(trimmed)}
        </p>
      );
    }
  }

  flushList('end');

  return <div className="space-y-2">{blocks}</div>;
};
