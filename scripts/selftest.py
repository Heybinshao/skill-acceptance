#!/usr/bin/env python3
"""selftest.py — skill_gate.py 全套正/负例回归测试 + 强制自指合规门禁。

用法:
  python3 selftest.py              # 跑全套夹具回归 + 对本 skill 自身跑 check --deep --strict
  python3 selftest.py --skip-self  # 仅跑临时夹具回归（文档迁移过渡期用）

退出码: 0 = 全过; 1 = 存在失败用例
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GATE = HERE / "skill_gate.py"
SELF_SKILL_DIR = HERE.parent

PASS = 0
FAIL = 0


def run_gate(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(GATE), *args],
        capture_output=True,
        text=True,
    )


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✅ {name}")
    else:
        FAIL += 1
        print(f"  ❌ {name}" + (f" — {detail}" if detail else ""))


def wr(base: Path, rel: str, text: str) -> Path:
    p = base / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def main() -> int:
    skip_self = "--skip-self" in sys.argv[1:]

    with tempfile.TemporaryDirectory(prefix="skill_gate_test_") as td:
        tmp = Path(td)
        skills = tmp / "skills"
        ext1 = tmp / "ext1"
        ext2 = tmp / "ext2"
        ext2.mkdir()

        # ------------------------------------------------------------------
        # G1 + G2: 正常 skill（含中文名 ref + 尖括号占位符 + 跨根引用 + .archive 忽略）
        # ------------------------------------------------------------------
        wr(ext1, "other-skill/SKILL.md", "---\nname: other-skill\nversion: 1.0.0\ndescription: \"外部工具\"\n---\n# Other\n")
        wr(ext1, "other-skill/references/shared-doc.md", "# Shared\n")
        wr(skills, ".archive/good-skill/SKILL.md", "---\nname: good-skill\nversion: 0.1.0\ndescription: \"旧归档\"\n---\n# Old\n")

        wr(
            skills,
            "good-skill/SKILL.md",
            "---\nname: good-skill\nversion: 1.0.0\ndescription: \"【好技能】测试正常通过的精简描述\"\n---\n"
            "# Good Skill\n\n"
            "见 [核心判据](references/核心判据.md) 与 [外部文档](skill://other-skill/references/shared-doc.md)。\n"
            "占位符示例不误报：references/<x>.md。\n\n"
            "## 章节一\n\n```bash\necho ok\n```\n",
        )
        wr(skills, "good-skill/references/核心判据.md", "# 核心判据\n\n见同目录 [补充](补充.md)，行内示例 `[示](references/no.md)` 不误报。\n")
        wr(skills, "good-skill/references/补充.md", "# 补充\n\n仅教学示例含 U+FFFD 字面：\ufffd\ufffd\ufffd。\n")
        # 补引用 补充.md 到 SKILL.md 避免孤儿
        good_md = skills / "good-skill/SKILL.md"
        good_md.write_text(good_md.read_text(encoding="utf-8") + "\n另见 references/补充.md。\n", encoding="utf-8")

        r = run_gate("check", str(skills / "good-skill"), "--skills-root", str(skills), "--extra-root", str(ext1), str(ext2), "--strict", "--json")
        check("G1-G2: 正常 skill（中文名/跨根/尖括号占位/.archive 忽略/U+FFFD 示例）strict 全绿", r.returncode == 0, f"rc={r.returncode} out={r.stdout[:200]} err={r.stderr[:200]}")

        # 重复 --extra-root 写法兼容
        r_rep = run_gate("check", str(skills / "good-skill"), "--skills-root", str(skills), "--extra-root", str(ext1), "--extra-root", str(ext2))
        check("G2: 重复传 --extra-root A --extra-root B 兼容", r_rep.returncode == 0, f"rc={r_rep.returncode}")

        # ------------------------------------------------------------------
        # G1 负例: 同名遮蔽 + 死缩进 triggers + 超限 description + 缺 frontmatter
        # ------------------------------------------------------------------
        wr(ext2, "dup-shadow/SKILL.md", "---\nname: good-skill\nversion: 0.9.0\ndescription: \"冲突副本\"\n---\n# Dup\n")
        r = run_gate("check", str(skills / "good-skill"), "--skills-root", str(skills), "--extra-root", str(ext1), str(ext2), "--json")
        d = json.loads(r.stdout)
        check("G1 负例: 跨根同名遮蔽报 exit 1", r.returncode == 1 and bool(d["duplicate_name"]), f"rc={r.returncode}")

        wr(
            skills,
            "bad-meta/SKILL.md",
            "---\nname: bad-meta\nversion: 1.0.0\ndescription: \"" + "超" * 70 + "\"\n"
            "metadata:\n  hermes:\n    triggers: [foo]\n---\n# Bad Meta\n",
        )
        r = run_gate("check", str(skills / "bad-meta"), "--skills-root", str(skills), "--json")
        d = json.loads(r.stdout)
        check("G1 注意级: 超限 description + 缩进死 triggers 检出但不阻断(exit 0)", r.returncode == 0 and d["description"]["over_limit"] and d["triggers_field"], f"rc={r.returncode}")

        wr(skills, "no-fm/SKILL.md", "# No Frontmatter\n")
        r = run_gate("check", str(skills / "no-fm"), "--skills-root", str(skills))
        check("G1 负例: 缺失 frontmatter 报 exit 1", r.returncode == 1, f"rc={r.returncode}")

        wr(skills, "mismatch-dir/SKILL.md", "---\nname: other-name\nversion: 1.0.0\ndescription: \"名与目录不符\"\n---\n# Body\n")
        r = run_gate("check", str(skills / "mismatch-dir"), "--skills-root", str(skills), "--json")
        d = json.loads(r.stdout)
        check("G1 负例: frontmatter name != 目录名 报 exit 1", r.returncode == 1 and d.get("name_mismatch") is True, f"rc={r.returncode}")

        wr(skills, "bad-name/SKILL.md", "---\nname: 中文Skill\nversion: 1.0.0\ndescription: \"非法name\"\n---\n# Body\n")
        r = run_gate("check", str(skills / "bad-name"), "--skills-root", str(skills), "--json")
        d = json.loads(r.stdout)
        check("G1 负例: 非法 name 字符集报 exit 1", r.returncode == 1 and d.get("name_invalid") is True, f"rc={r.returncode}")

        wr(skills, "no-name/SKILL.md", "---\nversion: 1.0.0\ndescription: \"缺name\"\n---\n# Body\n")
        r = run_gate("check", str(skills / "no-name"), "--skills-root", str(skills), "--json")
        d = json.loads(r.stdout)
        check("G1 负例: frontmatter 缺 name 报 exit 1", r.returncode == 1 and d.get("missing_name") is True, f"rc={r.returncode}")

        # ------------------------------------------------------------------
        # G2 负例: 孤儿 + 真断裂
        # ------------------------------------------------------------------
        wr(skills, "bad-refs/SKILL.md", "---\nname: bad-refs\nversion: 1.0.0\ndescription: \"断链测试\"\n---\n见 references/不存在.md\n")
        wr(skills, "bad-refs/references/孤儿文件.md", "# 孤儿\n")
        r = run_gate("check", str(skills / "bad-refs"), "--skills-root", str(skills), "--json")
        d = json.loads(r.stdout)
        check("G2 负例: 孤儿 + 断裂双检出 exit 1", r.returncode == 1 and "孤儿文件.md" in d["orphans"] and "不存在.md" in d["missing"], f"rc={r.returncode} d={d.get('orphans')}/{d.get('missing')}")

        # ------------------------------------------------------------------
        # G3 负例: references/ 内部相对链接恒绿盲区
        # ------------------------------------------------------------------
        wr(skills, "bad-rel/SKILL.md", "---\nname: bad-rel\nversion: 1.0.0\ndescription: \"相对链接\"\n---\n见 references/a.md 与 references/b.md\n")
        wr(skills, "bad-rel/references/a.md", "# A\n误写成 [B](references/b.md)\n")
        wr(skills, "bad-rel/references/b.md", "# B\n")
        r = run_gate("check", str(skills / "bad-rel"), "--skills-root", str(skills), "--json")
        d = json.loads(r.stdout)
        check("G3 负例: references 内 ](references/b.md) 断链必拦 exit 1", r.returncode == 1 and len(d["broken_rel_links"]) == 1, f"rc={r.returncode} rel={d.get('broken_rel_links')}")

        # ------------------------------------------------------------------
        # G4 负例: 重复 H2 + 缩进未闭合围栏 + 真 U+FFFD 损坏
        # ------------------------------------------------------------------
        wr(
            skills,
            "bad-struct/SKILL.md",
            "---\nname: bad-struct\nversion: 1.0.0\ndescription: \"结构坏\"\n---\n"
            "## 重复节\n  ```python\n  print(1)\n## 重复节\n真损坏：\ufffd\ufffd\ufffd\n",
        )
        r = run_gate("check", str(skills / "bad-struct"), "--skills-root", str(skills), "--json")
        d = json.loads(r.stdout)
        check(
            "G4 负例: 重复 H2 + 缩进围栏(strip) + 真 U+FFFD 全拦 exit 1",
            r.returncode == 1 and bool(d["dup_h2"]) and bool(d["unclosed_fences"]) and any(not x["example"] for x in d["fffd"]),
            f"rc={r.returncode} blockers={d.get('blockers')}",
        )

        # ------------------------------------------------------------------
        # G5 负例: Doc/Script 参数不一致（S5）
        # ------------------------------------------------------------------
        wr(skills, "bad-cli/SKILL.md", "---\nname: bad-cli\nversion: 1.0.0\ndescription: \"参数漏文档\"\n---\n运行 `tool.py --known`。\n")
        wr(
            skills,
            "bad-cli/scripts/tool.py",
            '"""tool.py --known"""\nimport argparse\nap = argparse.ArgumentParser()\n'
            'ap.add_argument("--known")\nap.add_argument("--secret-undoc")\n',
        )
        r_norm = run_gate("check", str(skills / "bad-cli"), "--skills-root", str(skills), "--json")
        r_strict = run_gate("check", str(skills / "bad-cli"), "--skills-root", str(skills), "--strict")
        d = json.loads(r_norm.stdout)
        check(
            "G5 负例: 未文档化 --secret-undoc 被 S5 抓出（strict 模式 exit 1）",
            r_norm.returncode == 0 and r_strict.returncode == 1 and bool(d["script_contract_gaps"]),
            f"norm={r_norm.returncode} strict={r_strict.returncode}",
        )

        # ------------------------------------------------------------------
        # G6: 私有路径 / 行号锚 / 体量预算 / --deep S8
        # ------------------------------------------------------------------
        fake_priv = "/" + "Users" + "/alice/secret.txt"
        wr(
            skills,
            "bad-hygiene/SKILL.md",
            "---\nname: bad-hygiene\nversion: 1.0.0\ndescription: \"卫生测试\"\n---\n"
            f"读取 {fake_priv}，规则见 SKILL.md:99 与 references/sub.md。\n" + ("字" * 9000) + "\n阈值 60 字符。\n",
        )
        wr(skills, "bad-hygiene/references/sub.md", "# Sub\n阈值 60 字符。\n")
        r = run_gate("check", str(skills / "bad-hygiene"), "--skills-root", str(skills), "--deep", "--json")
        d = json.loads(r.stdout)
        check(
            "G6: 私有路径 + 行号锚 + 体量超建议线 + S8 候选全检出",
            bool(d["private_paths"]) and bool(d["line_anchors"]) and d["budget"]["status"] == "warn_over" and bool(d["overlap_candidates"]),
            f"warnings={d.get('warnings')}",
        )

        # ------------------------------------------------------------------
        # G7: scan-all 孤儿目录检出（且正常 skill 不误报）
        # ------------------------------------------------------------------
        clean_root = tmp / "clean_root"
        wr(clean_root, "ok-skill/SKILL.md", "---\nname: ok-skill\nversion: 1.0.0\ndescription: \"正常\"\n---\n见 references/a.md\n")
        wr(clean_root, "ok-skill/references/a.md", "# A\n")
        r_ok = run_gate("scan-all", str(clean_root))
        check("G7 正例: 正常库 scan-all 返回 exit 0（不误报正常 references/）", r_ok.returncode == 0, f"rc={r_ok.returncode}")

        wr(clean_root, "ghost-skill/references/leftover.md", "# 残骸\n")
        r_ghost = run_gate("scan-all", str(clean_root), "--json")
        gd = json.loads(r_ghost.stdout)
        check("G7 负例: 孤儿目录 scan-all 返回 exit 1", r_ghost.returncode == 1 and len(gd["orphan_dirs"]) == 1, f"rc={r_ghost.returncode}")

        # ------------------------------------------------------------------
        # G8: ledger check / normalize / update 完整回归
        # ------------------------------------------------------------------
        led_root = tmp / "led_skills"
        wr(led_root, "flip-skill/SKILL.md", "---\nname: flip-skill\nversion: 1.2.0\ndescription: \"翻转\"\n---\n" + ("a" * 20100))
        wr(led_root, "kib-skill/SKILL.md", "---\nname: kib-skill\nversion: 2.0.0\ndescription: \"KiB\"\n---\n" + ("b" * 500))
        led_file = tmp / "ledger.json"
        led_file.write_text(
            json.dumps([
                {"name": "flip-skill", "version": "1.1.0", "size": 19900, "note": "首轮"},
                {"name": "kib-skill", "version": "1.9.0", "size": 10240, "note": "旧脏值"},
            ], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        # 19900 -> ~20150 仅 +1.3%（低于 5% 阈值），但跨 20,000 黄灯线 → 必须 exit 1!
        r_flip = run_gate("ledger", "check", str(led_file), str(led_root), "--threshold", "50")
        check("G8 负例: 跨黄灯线翻转压倒 --threshold 50，必报 exit 1", r_flip.returncode == 1, f"rc={r_flip.returncode} out={r_flip.stdout}")

        r_bad_th = run_gate("ledger", "check", str(led_file), str(led_root), "--threshold", "150")
        check("G8 负例: --threshold >100 报 exit 2", r_bad_th.returncode == 2, f"rc={r_bad_th.returncode}")

        r_norm = run_gate("ledger", "normalize", str(led_file), str(led_root))
        check("G8: ledger normalize 修正 KiB 脏值并返回 exit 0", r_norm.returncode == 0 and "10240" in r_norm.stdout, f"rc={r_norm.returncode} out={r_norm.stdout}")

        r_clean = run_gate("ledger", "check", str(led_file), str(led_root))
        check("G8 正例: normalize 后 ledger check 返回 exit 0", r_clean.returncode == 0, f"rc={r_clean.returncode} out={r_clean.stdout}")

        r_upd = run_gate(
            "ledger", "update",
            "--ledger", str(led_file), "--skills-root", str(led_root),
            "--name", "kib-skill", "--status", "已验收-已修复", "--version", "2.0.0",
            "--scope", "增量", "--coverage", "全流程", "--issues", "2", "--fixed", "2",
            "--note", "本轮验证通过",
        )
        upd_data = json.loads(led_file.read_text(encoding="utf-8"))
        kib_entry = [x for x in upd_data if x["name"] == "kib-skill"][0]
        check(
            "G8: ledger update 原子追加 note 且不增删条目",
            r_upd.returncode == 0 and len(upd_data) == 2 and "旧脏值 | 本轮验证通过" == kib_entry["note"],
            f"rc={r_upd.returncode} note={kib_entry.get('note')}",
        )

        # 缺文件 → exit 2
        upd_data.append({"name": "missing-skill", "version": "1.0.0", "size": 500})
        led_file.write_text(json.dumps(upd_data, ensure_ascii=False, indent=2), encoding="utf-8")
        r_miss = run_gate("ledger", "check", str(led_file), str(led_root))
        check("G8 负例: 台账含磁盘不存在 skill 报 exit 2（不报干净）", r_miss.returncode == 2, f"rc={r_miss.returncode}")

        # ------------------------------------------------------------------
        # G9: 退出码 2 契约
        # ------------------------------------------------------------------
        r_nodir = run_gate("check", str(tmp / "nonexistent"))
        check("G9: 不存在目录报 exit 2", r_nodir.returncode == 2, f"rc={r_nodir.returncode}")

        # ------------------------------------------------------------------
        # G11: 独立克隆目录（无 skills 祖先）不误扫本机默认库报同名遮蔽假阳性
        # ------------------------------------------------------------------
        standalone = tmp / "cloned-repo" / "skill-acceptance"
        wr(
            standalone,
            "SKILL.md",
            "---\nname: skill-acceptance\nversion: 3.0.2\ndescription: \"独立克隆目录防假阳性测试\"\n---\n# Standalone\n",
        )
        r_st = run_gate("check", str(standalone), "--strict", "--json")
        sd = json.loads(r_st.stdout)
        check(
            "G11: 独立克隆目录（同名于本机已装 skill）不静默扫本机库，exit 0 且标 standalone_dir",
            r_st.returncode == 0 and sd.get("standalone_dir") is True and not sd.get("duplicate_name"),
            f"rc={r_st.returncode} dupes={sd.get('duplicate_name')}",
        )

        # ------------------------------------------------------------------
        # G12: config.yaml external_dirs（如 skills-shared）自动识别为库内 skill，检出跨根遮蔽
        # ------------------------------------------------------------------
        fake_home = tmp / "fake_home"
        ext_pack = fake_home / ".hermes" / "skills-shared" / "authoring"
        wr(fake_home, ".hermes/config.yaml", f"skills:\n  external_dirs:\n    - {ext_pack}\n")
        wr(fake_home, ".hermes/skills/shared-one/SKILL.md", "---\nname: shared-one\nversion: 1.0.0\ndescription: \"本地重复\"\n---\n# Local\n")
        wr(ext_pack, "shared-one/SKILL.md", "---\nname: shared-one\nversion: 1.0.0\ndescription: \"共享层重复\"\n---\n# Shared\n")
        env_home = os.environ.copy()
        env_home["HOME"] = str(fake_home)
        r_ext = subprocess.run(
            [sys.executable, str(GATE), "check", str(ext_pack / "shared-one"), "--json"],
            capture_output=True, text=True, env=env_home,
        )
        ed = json.loads(r_ext.stdout)
        check(
            "G12: external_dirs 下 skill 自动识别非独立目录并检出跨根同名遮蔽 exit 1",
            r_ext.returncode == 1 and ed.get("standalone_dir") is False and bool(ed.get("duplicate_name")),
            f"rc={r_ext.returncode} standalone={ed.get('standalone_dir')} dupes={ed.get('duplicate_name')}",
        )

    # ------------------------------------------------------------------
        probe = skills / 'probe'
        header = '---\nname: probe\ndescription: example\n---\n'
        def run_probe(*opts):
            return run_gate('check', str(probe), '--strict', *opts)

        wr(probe, 'SKILL.md', header + '[a](references/shared-doc.md) [b](references/test.md)')
        result = run_probe('--extra-root', str(ext1), '--json')
        data = json.loads(result.stdout)
        check('G13: 同名外部文档与普通 test 文件不豁免本地断链',
              result.returncode == 1 and set(data['missing']) == {'test.md','shared-doc.md'}, result.stdout[:160])
        for flag in ('--skills-root','--extra-root'):
            result = run_probe(flag, str(tmp/'absent'))
            check('G14: 拒绝不存在的 '+flag, result.returncode == 2, result.stderr)
        wr(probe, 'scripts/tool.py', '"""--known"""\nimport argparse\np=argparse.ArgumentParser()\np.add_argument("--known")\np.parse_args()\n')
        example = '`python3 scripts/tool.py --known x --obsolete`'
        wr(probe, 'SKILL.md', header+example)
        result = run_probe()
        check('G15: 失效参数与严格模式结论', result.returncode == 1 and '--obsolete' in result.stdout and '严格模式不通过' in result.stdout, result.stdout[-220:])
        wr(probe, 'SKILL.md', header+'`python3 scripts/tool.py --known x && git status --porcelain`\n[ref](references/check.md)')
        wr(probe, 'references/check.md', 'aa')
        result = run_probe('--json')
        first = json.loads(result.stdout)
        check('G15: 不归入外部命令参数', result.returncode == 0, result.stdout[-180:])
        wr(probe, 'references/check.md', 'bb')
        second = json.loads(run_probe('--json').stdout)
        check('G16: 同长度参考变更可见', first['sha256']==second['sha256'] and first['input_sha256']!=second['input_sha256'], str(second['inputs']))
        wr(probe, 'references/check.md', '```\n/home/'+'demo/private\n```\n[a](test.md) [b](lost.md)')
        result = run_probe('--max-hits','1')
        check('G17: 围栏路径和断链摘要', '本机路径 1' in result.stdout and '省略 1 处' in result.stdout, result.stdout[-340:])
        data = json.loads(run_probe('--max-hits','1','--json').stdout)
        check('G17: JSON 断链不截断', len(data['broken_rel_links'])==2, str(data['broken_rel_links']))
        for record in ({'size':0},{'size':'bad'},{}):
            wr(tmp,'probe.json',json.dumps({'probe':record}))
            result = run_gate('ledger','check',str(tmp/'probe.json'),str(skills))
            check('G18: 未比对不得报可信 '+str(record),result.returncode==2 and '基线可信' not in result.stdout,result.stdout)

    # G10: 强制自指门禁（Dogfooding）
    # ------------------------------------------------------------------
    if not skip_self:
        r_self = run_gate("check", str(SELF_SKILL_DIR), "--deep", "--strict")
        check(
            "G10 自指门禁: 本 skill 自身通过 skill_gate.py check --deep --strict (exit 0)",
            r_self.returncode == 0,
            f"rc={r_self.returncode}\n{r_self.stdout}\n{r_self.stderr}",
        )

    print(f"\n== selftest 汇总: {PASS} 通过 / {FAIL} 失败 ==")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
