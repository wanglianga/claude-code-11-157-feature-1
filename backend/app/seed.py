"""本地虚构样例数据：账号、期刊设定、论文正文与图表清单、作者回避表、初始事件。

运行：
    cd backend && .venv/bin/python -m app.seed --reset
所有姓名、机构、账号、正文、图表均为虚构，仅用于隔离演示与验证。
"""
import json
import sys

from sqlalchemy.orm import Session

from app import clock
from app.constants import SIM_BASE_ISO
from app.database import Base, SessionLocal, get_engine, init_db
from app.models import (
    EditorAssignmentLog,
    Manuscript,
    RecusalEntry,
    TimelineEvent,
    User,
)
from app.security import hash_password

DEMO_PASSWORD = "Demo@2026"

ACCOUNTS = [
    # username, 角色, 姓名, 机构, 职称, 专业方向
    ("linzy", "author", "林知远", "星辰大学计算机学院", "副教授（通讯作者）", ["信息可视化", "学术传播"]),
    ("shenlan", "author", "沈澜", "云岭大学信息管理学院", "教授（共同通讯作者）", ["信息管理", "科学计量"]),
    ("editor_chen", "editor", "陈砚秋", "《图情学报》编辑部", "责任编辑", ["信息可视化", "科学计量", "学术出版"]),
    ("editor_gu", "editor", "顾怀瑾", "《图情学报》编辑部", "责任编辑", ["人机交互", "期刊编务"]),
    ("chief_zhou", "chief", "周明衡", "《图情学报》", "主编 / 教授", ["科学计量学", "学术评价"]),
    ("rev_wang", "reviewer", "王佩珊", "临澜大学设计学院", "教授", ["信息可视化", "图表设计", "视觉编码"]),
    ("rev_li", "reviewer", "李敬之", "衡川研究院信息研究所", "研究员", ["科学计量", "学术出版", "图表规范", "信息可视化"]),
    ("rev_zhao", "reviewer", "赵启铭", "北辰大学计算机学院", "副教授", ["人机交互", "可视化评估", "用户实验"]),
    ("rev_sun", "reviewer", "孙岚", "西江财经大学统计学院", "教授", ["统计图形", "数据可视化", "统计方法"]),
    ("rev_he", "reviewer", "何静姝", "墨川出版社数字出版部", "编审", ["期刊编辑", "图表规范", "科技出版"]),
]

PAPER_TITLE = "科研论文中图表的证据功能与可读性评估——基于120篇信息可视化论文的混合研究"
PAPER_DIRECTION = "信息可视化与学术传播"

ABSTRACT = (
    "图表是科研论证中承载证据的核心载体，但既有研究多关注图表的美学形式，"
    "对其在证据采信过程中的功能分工与可读性边界缺乏系统刻画。本研究以120篇"
    "信息可视化领域论文为样本，构建“概念框架—数据流程”双层分析框架，"
    "结合内容分析与18名读者的理解绩效实验，考察图表类型、视觉编码与标注完备度"
    "对证据理解的影响。结果表明：概念框架图与数据流程图承担不同论证职能，"
    "保留二者对照有助于读者建立完整证据链；标注缺失会显著降低数据型图表的"
    "理解正确率。研究为期刊匿名审稿与图表规范提供了可操作的核查清单。"
)

# 干净的匿名正文（不含任何账号表中的实名/机构/邮箱/电话）
CLEAN_CONTENT = """# 科研论文中图表的证据功能与可读性评估

## 摘要
""" + ABSTRACT + """

**关键词**：科研图表；证据功能；可读性；信息可视化；匿名评审

## 1 引言
图表在科研论文中不仅是数据的装饰，更是论证结构的一部分。读者在阅读一篇论文时，
往往先借助图表判断研究的证据强度，再回到正文核对推导。然而，许多投稿中的图表存在
功能定位不清、标注不全、同类图形重复表达等问题，导致审稿人与读者对同一图表产生
不同理解。本文聚焦三个问题：（1）科研图表在证据链条中承担哪些可区分的功能；
（2）图表的类型、编码与标注如何影响可读性；（3）期刊编务流程中能否形成可核查的
图表审查要点。

## 2 研究背景
图表研究大体沿两条路径展开：一条来自信息可视化，关注视觉编码与认知负荷；另一条来自
科学计量与学术出版，关注图表在论文传播中的引用与理解。前者提供了图形感知的实验基础，
后者强调图表作为学术证据的制度属性。近年来，开放数据与可复现研究的兴起，使数据流程类
图表需要同时面向人类读者与方法复核者，图表的“可复现说明”功能显著增强。

## 3 研究框架与方法
### 3.1 概念框架：图1
本研究提出图表证据功能的概念框架，如**图1**所示。框架将图表区分为三类证据功能：
`机制表达`（刻画变量关系与理论模型）、`数据呈现`（展示观测结果与统计分布）、
`流程说明`（描述数据处理与实验程序）。三类功能对应不同的读者任务：机制表达要求读者
完成关系推理，数据呈现要求完成数值读取与比较，流程说明要求完成步骤重建。
图1将“研究问题—图表特征—读者理解绩效—证据采信”组织为一条可检验的链路，
其中图表特征包括类型、视觉编码、标注完备度与图文交叉引用密度。

### 3.2 数据流程：图2
实证部分的数据处理与标注流程如**图2**所示：样本采集→字段清洗→视觉编码→渲染导出
→双人独立标注→一致性检验→分歧仲裁。样本为2023年1月至2025年6月期间发表于
四个信息可视化与科学传播相关期刊的120篇研究论文，每篇抽取全部正文图表，
共得到图表486幅。两名经过培训的标注者依据统一码表对图表功能类型与标注完备度
独立编码；理解绩效实验招募18名具有研究生阅读经验的被试，在控制阅读时间的条件下
完成图表理解任务。

### 3.3 图表清单与编码
**表1**报告样本论文的图表类型分布。我们将图表分为概念框架图、数据流程图、
统计图形（折线/柱状/散点等）、表格与其他五类。标注完备度从标题、坐标轴/图例、
单位、数据来源、注释五个维度评分（0–5）。

## 4 结果与分析
### 4.1 图表类型与标注质量
如表1所示，统计图形占比最高（41.7%），概念框架图与数据流程图合计占23.5%，
说明样本中“机制—流程”类图表已成为论证的常见载体。双人标注的总体一致性为
Kappa=0.78（p<0.001），达到良好水平；标注完备度平均分为3.4/5，
其中“数据来源”与“注释”两项缺失最多。

### 4.2 理解绩效
实验结果显示，标注完备度与理解正确率显著正相关（r=0.62）。对数据型图表，
缺少单位或数据来源的图表平均理解正确率比完备图表低17.3个百分点；
概念框架图若缺少节点定义，读者对变量关系的判断错误率上升约一倍。
值得注意的是，当一篇论文同时包含分工明确的概念框架图与数据流程图时，
被试对“方法可复现性”的评分最高，提示两类图的对照具有互补价值。

### 4.3 分歧与处理
在编码分歧中，约60%集中于“概念框架图”与“数据流程图”的边界判定：
部分作者把流程箭头同时用于理论模型与操作程序，导致同一幅图承载两种功能。
这一发现支持在写作与评审中明确每幅图的单一主功能，并在正文给出交叉引用。

## 5 讨论
本研究的局限在于样本集中于信息可视化领域，且实验被试规模有限。但结论对期刊
图表审查具有直接启示：编辑与审稿人可依据“功能定位—标注完备—图文一致—
重复表达”四个要点核查图表；对于功能不同的图表，不应仅因视觉相似而要求合并，
而应判断其论证职能是否重复。后续研究可扩大期刊范围，并引入眼动与修订前后对照实验。

## 6 结论
图表的可读性不是单纯的排版问题，而是证据功能能否被读者准确重建的问题。
概念框架图与数据流程图分别服务于理论推理与方法复核，保留二者的清晰对照
有助于提升论文证据链的完整性。本文形成的图表核查清单可作为匿名评审与
编辑审看的辅助工具，但不替代审稿人的专业判断与主编的最终决定。

## 参考文献（虚构示例）
[1] （虚构）Chen L, et al. Visual encoding and evidence comprehension. J Vis Lang, 2021.
[2] （虚构）Marsh A, et al. Figures as argument in scientific papers. Scientometrics, 2022.
[3] （虚构）王/李等. 学术论文图表规范的读者研究. 图情学报, 2023.
[4] （虚构）Harris R, et al. Annotation completeness in data graphics. IEEE TVCG, 2023.
[5] （虚构）赵家等. 可视化论文图表类型普查. 中国图像图形学报, 2024.
"""

# 投稿初始稿中故意残留的身份信息（匿名检查应检出；作者在“匿名补正”中删除）
LEAKY_TAIL = """
## 作者信息（投稿系统残留，正式匿名稿必须删除）
通讯作者：林知远，星辰大学计算机学院，副教授；
联系邮箱：linzy@star.edu.cn；手机：13800138000。
基金项目：某部人文社科规划项目（编号 26SKY001），感谢星辰大学可视化实验室全体成员在数据采集中的帮助。
作者简介：林知远，研究方向为信息可视化与学术传播，曾在临澜大学做访问学者。
"""

FIGURES = [
    {
        "id": "fig1", "kind": "figure", "label": "图1",
        "title": "科研图表证据功能与可读性评估概念框架",
        "caption": "图1 概念框架：研究问题→图表特征（类型/编码/标注/交叉引用）→读者理解绩效→证据采信。",
        "description": "方形框架图，上层为三类证据功能（机制表达/数据呈现/流程说明），下层为理解绩效指标。",
    },
    {
        "id": "fig2", "kind": "figure", "label": "图2",
        "title": "图表数据处理与标注流程",
        "caption": "图2 数据流程：样本采集→字段清洗→视觉编码→渲染导出→双人标注→一致性检验→分歧仲裁。",
        "description": "横向七步流程图，末步反馈至标注码表修订。",
    },
    {
        "id": "tab1", "kind": "table", "label": "表1",
        "title": "样本论文图表类型分布（n=120，图表总数486）",
        "caption": "表1 样本论文中五类图表的数量与占比；抽样时间范围 2023-01 至 2025-06。",
        "rows": [
            ["图表类型", "数量（幅）", "占比"],
            ["概念框架图", "58", "11.9%"],
            ["数据流程图", "56", "11.5%"],
            ["统计图形", "203", "41.7%"],
            ["表格", "121", "24.9%"],
            ["其他", "48", "9.9%"],
            ["合计", "486", "100%"],
        ],
    },
]

# 作者正式返修后的 V2 正文：保留两图并补充交叉引用、分类型一致性、表注与新表2、新参考文献
V2_CONTENT = CLEAN_CONTENT.replace(
    "图1将“研究问题—图表特征—读者理解绩效—证据采信”组织为一条可检验的链路，\n其中图表特征包括类型、视觉编码、标注完备度与图文交叉引用密度。",
    "图1将“研究问题—图表特征—读者理解绩效—证据采信”组织为一条可检验的链路，\n其中图表特征包括类型、视觉编码、标注完备度与图文交叉引用密度。"
    "需要特别说明：图1刻画理论层面的证据采信机制，图2刻画实证层面的操作流程，"
    "二者处于不同抽象层级，构成“概念框架—数据流程”的对照关系，分工明确，"
    "因此返修稿保留两幅图而不做合并。",
).replace(
    "样本为2023年1月至2025年6月期间发表于",
    "如图2所示，流程输出回映图1中的“图表特征”节点，形成理论框架与操作程序的闭环。\n样本为2023年1月至2025年6月期间发表于",
).replace(
    "双人标注的总体一致性为\nKappa=0.78（p<0.001），达到良好水平；标注完备度平均分为3.4/5，\n其中“数据来源”与“注释”两项缺失最多。",
    "双人标注的总体一致性为\nKappa=0.78（p<0.001），达到良好水平；分图表类型看，概念框架图 Kappa=0.82、\n数据流程图 Kappa=0.80、统计图形 Kappa=0.74、表格 Kappa=0.85；\n分歧一律由第三名资深标注者依据码表仲裁并记录仲裁理由。"
    "标注完备度平均分为3.4/5，其中“数据来源”与“注释”两项缺失最多。",
).replace(
    "实验结果显示，标注完备度与理解正确率显著正相关（r=0.62）。",
    "实验结果显示，标注完备度与理解正确率显著正相关（r=0.62）。"
    "按图表类型汇总的理解绩效见**表2**：概念框架图平均正确率71.2%、反应时42.6秒；"
    "数据流程图68.5%、47.1秒；统计图形82.3%、31.4秒；表格85.0%、28.9秒。",
).replace(
    "[5] （虚构）赵家等. 可视化论文图表类型普查. 中国图像图形学报, 2024.",
    "[5] （虚构）赵家等. 可视化论文图表类型普查. 中国图像图形学报, 2024.\n"
    "[13] （虚构）Wu B, et al. Per-figure inter-rater agreement in coding studies. Behav Res Methods, 2024.\n"
    "[14] （虚构）Sun L. Statistical graphics annotation standards. J Stat Educ, 2023.\n"
    "[15] （虚构）He J. Journal figure checklists for anonymous review. 编辑学报, 2025.",
)

FIGURES_V2 = [
    {**f} for f in FIGURES
]
FIGURES_V2[0]["caption"] = (
    "图1 概念框架（保留）：理论层面的证据采信机制；与图2为“概念框架—数据流程”对照，不合并。"
)
FIGURES_V2[1]["caption"] = (
    "图2 数据流程（保留）：实证操作程序；与图1交叉引用，流程输出回映图1“图表特征”节点。"
)
FIGURES_V2[2]["caption"] = "表1 样本论文图表类型分布（n=120，图表总数486）；抽样时间范围 2023-01 至 2025-06。"
FIGURES_V2.append({
    "id": "tab2", "kind": "table", "label": "表2",
    "title": "分图表类型的理解绩效与标注一致性（返修新增）",
    "caption": "表2 四类图表的平均理解正确率、平均反应时与双人标注 Kappa（n=18 名被试）。",
    "rows": [
        ["图表类型", "理解正确率", "平均反应时(秒)", "标注 Kappa"],
        ["概念框架图", "71.2%", "42.6", "0.82"],
        ["数据流程图", "68.5%", "47.1", "0.80"],
        ["统计图形", "82.3%", "31.4", "0.74"],
        ["表格", "85.0%", "28.9", "0.85"],
    ],
})


def seed_all(db: Session, reset: bool = False) -> dict:
    if reset:
        Base.metadata.drop_all(get_engine())
        init_db()
        db = SessionLocal()

    if db.query(User).filter(User.username == "linzy").first() is not None:
        db.close() if reset else None
        return {"skipped": True}

    now = SIM_BASE_ISO
    users: dict[str, User] = {}
    for username, role, name, institution, title, expertise in ACCOUNTS:
        u = User(
            username=username, password_hash=hash_password(DEMO_PASSWORD),
            role=role, display_name=name, institution=institution, title=title,
            expertise=json.dumps(expertise, ensure_ascii=False), is_active=True, created_at=now,
        )
        db.add(u)
        users[username] = u
    db.flush()

    author = users["linzy"]
    editor = users["editor_chen"]
    chief = users["chief_zhou"]

    m = Manuscript(
        code="J2026-001", title=PAPER_TITLE, direction=PAPER_DIRECTION, abstract=ABSTRACT,
        author_id=author.id, author_real_name=author.display_name,
        author_institution=author.institution, corresponding_email="linzy@example.edu.cn",
        status="submitted", responsible_editor_id=editor.id,
        current_content=CLEAN_CONTENT + "\n\n" + LEAKY_TAIL,
        figures_json=json.dumps(FIGURES, ensure_ascii=False),
        created_at=now, updated_at=now,
    )
    db.add(m)
    db.flush()

    db.add(EditorAssignmentLog(
        manuscript_id=m.id, editor_id=editor.id, action="assigned",
        actor_id=chief.id, note="主编分派陈砚秋为该稿责任编辑", at=now,
    ))
    # 作者申报回避表：孙岚、何静姝命中（另有条目仅登记姓名机构的情形也可匹配）
    db.add(RecusalEntry(
        manuscript_id=m.id, reviewer_id=users["rev_sun"].id, name="孙岚",
        institution="西江财经大学统计学院",
        reason="与通讯作者同属一个在研基金项目组成员，存在利益关联，作者申报回避。",
    ))
    db.add(RecusalEntry(
        manuscript_id=m.id, reviewer_id=users["rev_he"].id, name="何静姝",
        institution="墨川出版社数字出版部",
        reason="曾与通讯作者合作编写教材并共同署名，作者申报回避。",
    ))

    db.add(TimelineEvent(
        at=now, day_index=1, type="seed", title="虚构样例数据初始化",
        detail="9 个本地账号、1 份含匿名残留的投稿 J2026-001、正文与图表清单、作者回避表已就绪。",
        actor_name="系统", manuscript_id=m.id,
    ))
    db.add(TimelineEvent(
        at=now, day_index=1, type="submit", title="作者投稿 J2026-001",
        detail=f"通讯作者 {author.display_name}（{author.institution}）提交匿名正文与 {len(FIGURES)} 项图表清单。",
        actor_id=author.id, actor_name=author.display_name, role="author", manuscript_id=m.id,
    ))

    # 署名基线：投稿时已批准的正式作者名单（只增不改的 AuthorApproval 快照）。
    # 样例为 A/B 共同署名稿（林知远 primary 通讯、沈澜共同通讯），便于演练“新增C/机构更正”。
    from app.models import AuthorApproval
    baseline_authors = [
        {"person_key": "p:林知远", "name": "林知远", "affiliation": "星辰大学计算机学院",
         "role": "corresponding", "contribution": "研究设计、数据分析与论文撰写（通讯作者）",
         "user_id": author.id, "from_request": None},
        {"person_key": "p:沈澜", "name": "沈澜", "affiliation": "云岭大学信息管理学院",
         "role": "corresponding", "contribution": "研究框架、实验设计与图表编码（共同通讯作者）",
         "user_id": users["shenlan"].id, "from_request": None},
    ]
    db.add(AuthorApproval(
        manuscript_id=m.id, package_id=None,
        authors_json=json.dumps(baseline_authors, ensure_ascii=False),
        corresponding_user_id=author.id, status="active", approved_by_id=chief.id, approved_at=now,
    ))
    db.commit()
    info = {"skipped": False, "manuscript_id": m.id, "accounts": [a[0] for a in ACCOUNTS],
            "password": DEMO_PASSWORD}
    if reset:
        db.close()
    return info


def reset_demo() -> dict:
    init_db()
    db = SessionLocal()
    try:
        return seed_all(db, reset=True)
    finally:
        db.close()


def main():
    reset = "--reset" in sys.argv
    init_db()
    db = SessionLocal()
    try:
        info = seed_all(db, reset=reset)
    finally:
        db.close()
    print(json.dumps(info, ensure_ascii=False, indent=2))
    print("\n测试账号（口令均为 %s）：" % DEMO_PASSWORD)
    for username, role, name, institution, _title, _exp in ACCOUNTS:
        print(f"  {username:<12} [{role:<8}] {name} / {institution}")


if __name__ == "__main__":
    main()
