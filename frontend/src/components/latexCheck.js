import katex from "katex";

// Pure helpers for the algebra answer box (MathPreview and QuestionCard), tested in tests/latexCheck.test.js.
// They mirror the server's reading rules (backend/challenges/grading/algebra/parse.py) as warnings only:
// Submit stays enabled and the server decides.

export const MAX_LENGTH = 500; // parse.py MAX_LENGTH
export const COUNT_FROM = 400; // show "430 / 500" once the answer is this long

export const INPUT_NOTE = "The checker takes one final expression on one line, with no words or units.";

export const WARNINGS = {
  derivation: "This looks like working, not one final expression. Submit only your final expression; if you boxed it, paste only what's inside the box.",
  words_or_units: "Leave out words and units (\\text{…}, \\mathrm{…}): submit only the expression.",
  too_long: `This is longer than the checker accepts (${MAX_LENGTH} characters).`,
};

const DERIVATION = /\\\\|\\begin\{|&|\\\[/;
const WORDS_OR_UNITS = /\\(?:text|mathrm|textrm)\{/;

// The server first strips one outer pair of $…$, $$…$$, \(…\) or \[…\], so a wrapped answer isn't a derivation.
const DELIMITERS = [["$$", "$$"], ["$", "$"], ["\\(", "\\)"], ["\\[", "\\]"]];

export function unwrapped(latex) {
  const text = (latex ?? "").trim();
  for (const [open, close] of DELIMITERS) {
    if (text.length > open.length + close.length && text.startsWith(open) && text.endsWith(close)) {
      return text.slice(open.length, text.length - close.length).trim();
    }
  }
  return text;
}

// The warnings the server's checks would give, as keys of WARNINGS, in the server's order.
export function latexWarnings(latex) {
  const text = unwrapped(latex);
  if (!text) return [];
  const found = [];
  if (DERIVATION.test(text) || (text.match(/=/g) ?? []).length > 1) found.push("derivation");
  else if (WORDS_OR_UNITS.test(text)) found.push("words_or_units");
  if (text.length > MAX_LENGTH) found.push("too_long");
  return found;
}

// "430 / 500" once the answer passes COUNT_FROM characters, else "".
export function lengthCount(latex) {
  const length = unwrapped(latex).length;
  return length > COUNT_FROM ? `${length} / ${MAX_LENGTH}` : "";
}

// KaTeX's rendering, or its error. KaTeX escapes what it renders and, with trust off, runs no commands
// like \href, so the HTML is safe to insert. throwOnError: true so a mistake is named, not drawn in red.
// Rendered as the server reads it: one outer delimiter pair removed ("$L$" would be an error in KaTeX)
// and a non-breaking space made plain (KaTeX warns on it).
export function renderLatex(latex) {
  const text = unwrapped(latex).replace(/\u00a0/g, " ");
  if (!text) return { html: "", error: "" };
  try {
    const html = katex.renderToString(text, {
      throwOnError: true,
      displayMode: true,
      trust: false,
      strict: "ignore",
      maxSize: 20,
      maxExpand: 200,
    });
    return { html, error: "" };
  } catch (problem) {
    if (problem instanceof katex.ParseError) return { html: "", error: `LaTeX error: ${problem.message.replace(/^KaTeX parse error: /, "")}` };
    throw problem;
  }
}
