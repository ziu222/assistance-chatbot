import { describe, expect, it } from "vitest";
import { extractSpreadsheetId, validateSheetsSource } from "./sheets";

describe("google sheets source parser", () => {
  const sampleId = "1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgvE2upms";

  it("extracts spreadsheet id from raw id or full Google Sheets URL", () => {
    expect(extractSpreadsheetId(sampleId)).toBe(sampleId);
    expect(
      extractSpreadsheetId(`https://docs.google.com/spreadsheets/d/${sampleId}/edit#gid=0`),
    ).toBe(sampleId);
    expect(extractSpreadsheetId("too-short")).toBeNull();
    expect(extractSpreadsheetId("https://example.com/not-a-sheet")).toBeNull();
  });

  it("validates spreadsheet id and cell range with default A:G", () => {
    expect(validateSheetsSource(sampleId, "  ")).toEqual({
      ok: true,
      value: { spreadsheet_id: sampleId, range: "A:G" },
    });
    expect(validateSheetsSource(sampleId, "SanPham!A:H")).toEqual({
      ok: true,
      value: { spreadsheet_id: sampleId, range: "SanPham!A:H" },
    });
    expect(validateSheetsSource(sampleId, "bad/range?x=1").ok).toBe(false);
  });
});
