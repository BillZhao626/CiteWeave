"""Original fictional document sets for an optional first reading.

Return originals only. No upload, pre-indexed evidence or answer is shipped.
"""

from base64 import b64encode
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from typing import Literal
from xml.sax.saxutils import escape
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from pydantic import Field

from citeweave.office_parsing import CT, DOCX_MAIN, P, R, W

from .contract import Fixed


class ReadingExample(Fixed):
    filename: str
    source_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    content_base64: str = Field(max_length=65536)


# Original, redistributable material. The layout and prose are the only inputs.
_RECORDS = (
    (
        "河岸书房第一次会议纪要",
        "4 月 8 日，社区阅读组与志愿者小组商定周末开放试点的首期安排。开放四周后，双方将根据候补人数和现场反馈调整时段。",
        [
            (
                "周末开放时间",
                [
                    "从 4 月 13 日起，河岸书房每周六 10 时至 16 时开放。试点期间周日闭馆。",
                    "管理员在闭馆前半小时停止办理新入场，已入场的读者可以继续阅读至闭馆。",
                ],
            ),
            (
                "预约与入场",
                [
                    "每次预约最多登记 2 人。读者到场出示预约号即可入场，同行者须同时到场。",
                    "预约名额保留 15 分钟。超时未到，工作人员可把名额让给下一位候补读者。",
                ],
            ),
            (
                "活动与服务",
                [
                    "志愿者小组提议在周日下午举办亲子读书会。因场地未落实，会议未批准。",
                    "试点首月，服务台只提供借阅登记和现场咨询。自助还书箱开放时间待定。",
                ],
            ),
            ("下次会议", ["阅读组将在 5 月 6 日汇总四周的到访记录，再决定是否延长周六开放时间。"]),
        ],
    ),
    (
        "河岸书房第二次会议纪要",
        "5 月 6 日，社区阅读组与志愿者小组复盘了首月试点。周六下午候补较多，双方同意延长开放时间，并调整每次预约的人数上限。",
        [
            (
                "周末开放时间",
                [
                    "从 5 月 11 日起，河岸书房每周六 9 时至 18 时开放。周日仍然闭馆。",
                    "停止办理新入场的时间仍是闭馆前半小时。已入场的读者可以继续阅读至闭馆。",
                ],
            ),
            (
                "预约与入场",
                [
                    "每次预约最多登记 4 人，其中须包含预约人本人。同行者不需要另行预约。",
                    "名额继续保留 15 分钟。亲子读书会如获批准，将另设报名入口。",
                ],
            ),
            (
                "活动与服务",
                [
                    "周日下午的亲子读书会仍在讨论，活动室尚未确定。志愿者将核实场地后再申请。",
                    "自助还书箱已通过验收，从 5 月 11 日起全天开放。读者无需进馆即可还书。",
                ],
            ),
            ("下次会议", ["阅读组将核对候补及入场人数。是否增开周五夜场，留待 6 月例会决定。"]),
        ],
    ),
)


_PROJECT = (
    (
        "岛站通信第17次会议报告草案",
        "海岛观测站通信试点工作组于 3 月 8 日讨论春季近海试验。",
        [
            (
                "告警上报",
                [
                    "会议决定：试点期间，观测站正常情况下每 30 秒上报一次告警。电量低于 20% 时，每 60 秒上报一次。"
                ],
            ),
            ("备用电源", ["待定：备用电源能否按 48 小时配置，留待下次会议讨论。"]),
        ],
    ),
    (
        "岛站通信第18次会议报告草案",
        "海岛观测站通信试点工作组于 4 月 6 日复盘了近海试验，讨论告警上报和备用电源。",
        [
            (
                "告警上报",
                [
                    "会议决定：试点期间，观测站正常情况下每 15 秒上报一次告警。电量低于 20% 时，仍每 60 秒上报一次。"
                ],
            ),
            (
                "备用电源",
                [
                    "会议决定：下一轮试验仅验证备用电源能否连续供电 72 小时。",
                    "待定：备用电源正式配置的时长尚未确定。",
                ],
            ),
        ],
    ),
    (
        "标题：岸帆设备的定时上报提案",
        "提交方：岸帆设备",
        [
            (
                "告警上报",
                ["观察：缩短上报间隔可能增加传输耗电。", "提案：试点站点按固定间隔，每 20 秒上报一次告警。"],
            ),
        ],
    ),
    (
        "标题：松湾通信的节能上报提案",
        "提交方：松湾通信",
        [
            (
                "告警上报",
                [
                    "提案：试点站点正常情况下每 10 秒上报一次告警，电量低于 20% 时改为每 60 秒一次。",
                    "观察：现有测量仅覆盖近海试点。",
                ],
            ),
        ],
    ),
)

_FORUM = (
    (
        "标题：社区夜间阅览室预约方案建议书",
        "提交方：北厅读书会",
        [
            (
                "小规模试用",
                [
                    "建议 1：为保护读者隐私，预约时仅登记随机编号，离场后在当晚删除对应记录。",
                    "建议 2：试用阶段预算控制在每月 3800 元以内，先不购置新闸机。",
                    "观察 1：上月访客抱怨临时延长开放时间会有额外费用。",
                    "待定：周末是否开放仍需投票。",
                ],
            )
        ],
    ),
    (
        "标题：关于夜读空间的值守提案",
        "提交方：南区社区书屋",
        [
            (
                "预约与值守",
                [
                    "提案 1：前两周采用现场取号，不保留姓名，避免产生隐私风险。",
                    "提案 2：新增照明的费用按实际开放天数结算，每天不得超过 45 元。",
                    "观察：预算申请尚未通过。",
                    "待讨论：临时缺岗时由谁补班。",
                ],
            )
        ],
    ),
    (
        "标题：夜间开放的联合运营提案",
        "提交方：钟楼志愿服务社",
        [
            (
                "试运营安排",
                [
                    "建议 1：将首季度预算上限设为 12000 元，优先支付值守补贴。",
                    "建议 2：清洁费用由运营方按月垫付，季度末核销。",
                    "观察：已有读者询问该如何保障借阅隐私。",
                    "会议决定：本段转引的是另一次会议的场地安排，不能视为本提案已通过。",
                ],
            )
        ],
    ),
)


@dataclass(frozen=True)
class Numbered:
    """A native Word list in an original walkthrough document."""

    items: tuple[str, ...]


# Both sets explore the same fictional field trial. Filenames are for the
# reader's convenience. As in arbitrary uploads the attribution lives in the text.
_REPORTS = (
    (
        "风港 08 · 本次无线例会草案",
        (
            "Source: Windhaven Radio Forum",
            "Title: Draft Report of Forum #8 v1.1",
            "October 16, 2031",
            "Document for: review",
        ),
        (
            (
                "告警回传",
                (
                    "园区把电梯故障通知称为 ALERT，把收到通知后发回的短回执称为 ACK。",
                    "Decision:",
                    "For ALERT with payload size greater than 96 bytes, the retry limit will be selected from the following options at Forum #9.",
                    "Option A: 1",
                    "Option B: 3",
                    "Note: The need for extra retries needs to be confirmed by the field crew.",
                    "The short ACK carries 8–16 bytes in this trial.",
                    "Assess whether the reported drawbacks of FIXED timing are justified for 8–16 ACK bytes at Forum #9 and, if justified, recommend an alternative.",
                ),
            ),
            ("停车引导", ("For parking sensors the fixed retry limit is 2.",)),
        ),
    ),
    (
        "风港 07 · 上次无线例会草案",
        (
            "Source: Windhaven Radio Forum",
            "Title: Draft Report of Forum #7 v1.0",
            "August 19, 2031",
            "Document for: review",
        ),
        (
            (
                "告警回传",
                (
                    "Agreement:",
                    "For the evaluation of short ACK messages carrying 8–16 bytes, use these criteria:",
                    "Measure missing receipts in the lift lobby with the doors closed.",
                    "Note: Measurements with the doors open are optional.",
                ),
            ),
            ("停车引导", ("Keep the parking trial outside the lift lobby.",)),
        ),
    ),
)
_POSITIONS = (
    (
        "苔桥无线 · 告警重传建议",
        (
            "Source: 苔桥无线",
            "Title: Windhaven alert delivery in the lift lobby",
            "Document for: discussion",
        ),
        (
            (
                "电梯厅的遮挡",
                (
                    "Observation: ALERT packets larger than 96 bytes cannot reach the receiver reliably because the closing lift doors briefly block the signal.",
                    "Proposal: For ALERT packets larger than 96 bytes, consider the following changes:",
                    Numbered(("Allow up to three retries.", "Wait 60 ms before the first retry.")),
                ),
            ),
            ("车库试验", ("The parking sensors use a separate timer.",)),
        ),
    ),
    (
        "银汀运维 · 告警重传意见",
        (
            "Source: 银汀运维",
            "Title: Checking alert delivery in the lift lobby",
            "Document for: review",
        ),
        (
            (
                "试点范围",
                (
                    "Our view is that the need for extra retries for ALERT packets larger than 96 bytes should be checked and confirmed by other field teams.",
                    "The lobby trial covers the morning shift only.",
                ),
            ),
        ),
    ),
)


@dataclass(frozen=True)
class Table:
    """A native Word table in the fictional field notes."""

    rows: tuple[tuple[str, str, str], ...]

    def word(self) -> str:
        widths = (3800, 2610, 2610)
        border = 'w:val="single" w:sz="6" w:color="D4E2DF"'
        lines = "".join(f"<w:{k} {border}/>" for k in ("top", "bottom", "insideH", "insideV"))
        cols = "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)

        def cell(value: str, width: int, head: bool) -> str:
            fill = '<w:shd w:fill="DEEEEB"/>' if head else ""
            bold = "<w:rPr><w:b/></w:rPr>" if head else ""
            return (
                f'<w:tc><w:tcPr><w:tcW w:type="dxa" w:w="{width}"/>{fill}</w:tcPr>'
                f"<w:p><w:r>{bold}<w:t>{escape(value)}</w:t></w:r></w:p></w:tc>"
            )

        body = "".join(
            "<w:tr>" + "".join(cell(x, w, i == 0) for x, w in zip(row, widths, strict=True)) + "</w:tr>"
            for i, row in enumerate(self.rows)
        )
        return (
            f"<w:tbl><w:tblPr><w:tblBorders>{lines}</w:tblBorders></w:tblPr>"
            f"<w:tblGrid>{cols}</w:tblGrid>{body}</w:tbl>"
        )


_FIELD_NOTES = (
    (
        "风港 · 三次重发场测",
        (
            "现场组记录，2031 年 10 月 24 日。",
            "消息从 East 控制器发往电梯厅。超时 60 ms 后重发，最多重发三次。",
        ),
        (
            (
                "电梯厅告警送达试验",
                (
                    "表 1　ALERT 场测，按首次发出至接收时间统计。时延只计成功送达的消息。",
                    Table(
                        (
                            ("场测项目", "早班", "晚班"),
                            ("门状态", "开启", "关闭"),
                            ("载荷 (B)", "128", "128"),
                            ("发送数 (条)", "1000", "1000"),
                            ("重发上限 (次)", "3", "3"),
                            ("送达率 (%)", "97.6", "95.4"),
                            ("P95 时延 (ms)", "214", "235"),
                        )
                    ),
                    "早班更换门机时，轿门保持开启。晚班恢复关闭。每条告警最多计一次送达。",
                ),
            ),
        ),
    ),
    (
        "风港 · 一次重发场测",
        ("现场组记录，2031 年 10 月 23 日。", "消息从 East 控制器发往电梯厅。超时 60 ms 后只重发一次。"),
        (
            (
                "电梯厅告警送达试验",
                (
                    "表 1　ALERT 场测，按首次发出至接收时间统计。时延只计成功送达的消息。",
                    Table(
                        (
                            ("场测项目", "早班", "晚班"),
                            ("发送数 (条)", "1000", "1000"),
                            ("门状态", "关闭", "关闭"),
                            ("载荷 (B)", "128", "128"),
                            ("重发上限 (次)", "1", "1"),
                            ("P95 时延 (ms)", "146", "150"),
                            ("送达率 (%)", "94.0", "94.6"),
                        )
                    ),
                    "两个班次均在轿门关闭后试验。每条告警最多计一次送达。",
                ),
            ),
        ),
    ),
)


ExampleSet = Literal["library", "project", "forum", "reports", "positions", "briefing", "field"]
_COLLECTIONS = {
    "library": _RECORDS,
    "project": _PROJECT,
    "forum": _FORUM,
    "reports": _REPORTS,
    "positions": _POSITIONS,
    "field": _FIELD_NOTES,
}


def _doc(
    title: str,
    intro: str | tuple[str, ...],
    sections: Sequence[tuple[str, Sequence[str | Numbered | Table]]],
    *,
    note: str = "CiteWeave 原创演示资料，场景与数据均为虚构。",
) -> bytes:
    def paragraph(text: str, style: str = "Normal", group: int = 0) -> str:
        num = f'<w:numPr><w:ilvl w:val="0"/><w:numId w:val="{group}"/></w:numPr>' if group else ""
        return (
            f'<w:p><w:pPr><w:pStyle w:val="{style}"/>{num}</w:pPr><w:r><w:t>{escape(text)}</w:t></w:r></w:p>'
        )

    rows = [
        paragraph(title, "Title"),
        paragraph(note, "Note"),
        *(paragraph(line) for line in ((intro,) if isinstance(intro, str) else intro)),
    ]
    groups = []
    for heading, paragraphs in sections:
        rows.append(paragraph(heading, "Heading1"))
        for line in paragraphs:
            if isinstance(line, Table):
                rows.append(line.word())
            elif isinstance(line, Numbered):
                group = len(groups) + 1
                groups.append(f'<w:num w:numId="{group}"><w:abstractNumId w:val="0"/></w:num>')
                rows.extend(paragraph(text, group=group) for text in line.items)
            else:
                rows.append(paragraph(line))

    def rel(target: str, kind: str) -> str:
        return f'<Relationships xmlns="{P}"><Relationship Id="rId1" Type="{R}/{kind}" Target="{target}"/></Relationships>'

    styles = []
    for key, style_name, size, color in (
        ("Normal", "Normal", 23, "1C3230"),
        ("Title", "Title", 38, "133930"),
        ("Heading1", "heading 1", 29, "166654"),
        ("Note", "Note", 19, "536862"),
    ):
        prominent = key in {"Title", "Heading1"}
        outline = '<w:outlineLvl w:val="0"/>' if key == "Heading1" else ""
        strong = "<w:b/>" if prominent else ""
        style_default = ' w:default="1"' if key == "Normal" else ""
        styles.append(
            f'<w:style w:type="paragraph" w:styleId="{key}"{style_default}>'
            f'<w:name w:val="{style_name}"/><w:pPr><w:spacing w:before="{160 if prominent else 0}" w:after="90" w:line="315" w:lineRule="auto"/>{outline}</w:pPr>'
            f'<w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="Microsoft YaHei"/>{strong}'
            f'<w:color w:val="{color}"/><w:sz w:val="{size}"/></w:rPr></w:style>'
        )
    parts = {
        "[Content_Types].xml": (
            f'<Types xmlns="{CT}">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            f'<Override PartName="/word/document.xml" ContentType="{DOCX_MAIN}"/>'
            '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>'
        ),
        "_rels/.rels": rel("word/document.xml", "officeDocument"),
        "word/_rels/document.xml.rels": rel("styles.xml", "styles"),
        "word/document.xml": (
            f'<w:document xmlns:w="{W}"><w:body>{"".join(rows)}'
            '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="1110" w:right="1220" w:bottom="1110" w:left="1220" w:header="720" w:footer="720" w:gutter="0"/></w:sectPr></w:body></w:document>'
        ),
        "word/styles.xml": f'<w:styles xmlns:w="{W}">{"".join(styles)}</w:styles>',
    }
    if groups:
        parts["[Content_Types].xml"] = parts["[Content_Types].xml"].replace(
            "</Types>",
            '<Override PartName="/word/numbering.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/></Types>',
        )
        parts["word/_rels/document.xml.rels"] = parts["word/_rels/document.xml.rels"].replace(
            "</Relationships>",
            f'<Relationship Id="rId2" Type="{R}/numbering" Target="numbering.xml"/></Relationships>',
        )
        parts["word/numbering.xml"] = (
            f'<w:numbering xmlns:w="{W}"><w:abstractNum w:abstractNumId="0">'
            '<w:multiLevelType w:val="singleLevel"/><w:lvl w:ilvl="0"><w:start w:val="1"/>'
            '<w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/><w:lvlJc w:val="left"/>'
            '<w:pPr><w:ind w:left="420" w:hanging="420"/></w:pPr></w:lvl></w:abstractNum>'
            f"{''.join(groups)}</w:numbering>"
        )
    stream = BytesIO()
    with ZipFile(stream, "w", compression=ZIP_STORED) as archive:
        for name, xml in parts.items():
            # A fixed host marker, timestamp and uncompressed XML yield the
            # same original bytes across builds and platforms.
            info = ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.create_system = 0
            archive.writestr(info, xml.encode("utf-8"))
    return stream.getvalue()


@lru_cache(maxsize=len(_COLLECTIONS) + 1)
def originals(collection: ExampleSet = "library") -> tuple[ReadingExample, ...]:
    # A single destination, with the original files in their existing order.
    # No new Word files, synthetic roles or predetermined readings.
    if collection == "briefing":
        return originals("reports") + originals("positions")
    docs = []
    for title, intro, sections in _COLLECTIONS[collection]:
        data = _doc(title, intro, sections)
        docs.append(
            ReadingExample(
                filename=title.removeprefix("标题：") + ".docx",
                source_sha256=sha256(data).hexdigest(),
                content_base64=b64encode(data).decode("ascii"),
            )
        )
    return tuple(docs)
