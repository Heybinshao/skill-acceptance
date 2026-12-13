#!/usr/bin/env python3
"""skill_gate.py — 统一 Skill 静态硬门、全库巡检与台账引擎（纯 Python 3.9+ 标准库）。

子命令:
  check      单 skill 静态检查（S1–S7；加 --deep 追加 S8 跨文件判据候选）
  scan-all   全库巡检（description 预算、死 triggers、同名遮蔽、孤儿目录）
  ledger     台账工具（check 只读漂移体检 / normalize 口径归一 / update 原子更新）

用法:
  python3 skill_gate.py check <skill_dir> [--deep] [--strict] [--json]
      [--skills-root PATH] [--extra-root PATH [PATH ...]]
      [--desc-limit N] [--max-hits N] [--window-hours N]
      [--budget-warn N] [--budget-hard N]
  python3 skill_gate.py scan-all [skills_root] [--extra-root PATH [PATH ...]]
      [--desc-limit N] [--json]
  python3 skill_gate.py ledger check [ledger.json] [skills_root]
      [--threshold PCT] [--all] [--yellow-lamp N]
  python3 skill_gate.py ledger normalize [ledger.json] [skills_root]
  python3 skill_gate.py ledger update --name NAME --status STATUS --version VER
      --scope SCOPE --coverage COV --issues N --fixed N --note TEXT
      [--executor EXEC] [--skill-dir DIR] [--ledger PATH] [--skills-root PATH]

统一退出码:
  0 = 通过 / 干净
  1 = 检出阻断级问题或台账漂移 / 结论翻转（--strict 下含 S1/S5/S6/S7 告警）
  2 = 用法错误、路径/环境不可用或台账存在未核对条目
  3 = 未预期脚本内部异常
"""
from __future__ import annotations

import argparse
import ast
import datetime
import glob
import hashlib
import json
import os
import re
import shlex
import shutil
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

# =============================================================================
# 常量与共享正则（全引擎唯一事实源，杜绝跨脚本口径打架）
# =============================================================================

EXTERNAL_REF_RE = re.compile(r"skill://([a-z0-9_-]+)/references/([\w.-]+\.md)")
# 字符类必须用 \w 覆盖中文名 reference；排除尖括号占位符（如 references/<x>.md）
CITED_RE = re.compile(r"(?<![<\w])references/([\w.\-]+\.md)")
# Markdown 链接提取（检查 references/*.md 内部相对链接）
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)\)")
# 2c 散文指路语
TOC_STRONG_RE = re.compile(
    r"见第|见 *Step|第 *[0-9]+ *(条|项|步|点)|上文|上节|前文|先见"
    r"|section above|见下方|见前|对应条目[：:]"
)
TOC_WEAK_RE = re.compile(r"[①②③④⑤⑥⑦⑧⑨⑩]")
# 永久规则里禁止写死行号引用（示例/报告除外）
LINE_ANCHOR_RE = re.compile(r"(?:SKILL\.md|references/[\w.\-]+\.md):\d+")
# 本机私有绝对路径检测
PRIVATE_PATH_RE = re.compile(r"(?:/Users/[A-Za-z0-9._-]+/|/home/[A-Za-z0-9._-]+/|C:\\\\Users\\\\[A-Za-z0-9._-]+\\\\)")
# 合法 skill name 正则（与 Agent Skills / skill_manage 契约一致）
VALID_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
# 孤儿目录判定 marker
MARKER_DIRS = ("references", "scripts", "templates", "assets")
SKIP_DIR_PARTS = {".archive", ".curator_backups", ".git", "__pycache__", ".locks", ".hub"}
LEDGER_SKIP_KEYS = {"_meta", "_changelog"}
DEFAULT_YELLOW_LAMP = 20000
DEFAULT_BUDGET_WARN = 8000
DEFAULT_BUDGET_HARD = 12000

OVERLAP_STOP = {
    "hermes", "config", "yaml", "json", "bash", "python", "python3", "read_file",
    "write_file", "search_files", "skill", "skills", "references", "https", "http",
    "com", "the", "and", "or", "true", "false", "none", "md", "py", "sh", "txt",
    "github", "owner", "repo", "name", "version", "description", "memory", "user",
    "skill_dir", "skill_gate.py",
}
LURE_PATTERNS = {
    "范围/义务": r"必须|唯一|一律|禁止|不得|所有|每条|凡",
    "外部权威": r"源码|第 *[0-9]+ *行|官方|\.py:[0-9]+",
    "能力/行为": r"支持|会自动|会报|退出码|可传|接受",
}


# =============================================================================
# 通用工具函数
# =============================================================================

def read_utf8(path: str | Path) -> str:
    with open(path, "rb") as f:
        return f.read().decode("utf-8", errors="replace")


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_hermes_skills_cfg(config_path: str | None = None) -> tuple[list[str], int]:
    """读取 ~/.hermes/config.yaml 的 skills.external_dirs 与 skills.index_desc_limit。"""
    cfg = config_path or os.path.expanduser("~/.hermes/config.yaml")
    ext_dirs: list[str] = []
    desc_limit = 60
    if not os.path.isfile(cfg):
        return ext_dirs, desc_limit
    try:
        import yaml  # type: ignore
        with open(cfg, encoding="utf-8", errors="replace") as f:
            data = yaml.safe_load(f) or {}
        sk = data.get("skills") if isinstance(data, dict) else None
        if isinstance(sk, dict):
            raw = sk.get("external_dirs") or []
            if isinstance(raw, list):
                ext_dirs = [os.path.abspath(os.path.expanduser(str(x))) for x in raw if x]
            lim = sk.get("index_desc_limit")
            if isinstance(lim, int) and not isinstance(lim, bool):
                desc_limit = max(60, min(lim, 1024))
    except Exception:
        in_skills = in_ext = False
        with open(cfg, encoding="utf-8", errors="replace") as f:
            for line in f:
                if re.match(r"^skills:\s*$", line):
                    in_skills, in_ext = True, False
                elif in_skills and re.match(r"^\S", line):
                    in_skills = in_ext = False
                elif in_skills and re.match(r"^\s+external_dirs:\s*$", line):
                    in_ext = True
                elif in_skills and re.match(r"^\s+index_desc_limit:\s*(\d+)\s*$", line):
                    m = re.match(r"^\s+index_desc_limit:\s*(\d+)\s*$", line)
                    if m:
                        desc_limit = max(60, min(int(m.group(1)), 1024))
                    in_ext = False
                elif in_ext and re.match(r"^\s*-\s+(.+)$", line):
                    m = re.match(r"^\s*-\s+(.+)$", line)
                    if m:
                        ext_dirs.append(
                            os.path.abspath(os.path.expanduser(m.group(1).strip().strip('"\'')))
                        )
                elif in_ext and re.match(r"^\s+\w", line):
                    in_ext = False
    return [d for d in ext_dirs if os.path.isdir(d)], desc_limit


def skills_root_for(skill_dir: str) -> str | None:
    """向上查找名为 skills 的祖先目录；若无（独立克隆目录），返回 None 而不静默回退到本机库。"""
    p = os.path.abspath(skill_dir)
    while p != os.path.dirname(p):
        if os.path.basename(p) == "skills":
            return p
        p = os.path.dirname(p)
    return None


def is_under_dir(path: str, parent: str) -> bool:
    """判断 path 是否严格位于 parent 目录之下（符号链接/相对路径均按 abspath 归一）。"""
    ap = os.path.abspath(path)
    ab = os.path.abspath(parent)
    try:
        return ap != ab and os.path.commonpath([ap, ab]) == ab
    except ValueError:
        return False


def resolve_roots(
    skills_root: str | None,
    extra_roots: list[str] | None = None,
    skill_dir: str | None = None,
    include_profiles: bool = False,
) -> tuple[list[str], bool]:
    """返回 (搜索根列表, 是否独立目录模式)。
    当未显式传 --skills-root 且被测目录无 skills 祖先、也不在 config.yaml 的 skills.external_dirs 下时，
    视为独立目录，不静默扫 ~/.hermes/skills。
    """
    standalone = False
    primary: str | None = None
    default_home = os.path.abspath(os.path.expanduser("~/.hermes/skills"))
    if skills_root:
        primary = os.path.abspath(os.path.expanduser(skills_root))
    elif skill_dir:
        inferred = skills_root_for(skill_dir)
        if inferred is not None:
            primary = inferred
        else:
            ext_cfg, _ = load_hermes_skills_cfg()
            matched_ext = next((d for d in ext_cfg if is_under_dir(skill_dir, d)), None)
            if matched_ext is not None:
                primary = default_home if os.path.isdir(default_home) else matched_ext
            else:
                standalone = True
    else:
        primary = default_home

    roots: list[str] = []
    if primary and os.path.isdir(primary):
        roots.append(primary)
    cands: list[str] = []
    if extra_roots is not None:
        cands.extend(os.path.abspath(os.path.expanduser(r)) for r in extra_roots)
    elif primary == default_home:
        ext, _ = load_hermes_skills_cfg()
        cands.extend(ext)
        if include_profiles:
            profiles = Path.home() / ".hermes" / "profiles"
            if profiles.is_dir():
                cands.extend(str(p / "skills") for p in sorted(profiles.iterdir()) if (p / "skills").is_dir())
    for c in cands:
        if os.path.isdir(c) and c not in roots:
            roots.append(c)
    return roots, standalone


def is_ignored_path(path_str: str) -> bool:
    parts = set(Path(path_str).parts)
    return bool(parts & SKIP_DIR_PARTS)


def parse_frontmatter(text: str) -> dict[str, Any]:
    out: dict[str, Any] = {"has_frontmatter": False, "triggers": False}
    stripped = text.lstrip()
    if not stripped.startswith("---"):
        return out
    end = stripped.find("\n---", 3)
    if end == -1:
        return out
    out["has_frontmatter"] = True
    body = stripped[3:end]
    for key in ("name", "version", "description", "license"):
        m = re.search(rf"^{key}:\s*(.+)$", body, re.M)
        if m:
            out[key] = m.group(1).strip().strip('"').strip("'")
    if re.search(r"^\s*triggers:\s*(.*)$", body, re.M):
        out["triggers"] = True
    return out


def strip_fenced_blocks(text: str) -> list[tuple[int, str]]:
    """返回非代码块内的 (行号, 行文本)，按 strip 口径识别围栏。
    若存在未闭合围栏，末尾未闭合段仍按正文扫描，避免未闭合块吞掉后续重复标题或断链。
    """
    lines = text.splitlines()
    fence_indices = [i for i, line in enumerate(lines) if line.lstrip().startswith("```")]
    # 只成对配对的围栏才视为代码块区间；落单的最后一个围栏不吞掉文件后半段
    paired_ranges: list[tuple[int, int]] = []
    for i in range(0, len(fence_indices) - 1, 2):
        paired_ranges.append((fence_indices[i], fence_indices[i + 1]))

    def in_paired(idx0: int) -> bool:
        return any(a <= idx0 <= b for a, b in paired_ranges)

    return [(idx0 + 1, line) for idx0, line in enumerate(lines) if not in_paired(idx0)]


def count_fences_strip(text: str) -> int:
    return sum(1 for line in text.splitlines() if line.lstrip().startswith("```"))


def recent_writes(hours: float = 6, limit: int = 8, ledger: str | None = None) -> list[dict[str, Any]]:
    ledger = ledger or os.path.join(os.path.expanduser("~/.hermes/skills"), ".curator_ledger.jsonl")
    out: list[dict[str, Any]] = []
    cutoff = time.time() - hours * 3600
    if not os.path.isfile(ledger):
        return out
    with open(ledger, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
                t = datetime.datetime.strptime(d.get("ts", "")[:19], "%Y-%m-%dT%H:%M:%S")
            except Exception:
                continue
            unix = t.replace(tzinfo=datetime.timezone.utc).timestamp()
            if unix < cutoff:
                continue
            ev = d.get("evidence") or {}
            out.append({
                "ts": datetime.datetime.fromtimestamp(unix).strftime("%m-%d %H:%M:%S"),
                "actor": d.get("actor"),
                "action": d.get("action"),
                "skill": d.get("skill"),
                "session_tail": (ev.get("session_id") or "")[-9:],
                "file": ev.get("file_path") or "",
            })
    return out[-limit:]


def default_ledger_path() -> Path:
    env_p = os.environ.get("SKILL_ACCEPTANCE_LEDGER")
    if env_p:
        return Path(env_p).expanduser()
    local_cfg = Path.home() / ".hermes" / "skill-acceptance.local.json"
    if local_cfg.is_file():
        try:
            data = json.loads(local_cfg.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("ledger_path"):
                return Path(str(data["ledger_path"])).expanduser()
        except Exception:
            pass
    return Path.home() / "workspace" / "skill-acceptance" / "ledger.json"


# =============================================================================
# S1–S8 单 Skill 静态检查
# =============================================================================

def check_refs_relative_links(skill_dir: str, ref_files: list[str]) -> list[dict[str, Any]]:
    """S3: 检查 references/*.md 内部的相对 Markdown 链接是否真实存在（从所在文件目录解析）。
    自动剥除行内反引号代码片段（如 `[名](url)` 示例），避免教学字面误报。
    """
    broken: list[dict[str, Any]] = []
    refs_dir = os.path.join(skill_dir, "references")
    for fname in [None, *sorted(ref_files)]:
        fpath = os.path.join(refs_dir, fname) if fname else os.path.join(skill_dir, "SKILL.md")
        text = read_utf8(fpath)
        for lineno, line in strip_fenced_blocks(text):
            cleaned_line = re.sub(r"`[^`]*`", "", line)
            for m in MD_LINK_RE.finditer(cleaned_line):
                raw_target = m.group(1).strip()
                if not raw_target or raw_target.startswith(("#", "http://", "https://", "mailto:", "file://")):
                    continue
                if "<" in raw_target or ">" in raw_target:
                    continue
                target_no_anchor = raw_target.split("#", 1)[0].split("?", 1)[0]
                if not target_no_anchor or target_no_anchor.lower() in {"url", "link", "path"}:
                    continue
                if EXTERNAL_REF_RE.fullmatch(target_no_anchor):
                    continue
                # 仅校验明确的文件/目录相对链接（带扩展名或含 /）
                if "." not in os.path.basename(target_no_anchor) and "/" not in target_no_anchor:
                    continue
                resolved = os.path.normpath(os.path.join(os.path.dirname(fpath), target_no_anchor))
                if not os.path.exists(resolved):
                    broken.append({
                        "file": os.path.relpath(fpath, skill_dir),
                        "line": lineno,
                        "target": raw_target,
                        "resolved": os.path.relpath(resolved, skill_dir),
                    })
    return broken


def extract_argparse_flags(py_path: str) -> tuple[set[str], str]:
    """通过 AST 提取脚本中所有 add_argument('--xxx') 长参数以及模块 docstring。"""
    src = read_utf8(py_path)
    flags: set[str] = set()
    doc = ""
    try:
        tree = ast.parse(src)
        doc = ast.get_docstring(tree) or ""
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                fn = node.func
                attr = fn.attr if isinstance(fn, ast.Attribute) else (fn.id if isinstance(fn, ast.Name) else "")
                if attr == "add_argument":
                    for arg in node.args:
                        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                            if arg.value.startswith("--"):
                                flags.add(arg.value)
    except SyntaxError:
        for m in re.finditer(r'add_argument\([^)]*["\'](--[a-zA-Z0-9_-]+)["\']', src):
            flags.add(m.group(1))
    return flags, doc


def documented_flags(text: str, filename: str) -> set[str]:
    """Only attribute explicit Python command examples; stop at shell boundaries."""
    flags = set()
    for line in re.sub(r"\\\r?\n", " ", text).splitlines():
        for fragment in line.split('`'):
            for command in re.split(r'[;&|]', fragment):
                try:
                    words = shlex.split(command, comments=True)
                except ValueError:
                    continue
                for i, word in enumerate(words):
                    if not re.fullmatch(r'(?:.*/)?python(?:3(?:\.\d+)?)?', word):
                        continue
                    rest = words[i+1:]
                    while rest and rest[0] in ('-B', '-u', '-I', '-O'):
                        rest = rest[1:]
                    if not rest or rest[0] not in (filename, './'+filename, 'scripts/'+filename,
                                                   './scripts/'+filename, '<本skill目录>/scripts/'+filename):
                        continue
                    for arg in rest[1:]:
                        if arg == '--':
                            break
                        flag = arg.partition('=')[0]
                        if re.fullmatch(r'--[\w-]+', flag):
                            flags.add(flag)
    return flags


def check_scripts_contract(skill_dir: str, all_md_text: str) -> list[dict[str, Any]]:
    """S5: 检查 scripts/*.py（排除 selftest.py）的 argparse flag 与 docstring/Markdown 文档的双向一致性。"""
    scripts_dir = os.path.join(skill_dir, "scripts")
    if not os.path.isdir(scripts_dir):
        return []
    findings: list[dict[str, Any]] = []
    for fname in sorted(os.listdir(scripts_dir)):
        if not fname.endswith(".py") or fname.startswith("_") or fname == "selftest.py":
            continue
        py_path = os.path.join(scripts_dir, fname)
        code_flags, doc = extract_argparse_flags(py_path)
        if not code_flags and "argparse" not in read_utf8(py_path):
            continue
        doc_flags = set(re.findall(r"--[a-zA-Z0-9][a-zA-Z0-9_-]*", doc))
        md_flags = set(re.findall(r"--[a-zA-Z0-9][a-zA-Z0-9_-]*", all_md_text))
        missing_in_docstring = sorted(code_flags - doc_flags)
        missing_in_md = sorted(code_flags - md_flags)
        extra_in_docstring = sorted(f for f in (doc_flags - code_flags) if f != "--help")
        extra_in_md = sorted(documented_flags(all_md_text, fname) - code_flags - {'--help'})
        if missing_in_docstring or missing_in_md or extra_in_docstring or extra_in_md:
            findings.append({
                "script": f"scripts/{fname}",
                "code_flags": sorted(code_flags),
                "missing_in_docstring": missing_in_docstring,
                "missing_in_md": missing_in_md,
                "extra_in_docstring": extra_in_docstring,
                "extra_in_md": extra_in_md,
            })
    return findings


def scan_overlap_candidates(skill_dir: str, md_files: dict[str, str]) -> list[dict[str, Any]]:
    """S8 (--deep): 跨文件高信噪比数值阈值/预算重复候选（聚焦易漂移的数值上限，过滤路由编号与小计数噪音）。"""
    if len(md_files) < 2:
        return []
    loc: dict[str, set[str]] = defaultdict(set)
    # 聚焦容易跨文件漂移的数值口径：千分位数字、百分比、KB，或 ≥5 的带单位上限/预算
    num_re = re.compile(r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?\s*(?:%|KB)|\b(\d+(?:\.\d+)?)\s*(?:字符|分钟|轮|小时))")
    for rel, text in md_files.items():
        tokens: set[str] = set()
        for m in num_re.finditer(text):
            raw = re.sub(r"\s+", "", m.group(1))
            if m.group(2) is not None:
                try:
                    if float(m.group(2)) < 5:
                        continue
                except ValueError:
                    pass
            tokens.add("NUM:" + raw)
        for tok in tokens:
            loc[tok].add(rel)
    pairs = [
        {"token": k, "files": sorted(v), "cross_main": "SKILL.md" in v and len(v) >= 2}
        for k, v in loc.items()
        if len(v) >= 2
    ]
    pairs.sort(key=lambda x: (0 if x["cross_main"] else 1, x["token"]))
    return pairs[:30]


def check_skill(
    skill_dir: str,
    skills_root: str | None,
    *,
    deep: bool = False,
    extra_roots: list[str] | None = None,
    desc_limit: int | None = None,
    max_hits: int = 25,
    window_hours: float = 6.0,
    budget_warn: int = DEFAULT_BUDGET_WARN,
    budget_hard: int = DEFAULT_BUDGET_HARD,
) -> dict[str, Any] | None:
    skill_dir = os.path.abspath(skill_dir)
    skill_md_path = os.path.join(skill_dir, "SKILL.md")
    if not os.path.isfile(skill_md_path):
        return None

    text = read_utf8(skill_md_path)
    meta = parse_frontmatter(text)
    _, cfg_desc_limit = load_hermes_skills_cfg()
    eff_desc_limit = desc_limit if desc_limit is not None else cfg_desc_limit
    roots, standalone_dir = resolve_roots(skills_root, extra_roots, skill_dir=skill_dir)

    # S2: 引用完整性（统一 \w 支持中文名）
    refs_dir = os.path.join(skill_dir, "references")
    actual_refs = sorted(
        f for f in os.listdir(refs_dir) if f.endswith(".md")
    ) if os.path.isdir(refs_dir) else []
    local_text = EXTERNAL_REF_RE.sub('', text)
    cited = sorted(set(CITED_RE.findall(local_text)))
    orphans = sorted(set(actual_refs) - set(cited))
    missing_real = sorted(set(cited) - set(actual_refs))
    cross_skill: list[dict[str, str]] = []
    for owner, fname in sorted(set(EXTERNAL_REF_RE.findall(text))):
        match = next((h for r in roots for h in glob.iglob(
            os.path.join(glob.escape(r), '**', owner, 'references', fname), recursive=True)
            if os.path.isfile(h) and not is_ignored_path(h)
            and (Path(h).parents[1] / 'SKILL.md').is_file()), None)
        if match:
            cross_skill.append({'file': fname, 'owner': owner})
        else:
            missing_real.append(f'skill://{owner}/references/{fname}')

    # S1: 命名规范 + 同名副本遮蔽（覆盖全部 roots，跳过 .archive/.curator_backups）
    dirname = os.path.basename(skill_dir.rstrip(os.sep))
    fm_name = meta.get("name") or ""
    missing_name = meta["has_frontmatter"] and not fm_name
    name_invalid = bool(fm_name) and not bool(VALID_NAME_RE.match(fm_name))
    name_mismatch = bool(fm_name) and fm_name != dirname
    name = fm_name or dirname
    dupes: list[str] = []
    for r in roots:
        for walk_root, dirs, files in os.walk(r):
            dirs[:] = [d for d in dirs if d not in SKIP_DIR_PARTS]
            if "SKILL.md" not in files:
                continue
            if os.path.abspath(walk_root) == skill_dir:
                continue
            cand = os.path.join(walk_root, "SKILL.md")
            if parse_frontmatter(read_utf8(cand)).get("name") == name and cand not in dupes:
                dupes.append(cand)

    # 读取全部 Markdown 文件
    md_files: dict[str, str] = {"SKILL.md": text}
    for rf in actual_refs:
        md_files[f"references/{rf}"] = read_utf8(os.path.join(refs_dir, rf))
    ref_chars = sum(len(v) for k, v in md_files.items() if k != "SKILL.md")

    # Anchor the local inputs, not unrelated changes elsewhere in the library.
    inputs = {key: sha256_file(Path(skill_dir) / key) for key in md_files}
    for script in sorted((Path(skill_dir) / 'scripts').rglob('*.py')):
        if script.is_file():
            inputs[script.relative_to(skill_dir).as_posix()] = sha256_file(script)
    tree_hash = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()

    # S3: references/ 内部相对链接
    broken_rel_links = check_refs_relative_links(skill_dir, actual_refs)

    # S4: 重复 H2、代码块配对（strip 口径，覆盖全部 md）、U+FFFD 编码
    h2_counts: dict[str, int] = defaultdict(int)
    for _, line in strip_fenced_blocks(text):
        m = re.match(r"^##\s+(.+)$", line)
        if m:
            h2_counts[m.group(1).strip()] += 1
    dup_h2 = {h: c for h, c in h2_counts.items() if c > 1}

    unclosed_fences: list[dict[str, Any]] = []
    for rel, content in md_files.items():
        cnt = count_fences_strip(content)
        if cnt % 2 != 0:
            unclosed_fences.append({"file": rel, "count": cnt})

    fffd_hits: list[dict[str, Any]] = []
    toc_strong: list[dict[str, Any]] = []
    toc_weak: list[dict[str, Any]] = []
    line_anchors: list[dict[str, Any]] = []
    private_paths: list[dict[str, Any]] = []

    for rel, content in md_files.items():
        for lineno, line in enumerate(content.splitlines(), 1):
            if "\ufffd" in line:
                is_ex = bool(re.search(r"U\+FFFD|0xfffd|chr\(0xfffd\)", line, re.I))
                fffd_hits.append({
                    "file": rel, "line": lineno, "count": line.count("\ufffd"),
                    "example": is_ex, "text": line.strip()[:60],
                })
        for lineno, line in strip_fenced_blocks(content):
            if TOC_STRONG_RE.search(line):
                toc_strong.append({"file": rel, "line": lineno, "text": line.strip()[:80]})
            elif TOC_WEAK_RE.search(line):
                toc_weak.append({"file": rel, "line": lineno, "text": line.strip()[:60]})
            if LINE_ANCHOR_RE.search(line) and "示例" not in line and "禁止" not in line and "如 `" not in line:
                line_anchors.append({"file": rel, "line": lineno, "text": line.strip()[:80]})
        for lineno, line in enumerate(content.splitlines(), 1):
            if PRIVATE_PATH_RE.search(line) and "示例" not in line:
                private_paths.append({"file": rel, "line": lineno, "text": line.strip()[:80]})

    # S5: Doc/Script 参数一致性
    all_md_text = "\n".join(md_files.values())
    script_contract_gaps = check_scripts_contract(skill_dir, all_md_text)

    # S7: 体量预算
    skill_chars = len(text)
    skill_bytes = os.path.getsize(skill_md_path)
    budget_status = "ok"
    if skill_chars > budget_hard:
        budget_status = "hard_over"
    elif skill_chars > budget_warn:
        budget_status = "warn_over"

    # S8 (--deep)
    overlap_cands = scan_overlap_candidates(skill_dir, md_files) if deep else []

    desc = meta.get("description", "")
    real_fffd = [x for x in fffd_hits if not x["example"]]

    blockers: list[str] = []
    if not meta["has_frontmatter"]:
        blockers.append("S1: frontmatter 缺失或未闭合")
    if missing_name:
        blockers.append("S1: frontmatter 缺 name 字段")
    if name_invalid:
        blockers.append(f"S1: name 格式不合法 ({fm_name}，须匹配 ^[a-z0-9][a-z0-9._-]*$)")
    if name_mismatch:
        blockers.append(f"S1: frontmatter name ({fm_name}) != 目录名 ({dirname})")
    if dupes:
        blockers.append(f"S1: 同名副本遮蔽 ({len(dupes)} 处)")
    if orphans:
        blockers.append(f"S2: 孤儿 references ({orphans})")
    if missing_real:
        blockers.append(f"S2: 断裂引用 ({missing_real})")
    if broken_rel_links:
        blockers.append(f"S3: references 内部相对链接断裂 ({len(broken_rel_links)} 处)")
    if dup_h2:
        blockers.append(f"S4: SKILL.md 重复二级标题 ({dup_h2})")
    if unclosed_fences:
        blockers.append(f"S4: 代码块未配对 ({unclosed_fences})")
    if real_fffd:
        blockers.append(f"S4: U+FFFD 编码损坏 ({len(real_fffd)} 处)")

    warnings: list[str] = []
    if len(desc) > eff_desc_limit:
        warnings.append(f"S1: description 超限 ({len(desc)}/{eff_desc_limit})")
    if meta["triggers"]:
        warnings.append("S1: 存在死 triggers 字段")
    if script_contract_gaps:
        warnings.append(f"S5: doc/script 参数不一致 ({len(script_contract_gaps)} 个脚本)")
    if private_paths:
        warnings.append(f"S6: 检测到本机绝对路径 ({len(private_paths)} 处)")
    if line_anchors:
        warnings.append(f"S6: 正文含硬编码行号锚 ({len(line_anchors)} 处)")
    if budget_status == "hard_over":
        warnings.append(f"S7: SKILL.md 超硬预算 ({skill_chars} > {budget_hard} 字符)")
    elif budget_status == "warn_over":
        warnings.append(f"S7: SKILL.md 超建议预算 ({skill_chars} > {budget_warn} 字符)")

    return {
        "skill_dir": skill_dir,
        "name": name,
        "version": meta.get("version"),
        "license": meta.get("license"),
        "sha256": inputs["SKILL.md"], "input_sha256": tree_hash, "inputs": inputs,
        "max_hits": max_hits,
        "chars": skill_chars,
        "bytes": skill_bytes,
        "budget": {"warn": budget_warn, "hard": budget_hard, "status": budget_status},
        "references": {"count": len(actual_refs), "chars": ref_chars, "total_md_chars": skill_chars + ref_chars},
        "description": {
            "chars": len(desc), "limit": eff_desc_limit,
            "over_limit": len(desc) > eff_desc_limit, "first57": desc[:57],
        },
        "has_frontmatter": meta["has_frontmatter"],
        "missing_name": missing_name,
        "name_invalid": name_invalid,
        "name_mismatch": name_mismatch,
        "triggers_field": bool(meta["triggers"]),
        "standalone_dir": standalone_dir,
        "duplicate_name": dupes,
        "cited": cited,
        "orphans": orphans,
        "missing": missing_real,
        "cross_skill": cross_skill,
        "broken_rel_links": broken_rel_links,
        "dup_h2": dup_h2,
        "unclosed_fences": unclosed_fences,
        "fffd": fffd_hits,
        "script_contract_gaps": script_contract_gaps,
        "toc_strong": toc_strong[:max_hits],
        "toc_strong_total": len(toc_strong),
        "toc_weak_total": len(toc_weak),
        "line_anchors": line_anchors[:max_hits],
        "private_paths": private_paths[:max_hits],
        "recent_writes": [w for w in recent_writes(window_hours) if w.get("skill") == name],
        "window_hours": window_hours,
        "deep": deep,
        "overlap_candidates": overlap_cands,
        "lures": LURE_PATTERNS if deep else {},
        "blockers": blockers,
        "warnings": warnings,
    }


def render_check(d: dict[str, Any]) -> str:
    L: list[str] = []
    a = L.append
    a(f"== skill_gate check: {d['name']} (v{d['version']}) ==")
    a(f"[锚点] sha256={d['sha256'][:16]}… | SKILL.md {d['chars']:,} 字符 / {d['bytes']:,}B"
      f" | refs {d['references']['count']} 个 ({d['references']['chars']:,} 字符)")
    a(f"[输入清单] {len(d['inputs'])} 文件 | sha256={d['input_sha256']}")
    desc = d["description"]
    dupe_str = (
        "🔴 " + str(d["duplicate_name"])
        if d["duplicate_name"]
        else ("ℹ️ 独立目录跳过（需跨库核对请传 --skills-root）" if d.get("standalone_dir") else "无 ✅")
    )
    name_ok = not (d.get("missing_name") or d.get("name_invalid") or d.get("name_mismatch"))
    name_str = "✅" if name_ok else "🔴 异常"
    a(f"[S1]  frontmatter={'✅' if d['has_frontmatter'] else '🔴 缺失'}"
      f" | name={name_str}"
      f" | description {desc['chars']}/{desc['limit']} {'⚠️ 超限' if desc['over_limit'] else '✅'}"
      f" | 死 triggers={'⚠️ 有' if d['triggers_field'] else '无 ✅'}"
      f" | 同名遮蔽={dupe_str}")
    a(f"[S2]  引用 {len(d['cited'])} / 实存 {d['references']['count']}"
      f" → 孤儿 {len(d['orphans'])} {d['orphans'] or ''} | 断裂 {len(d['missing'])} {d['missing'] or ''}")
    for c in d["cross_skill"]:
        a(f"      ℹ️ 跨 skill 引用（非问题）: {c['file']} → {c['owner']}")
    if d["broken_rel_links"]:
        a(f"[S3]  🔴 references 内部相对链接断裂 {len(d['broken_rel_links'])} 处:")
        limit = max(0, d['max_hits'])
        if len(d['broken_rel_links']) > limit:
            a(f"      省略 {len(d['broken_rel_links'])-limit} 处，完整清单见 --json")
        for b in d['broken_rel_links'][:limit]:
            a(f"      {b['file']}:{b['line']}  ({b['target']} → 解析为 {b['resolved']} 不存在)")
    else:
        a("[S3]  references 内部相对链接: 干净 ✅")
    real_fffd = [x for x in d["fffd"] if not x["example"]]
    ex_fffd = [x for x in d["fffd"] if x["example"]]
    fffd_str = (
        f"🔴 损坏 {len(real_fffd)} 处" if real_fffd
        else (f"ℹ️ 仅示例 {len(ex_fffd)} 处 ✅" if ex_fffd else "无 ✅")
    )
    a(f"[S4]  重复 H2={'🔴 ' + str(d['dup_h2']) if d['dup_h2'] else '无 ✅'}"
      f" | 代码块(strip)={'🔴 ' + str(d['unclosed_fences']) if d['unclosed_fences'] else '配对 ✅'}"
      f" | U+FFFD={fffd_str}")
    if d["script_contract_gaps"]:
        a(f"[S5]  ⚠️ Doc/Script 参数不一致 ({len(d['script_contract_gaps'])} 个脚本):")
        for g in d["script_contract_gaps"]:
            a(f"      {g['script']}: docstring漏={g['missing_in_docstring']} | md漏={g['missing_in_md']} | docstring多={g['extra_in_docstring']} | md多={g['extra_in_md']}")
    else:
        a("[S5]  Doc/Script 参数一致性: 干净 ✅")
    a(f"[S6]  2c 强信号 {d['toc_strong_total']} 条 / 弱信号 {d['toc_weak_total']} 条"
      f" | 行号锚 {len(d['line_anchors'])} | 本机路径 {len(d['private_paths'])}")
    for h in d["toc_strong"][:10]:
        a(f"      2c {h['file']}:{h['line']}  {h['text']}")
    for h in d["private_paths"][:5]:
        a(f"      路径 {h['file']}:{h['line']}  {h['text']}")
    for h in d["line_anchors"][:5]:
        a(f"      行号 {h['file']}:{h['line']}  {h['text']}")
    bstat = d["budget"]["status"]
    btag = "✅" if bstat == "ok" else ("🔴 超硬线" if bstat == "hard_over" else "⚠️ 超建议线")
    a(f"[S7]  体量预算: {d['chars']:,} 字符（建议 ≤{d['budget']['warn']:,} / 硬线 ≤{d['budget']['hard']:,}）{btag}")
    rw = d["recent_writes"]
    if rw:
        a(f"[并发] 近 {d['window_hours']:g}h skills 目录写入 {len(rw)} 次（最近: {rw[-1]['ts']} {rw[-1]['actor']}/{rw[-1]['action']} {rw[-1]['skill']}）")
    if d["deep"]:
        a(f"[S8]  跨文件重复判据候选: {len(d['overlap_candidates'])} 个")
        for c in d["overlap_candidates"][:20]:
            mark = "★" if c["cross_main"] else " "
            a(f"      {mark} {c['token']}  [{', '.join(c['files'])}]")
    if d["blockers"]:
        a(f"\n结论: 🔴 不通过 — {len(d['blockers'])} 个阻断项 | {len(d['warnings'])} 个注意项")
        for item in d["blockers"]:
            a(f"  - 🔴 {item}")
    elif d["warnings"]:
        status = "严格模式不通过" if d.get('strict') else "通过"
        a(f"\n结论: ⚠️ {status}（带 {len(d['warnings'])} 个注意项）")
        for item in d["warnings"]:
            a(f"  - ⚠️ {item}")
    else:
        a("\n结论: ✅ 静态硬门全绿（S1–S7 无阻断、无告警）")
    return "\n".join(L)


# =============================================================================
# 全库巡检 scan-all（门面 + 遮蔽 + 孤儿目录）
# =============================================================================

def scan_orphan_dirs_in_root(root: Path) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []

    def walk(d: Path, has_skill_above: bool) -> None:
        has_skill_here = (d / "SKILL.md").is_file()
        markers = [m for m in MARKER_DIRS if (d / m).is_dir()]
        if markers and not has_skill_here and not has_skill_above:
            files = [p for p in d.rglob("*") if p.is_file()]
            found.append({
                "path": str(d),
                "files": len(files),
                "markers": markers,
                "newest": max((p.stat().st_mtime for p in files), default=0),
            })
        try:
            children = sorted(c for c in d.iterdir() if c.is_dir() and not c.is_symlink())
        except OSError:
            return
        for c in children:
            if c.name.startswith(".") or c.name in SKIP_DIR_PARTS:
                continue
            walk(c, has_skill_above or has_skill_here)

    walk(root, False)
    return found


def run_scan_all(
    skills_root: str | None,
    extra_roots: list[str] | None = None,
    desc_limit: int | None = None,
) -> dict[str, Any]:
    _, cfg_limit = load_hermes_skills_cfg()
    eff_limit = desc_limit if desc_limit is not None else cfg_limit
    roots, _ = resolve_roots(skills_root, extra_roots, include_profiles=True)
    rows: list[dict[str, Any]] = []
    by_name: dict[str, list[str]] = defaultdict(list)
    seen_files: set[str] = set()
    orphan_dirs: list[dict[str, Any]] = []

    for r in roots:
        orphan_dirs.extend(scan_orphan_dirs_in_root(Path(r)))
        for f in sorted(glob.glob(os.path.join(r, "**", "SKILL.md"), recursive=True)):
            ap = os.path.abspath(f)
            if ap in seen_files or is_ignored_path(ap):
                continue
            seen_files.add(ap)
            text = read_utf8(ap)
            meta = parse_frontmatter(text)
            name = meta.get("name") or os.path.basename(os.path.dirname(ap))
            desc = meta.get("description", "")
            by_name[name].append(os.path.dirname(ap))
            rows.append({
                "skill": name,
                "dir": os.path.dirname(ap),
                "chars": len(desc),
                "over": len(desc) > eff_limit,
                "dead_triggers": bool(meta["triggers"]),
            })

    duplicates = {k: v for k, v in by_name.items() if len(v) > 1}
    return {
        "roots": roots,
        "limit": eff_limit,
        "skills_count": len(rows),
        "over_limit": [r for r in sorted(rows, key=lambda x: -x["chars"]) if r["over"]],
        "dead_triggers": [r for r in rows if r["dead_triggers"]],
        "duplicates": duplicates,
        "orphan_dirs": orphan_dirs,
    }


def render_scan_all(res: dict[str, Any]) -> str:
    L = [
        f"== skill_gate scan-all（{len(res['roots'])} 根 / {res['skills_count']} 个 skill）==",
        f"description >{res['limit']} 字符: {len(res['over_limit'])} | 死 triggers: {len(res['dead_triggers'])}"
        f" | 同名遮蔽: {len(res['duplicates'])} | 孤儿目录: {len(res['orphan_dirs'])}",
    ]
    if res["duplicates"]:
        L.append("\n[🔴 同名副本遮蔽]")
        for k, v in res["duplicates"].items():
            L.append(f"  {k}: {v}")
    if res["orphan_dirs"]:
        L.append("\n[🔴 孤儿目录（无 SKILL.md）]")
        for o in res["orphan_dirs"]:
            L.append(f"  {o['path']} (files={o['files']}, markers={','.join(o['markers'])})")
    if res["over_limit"]:
        L.append(f"\n[⚠️ description 超限（限 {res['limit']} 字符）]")
        for r in res["over_limit"][:20]:
            L.append(f"  {r['chars']:4d} 字符  {r['skill']}")
        if len(res["over_limit"]) > 20:
            L.append(f"  …另有 {len(res['over_limit']) - 20} 个")
    if res["dead_triggers"]:
        L.append("\n[⚠️ 死 triggers 字段]")
        for r in res["dead_triggers"]:
            L.append(f"  {r['skill']}")
    return "\n".join(L)


# =============================================================================
# 台账工具 ledger (check / normalize / update)
# =============================================================================

def find_skill_md_for_ledger(skills_root: Path, name: str) -> Path | None:
    roots = [skills_root]
    ext, _ = load_hermes_skills_cfg()
    for d in ext:
        p = Path(d)
        if p not in roots:
            roots.append(p)
    shared = Path.home() / ".hermes" / "skills-shared"
    if shared.is_dir() and shared not in roots:
        roots.append(shared)
    for base in roots:
        if not base.is_dir():
            continue
        for hit in sorted(base.rglob(f"{name}/SKILL.md")):
            if not is_ignored_path(str(hit)):
                return hit
    return None


def looks_like_kib_artifact(n: Any) -> bool:
    return isinstance(n, int) and n >= 4096 and n % 1024 == 0


def cmd_ledger_check(args: argparse.Namespace) -> int:
    if not (0 < args.threshold <= 100):
        print(f"用法错误: --threshold 需在 (0, 100]，收到 {args.threshold!r}", file=sys.stderr)
        return 2
    ledger_p = Path(args.ledger).expanduser() if args.ledger else default_ledger_path()
    root = Path(args.skills_root).expanduser() if args.skills_root else Path.home() / ".hermes" / "skills"
    if not ledger_p.is_file():
        print(f"台账不存在: {ledger_p}", file=sys.stderr)
        return 2
    if not root.is_dir():
        print(f"skills 根不存在: {root}", file=sys.stderr)
        return 2
    try:
        data = json.loads(ledger_p.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"台账解析失败: {e}", file=sys.stderr)
        return 3

    if isinstance(data, dict):
        items = [(k, v) for k, v in data.items() if k not in LEDGER_SKIP_KEYS]
    elif isinstance(data, list):
        items = [
            (str(rec["name"]), rec)
            for rec in data
            if isinstance(rec, dict) and rec.get("name") and str(rec["name"]) not in LEDGER_SKIP_KEYS
        ]
    else:
        print("台账顶层既非数组也非对象", file=sys.stderr)
        return 2

    yellow = args.yellow_lamp
    rows, no_size, not_found, unreadable = [], [], [], []
    invalid_size = []
    has_size = 0
    for name, rec in items:
        if not isinstance(rec, dict):
            invalid_size.append(name)
            continue
        if "size" not in rec:
            no_size.append(name)
            continue
        value = str(rec['size']).strip()
        if not re.fullmatch(r'[0-9]{1,18}', value) or int(value) <= 0:
            invalid_size.append(name)
            continue
        recorded = int(value)
        has_size += 1
        hit = find_skill_md_for_ledger(root, name)
        if hit is None:
            not_found.append(name)
            continue
        try:
            real = len(hit.read_text(encoding="utf-8", errors="replace"))
        except OSError as exc:
            unreadable.append(f"{name}({exc.strerror or exc})")
            continue
        delta = real - recorded
        pct = delta / recorded * 100.0
        rows.append({
            "name": name,
            "version": str(rec.get("version", "—")),
            "recorded": recorded,
            "real": real,
            "delta": delta,
            "pct": pct,
            "recorded_lamp": recorded > yellow,
            "real_lamp": real > yellow,
        })

    show = rows if args.all else sorted(
        (r for r in rows if abs(r["pct"]) >= args.threshold or r["recorded_lamp"] != r["real_lamp"]),
        key=lambda r: -abs(r["pct"]),
    )
    print(f"== ledger check: {ledger_p} (共 {len(items)} 条 | 有 size {has_size} | 实比 {len(rows)} | 未找到 {len(not_found)} | 读不了 {len(unreadable)}) ==")
    if not_found:
        print(f"⚠️ 磁盘找不到: {', '.join(sorted(not_found))}")
    if unreadable:
        print(f"⚠️ 读不了: {', '.join(sorted(unreadable))}")
    if show:
        print(f"\n| skill | 台账 | 实测 | Δ | 偏差% | 黄灯(>{yellow:,}) |")
        print("|---|---|---|---|---|---|")
        for r in show:
            lamp = (
                f"🔴 翻转({'亮→暗' if r['recorded_lamp'] else '暗→亮'})"
                if r["recorded_lamp"] != r["real_lamp"]
                else ("⚠️ 亮" if r["real_lamp"] else "—")
            )
            print(f"| {r['name']} | {r['recorded']} (v{r['version']}) | {r['real']} | {r['delta']:+d} | {r['pct']:+.1f}% | {lamp} |")

    flips = [r for r in rows if r["recorded_lamp"] != r["real_lamp"]]
    over = [r for r in rows if abs(r["pct"]) >= args.threshold]
    if no_size:
        print(f"无 size 基线（不参与比较）: {', '.join(no_size)}")
    if invalid_size:
        print(f"无效 size: {', '.join(invalid_size)}")
    if invalid_size or not rows or unreadable or not_found:
        print("结论: 未完成有效核对，基线不完整")
        return 2
    if flips:
        print(f"\n结论: 🔴 {len(flips)} 条跨黄灯线翻转（{', '.join(r['name'] for r in flips)}），须先跑 ledger normalize")
        return 1
    if over:
        print(f"\n结论: ⚠️ {len(over)} 条漂移超过 {args.threshold:g}%（未翻转方向）")
        return 1
    print("\n结论: ✅ 已比对的 size 基线可信")
    return 0


def cmd_ledger_normalize(args: argparse.Namespace) -> int:
    ledger_p = Path(args.ledger).expanduser() if args.ledger else default_ledger_path()
    root = Path(args.skills_root).expanduser() if args.skills_root else Path.home() / ".hermes" / "skills"
    if not ledger_p.is_file() or not root.is_dir():
        print("用法错误: ledger 或 skills_root 不存在", file=sys.stderr)
        return 2
    data = json.loads(ledger_p.read_text(encoding="utf-8"))
    if isinstance(data, list):
        entries = [(e.get("name"), e) for e in data if isinstance(e, dict) and e.get("name")]
        is_list = True
    elif isinstance(data, dict):
        entries = [(k, v) for k, v in data.items() if k not in LEDGER_SKIP_KEYS and isinstance(v, dict)]
        is_list = False
    else:
        print("台账顶层既非数组也非对象", file=sys.stderr)
        return 2

    bak = ledger_p.with_name(f"{ledger_p.name}.bak-{datetime.datetime.now():%Y%m%d-%H%M%S}")
    shutil.copy2(ledger_p, bak)

    convention = "python len(text) 字符（禁用字节口径）"
    today = datetime.date.today().isoformat()
    changed, skips, kib = 0, [], []
    for name, entry in entries:
        if "size" not in entry:
            continue
        hit = find_skill_md_for_ledger(root, str(name))
        if not hit:
            skips.append(str(name))
            continue
        text = read_utf8(hit)
        old = entry.get("size")
        if looks_like_kib_artifact(old):
            kib.append((name, old))
        new_size = len(text)
        entry["size"] = new_size
        entry["size_measured_version"] = parse_frontmatter(text).get("version") or "?"
        if is_list:
            entry["size_convention"] = convention
            entry["size_normalized_at"] = today
        if old != new_size:
            changed += 1
    if not is_list:
        data.setdefault("_meta", {})
        data["_meta"]["size_convention"] = convention
        data["_meta"]["size_normalized_at"] = today

    ledger_p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"✅ 归一完成：改动 {changed} 条 | 脏值(n×1024): {kib or '无'} | 未找到跳过: {skips or '无'} | 备份: {bak.name}")
    return 0


def cmd_ledger_update(args: argparse.Namespace) -> int:
    ledger_p = Path(args.ledger).expanduser() if args.ledger else default_ledger_path()
    root = Path(args.skills_root).expanduser() if args.skills_root else Path.home() / ".hermes" / "skills"
    if not ledger_p.is_file():
        print(f"台账不存在: {ledger_p}", file=sys.stderr)
        return 2
    data = json.loads(ledger_p.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        print("ledger update 仅支持顶层数组格式台账", file=sys.stderr)
        return 2

    # 计算实测 size
    skill_md: Path | None = None
    if args.skill_dir:
        cand = Path(args.skill_dir).expanduser() / "SKILL.md"
        if cand.is_file():
            skill_md = cand
    if skill_md is None:
        skill_md = find_skill_md_for_ledger(root, args.name)
    if skill_md is None:
        print(f"找不到 {args.name} 的 SKILL.md（请传 --skill-dir）", file=sys.stderr)
        return 2
    text = read_utf8(skill_md)
    measured_size = len(text)
    measured_ver = parse_frontmatter(text).get("version") or args.version

    bak = ledger_p.with_name(f"{ledger_p.name}.bak-{datetime.datetime.now():%Y%m%d-%H%M%S}")
    shutil.copy2(ledger_p, bak)
    orig_len = len(data)
    matches = [x for x in data if isinstance(x, dict) and x.get("name") == args.name]
    if matches:
        entry = matches[0]
        expected_len = orig_len
    else:
        entry = {"name": args.name}
        data.append(entry)
        expected_len = orig_len + 1

    entry.update({
        "status": args.status,
        "version": args.version,
        "issues": args.issues,
        "fixed": args.fixed,
        "size": measured_size,
        "size_measured_version": measured_ver,
        "scope": args.scope,
        "coverage": args.coverage,
        "executor": args.executor,
        "date": datetime.date.today().isoformat(),
    })
    prev_note = (entry.get("note") or "").strip()
    entry["note"] = f"{prev_note} | {args.note}" if prev_note else args.note

    ledger_p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    reloaded = json.loads(ledger_p.read_text(encoding="utf-8"))
    if len(reloaded) != expected_len:
        print("写入校验失败：条目数异常", file=sys.stderr)
        return 3
    print(f"✅ 台账已更新：{args.name} v{args.version} (size={measured_size}, 条目数={len(reloaded)}, 备份={bak.name})")
    return 0


# =============================================================================
# CLI 入口
# =============================================================================

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="skill_gate.py", description="统一 Skill 静态硬门、全库巡检与台账引擎")
    sub = ap.add_subparsers(dest="cmd")

    p_chk = sub.add_parser("check", help="单 skill 静态检查（S1–S7；--deep 追加 S8）")
    p_chk.add_argument("skill_dir", help="被测 skill 目录路径")
    p_chk.add_argument("--deep", action="store_true", help="追加 S8 跨文件判据重复候选")
    p_chk.add_argument("--strict", action="store_true", help="严格模式：S5/S7 等注意项也触发 exit 1（用于自测/发版门禁）")
    p_chk.add_argument("--json", action="store_true", help="输出结构化 JSON")
    p_chk.add_argument("--skills-root", default=None, help="主 skills 根目录（默认按 skill_dir 向上推导）")
    p_chk.add_argument("--extra-root", action="extend", nargs="+", default=None, help="附加 skills 根（可多值或重复传；skill_dir 须在它之前）")
    p_chk.add_argument("--desc-limit", type=int, default=None, help="覆盖 description 长度上限")
    p_chk.add_argument("--max-hits", type=int, default=25, help="相对断链文本、2c/hygiene 最多展示条数")
    p_chk.add_argument("--window-hours", type=float, default=6.0, help="并发写入提示时间窗（小时）")
    p_chk.add_argument("--budget-warn", type=int, default=DEFAULT_BUDGET_WARN, help="SKILL.md 建议体量线（字符）")
    p_chk.add_argument("--budget-hard", type=int, default=DEFAULT_BUDGET_HARD, help="SKILL.md 硬告警线（字符）")

    p_scan = sub.add_parser("scan-all", help="全库巡检（description / 死 triggers / 同名遮蔽 / 孤儿目录）")
    p_scan.add_argument("skills_root", nargs="?", default=None, help="要扫描的 skills 根（默认 ~/.hermes/skills）")
    p_scan.add_argument("--extra-root", action="extend", nargs="+", default=None, help="附加 skills 根")
    p_scan.add_argument("--desc-limit", type=int, default=None, help="覆盖 description 长度上限")
    p_scan.add_argument("--json", action="store_true", help="输出结构化 JSON")

    p_led = sub.add_parser("ledger", help="台账工具（check / normalize / update）")
    lsub = p_led.add_subparsers(dest="ledger_cmd")

    pl_chk = lsub.add_parser("check", help="只读漂移体检")
    pl_chk.add_argument("ledger", nargs="?", default=None)
    pl_chk.add_argument("skills_root", nargs="?", default=None)
    pl_chk.add_argument("--threshold", type=float, default=5.0, help="偏差百分比阈值 (0, 100]")
    pl_chk.add_argument("--all", action="store_true", help="显示含 0 偏差的全部条目")
    pl_chk.add_argument("--yellow-lamp", type=int, default=DEFAULT_YELLOW_LAMP, help="台账黄灯字符线")

    pl_norm = lsub.add_parser("normalize", help="全表字符口径归一")
    pl_norm.add_argument("ledger", nargs="?", default=None)
    pl_norm.add_argument("skills_root", nargs="?", default=None)

    pl_upd = lsub.add_parser("update", help="原子更新或新增一条台账记录")
    pl_upd.add_argument("--name", required=True)
    pl_upd.add_argument("--status", required=True)
    pl_upd.add_argument("--version", required=True)
    pl_upd.add_argument("--scope", required=True)
    pl_upd.add_argument("--coverage", required=True)
    pl_upd.add_argument("--issues", type=int, required=True)
    pl_upd.add_argument("--fixed", type=int, required=True)
    pl_upd.add_argument("--note", required=True)
    pl_upd.add_argument("--executor", default="主会话")
    pl_upd.add_argument("--skill-dir", default=None)
    pl_upd.add_argument("--ledger", default=None)
    pl_upd.add_argument("--skills-root", default=None)

    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help(sys.stderr)
        return 2

    for root in [getattr(args, 'skills_root', None), *(getattr(args, 'extra_root', None) or [])]:
        if root is not None and not os.path.isdir(os.path.expanduser(root)):
            print(f"用法错误: 根目录不存在 {root}", file=sys.stderr)
            return 2
    if args.cmd == "check":
        if not os.path.isdir(args.skill_dir):
            print(f"用法错误: 目录不存在 {args.skill_dir}", file=sys.stderr)
            return 2
        res = check_skill(
            args.skill_dir,
            args.skills_root,
            deep=args.deep,
            extra_roots=args.extra_root,
            desc_limit=args.desc_limit,
            max_hits=args.max_hits,
            window_hours=args.window_hours,
            budget_warn=args.budget_warn,
            budget_hard=args.budget_hard,
        )
        if res is None:
            print(f"用法错误: {args.skill_dir} 下无 SKILL.md", file=sys.stderr)
            return 2
        res["strict"] = args.strict
        print(json.dumps(res, ensure_ascii=False, indent=2) if args.json else render_check(res))
        if res["blockers"]:
            return 1
        if args.strict and res["warnings"]:
            return 1
        return 0

    if args.cmd == "scan-all":
        if args.skills_root and not os.path.isdir(os.path.expanduser(args.skills_root)):
            print(f"用法错误: 目录不存在 {args.skills_root}", file=sys.stderr)
            return 2
        res = run_scan_all(args.skills_root, extra_roots=args.extra_root, desc_limit=args.desc_limit)
        print(json.dumps(res, ensure_ascii=False, indent=2) if args.json else render_scan_all(res))
        return 1 if (res["duplicates"] or res["orphan_dirs"]) else 0

    if args.cmd == "ledger":
        if args.ledger_cmd == "check":
            return cmd_ledger_check(args)
        if args.ledger_cmd == "normalize":
            return cmd_ledger_normalize(args)
        if args.ledger_cmd == "update":
            return cmd_ledger_update(args)
        print("用法错误: ledger 需要子命令 check | normalize | update", file=sys.stderr)
        return 2

    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as exc:
        print(f"内部异常: {exc}", file=sys.stderr)
        sys.exit(3)
