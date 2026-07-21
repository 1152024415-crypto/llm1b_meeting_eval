import tempfile
import unittest
from pathlib import Path

from meeting_eval.prompting import (
    PromptError,
    load_prompt_template,
    render_format_repair,
    render_prompt,
)


class PromptingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.template = (
            "请先独立总结现实场景，再判断是否正在开会。\n"
            "{{ASR_TEXT}}\n"
            "总结：\n开会？：\n置信度："
        )

    def test_render_inserts_only_asr_text(self) -> None:
        rendered = render_prompt(self.template, "项目讨论正文")

        self.assertIn("项目讨论正文", rendered)
        self.assertNotIn("{{ASR_TEXT}}", rendered)
        self.assertNotIn("2madd12db", rendered)
        self.assertLess(rendered.index("独立总结"), rendered.index("是否正在开会"))

    def test_load_requires_exactly_one_placeholder(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "prompt.txt"
            path.write_text("没有变量", encoding="utf-8")
            with self.assertRaisesRegex(PromptError, "ASR_TEXT"):
                load_prompt_template(path)

            path.write_text("{{ASR_TEXT}} 和 {{ASR_TEXT}}", encoding="utf-8")
            with self.assertRaisesRegex(PromptError, "一次"):
                load_prompt_template(path)

    def test_repair_prompt_preserves_semantic_judgment(self) -> None:
        repair = render_format_repair("判断为会议，八成可信")

        self.assertIn("不得重新判断", repair)
        self.assertIn("判断为会议，八成可信", repair)
        self.assertIn("总结：", repair)
        self.assertIn("开会？：", repair)
        self.assertIn("置信度：", repair)

    def test_production_prompt_is_bounded_for_small_models(self) -> None:
        prompt_path = Path(__file__).resolve().parents[1] / "prompts/meeting_scene_v1.txt"
        prompt = prompt_path.read_text(encoding="utf-8")

        self.assertIn("总结不超过 60 个汉字", prompt)
        self.assertIn("不要展示思考过程", prompt)
        self.assertIn("不要重复", prompt)


if __name__ == "__main__":
    unittest.main()
