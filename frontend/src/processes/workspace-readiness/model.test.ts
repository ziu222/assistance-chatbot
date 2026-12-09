import { describe, expect, it } from "vitest";
import { BLOCKER_COPY, CHECKLIST_COPY, STATE_LABELS } from "./model";

describe("processes/workspace-readiness/model", () => {
  it("provides Vietnamese copy for every operational state, blocker, and checklist item", () => {
    expect(Object.keys(STATE_LABELS)).toHaveLength(5);
    expect(Object.keys(BLOCKER_COPY)).toHaveLength(7);
    expect(Object.keys(CHECKLIST_COPY)).toHaveLength(5);

    for (const info of Object.values(BLOCKER_COPY)) {
      expect(info.title.length).toBeGreaterThan(5);
      expect(info.explanation.length).toBeGreaterThan(10);
      expect(info.actionLabel.length).toBeGreaterThan(2);
    }
  });
});
