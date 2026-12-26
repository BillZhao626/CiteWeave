import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { listDocs } from "../api";
import { ReaderUpload } from "./upload";
import type { ExampleSet } from "./examples";
import { newLibrary, useReaderDocs } from "./library";
import "./reader.css";

// This key is scoped by the server to the signed-in workspace. A similarly
// named personal library must never receive the example uploads.
const sampleKey = "reading-original-examples-1";

export default function Trial({
  close,
  collection = "library",
}: {
  close: () => void;
  collection?: ExampleSet;
}) {
  const project = collection === "project";
  const navigate = useNavigate();
  const client = useQueryClient();
  const [id, setId] = useState("");
  const docs = useReaderDocs(id);
  async function destination() {
    const kb = await newLibrary(
      project ? "岛站通信 · 试读" : "河岸书房 · 试读",
      project
        ? "虚构的试点会议报告和两份署名提案。"
        : "两份虚构会议纪要，用于核对文档变化。",
      project ? "reading-original-project-1" : sampleKey,
    );
    void client.invalidateQueries({ queryKey: ["kbs"] });
    const catalog = await client.fetchQuery({
      queryKey: ["documents", kb.id],
      queryFn: () => listDocs(kb.id),
      staleTime: 0,
      retry: false,
    });
    setId(kb.id);
    return { id: kb.id, docs: catalog };
  }
  return (
    <div className="rd-trial-wrap">
      <ReaderUpload
        kb={id}
        docs={docs.data ?? []}
        destination={destination}
        retryDocs={docs.isError ? () => void docs.refetch() : undefined}
        preview
        collection={collection}
        close={close}
        useFiles={(ids) => {
          void navigate(`/kb/${id}?ask=read`, {
            state: {
              exampleKb: id,
              exampleIds: ids,
              ...(project ? { exampleSet: collection } : {}),
            },
          });
        }}
      />
    </div>
  );
}
