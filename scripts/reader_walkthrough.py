"""Write original example documents for the reader walkthroughs.

No services, database, credentials, model, precomputed answers or user files.
Run in the installed project, with a new directory as the only argument.
"""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from citeweave.briefing.examples import Numbered, _doc

_PAPERS = (
    (
        "01-桥北实验室.docx",
        "桥北实验室",
        "终端测试场地与测量条件提案",
        [
            "建议：TX7 先在室内完成对照测试，再到站台复测。",
            "建议：TX7 的时延从按下对讲键算到第一帧语音到达。",
            "建议：TX7 的时延分别记录中位数和第 95 百分位数，不能只报平均值。",
            "建议：TX8 的时延只统计空闲网络下的结果。",
        ],
    ),
    (
        "02-西岸试验站.docx",
        "西岸试验站",
        "新站台的现场测试安排提案",
        [
            "建议：TX7 的时延应按早高峰和晚高峰分别统计。",
            "建议：TX7 的时延超过一秒时，另存对应的录音用于复核。",
            "观察：雨天的样本量尚不足。",
        ],
    ),
    (
        "03-松林工程组.docx",
        "松林工程组",
        "便携终端外场试用提案",
        [
            "建议：TX7 的时延从设备唤醒后开始计时，首次冷启动另行记录。",
            "建议：TX7 的时延分站台、车厢两组报告，保留测试时段。",
            "建议：TX7 的时延测试连续做三轮，设备断线后该轮重测。",
            "观察：TX7 的时延目标仍在讨论。",
        ],
    ),
)


def proposals() -> dict[str, bytes]:
    return {
        filename: _doc(f"标题：{title}", f"提交方：{issuer}", [("试测建议", statements)])
        for filename, issuer, title, statements in _PAPERS
    }


def meeting() -> dict[str, bytes]:
    return {
        "01-city-gallery.docx": _doc(
            "Draft report of City Gallery #12",
            "The committee reviewed visitor access for the spring exhibition.",
            [
                (
                    "Visitor access",
                    [
                        "Agreement:",
                        "For the KS4 pass, the following is supported:",
                        "Registration with KS4 is mandatory for visitors except for school groups, "
                        "for whom it is optional.",
                        "Note: Whether any additional exception is needed is up to the steering committee decision.",
                        "Note: This access rule applies on weekdays only.",
                        "Food must stay outside.",
                    ],
                )
            ],
        )
    }


def stations() -> dict[str, bytes]:
    """Two pieces of ordinary business writing. No scores, labels or saved answers."""
    return {
        "01-沿河客运站.docx": _doc(
            "标题：旅客服务改进提案",
            "提交方：沿河客运站",
            [
                (
                    "到站服务",
                    [
                        "建议：失物招领窗口移到出站口，以便下车的旅客顺路登记。",
                        "建议：失物招领登记表保留三十天。",
                    ],
                ),
                (
                    "末班车之后",
                    [
                        "建议：夜间取件改为预约制，预期有以下好处：",
                        Numbered(("减少旅客在站外等候的时间。", "值班员可以提前把物品从库房取出。")),
                        "观察：夜班车的到站时间也有变化。",
                    ],
                ),
            ],
        ),
        "02-花园客运站.docx": _doc(
            "标题：客运服务区试点提案",
            "提交方：花园客运站",
            [
                (
                    "大厅服务",
                    [
                        "建议：失物招领暂留在服务台，原因在于出站口正在施工。",
                        "建议：失物招领提供线上登记，以便旅客离站后补充信息。",
                    ],
                ),
                (
                    "闭站后的安排",
                    [
                        "服务应满足以下设计要求：",
                        Numbered(("闭站后仍能领取小件物品。", "取件时不用进入候车厅。")),
                        "为满足上述设计要求，我们建议在站外设置夜间取件柜。",
                        "观察：出租车候车区需要重新划线。",
                    ],
                ),
            ],
        ),
    }


def _inventory() -> bytes:
    rows = [("观测台", "备用电池", "脚架"), ("南台", "0", "2"), ("北台", "6", "3")]
    table = (
        "<w:tbl>"
        + "".join(
            "<w:tr>"
            + "".join(f"<w:tc><w:p><w:r><w:t>{item}</w:t></w:r></w:p></w:tc>" for item in row)
            + "</w:tr>"
            for row in rows
        )
        + "</w:tbl>"
    )
    # Use the same deterministic package as the other examples. Only the
    # fixed example above is inserted, before the final section properties.
    original = _doc("观测台值班器材表", "截至领用前的剩余件数。", [])
    output = BytesIO()
    with ZipFile(BytesIO(original)) as doc, ZipFile(output, "w") as new:
        for entry in doc.infolist():
            data = doc.read(entry)
            if entry.filename == "word/document.xml":
                body, marker, rest = data.partition(b"<w:sectPr")
                if not marker:
                    raise ValueError("missing example section")
                data = body + table.encode() + marker + rest
            new.writestr(entry, data)
    return output.getvalue()


def editions() -> dict[str, bytes]:
    def manual(intro: str, meeting_time: str, gate: str) -> bytes:
        return _doc(
            "云岭观测夜手册",
            intro,
            [
                ("集合地点与时间", [f"参加者须在 {meeting_time}到{gate}集合。迟到者请先联系领队。"]),
                ("携带物品", ["参加者自带水和保暖衣物。望远镜由值班员统一发放。"]),
                ("返程安排", ["结束后按小组清点人数，乘校车返回。"]),
            ],
        )

    return {
        "v1/云岭观测夜手册.docx": manual(
            "天文社的秋季夜间观测对新成员开放。遇雨取消活动。", "18 时 30 分", "东门"
        ),
        "v2/云岭观测夜手册.docx": manual(
            "因施工围挡调整秋季夜间观测安排。遇雨取消活动。", "19 时 15 分", "西门"
        ),
        "值班器材表.docx": _inventory(),
    }


def counters() -> dict[str, bytes]:
    """Compare two uses of the same connective in original, fictional proposals."""
    documents = (
        ("海湾书店", "We suggest two RX4 desks, since one desk cannot cover the lobby."),
        ("星河书园", "We recommend retaining RX4 receipts issued since this month began."),
    )
    return {
        f"{issuer} · 图书节.docx": _doc(
            "标题：图书节借阅办法提案",
            f"提交方：{issuer}",
            [("服务安排", ("Proposal 1: " + proposal, "观察：一楼入口较窄。"))],
        )
        for issuer, proposal in documents
    }


def field_test() -> dict[str, bytes]:
    """A local test report with a deliberately limited comparison."""
    return {
        "山谷步道 · 语音回传试验.docx": _doc(
            "两种语音回传设置的试验记录",
            "本研究比较 Pine 和 Reed 在步道上的语音回传延迟。为此，两台终端采用相同的发射功率。",
            [
                ("测试安排", ("Pine 和 Reed 是两种设置的代号。试验共走了三趟。",)),
                (
                    "研究结果 · 白天的开阔路段",
                    (
                        "在无雨且没有其他业务的开阔路段，Pine 的中位延迟低于 Reed，"
                        "分别为 180 毫秒和 230 毫秒。隧道和夜间没有测量，不能据此判断哪一种在全程更快。",
                    ),
                ),
            ],
        )
    }


def proceedings() -> dict[str, bytes]:
    """A joint reading needs a match in the register and an explicit disposition."""
    title = "馆藏手稿的 OCR 复核与影像留存"
    paper = _doc(
        "馆藏数字化工作组 #18    NZ-2403",
        ("来源：北岸书库", "标题：" + title, "议题：3.4", "用途：讨论"),
        [
            (
                "古籍数字化",
                [
                    "现有的手稿转录有时会漏掉页边批注。在这轮试点中，我们希望同时核查图像和识别结果。",
                    "建议一览",
                    "建议 1：OCR 试点中的每页手稿应由两人复核。",
                    "建议 2：OCR 试点应把未压缩的图像保留三年。",
                    "照片的元数据另由图像组管理。",
                ],
            )
        ],
    )
    minutes = _doc(
        "馆藏数字化工作组 #18    NZ-2488",
        ("来源：整理组", "标题：馆藏数字化工作组会议纪要 #18", "用途：存档"),
        [
            ("照片编目", ["决议：", "同意试用新的照片日期字段。"]),
            (
                "古籍数字化",
                [
                    "决议：",
                    "通过 NZ-2403 的第 1 项建议，OCR 双人复核仅限本季度手稿试点。",
                    "例外：照片不在本次批准范围内。",
                    "第 2 项图像留存期限仍待经费评审。",
                    "相关材料",
                    "NZ-2403\t" + title + "\t北岸书库",
                    "NZ-2406\t手稿批注的录入格式\t东桥读书社",
                ],
            ),
            ("人员培训", ["讨论了新志愿者培训计划。"]),
        ],
    )
    return {"北岸书库-试点提案.docx": paper, "数字化工作组-18会议纪要.docx": minutes}


def link_experiment() -> dict[str, bytes]:
    # Other examples can run without the optional PDF tooling.
    if __package__:
        from .link_experiment import documents
    else:
        from link_experiment import documents
    return documents()


def receiver_experiment() -> dict[str, bytes]:
    if __package__:
        from .ofdm_notebook import documents
    else:
        from ofdm_notebook import documents
    return documents()


def write(
    folder: Path,
    *,
    conditions: bool = False,
    reasons: bool = False,
    versions: bool = False,
    scope: bool = False,
    study: bool = False,
    register: bool = False,
    link: bool = False,
    ofdm: bool = False,
) -> None:
    selected = [
        factory
        for enabled, factory in (
            (versions, editions),
            (reasons, stations),
            (conditions, meeting),
            (scope, counters),
            (study, field_test),
            (register, proceedings),
            (link, link_experiment),
            (ofdm, receiver_experiment),
        )
        if enabled
    ]
    if len(selected) > 1:
        raise ValueError("choose a single walkthrough")
    if ofdm and folder.exists():
        raise FileExistsError(folder)
    files = (selected[0] if selected else proposals)()
    folder.mkdir()
    if versions:
        print("本示例的场景与数据均为虚构。请把 v2 作为 v1 的新版本上传。")
        (folder / "v1").mkdir()
        (folder / "v2").mkdir()
    for filename, data in files.items():
        with (folder / filename).open("xb") as stream:
            stream.write(data)
        print(sha256(data).hexdigest(), filename)


if __name__ == "__main__":
    parser = ArgumentParser(description="生成 CiteWeave 原创导读示例，仅写入新建目录。")
    parser.add_argument("directory", type=Path, help="父目录必须存在，目标目录不能已存在。")
    demo = parser.add_mutually_exclusive_group()
    demo.add_argument(
        "--conditions",
        action="store_true",
        help="生成一份有例外条件的美术馆会议草案。默认生成三份终端测试提案。",
    )
    demo.add_argument("--reasons", action="store_true", help="生成两份带原生编号清单的客运站提案。")
    demo.add_argument("--versions", action="store_true", help="生成两版同名手册和一张器材表。")
    demo.add_argument("--scope", action="store_true", help="生成两份图书节提案，比较原因和时间。")
    demo.add_argument("--study", action="store_true", help="生成带场景限制的语音回传试验记录。")
    demo.add_argument("--register", action="store_true", help="生成馆藏手稿的提案和部分批准的纪要。")
    demo.add_argument("--link", action="store_true", help="运行 BPSK 链路仿真，生成 PDF 曲线和 Word 原表。")
    demo.add_argument(
        "--ofdm", action="store_true", help="生成接收机实验的原始误码记录、配对差值和核查用 PDF。"
    )
    args = parser.parse_args()
    try:
        write(
            args.directory,
            conditions=args.conditions,
            reasons=args.reasons,
            versions=args.versions,
            scope=args.scope,
            study=args.study,
            register=args.register,
            link=args.link,
            ofdm=args.ofdm,
        )
    except FileExistsError:
        parser.error("指定位置已经存在。请换一个空闲目录名。")
