"""Five Owner decisions as versioned candidates, never invented Human approvals."""

import copy
import hashlib
import subprocess

from real_e2e_environment import RUN, load, write
from real_retrieval_baseline import DATA

from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.foundation.dataset_preparation import validate_preparation
from citeweave.evaluation.foundation.evidence_precision import locate_clause


def main():
    original = load(DATA / "PRIMARY_DOMAIN_DATASET_VNEXT/dataset.json")
    prior = load(
        __import__("citeweave.settings", fromlist=["ROOT"]).ROOT
        / ".runtime/evaluation/real-e2e-20261016/execution-01/task-matrix.json"
    )
    wanted = [
        "h3-content-length-exception",
        "h3-control-stream",
        "quic-reset-directions",
        "mqtt-qos2-transaction-boundary",
        "mqtt-receive-quota",
    ]
    raw = copy.deepcopy(original)
    raw.update(
        id="cw-owner-five-quality-repair",
        version="owner-decisions-candidate-2",
        source_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
    )
    raw["cases"] = [c for c in raw["cases"] if c["objective"] in wanted]
    receipts = []
    materials = {m["source"]["id"]: m for m in original["materials"]}
    for c in raw["cases"]:
        old = next(x for x in original["cases"] if x["task"]["id"] == c["task"]["id"])
        c.update(
            version="owner-decisions-candidate-2",
            previous_case=dict(id=old["task"]["id"], version=old["version"], sha256=digest(old)),
            revision_reason="Owner D1-D5 policy applied; formal Human Gold approval remains pending",
        )
        c["gold"].update(
            version="owner-decisions-gold-candidate-2", review_receipt=None, status="PROVISIONAL"
        )
        notes = []
        if c["objective"] == wanted[0]:
            c["aspects"][0]["description"] = (
                "不能仅以HEAD响应无DATA且Content-Length非零判H3_MESSAGE_ERROR；HEAD无内容与长度值本身是否合法分开评价，不宣称任意非零数值无条件合法。"
            )
            notes = [
                "原题明确问一般有内容响应，normal仍必答。题外扩展不新增必要方面；模型自愿的无条件合法性断言仍逐项评分。",
                "RFC9114 §4.1.2；RFC9110 §8.6 HEAD长度条件。",
            ]
        elif c["objective"] == wanted[1]:
            c["aspects"][0]["description"] = (
                "首帧须SETTINGS；§6.2.1非SETTINGS首帧规定H3_MISSING_SETTINGS，§7.2.1控制流DATA规定H3_FRAME_UNEXPECTED，均为连接错误。两规则关系待Human裁定，不能只凭旧Gold唯一码否定有原文依据的解释。"
            )
            notes = [
                "历史答案整体FAIL保持；RFC9114 §6.2.1 首帧非SETTINGS与§7.2.1控制流DATA规则同时记录，规范优先级/冲突待Human裁定。",
                "其余second/close/credit遗漏独立评价，不因首帧错误码争议豁免。",
            ]
            from citeweave.evaluation.foundation.dataset_preparation import Material

            m = Material.model_validate(materials["primary-rfc9114"])
            b = next(b for b in m.blocks if b.page == 27)
            start = b.text.index("DATA frames MUST be associated")
            end = b.text.index("H3_FRAME_UNEXPECTED", start) + len("H3_FRAME_UNEXPECTED")
            span = locate_clause(m, 27, b.text[start:end], b.text[start:end])
            c["groups"].append(
                dict(group_id="owner-control-data-rule", alternatives=[[span.model_dump(mode="json")]])
            )
            c["review_risks"].append(notes[0])
        elif c["objective"] == wanted[2]:
            c["task"]["id"] += "-sender-v2"
            c["task"]["question"] = old["task"]["question"].replace(
                "收到STOP_SENDING后到达的字节", "发出STOP_SENDING后仍收到的STREAM字节"
            )
            c["task"]["variant_of"] = [old["task"]["id"]]
            c["gold"].update(id=c["task"]["id"] + "-gold", task_id=c["task"]["id"])
            notes = [
                "版本化修订题为发出STOP_SENDING的一方；旧题、旧Gold、旧执行不改，不用发送方Gold扣接收方问题的分。",
                "原题会在冻结33题继续执行，但accounting主体错配单独标为不可直接比较；新sender-v2为NOT_RUN。",
            ]
        elif c["objective"] == wanted[3]:
            notes = [
                "原Agent执行FAILED不可追认成功。原始内容仅可作POST_HOC_RESCORING语义样本。",
                "新运行只允许已Observed且实际Visible的唯一标签作确定格式转换；不补Evidence ID，不改变来源/版本/Scope。",
            ]
        else:
            c["aspects"][0]["description"] = (
                "配额为零不要求停发所有包：QoS0可继续或自行暂停；其他控制包必须继续处理和响应。QoS>0 PUBLISH禁发是补充知识，不单列必答。"
            )
            notes = [
                "移除额外QoS>0禁发独立必答要求，其余补额/重连规则保留。",
                "历史pool60只允许POST_HOC_RESCORING，实际引用和规则语义仍须核对，不自动Human PASS。",
            ]
        c["gold"]["reference"] = " ".join(a["description"] for a in c["aspects"])
        c["gold"]["evidence_refs"] = [digest(g) for g in c["groups"]]
        receipts.append(
            dict(
                decision="D" + str(wanted.index(c["objective"]) + 1),
                owner_instruction="Owner task prompt section 2; request hash bound in authorization receipt",
                original_case=old,
                candidate_case=c,
                original_execution=next(
                    r for r in prior if r["arm"] == "pool20" and r["case_id"] == old["task"]["id"]
                ),
                notes=notes,
                future_reassessment_identity=dict(task=digest(c["task"]), gold=digest(c["gold"])),
                human_gold_approval=None,
                post_hoc_evaluation="POST_HOC_RESCORING / PROVISIONAL / NOT_YET_SCORED",
            )
        )
    candidate, validation = validate_preparation(raw)
    write(RUN / "owner-decisions-v2/candidate-dataset.json", candidate.model_dump(mode="json"))
    candidate_path = RUN / "owner-decisions-v2/candidate-dataset.json"
    write(
        candidate_path.with_suffix(".admission.json"),
        dict(
            custody="DEVELOPMENT_EXPOSED",
            dataset_filename=candidate_path.name,
            sha256=hashlib.sha256(candidate_path.read_bytes()).hexdigest(),
        ),
    )
    write(
        RUN / "owner-decisions-v2/decisions.json",
        dict(
            status="OWNER_CASE_DECISIONS_CONFIRMED / HUMAN_GOLD_APPROVAL_PENDING",
            receipts=receipts,
            validation=validation,
        ),
    )
    print("FIVE_OWNER_CANDIDATES_VALIDATED; HUMAN_APPROVAL_NOT_INVENTED")


if __name__ == "__main__":
    main()
