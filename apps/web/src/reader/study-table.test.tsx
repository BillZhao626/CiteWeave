// @vitest-environment jsdom
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import type { Result } from "./service";
import { checkStudy, studyIdentity } from "./study-data";
import { StudyTable } from "./study-table";

function result() {
  const texts = ["later", "earlier", "Delay", "median (s)", "5", "4"];
  const labels = texts.map((_, i) => "E" + (i + 1));
  const value = (text: string, ...ids: number[]) => ({
    text,
    labels: ids.map((i) => labels[i]),
  });
  const field = (n: number) => ({
    position: 3,
    heading: value("Delay / median (s)", 2, 3),
    value: value(texts[n], n),
  });
  const record = { axis: "row", version_id: "one", table: 2, headers: 2 };
  return {
    reading: {
      focus: { target: "table", purpose: "compare", origin: "explicit" },
      request: {
        version_ids: ["one"],
        study: {
          subject: { ...record, position: 4 },
          baseline: { ...record, position: 3 },
          measures: [3],
          relative: true,
        },
      },
      documents: [
        {
          source: {
            format: "DOCX",
            version_id: "one",
            filename: "timings.docx",
            sequence: 1,
          },
          points: [],
        },
      ],
      references: labels.map((label) => ({
        label,
        version_id: "one",
        location: "row " + label,
      })),
      guidance: "The two observations differ.",
      claims: [],
      study_proof: {
        method: "word-records-v1",
        subject: value(texts[0], 0),
        baseline: value(texts[1], 1),
        rows: [
          {
            subject: field(4),
            baseline: field(5),
            match: "different",
            change: "+1",
            percent: "+25.00%",
          },
        ],
      },
    },
    excerpts: texts.map((text, i) => ({ text, label: labels[i] })),
  } as unknown as Result;
}
it("preserves the two operands, source controls, audit group and arithmetic direction", () => {
  const x = result();
  expect(() => checkStudy(x)).not.toThrow();
  const show = vi.fn();
  render(<StudyTable result={x} show={show} locators={true} />);
  fireEvent.click(screen.getByRole("button", { name: /核对 E5/ }));
  expect(show).toHaveBeenCalledWith({
    label: "E5",
    group: expect.arrayContaining(["E1", "E2", "E3", "E4", "E5", "E6"]),
  });
  expect(screen.getByText("相对差 +25.00%")).toBeTruthy();
  const a = x.reading.request;
  const previous = studyIdentity(a);
  [a.study!.subject, a.study!.baseline] = [a.study!.baseline, a.study!.subject];
  expect(studyIdentity(a)).not.toEqual(previous);
  expect(studyIdentity({ ...a, study: null })).toEqual("");
});
it("will not display a study when any binding, original or axis has changed", () => {
  const edits: ((data: Result["reading"]) => void)[] = [
    (r) => {
      r.references[3].version_id = "external";
    },
    (r) => {
      r.request.study!.baseline.headers = 1;
    },
    (r) => {
      r.request.study!.subject.version_id = "foreign";
    },
    (r) => {
      r.request.study!.relative = false;
    },
    (r) => {
      r.study_proof!.rows[0].subject!.value.text = "50";
    },
    (r) => {
      r.study_proof!.rows[0].match = "same";
    },
    (r) => {
      r.study_proof!.baseline.labels = [];
    },
    (r) => {
      r.study_proof!.rows[0].baseline!.heading.labels.reverse();
    },
    (r) => {
      r.study_proof!.rows[0].baseline = null;
    },
    (r) => {
      r.study_proof = undefined;
    },
    (r) => {
      r.request.study = undefined;
    },
    (r) => {
      r.request.study!.measures = [];
    },
    (r) => {
      r.study_proof!.rows.push(r.study_proof!.rows[0]);
    },
    (r) => {
      r.request.reply_to = r.id;
    },
    (r) => {
      r.references.push({ ...r.references[0], label: "E9" });
    },
  ];
  for (const edit of edits) {
    const v = result();
    edit(v.reading);
    expect(() => checkStudy(v)).toThrow("reading_identity_invalid");
  }
  const old = result();
  old.reading.request.study = undefined;
  old.reading.study_proof = undefined;
  expect(() => checkStudy(old)).not.toThrow();
});

it("opens only the numbered note for this source and includes context in identity", () => {
  const data = result(),
    r = data.reading;
  const id = studyIdentity(r.request);
  r.request.study!.context = "numbered";
  expect(studyIdentity(r.request)).not.toEqual(id);
  const text = "Table III. Observations after 30 days";
  r.references.push({ ...r.references[0], label: "E7", location: "p. 14" });
  data.excerpts.push({ ...data.excerpts[0], label: "E7", text });
  const block = {
    version_id: "one",
    table: 2,
    lines: [{ text, labels: ["E7"] }],
  };
  r.study_proof!.above = [block];
  expect(() => checkStudy(data)).not.toThrow();
  const show = vi.fn();
  render(<StudyTable result={data} show={show} locators={true} />);
  fireEvent.click(screen.getByRole("button", { name: /核对 E7/ }));
  expect(show).toHaveBeenCalledWith({ label: "E7", group: ["E7"] });
  for (const changed of [
    [{ ...block, version_id: "other" }],
    [{ ...block, table: 3 }],
    [block, block],
    [{ ...block, lines: [{ text: "replaced", labels: ["E7"] }] }],
    [{ ...block, lines: [{ text: "later", labels: ["E1"] }] }],
  ]) {
    r.study_proof!.above = changed;
    expect(() => checkStudy(data)).toThrow("reading_identity_invalid");
  }
  r.study_proof!.above = [block];
  delete r.request.study!.context;
  expect(() => checkStudy(data)).toThrow("reading_identity_invalid");
});

it("keeps the explicit comparison prerequisites by physical field and opens the real citation", () => {
  const data = result(),
    r = data.reading;
  const before = studyIdentity(r.request);
  r.request.study!.basis = { method: "basis-v1", conditions: [3] };
  r.request.study!.measures = [];
  r.request.study!.relative = false;
  const pair = r.study_proof!.rows[0];
  delete pair.change;
  delete pair.percent;
  expect(studyIdentity(r.request)).not.toEqual(before);
  expect(() => checkStudy(data)).toThrow("reading_identity_invalid");
  r.study_proof!.method = "word-records-v2";
  expect(() => checkStudy(data)).not.toThrow();
  const show = vi.fn();
  const panel = render(
    <StudyTable result={data} show={show} locators={false} />,
  );
  const scope = panel.getByRole("rowgroup", { name: "我选择的比较前提" });
  expect(scope.textContent).toContain("median (s)");
  const cite = scope.querySelector<HTMLElement>('[data-label="E5"]')!;
  fireEvent.click(cite);
  expect(show).toHaveBeenCalledWith(expect.objectContaining({ label: "E5" }));
  const previous = studyIdentity(r.request);
  for (const broken of [[2], [3, 3], [4], [0], [3, 1]]) {
    r.request.study!.basis.conditions = broken;
    expect(studyIdentity(r.request)).not.toEqual(previous);
    expect(() => checkStudy(data)).toThrow("reading_identity_invalid");
  }
  r.request.study!.basis.conditions = [3];
  r.request.study!.measures = [3];
  expect(() => checkStudy(data)).toThrow("reading_identity_invalid");
  delete r.request.study!.basis;
  expect(() => checkStudy(data)).toThrow("reading_identity_invalid");
});

it("links the source of the first heading without letting a different table explain this axis", () => {
  const data = result(),
    r = data.reading;
  const c = r.request.study!,
    p = r.study_proof!;
  c.subject.axis = "col";
  c.baseline.axis = "col";
  c.basis = { method: "basis-v2", conditions: [] };
  p.method = "word-records-v2";
  const text = "Scenario";
  r.references.push({ ...r.references[0], label: "E7" });
  data.excerpts.push({ ...data.excerpts[0], label: "E7", text });
  const corner = {
    version_id: "one",
    table: 2,
    heading: { text, labels: ["E7"] },
  };
  p.corners = [corner];
  expect(() => checkStudy(data)).not.toThrow();
  const show = vi.fn();
  const panel = render(
    <StudyTable result={data} show={show} locators={true} />,
  );
  const button = panel.container.querySelector('.st-corner [data-label="E7"]')!;
  fireEvent.click(button);
  expect(show).toHaveBeenCalledWith(expect.objectContaining({ label: "E7" }));
  for (const broken of [
    [{ ...corner, version_id: "other" }],
    [{ ...corner, table: 3 }],
    [corner, corner],
    [{ ...corner, heading: { text: "later", labels: ["E1"] } }],
    [{ ...corner, heading: { text: "Altered", labels: ["E7"] } }],
  ]) {
    p.corners = broken;
    expect(() => checkStudy(data)).toThrow("reading_identity_invalid");
  }
  p.corners = [corner];
  c.basis.method = "basis-v1";
  expect(() => checkStudy(data)).toThrow("reading_identity_invalid");
});
