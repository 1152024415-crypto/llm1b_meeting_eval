import re
import unittest
from pathlib import Path


REPOSITORY = Path(__file__).resolve().parents[1]
SKILL_ROOT = REPOSITORY / "skills" / "meeting-scene-eval"


class DocumentationTests(unittest.TestCase):
    def test_readme_is_a_short_progressive_entrypoint(self) -> None:
        readme = (REPOSITORY / "README.md").read_text(encoding="utf-8")

        self.assertLessEqual(len(readme.splitlines()), 200)
        for link in (
            "docs/SPEC.md",
            "docs/OFFLINE_PACKAGE.md",
            "docs/RESULT_GUIDE.md",
        ):
            self.assertIn(link, readme)

    def test_agents_routes_internal_ai_to_project_skill(self) -> None:
        text = (REPOSITORY / "AGENTS.md").read_text(encoding="utf-8")

        self.assertIn("skills/meeting-scene-eval/SKILL.md", text)
        self.assertIn("不得修改", text)
        self.assertIn("不得在提示词", text)
        self.assertIn("Python", text)
        self.assertIn("PowerShell", text)

    def test_skill_has_valid_frontmatter_and_six_task_routes(self) -> None:
        text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        match = re.match(r"---\n(?P<header>.*?)\n---\n", text, re.DOTALL)

        self.assertIsNotNone(match)
        header = match.group("header")
        self.assertIn("name: meeting-scene-eval", header)
        self.assertRegex(header, r"(?m)^description: Use when\b")
        self.assertLessEqual(len(text.splitlines()), 180)
        for reference in (
            "data-layout.md",
            "prompt-contract.md",
            "inference-runbook.md",
            "output-format.md",
            "troubleshooting.md",
            "development.md",
        ):
            self.assertIn(f"references/{reference}", text)

    def test_skill_relative_markdown_links_exist(self) -> None:
        for markdown in SKILL_ROOT.rglob("*.md"):
            text = markdown.read_text(encoding="utf-8")
            for target in re.findall(r"\[[^]]+\]\(([^)]+)\)", text):
                if "://" in target or target.startswith("#"):
                    continue
                resolved = (markdown.parent / target.split("#", 1)[0]).resolve()
                self.assertTrue(resolved.exists(), f"{markdown}: {target}")

    def test_skill_interface_is_readable_and_invokable(self) -> None:
        text = (SKILL_ROOT / "agents" / "openai.yaml").read_text(encoding="utf-8")

        self.assertIn('display_name: "会议场景离线评测"', text)
        self.assertIn("$meeting-scene-eval", text)

    def test_each_reference_declares_when_to_read_and_skip(self) -> None:
        references = SKILL_ROOT / "references"
        self.assertEqual(len(list(references.glob("*.md"))), 6)
        for markdown in references.glob("*.md"):
            text = markdown.read_text(encoding="utf-8")
            self.assertIn("## 何时读取", text, markdown.name)
            self.assertIn("## 不需要读取的情况", text, markdown.name)

    def test_user_docs_state_evaluation_limits(self) -> None:
        for relative in ("README.md", "docs/SPEC.md", "docs/RESULT_GUIDE.md"):
            text = (REPOSITORY / relative).read_text(encoding="utf-8")
            self.assertIn("没有负样本", text, relative)
            self.assertIn("不能称为准确率", text, relative)
            self.assertIn("未经校准", text, relative)

    def test_current_user_docs_describe_qwen35_2b_q4_model(self) -> None:
        for relative in (
            "README.md",
            "docs/SPEC.md",
            "docs/OFFLINE_PACKAGE.md",
        ):
            text = (REPOSITORY / relative).read_text(encoding="utf-8")
            self.assertIn("Qwen3.5-2B", text, relative)
            self.assertIn("Q4_K_M", text, relative)
            self.assertNotIn("默认模型：Qwen3.5-0.8B", text, relative)


if __name__ == "__main__":
    unittest.main()
