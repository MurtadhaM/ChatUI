import { createContext } from 'react';
import type { Parent, Root, RootContent } from 'mdast';
import type { KnowledgeFile, SourceItem } from './types';

export function fileCatalog(files: KnowledgeFile[]) {
  const byName = new Map<string, KnowledgeFile[]>();
  for (const file of files) {
    const name = file.name.toLowerCase();
    const group = byName.get(name);
    if (group) group.push(file);
    else byName.set(name, [file]);
  }
  const names = [...byName.keys()].sort((a, b) => b.length - a.length);
  const escaped = names.map(name => name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  const pattern = names.length ? new RegExp(
    '(?<![\\p{L}\\p{N}_.-])(' + escaped.join('|') + ')(?![\\p{L}\\p{N}_-]|\\.[\\p{L}\\p{N}])', 'giu',
  ) : null;
  const url = (name: string, source?: SourceItem) => {
    const matches = byName.get(name.toLowerCase());
    if (!matches) return undefined;
    const path = source?.path?.replace(/\\/g, '/');
    const file = path ? matches.find(candidate => candidate.path.replace(/\\/g, '/') === path)
      : matches.length === 1 ? matches[0] : undefined;
    return file && `/api/knowledge/files/${file.id}/content`;
  };
  return { pattern, url };
}

export const FileCatalogContext = createContext(fileCatalog([]));

// Transform text and inline filenames in the Markdown tree so code blocks, URLs,
// diagrams and existing hyperlinks are never split by string substitution.
export function indexedFileLinks(catalog: ReturnType<typeof fileCatalog>, sources: SourceItem[] = []) {
  function transform(parent: Parent) {
    const children: RootContent[] = [];
    for (const node of parent.children) {
      if ((node.type === 'text' || node.type === 'inlineCode') && catalog.pattern) {
        let end = 0;
        for (const match of node.value.matchAll(catalog.pattern)) {
          const name = match[0];
          if (node.type === 'inlineCode' && name !== node.value) continue;
          const refs = sources.filter(s => s.name.toLowerCase() === name.toLowerCase());
          const paths = new Set(refs.map(s => s.path));
          const url = catalog.url(name, paths.size === 1 ? refs[0] : undefined);
          if (!url) continue;
          const start = match.index!;
          if (end < start) children.push({ type: 'text', value: node.value.slice(end, start) });
          children.push({ type: 'link', url, children: [{ type: 'text', value: name }] });
          end = start + name.length;
        }
        if (end) {
          if (end < node.value.length) children.push({ type: 'text', value: node.value.slice(end) });
          continue;
        }
      } else if ('children' in node && node.type !== 'link' && node.type !== 'linkReference') {
        transform(node);
      }
      children.push(node);
    }
    parent.children = children;
  }
  return () => (tree: Root) => transform(tree);
}
