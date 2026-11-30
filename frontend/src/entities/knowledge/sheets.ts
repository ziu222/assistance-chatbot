import type { SheetsSourceConfig } from "./api";

const SPREADSHEET_ID = /^[A-Za-z0-9_-]{20,100}$/;
const CELL_RANGE = /^[^/?#\\]{1,100}$/;
const SHEETS_URL = /\/spreadsheets\/d\/([A-Za-z0-9_-]{20,100})/;

/** Tách Spreadsheet ID từ đường dẫn Google Sheets đầy đủ hoặc ID thuần. */
export function extractSpreadsheetId(raw: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  if (SPREADSHEET_ID.test(trimmed)) return trimmed;
  const match = SHEETS_URL.exec(trimmed);
  return match ? match[1] : null;
}

export function validateSheetsSource(
  rawIdOrUrl: string,
  rawRange: string,
): { ok: true; value: SheetsSourceConfig } | { ok: false; error: string } {
  const spreadsheet_id = extractSpreadsheetId(rawIdOrUrl);
  if (!spreadsheet_id) {
    return {
      ok: false,
      error: "Không nhận diện được Spreadsheet ID. Hãy dán link Google Sheets đầy đủ hoặc ID hợp lệ (20–100 ký tự).",
    };
  }
  const range = rawRange.trim() || "A:G";
  if (!CELL_RANGE.test(range)) {
    return { ok: false, error: "Vùng ô (range) không hợp lệ (vd: A:G hoặc SanPham!A:H)." };
  }
  return { ok: true, value: { spreadsheet_id, range } };
}
