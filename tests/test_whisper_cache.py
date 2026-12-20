# -*- coding: utf-8 -*-
import os
import tempfile
import unittest
from contextlib import redirect_stderr
from io import StringIO

from music_evidence_engine.legacy.analyze import (
    _resolve_whisper_target,
    _whisper_cache_size,
)


def _touch(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(b"")


class WhisperCacheTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def _flat(self, size):
        d = os.path.join(self.root, size)
        _touch(os.path.join(d, "model.bin"))
        return d

    def _hf(self, repo, snapshot="a1b2c3", ref=True, model_bin=True):
        base = os.path.join(self.root, "models--" + repo)
        snap = os.path.join(base, "snapshots", snapshot)
        if model_bin:
            _touch(os.path.join(snap, "model.bin"))
        else:
            os.makedirs(snap, exist_ok=True)
        if ref:
            _touch(os.path.join(base, "refs", "main"))
            with open(os.path.join(base, "refs", "main"), "w", encoding="utf-8") as fh:
                fh.write(snapshot)
        return snap

    def test_cache_size_parsing(self):
        self.assertEqual(
            _whisper_cache_size("models--Systran--faster-whisper-base"), "base")
        self.assertEqual(
            _whisper_cache_size("models--mobiuslabsgmbh--faster-whisper-large-v3-turbo"),
            "large-v3-turbo")
        self.assertIsNone(_whisper_cache_size("models--Systran--faster-whisper-"))
        self.assertIsNone(_whisper_cache_size("models--Systran--something-else"))
        self.assertIsNone(_whisper_cache_size("base"))

    def test_flat_layout_still_wins(self):
        flat = self._flat("base")
        target, used = _resolve_whisper_target("base", self.root)
        self.assertEqual(target, flat)
        self.assertEqual(used, "base")

    def test_hf_cache_snapshot_for_requested_size(self):
        snap = self._hf("Systran--faster-whisper-base")
        target, used = _resolve_whisper_target("base", self.root)
        self.assertEqual(os.path.normcase(target), os.path.normcase(snap))
        self.assertEqual(used, "base")

    def test_refs_main_preferred_over_directory_listing(self):
        old = self._hf("Systran--faster-whisper-base", snapshot="aaa", ref=False)
        cur = self._hf("Systran--faster-whisper-base", snapshot="zzz", ref=False)
        base = os.path.join(self.root, "models--Systran--faster-whisper-base")
        _touch(os.path.join(base, "refs", "main"))
        with open(os.path.join(base, "refs", "main"), "w", encoding="utf-8") as fh:
            fh.write("aaa")
        target, _ = _resolve_whisper_target("base", self.root)
        self.assertEqual(os.path.normcase(target), os.path.normcase(old))
        self.assertNotEqual(os.path.normcase(target), os.path.normcase(cur))

    def test_snapshot_without_model_bin_is_ignored(self):
        self._hf("Systran--faster-whisper-base", model_bin=False)
        target, used = _resolve_whisper_target("base", self.root)
        self.assertEqual((target, used), ("base", "base"))

    def test_falls_back_to_other_cached_size(self):
        snap = self._hf("mobiuslabsgmbh--faster-whisper-large-v3-turbo")
        err = StringIO()
        with redirect_stderr(err):
            target, used = _resolve_whisper_target("base", self.root)
        self.assertEqual(os.path.normcase(target), os.path.normcase(snap))
        self.assertEqual(used, "large-v3-turbo")
        self.assertIn("large-v3-turbo", err.getvalue())

    def test_requested_size_wins_over_other_cached_sizes(self):
        small = self._hf("Systran--faster-whisper-small")
        self._hf("mobiuslabsgmbh--faster-whisper-large-v3-turbo")
        target, used = _resolve_whisper_target("small", self.root)
        self.assertEqual(os.path.normcase(target), os.path.normcase(small))
        self.assertEqual(used, "small")

    def test_preference_order_when_only_other_sizes_are_cached(self):
        self._hf("Systran--faster-whisper-tiny")
        turbo = self._hf("mobiuslabsgmbh--faster-whisper-large-v3-turbo")
        with redirect_stderr(StringIO()):
            target, used = _resolve_whisper_target("base", self.root)
        self.assertEqual(os.path.normcase(target), os.path.normcase(turbo))
        self.assertEqual(used, "large-v3-turbo")

    def test_no_cache_returns_model_name(self):
        target, used = _resolve_whisper_target("base", self.root)
        self.assertEqual((target, used), ("base", "base"))

    def test_missing_root_returns_model_name(self):
        target, used = _resolve_whisper_target(
            "base", os.path.join(self.root, "does-not-exist"))
        self.assertEqual((target, used), ("base", "base"))


if __name__ == "__main__":
    unittest.main()
