import type { Result } from "./service";
import { Pill, type Target } from "./quote";

export function RelatedPassages({
  result,
  show,
}: {
  result: Result;
  show: (t: Target) => void;
}) {
  const { reading: b, excerpts } = result;
  const texts = new Map(excerpts.map((x) => [x.label, x.text]));
  const cards = b.documents.map((d) => {
    const claims = b.claims.filter(
      (c) =>
        c.quotes.length &&
        b.references.some(
          (r) =>
            r.label === c.quotes[0] && r.version_id === d.source.version_id,
        ),
    );
    return { doc: d.source, claims };
  });
  const common =
    cards.length === 2 &&
    cards.every((d) => d.claims[0]?.quotes.length === 1) &&
    texts.get(cards[0].claims[0].quotes[0]) ===
      texts.get(cards[1].claims[0].quotes[0]);
  return (
    <section aria-label="按文件核对条款" className="rd-provisions">
      {common && (
        <div className="rd-equal-rule">
          两份资料首条摘录逐字相同，请一并核对另列条款。
        </div>
      )}
      <div className="rd-provision-files" data-pair={cards.length === 2}>
        {cards.map(({ doc, claims }) => (
          <section key={doc.version_id} className="rd-provision-file">
            <div className="rd-rule-tag">
              资料{" "}
              {String.fromCharCode(
                65 + b.request.version_ids.indexOf(doc.version_id),
              )}{" "}
              · {doc.format} · v{doc.sequence}
            </div>
            {claims.length === 0 && <p>本文件未得到可核对的条款。</p>}
            {claims.map((c, i) => (
              <section
                key={c.quotes[0]}
                className="rd-provision"
                data-related={i > 0}
              >
                <h3>{c.text}</h3>
                {c.quotes.map((k) => (
                  <p key={k}>
                    {texts.get(k)}{" "}
                    <Pill label={k} group={c.labels} show={show} />
                  </p>
                ))}
              </section>
            ))}
          </section>
        ))}
      </div>
    </section>
  );
}
