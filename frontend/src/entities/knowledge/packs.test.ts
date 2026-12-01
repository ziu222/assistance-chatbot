import { describe, expect, it } from "vitest";
import { findUnfilledPlaceholders, previewPackFaq, substitutePlaceholders } from "./packs";

describe("starter knowledge packs helpers", () => {
  it("extracts unique unfilled placeholders in order", () => {
    expect(
      findUnfilledPlaceholders(
        "Ship nội thành {{phi_ship_noi_thanh}}, tỉnh {{ phi_ship_tinh }}",
        "Nhắc lại {{phi_ship_noi_thanh}} hoặc {{dieu_kien_freeship}}",
      ),
    ).toEqual(["phi_ship_noi_thanh", "phi_ship_tinh", "dieu_kien_freeship"]);
    expect(findUnfilledPlaceholders("Đã điền đầy đủ")).toEqual([]);
  });

  it("substitutes non-empty values and leaves blank placeholders intact", () => {
    expect(
      substitutePlaceholders("Mở {{gio_mo_cua}}, ship {{phi_ship_noi_thanh}}", {
        gio_mo_cua: " 8h - 21h ",
        phi_ship_noi_thanh: "   ",
      }),
    ).toBe("Mở 8h - 21h, ship {{phi_ship_noi_thanh}}");
  });

  it("builds FAQ preview with remaining unfilled placeholders", () => {
    const preview = previewPackFaq(
      {
        key: "shipping",
        question: "Phí ship bao nhiêu?",
        answer: "Nội thành {{phi_ship_noi_thanh}}, tỉnh {{phi_ship_tinh}}.",
        topics: ["shipping"],
      },
      { phi_ship_noi_thanh: "25.000đ" },
    );
    expect(preview.answer).toBe("Nội thành 25.000đ, tỉnh {{phi_ship_tinh}}.");
    expect(preview.unfilled).toEqual(["phi_ship_tinh"]);
  });
});
