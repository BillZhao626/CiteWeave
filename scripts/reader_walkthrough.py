"""Write three original, fictional Word proposals for the reader walkthrough.

No services, database, credentials, model, precomputed answers or user files.
Run in the installed project, with a new directory as the only argument.
"""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path

from citeweave.briefing.examples import _doc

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


def write(folder: Path) -> None:
    files = proposals()
    folder.mkdir()
    for filename, data in files.items():
        with (folder / filename).open("xb") as stream:
            stream.write(data)
        print(sha256(data).hexdigest(), filename)


if __name__ == "__main__":
    parser = ArgumentParser(description="生成三份原创虚构的终端测试提案，仅写入新建目录。")
    parser.add_argument("directory", type=Path, help="父目录必须存在，目标目录不能已存在。")
    args = parser.parse_args()
    try:
        write(args.directory)
    except FileExistsError:
        parser.error("指定位置已经存在。请换一个空闲目录名。")
