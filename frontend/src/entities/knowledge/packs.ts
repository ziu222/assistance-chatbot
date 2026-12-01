import type { PackFaq } from "./api";

const PLACEHOLDER_RE = /\{\{\s*([a-zA-Z0-9_]+)\s*\}\}/g;

/** Trả danh sách tên biến giữ chỗ `{{...}}` còn sót (không trùng, giữ thứ tự xuất hiện). */
export function findUnfilledPlaceholders(...texts: string[]): string[] {
  const found: string[] = [];
  const seen = new Set<string>();
  for (const text of texts) {
    for (const match of text.matchAll(PLACEHOLDER_RE)) {
      const name = match[1];
      if (name && !seen.has(name)) {
        seen.add(name);
        found.push(name);
      }
    }
  }
  return found;
}

export function substitutePlaceholders(text: string, values: Record<string, string>): string {
  return text.replace(PLACEHOLDER_RE, (full, name: string) => {
    const val = (values[name] ?? "").trim();
    return val ? val : full;
  });
}

export type PackFaqPreview = {
  key: string;
  question: string;
  answer: string;
  topics: string[];
  unfilled: string[];
};

export function previewPackFaq(faq: PackFaq, values: Record<string, string>): PackFaqPreview {
  const question = substitutePlaceholders(faq.question, values);
  const answer = substitutePlaceholders(faq.answer, values);
  return {
    key: faq.key,
    question,
    answer,
    topics: faq.topics,
    unfilled: findUnfilledPlaceholders(question, answer),
  };
}
