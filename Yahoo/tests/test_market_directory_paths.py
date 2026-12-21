import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

MODEL_DIR = Path(__file__).resolve().parents[1] / "Yahoo_model"
sys.path.insert(0, str(MODEL_DIR))
import Yahoo_config  # noqa: E402


class MarketDirectoryPathTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name) / "raw_data"
        self.root.mkdir()
        self.root_patch = patch.object(Yahoo_config, "RAW_DATA_ROOT", self.root)
        self.root_patch.start()

    def tearDown(self):
        self.root_patch.stop()
        self.temp_dir.cleanup()

    def test_downloader_and_model_share_canonical_snp_path(self):
        market = Yahoo_config.DOWNLOAD_COUNTRY_MARKETS["Snp500_Ru1000"]
        download_dir = Yahoo_config.market_data_dir(market, "209912")
        model_candidates = Yahoo_config.market_data_dir_candidates("SnP", "209912")

        self.assertEqual(download_dir.name, "SnP.209912")
        self.assertEqual(model_candidates[0], download_dir)

    def test_legacy_snp_directory_is_read_without_renaming_or_redownloading(self):
        legacy_dir = self.root / "Snp.209912"
        legacy_dir.mkdir()
        ticker_file = legacy_dir / "TEST.csv"
        ticker_file.write_text("Date,Close\n2099-12-31,1\n", encoding="utf-8")

        existing_dirs = Yahoo_config.existing_market_data_dirs("SnP", "209912")
        existing_file = Yahoo_config.find_market_data_file("SnP", "209912", "TEST.csv")
        canonical_dir = Yahoo_config.market_data_dir("SnP", "209912")

        self.assertEqual(existing_dirs, (legacy_dir,))
        self.assertEqual(existing_file, ticker_file)
        self.assertFalse(canonical_dir.exists())
        self.assertTrue(ticker_file.is_file())

    @unittest.skipUnless(os.name == "posix", "Case-distinct directory test requires Linux/POSIX")
    def test_linux_keeps_snp_and_snp_as_distinct_directories_and_prefers_canonical(self):
        legacy_dir = self.root / "Snp.209912"
        canonical_dir = self.root / "SnP.209912"
        legacy_dir.mkdir()
        canonical_dir.mkdir()
        legacy_file = legacy_dir / "TEST.csv"
        canonical_file = canonical_dir / "TEST.csv"
        legacy_file.write_text("legacy", encoding="utf-8")
        canonical_file.write_text("canonical", encoding="utf-8")

        self.assertEqual(
            Yahoo_config.existing_market_data_dirs("SnP", "209912"),
            (canonical_dir, legacy_dir),
        )
        self.assertEqual(
            Yahoo_config.find_market_data_file("SnP", "209912", "TEST.csv"),
            canonical_file,
        )
        self.assertEqual(legacy_file.read_text(encoding="utf-8"), "legacy")

    def test_other_markets_use_matching_canonical_directory_names(self):
        expected = {
            "Shanghai_Shenzhen": "China.209912",
            "TSX": "TSX.209912",
        }
        for download_country, directory_name in expected.items():
            market = Yahoo_config.DOWNLOAD_COUNTRY_MARKETS[download_country]
            self.assertEqual(Yahoo_config.market_data_dir(market, "209912").name, directory_name)


if __name__ == "__main__":
    unittest.main()
