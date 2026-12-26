import { useMemo, useState } from "react";
import katex from "katex";
// Chemistry: teaches KaTeX the \ce{...} command. It ships with KaTeX, nothing is downloaded.
import "katex/contrib/mhchem";

export interface ContentBlockDTO {
  type: "text" | "math" | "image" | string;
  text?: string;
  /** The author underlined it: "the underlined word". */
  underline?: boolean;
  latex?: string;
  asset_id?: string;
  alt?: string;
  /** The formula stood alone on its line in the file. */
  display?: boolean;
  /** The formula is part of a word or already has its own spaces around it. */
  tight?: boolean;
  parse_warning?: boolean;
}

interface RichContentBlocksProps {
  blocks: ContentBlockDTO[];
}

function MathSpan({ latex, display = false, tight = false }: { latex: string; display?: boolean; tight?: boolean }) {
  const html = useMemo(() => {
    try {
      return katex.renderToString(latex, {
        throwOnError: false,
        displayMode: display,
        strict: false,
        trust: false,
      });
    } catch {
      return "";
    }
  }, [latex, display]);

  if (!latex.trim()) {
    return <span className="rounded bg-amber-50 px-1 text-[#92400E]">[Không đọc được công thức]</span>;
  }
  if (!html) {
    return <code className="font-mono-data rounded bg-amber-50 px-1 text-xs">{latex}</code>;
  }
  return <span data-math className={tight || display ? "" : "mx-[0.15em]"} dangerouslySetInnerHTML={{ __html: html }} />;
}

export function RichContentBlocks({ blocks }: RichContentBlocksProps) {
  const [zoomAssetUrl, setZoomAssetUrl] = useState<string | null>(null);

  return (
    <div className="min-w-0 space-y-1.5 text-slate-900 leading-relaxed">
      {/* Text and formulas share one line and one baseline; a formula wider than the phone scrolls sideways.
          KaTeX draws up to 2px past its own box: without the right padding every short formula gets a scrollbar. */}
      <div className="overflow-x-auto overflow-y-hidden pt-0.5 pr-1 pb-1.5 whitespace-pre-wrap">
        {blocks.map((block, index) => {
          if (block.type === "text") {
            const Piece = block.underline ? "u" : "span";
            return <Piece key={index}>{block.text ?? ""}</Piece>;
          }
          if (block.type === "math") {
            return <MathSpan key={index} latex={block.latex ?? ""} display={block.display} tight={block.tight} />;
          }
          if (block.type === "image" && block.asset_id) {
            const src = `/api/v1/assets/${block.asset_id}`;
            return (
              <div key={index} className="my-2 w-full">
                <button
                  type="button"
                  onClick={() => setZoomAssetUrl(src)}
                  className="rounded-lg border border-slate-200 bg-white p-1 hover:border-[#1E3A5F]"
                  title="Nhấn để phóng to hình ảnh"
                >
                  <img
                    src={src}
                    alt={block.alt ?? "Hình minh họa câu hỏi"}
                    className="max-h-56 w-auto rounded object-contain"
                  />
                </button>
              </div>
            );
          }
          return null;
        })}
      </div>

      {zoomAssetUrl ? (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/75 p-4"
          onClick={() => setZoomAssetUrl(null)}
        >
          <div className="max-h-[90vh] max-w-3xl rounded-xl bg-white p-3">
            <img src={zoomAssetUrl} alt="Ảnh phóng to" className="max-h-[82vh] w-auto object-contain" />
            <p className="mt-2 text-center text-xs text-slate-500">Nhấn bất kỳ để đóng</p>
          </div>
        </div>
      ) : null}
    </div>
  );
}
