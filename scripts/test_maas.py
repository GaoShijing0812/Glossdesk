"""Test the MaaS client and its integration with Translator / Pipeline.

  python scripts/test_maas.py --mock                     # offline: start local mock and test
  python scripts/test_maas.py --endpoint URL --key KEY --model NAME   # real MaaS connectivity
  # or set GLOSSDESK_MAAS_ENDPOINT / _API_KEY / _MODEL and run without args
"""
from __future__ import annotations

import argparse
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from glossdesk.maas import MaasConfig, MaasTranslator  # noqa: E402
from glossdesk.translate import Translator  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--endpoint", default="")
    ap.add_argument("--key", default="")
    ap.add_argument("--model", default="")
    args = ap.parse_args()

    if args.mock:
        import mock_maas  # scripts dir is on sys.path when run as script

        threading.Thread(target=lambda: mock_maas.serve(9009), daemon=True).start()
        time.sleep(0.4)
        cfg = MaasConfig(endpoint="http://127.0.0.1:9009/v1", api_key="test-key", model="mock")
    else:
        cfg = MaasConfig.from_env()
        if args.endpoint:
            cfg.endpoint = args.endpoint
        if args.key:
            cfg.api_key = args.key
        if args.model:
            cfg.model = args.model

    print("endpoint:", cfg.endpoint, "| model:", cfg.model, "| configured:", cfg.configured)
    translator = MaasTranslator(cfg)
    ok, msg = translator.test_connection()
    print("connection:", ok, "|", msg)
    if not ok and not args.mock:
        print("请检查 Endpoint / API Key / 模型名，或网络是否可达华为云 MaaS。")
        return 1

    sample = ["General", "Network Settings", "Connection timed out. Retry?"]
    print("maas.translate:", translator.translate(sample, "en", "zh"))

    tr = Translator("maas", maas_config=cfg)
    print("Translator(maas) batch:", tr.translate_batch(["Settings", "Appearance"]))
    print("MAAS TEST OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
