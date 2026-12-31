"""Opt-in software rendering for the CPU-only scientific verification suite."""
import os

import pytest


@pytest.fixture(scope="session", autouse=True)
def software_rendering():
    """Keep the application's WebGL tests active on a software renderer when GPU use is excluded."""
    if os.getenv("ATLAS_CPU_ONLY") != "1":
        yield
        return
    from playwright.sync_api import BrowserType

    launch = BrowserType.launch

    def software_browser(self, **options):
        # Chromium's SwiftShader implements WebGL on CPU.
        # https://chromium.googlesource.com/chromium/src/+/main/docs/gpu/swiftshader.md
        args = list(options.pop("args", None) or [])
        args.extend(["--disable-gpu", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                     "--disable-accelerated-video-decode", "--disable-accelerated-video-encode"])
        return launch(self, args=list(dict.fromkeys(args)), **options)

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("CUDA_VISIBLE_DEVICES", "-1")
        patch.setattr(BrowserType, "launch", software_browser)
        yield
