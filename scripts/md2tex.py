#!/usr/bin/env python3
"""Convert a restricted markdown dialect to IEEEtran LaTeX (no pandoc on
this box; manuscript is hand-rolled and compiled on Overleaf).

Dialect (the only syntax this script accepts — see paper/manuscript.md):
  # / ## / ### headings; paragraphs; fenced ```code blocks```;
  tables with header|rows and `colalign` spec (l/r/c, optional :---:);
  ordered/unordered lists; **bold**; *italic*; `code`;
  [figure](path "width=\\columnwidth"){#fig:id Caption text}.

Usage: python3 scripts/md2tex.py paper/manuscript.md paper/manuscript.tex
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

CAPTION_FILE = "paper/figure_captions.md"  # captions live here (single source)


def esc(t: str) -> str:
    """Escape LaTeX specials in literal text (keep our markup intact first)."""
    out = t
    # code spans -> \texttt{...}
    out = re.sub(r"`([^`]+)`", lambda m: r"\texttt{" + esc_plain(m.group(1)) + "}", out)
    # bold / italic
    out = re.sub(r"\*\*([^*]+)\*\*", lambda m: r"\textbf{" + m.group(1) + "}", out)
    out = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", lambda m: r"\emph{" + m.group(1) + "}", out)
    return esc_plain(out) if "\\texttt{" not in out and "\\textbf{" not in out else _esc_outside(out)


def esc_plain(t: str) -> str:
    for a, b in (("&", r"\&"), ("%", r"\%"), ("#", r"\#"),
                 ("_", r"\_"), ("{", r"\{"), ("}", r"\}"),
                 ("<", "$<$"), (">", "$>$"), ("|", r"\textbar{}")):
        t = t.replace(a, b)
    return t


def _esc_outside(t: str) -> str:
    """Escape specials in a string that already contains \texttt/\textbf groups."""
    parts = re.split(r"(\\texttt\{[^}]*\}|\\textbf\{[^}]*\}|\\emph\{[^}]*\})", t)
    for i in range(0, len(parts), 2):
        parts[i] = esc_plain(parts[i])
    return "".join(parts)


def load_captions() -> dict[str, str]:
    caps: dict[str, str] = {}
    p = Path(CAPTION_FILE)
    if not p.exists():
        return caps
    for line in p.read_text().splitlines():
        m = re.match(r"\[([^\]]+)\]:\s*(.+)", line.strip())
        if m:
            caps[m.group(1)] = m.group(2).strip()
    return caps


def md2tex(md: str, figures: dict[str, str]) -> str:
    lines = md.split("\n")
    out: list[str] = []
    i = 0
    first_para = True

    while i < len(lines):
        ln = lines[i]
        stripped = ln.strip()

        # code fence
        if stripped.startswith("```"):
            i += 1
            block: list[str] = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(lines[i])
                i += 1
            i += 1
            out.append(r"\begin{verbatim}")
            out.extend(block)
            out.append(r"\end{verbatim}")
            continue

        # headings
        if stripped.startswith("# "):
            out.append(r"\section{" + esc(stripped[2:]) + "}")
            i += 1
            continue
        if stripped.startswith("## "):
            out.append(r"\subsection{" + esc(stripped[3:]) + "}")
            i += 1
            continue
        if stripped.startswith("### "):
            out.append(r"\subsubsection{" + esc(stripped[4:]) + "}")
            i += 1
            continue

        # figure: [Figure](path "width=\\columnwidth"){#fig:id optional-caption}
        m = re.match(r"\[Figure\]\(([^)\s]+)\s+\"([^\"]+)\"\)\{(.*)\}$", stripped)
        if m:
            path, opts, meta = m.group(1), m.group(2), m.group(3)
            path = path.replace("paper/figures/", "figures/")  # compile inside paper/
            fm = re.match(r"#(fig:[\w]+)\s*(.*)$", meta)
            fkey = fm.group(1) if fm else None
            inline_cap = (fm.group(2) if fm else "").strip()
            cap = inline_cap or figures.get(fkey or "", "")
            out.append(r"\begin{figure}[t]")
            out.append(r"\centering")
            ext = path.rsplit(".", 1)[-1]
            out.append(rf"\includegraphics[{opts}]{{{path.rsplit('.', 1)[0]}.{ext}}}")
            if cap:
                out.append(r"\caption{" + esc(cap) + "}")
            if fkey:
                out.append(rf"\label{{{fkey}}}")
            out.append(r"\end{figure}")
            i += 1
            continue

        # table: header line, |---| line, rows
        if stripped.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:\-|]+\|$", lines[i + 1].strip()):
            header = [c.strip() for c in stripped.strip("|").split("|")]
            aligns = [c.strip() for c in lines[i + 1].strip().strip("|").split("|")]
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            spec = "l" * len(header)
            # honor :---: centering
            cols = []
            for k, a in enumerate(aligns):
                if a.startswith(":") and a.endswith(":"):
                    cols.append("c")
                elif a.endswith(":"):
                    cols.append("r")
                else:
                    cols.append("l" if k < len(header) else "l")
            spec = "".join(cols[: len(header)])

            def cell(c: str) -> str:
                c = c.replace("_", r"\_").replace("%", r"\%").replace("&", r"\&")
                c = re.sub(r"\*\*([^*]+)\*\*", r"\\textbf{\1}", c)
                return c

            out.append(r"\begin{table}[t]")
            out.append(r"\centering")
            out.append(rf"\begin{{tabular}}{{{spec}}}")
            out.append(r"\toprule")
            out.append(" & ".join(cell(c) for c in header) + r" \\")
            out.append(r"\midrule")
            for row in rows:
                out.append(" & ".join(cell(c) for c in row) + r" \\")
            out.append(r"\bottomrule")
            out.append(r"\end{tabular}")
            cap = f"Table from manuscript (source: {CAPTION_FILE.split('/')[-1]})"
            # optional caption line right after table: <!-- caption: ... -->
            if i < len(lines) and lines[i].strip().startswith("<!-- caption:"):
                raw = lines[i].strip()[len("<!-- caption:") :].strip()
                cap = raw[:-3].strip() if raw.endswith("-->") else raw
                i += 1
            out.append(r"\caption{" + esc(cap) + "}")
            out.append(r"\end{table}")
            continue

        # ordered list
        if re.match(r"^\d+\.\s+", stripped):
            out.append(r"\begin{enumerate}")
            while i < len(lines) and re.match(r"^\d+\.\s+", lines[i].strip()):
                item = re.sub(r"^\d+\.\s+", "", lines[i].strip())
                out.append(r"\item " + md_inline(item))
                i += 1
            out.append(r"\end{enumerate}")
            continue

        # unordered list
        if stripped.startswith("- "):
            out.append(r"\begin{itemize}")
            while i < len(lines) and lines[i].strip().startswith("- "):
                out.append(r"\item " + md_inline(lines[i].strip()[2:]))
                i += 1
            out.append(r"\end{itemize}")
            continue

        # blank
        if not stripped:
            i += 1
            continue

        # paragraph (merge consecutive plain lines)
        para = [stripped]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(
            r"^(#|\||```|\d+\.|- |\[Figure\])", lines[i].strip()
        ):
            para.append(lines[i].strip())
            i += 1
        text = " ".join(para)
        if first_para and "IEEEtran" in text:
            continue  # skip dialect note
        first_para = False
        out.append(md_inline(text))
        out.append("")

    return "\n".join(out)


def md_inline(t: str) -> str:
    out = t
    out = re.sub(r"`([^`]+)`", lambda m: r"\texttt{" + esc_plain(m.group(1)) + "}", out)
    out = re.sub(r"\*\*([^*]+)\*\*", lambda m: r"\textbf{" + m.group(1) + "}", out)
    out = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", lambda m: r"\emph{" + m.group(1) + "}", out)
    # escape remaining specials outside markup groups
    parts = re.split(r"(\\texttt\{[^}]*\}|\\textbf\{[^}]*\}|\\emph\{[^}]*\})", out)
    for i in range(0, len(parts), 2):
        parts[i] = esc_plain(parts[i])
    return "".join(parts)


PREAMBLE = r"""% Hand-rolled IEEEtran manuscript — generated by scripts/md2tex.py
% from paper/manuscript.md. Compile on Overleaf (IEEEtran cls required).
\documentclass[conference]{IEEEtran}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{amsmath,amssymb}
\usepackage{url}
\usepackage[hidelinks]{hyperref}
\graphicspath{{figures/}}
\begin{document}
"""

POSTAMBLE = "\n\\end{document}\n"


def main() -> int:
    src = Path(sys.argv[1] if len(sys.argv) > 1 else "paper/manuscript.md")
    dst = Path(sys.argv[2] if len(sys.argv) > 2 else "paper/manuscript.tex")
    caps = load_captions()
    body = md2tex(src.read_text(), caps)
    dst.write_text(PREAMBLE + body + POSTAMBLE)
    print(f"wrote {dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
