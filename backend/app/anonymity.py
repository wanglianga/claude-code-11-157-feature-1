"""匿名材料身份夹带扫描（服务端强制，不靠前端隐藏）。

扫描已知虚构账号的实名/机构/邮箱、电话、常见身份残留标记。
返回命中片段；责任编辑据此决定通过或退回匿名补正。
"""
import json
import re
from dataclasses import dataclass

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
# 常见身份残留栏目
IDENTITY_MARKERS = [
    "作者简介", "作者信息", "通讯作者：", "通信作者：", "基金项目", "致谢", "Acknowledg",
    "投稿系统残留", "单位：", "邮政编码",
]


@dataclass
class Finding:
    kind: str
    match: str
    snippet: str

    def to_dict(self) -> dict:
        return {"kind": self.kind, "match": self.match, "snippet": self.snippet}


def _snippet(text: str, start: int, end: int, width: int = 24) -> str:
    a = max(0, start - width)
    b = min(len(text), end + width)
    return text[a:b].replace("\n", " ").strip()


def collect_identity_tokens(users) -> list[str]:
    """从账号表收集不得出现在匿名稿中的身份词（实名、机构、用户名、邮箱前缀等）。"""
    tokens: set[str] = set()
    for u in users:
        if u.display_name and len(u.display_name) >= 2:
            tokens.add(u.display_name)
        if u.institution:
            for part in re.split(r"[，,、\s]+", u.institution):
                if len(part) >= 3:
                    tokens.add(part)
        # 虚构邮箱形如 linzy@example.edu.cn —— 用用户名作为线索
        if u.username and len(u.username) >= 3:
            tokens.add(u.username)
    return sorted(tokens, key=len, reverse=True)


def scan_text(content: str, tokens: list[str]) -> list[Finding]:
    findings: list[Finding] = []
    for m in EMAIL_RE.finditer(content):
        findings.append(Finding("email", m.group(0), _snippet(content, m.start(), m.end())))
    for m in PHONE_RE.finditer(content):
        findings.append(Finding("phone", m.group(0), _snippet(content, m.start(), m.end())))
    for tok in tokens:
        start = content.find(tok)
        while start != -1:
            findings.append(Finding("identity_token", tok, _snippet(content, start, start + len(tok))))
            start = content.find(tok, start + len(tok))
    for marker in IDENTITY_MARKERS:
        start = content.find(marker)
        if start != -1:
            findings.append(Finding("identity_section", marker, _snippet(content, start, start + len(marker), 36)))
    # 去重（同一片段可能被多个规则命中）
    seen: set[tuple] = set()
    uniq: list[Finding] = []
    for f in findings:
        key = (f.kind, f.match, f.snippet[:40])
        if key not in seen:
            seen.add(key)
            uniq.append(f)
    return uniq


def scan_manuscript(db, manuscript) -> list[Finding]:
    from app.models import User
    users = db.query(User).all()
    tokens = collect_identity_tokens(users)
    findings = scan_text(manuscript.current_content or "", tokens)
    try:
        figures = json.loads(manuscript.figures_json or "[]")
    except json.JSONDecodeError:
        figures = []
    for fig in figures:
        blob = f"{fig.get('label','')} {fig.get('title','')} {fig.get('caption','')}"
        for f in scan_text(blob, tokens):
            f.snippet = f"图表 {fig.get('label','')}：{f.snippet}"
            findings.append(f)
    return findings


def has_identity_leak(db, manuscript) -> bool:
    return bool(scan_manuscript(db, manuscript))
