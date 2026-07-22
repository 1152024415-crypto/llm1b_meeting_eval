import importlib.util
import unittest
from pathlib import Path


REPOSITORY = Path(__file__).resolve().parents[1]
BUILDER_PATH = REPOSITORY / "scripts" / "build_qwen35_2b_model.py"


class ModelBuilderTests(unittest.TestCase):
    def test_builder_script_exists(self) -> None:
        self.assertTrue(BUILDER_PATH.is_file())

    def test_commands_pin_text_trunk_and_q4_k_m(self) -> None:
        if not BUILDER_PATH.is_file():
            self.skipTest("builder not implemented yet")
        spec = importlib.util.spec_from_file_location("model_builder", BUILDER_PATH)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        conversion = module.conversion_command(
            Path("python.exe"),
            Path("convert_hf_to_gguf.py"),
            Path("source"),
            Path("model-f16.gguf"),
        )
        quantize = module.quantize_command(
            Path("llama-quantize.exe"),
            Path("model-f16.gguf"),
            Path("model-q4.gguf"),
        )

        self.assertIn("--no-mtp", conversion)
        self.assertIn("f16", conversion)
        self.assertNotIn("--mmproj", conversion)
        self.assertNotIn("--mtp", conversion)
        self.assertEqual(quantize[-1], "Q4_K_M")


if __name__ == "__main__":
    unittest.main()
