/**
 * The subset of Markdown the disclosure documents are written in: headings, paragraphs, bullet
 * lists, bold and inline code.
 *
 * There is no Markdown dependency in this app and adding a pipeline to render one file whose shape
 * we control is not worth the surface. Anything this renderer does not understand is printed as
 * plain text rather than dropped, so a document that grows a table or a link shows up as words
 * instead of disappearing.
 */
import React, { ReactNode } from "react";

/** `code`, **bold**, and everything else, in one pass. */
// A long token has to break: at 390 an inline code span of 487 px pushed the whole
// page sideways, because the only scroll container was the main area.
function inline(text: string, keyBase: string): ReactNode[] {
  const out: ReactNode[] = [];
  const pattern = /(`[^`]+`|\*\*[^*]+\*\*)/g;
  let last = 0;
  let match: RegExpExecArray | null;
  let n = 0;
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > last) out.push(text.slice(last, match.index));
    const token = match[0];
    if (token.startsWith("`")) {
      out.push(
        <code key={`${keyBase}-c${n++}`} className="font-mono text-zinc-200 [overflow-wrap:anywhere]">
          {token.slice(1, -1)}
        </code>,
      );
    } else {
      out.push(
        <strong key={`${keyBase}-b${n++}`} className="font-semibold text-white">
          {token.slice(2, -2)}
        </strong>,
      );
    }
    last = match.index + token.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

export default function MarkdownDoc({ source }: { source: string }) {
  const lines = source.replace(/\r\n/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  let paragraph: string[] = [];
  let bullets: string[] = [];

  const flushParagraph = () => {
    if (paragraph.length === 0) return;
    const text = paragraph.join(" ");
    blocks.push(
      <p key={`p${blocks.length}`} className="text-sm leading-relaxed text-zinc-300">
        {inline(text, `p${blocks.length}`)}
      </p>,
    );
    paragraph = [];
  };
  const flushBullets = () => {
    if (bullets.length === 0) return;
    const items = bullets;
    blocks.push(
      <ul key={`u${blocks.length}`} className="ml-5 list-disc space-y-1.5">
        {items.map((item, i) => (
          <li key={i} className="text-sm leading-relaxed text-zinc-300">
            {inline(item, `u${blocks.length}-${i}`)}
          </li>
        ))}
      </ul>,
    );
    bullets = [];
  };

  for (const raw of lines) {
    const line = raw.trimEnd();
    if (line.trim() === "") {
      flushParagraph();
      flushBullets();
      continue;
    }
    const heading = /^(#{1,3})\s+(.*)$/.exec(line);
    if (heading) {
      flushParagraph();
      flushBullets();
      const level = heading[1].length;
      const text = heading[2];
      if (level === 1) {
        blocks.push(
          <h1 key={`h${blocks.length}`} className="text-2xl font-semibold text-white">
            {text}
          </h1>,
        );
      } else if (level === 2) {
        blocks.push(
          <h2 key={`h${blocks.length}`} className="mt-2 text-lg font-semibold text-white">
            {text}
          </h2>,
        );
      } else {
        blocks.push(
          <h3 key={`h${blocks.length}`} className="mt-2 text-sm font-bold uppercase tracking-wide text-zinc-300">
            {text}
          </h3>,
        );
      }
      continue;
    }
    // A wrapped bullet: the continuation line is indented and belongs to the item above it.
    if (/^\s{2,}\S/.test(raw) && bullets.length > 0 && !/^\s*[-*]\s+/.test(raw)) {
      bullets[bullets.length - 1] = `${bullets[bullets.length - 1]} ${line.trim()}`;
      continue;
    }
    const bullet = /^[-*]\s+(.*)$/.exec(line);
    if (bullet) {
      flushParagraph();
      bullets.push(bullet[1]);
      continue;
    }
    flushBullets();
    paragraph.push(line.trim());
  }
  flushParagraph();
  flushBullets();

  return <div data-testid="markdown-doc" className="space-y-4">{blocks}</div>;
}
