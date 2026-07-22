import hashlib
import json
import subprocess
import tempfile
import unittest
import urllib.parse
import zipfile
from pathlib import Path


REPOSITORY = Path(__file__).resolve().parents[1]


class DistributionTests(unittest.TestCase):
    def test_dependency_manifest_is_pinned_to_official_sources(self) -> None:
        payload = json.loads(
            (REPOSITORY / "scripts/dependencies.json").read_text(encoding="utf-8")
        )

        self.assertEqual(payload["schema_version"], 2)
        self.assertEqual(payload["bundle_name"], "llm1b_meeting_eval-offline")
        self.assertEqual(payload["bundle_version"], "0.3.0")
        dependencies = payload["dependencies"]
        self.assertEqual(
            {item["id"] for item in dependencies},
            {"python", "llama", "model", "llama_license", "model_license"},
        )
        allowed_hosts = {
            "github.com",
            "huggingface.co",
            "raw.githubusercontent.com",
            "www.python.org",
            "docs.python.org",
        }
        for item in dependencies:
            self.assertGreater(item["size"], 0)
            self.assertRegex(item["sha256"], r"^[0-9a-f]{64}$")
            self.assertIn(urllib.parse.urlsplit(item["url"]).hostname, allowed_hosts)
            self.assertIn(
                urllib.parse.urlsplit(item["license_url"]).hostname,
                allowed_hosts,
            )

        model = next(item for item in dependencies if item["id"] == "model")
        self.assertEqual(model["name"], "Qwen3.5-2B Q4_K_M")
        self.assertEqual(
            model["version"],
            "15852e8c16360a2fea060d615a32b45270f8a8fc+b9637+Q4_K_M",
        )
        self.assertEqual(model["file_name"], "Qwen3.5-2B-Q4_K_M.gguf")
        self.assertEqual(model["source_revision"], "15852e8c16360a2fea060d615a32b45270f8a8fc")
        self.assertEqual(model["builder_version"], "b9637")
        self.assertEqual(model["builder_commit"], "aedb2a5e9ca3d4064148bbb919e0ddc0c1b70ab3")
        self.assertEqual(model["quantization"], "Q4_K_M")
        self.assertEqual(model["kind"], "generated")
        self.assertEqual(model["size"], 1_274_396_160)
        self.assertEqual(
            model["sha256"],
            "7217a0fc69ea4f201fd9abe05361ccfd4d7537cd5f1c605711cd6a6568902e8d",
        )
        self.assertIn(model["source_revision"], model["url"])
        self.assertIn("Qwen3.5-2B", model["url"])
        source_weights = next(
            item for item in model["source_files"]
            if item["file_name"].endswith(".safetensors")
        )
        self.assertEqual(source_weights["size"], 4_548_221_488)
        self.assertEqual(
            source_weights["sha256"],
            "aa33250c4fc64891ddfaba3a314fd9542ea371843c387178b425fbcc5ed680b1",
        )

        model_license = next(
            item for item in dependencies if item["id"] == "model_license"
        )
        self.assertEqual(model_license["file_name"], "Qwen3.5-LICENSE.txt")
        self.assertEqual(
            model_license["version"],
            "15852e8c16360a2fea060d615a32b45270f8a8fc",
        )
        self.assertEqual(model_license["size"], 11_544)
        self.assertEqual(
            model_license["sha256"],
            "bbedc3fda3305820b977265f01b8619d87570a6739de3a5582c3464840f1e57a",
        )

    def test_windows_entrypoint_only_delegates_to_python(self) -> None:
        text = (REPOSITORY / "run.bat").read_text(encoding="utf-8")

        self.assertIn("%~dp0scripts\\run.py", text)
        self.assertIn("%*", text)
        self.assertNotIn("powershell", text.casefold())

    def test_private_and_large_directories_are_git_ignored(self) -> None:
        patterns = (REPOSITORY / ".gitignore").read_text(encoding="utf-8").splitlines()

        for required in ("data/", "models/", "runtime/", "results/", "dist/", "*.gguf"):
            self.assertIn(required, patterns)

    def test_python_distribution_scripts_compile(self) -> None:
        for relative in (
            "scripts/run.py",
            "scripts/test.py",
            "scripts/prepare_offline.py",
            "scripts/build_qwen35_2b_model.py",
            "scripts/verify_bundle.py",
        ):
            command = [
                "python",
                "-m",
                "py_compile",
                str(REPOSITORY / relative),
            ]
            completed = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(completed.returncode, 0, completed.stderr)

    def test_distribution_has_no_powershell_business_scripts(self) -> None:
        self.assertEqual(list((REPOSITORY / "scripts").glob("*.ps1")), [])

    def test_cached_fixture_builds_and_tamper_is_detected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cache = root / "cache"
            output = root / "output"
            cache.mkdir()
            self._write_zip(
                cache / "python.zip",
                {"python.exe": b"fake-python", "python311._pth": b"python311.zip\n.\n"},
            )
            self._write_zip(
                cache / "llama.zip",
                {"llama-server.exe": b"fake-llama", "ggml.dll": b"fake-dll"},
            )
            (cache / "model.gguf").write_bytes(b"fake-model")
            (cache / "llama-license.txt").write_bytes(b"fake-llama-license")
            (cache / "model-license.txt").write_bytes(b"fake-model-license")
            dependencies_path = root / "dependencies.json"
            dependencies_path.write_text(
                json.dumps(
                    {
                        "schema_version": 2,
                        "bundle_name": "llm1b_meeting_eval-offline",
                        "bundle_version": "test",
                        "dependencies": [
                            self._dependency("python", "python.zip", cache),
                            self._dependency("llama", "llama.zip", cache),
                            self._dependency("model", "model.gguf", cache),
                            self._dependency("llama_license", "llama-license.txt", cache),
                            self._dependency("model_license", "model-license.txt", cache),
                        ],
                    }
                ),
                encoding="utf-8",
            )
            prepare = subprocess.run(
                [
                    "python",
                    str(REPOSITORY / "scripts/prepare_offline.py"),
                    "--dependencies",
                    str(dependencies_path),
                    "--cache-dir",
                    str(cache),
                    "--output-dir",
                    str(output),
                    "--skip-download",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(prepare.returncode, 0, prepare.stdout + prepare.stderr)
            bundle = output / "llm1b_meeting_eval-offline"
            for relative in (
                "run.bat",
                "README.md",
                "docs/OFFLINE_PACKAGE.md",
                "skills/meeting-scene-eval/SKILL.md",
                "scripts/test.py",
                "tests/test_distribution.py",
                "src/meeting_eval/cli.py",
                "runtime/python/python.exe",
                "runtime/llama/llama-server.exe",
                "models/model.gguf",
                "third_party/licenses/llama.cpp-LICENSE.txt",
                "third_party/licenses/Qwen3.5-LICENSE.txt",
                "bundle-manifest.json",
            ):
                self.assertTrue((bundle / relative).exists(), relative)

            (bundle / "models/model.gguf").write_bytes(b"tampered")
            verify = subprocess.run(
                [
                    "python",
                    str(REPOSITORY / "scripts/verify_bundle.py"),
                    "--bundle-root",
                    str(bundle),
                ],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(verify.returncode, 0)
            self.assertIn("SHA-256", verify.stdout + verify.stderr)

            archive_path = output / "llm1b_meeting_eval-offline-test.zip"
            extracted = root / "extracted"
            with zipfile.ZipFile(archive_path) as archive:
                archive.extractall(extracted)
            extracted_bundle = extracted / "llm1b_meeting_eval-offline"
            for condition in ("2m", "2madd12db", "5m", "5madd12db"):
                self.assertTrue(
                    (extracted_bundle / "data" / condition).is_dir(),
                    f"archive omitted empty data/{condition}",
                )

    def test_missing_generated_model_points_to_builder(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cache = root / "cache"
            output = root / "output"
            cache.mkdir()
            self._write_zip(
                cache / "python.zip",
                {"python.exe": b"fake-python", "python311._pth": b"python311.zip\n.\n"},
            )
            self._write_zip(cache / "llama.zip", {"llama-server.exe": b"fake"})
            (cache / "llama-license.txt").write_bytes(b"llama-license")
            (cache / "model-license.txt").write_bytes(b"model-license")
            dependencies = [
                self._dependency("python", "python.zip", cache),
                self._dependency("llama", "llama.zip", cache),
                {
                    "id": "model",
                    "name": "generated-model",
                    "version": "test",
                    "file_name": "missing.gguf",
                    "url": "https://huggingface.co/Qwen/Qwen3.5-2B/tree/revision",
                    "sha256": "0" * 64,
                    "size": 1,
                    "license_url": "https://huggingface.co/Qwen/Qwen3.5-2B/blob/revision/LICENSE",
                    "kind": "generated",
                },
                self._dependency("llama_license", "llama-license.txt", cache),
                self._dependency("model_license", "model-license.txt", cache),
            ]
            manifest = root / "dependencies.json"
            manifest.write_text(
                json.dumps(
                    {
                        "schema_version": 2,
                        "bundle_name": "llm1b-meeting-eval-offline",
                        "bundle_version": "test",
                        "dependencies": dependencies,
                    }
                ),
                encoding="utf-8",
            )

            completed = subprocess.run(
                [
                    "python",
                    str(REPOSITORY / "scripts/prepare_offline.py"),
                    "--dependencies",
                    str(manifest),
                    "--cache-dir",
                    str(cache),
                    "--output-dir",
                    str(output),
                    "--no-archive",
                ],
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("build_qwen35_2b_model.py", completed.stdout + completed.stderr)

    @staticmethod
    def _write_zip(path: Path, files: dict[str, bytes]) -> None:
        with zipfile.ZipFile(path, "w") as archive:
            for name, content in files.items():
                archive.writestr(name, content)

    @staticmethod
    def _dependency(identifier: str, filename: str, cache: Path) -> dict[str, object]:
        source = cache / filename
        return {
            "id": identifier,
            "name": f"fixture-{identifier}",
            "version": "test",
            "file_name": filename,
            "url": f"https://www.python.org/{filename}",
            "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "size": source.stat().st_size,
            "license_url": "https://docs.python.org/3/license.html",
            "kind": "zip" if filename.endswith(".zip") else "file",
        }


if __name__ == "__main__":
    unittest.main()
