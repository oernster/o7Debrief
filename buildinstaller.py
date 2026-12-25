#!/usr/bin/env python3
"""Build the o7Debrief Windows installer.

This mirrors the author's installer approach: a self-contained GUI installer
executable that carries the built application as an embedded payload plus the
LICENSE text. The installer UI is a PySide6 program compiled with Nuitka (the
same toolchain used for the application itself and for EDColonisationAsst's GUI
installer), so end users get a single double-clickable setup binary with no
external installer framework (no Inno Setup / NSIS) required.

Two-step workflow (run from the project root):

    1) Build the app bundle:   python buildexe.py
    2) Build the installer:     python buildinstaller.py

Step 2 reads the standalone bundle produced by step 1, stages it (together with
the LICENSE) as the installer payload, then compiles the installer UI into a
single onefile executable.

Like buildexe.py, this stamps the published site from VERSION before it builds,
so stamping is a build rule rather than a step someone has to remember.

The installer itself is the ``installer`` package, entered through the script
named by INSTALLER_ENTRY below (installer_main.py at the repository root); it is
out of scope here, since this script only compiles and packages it. That program
reads the bundled payload directory (PAYLOAD_DIR_NAME) plus LICENSE, then
deploys the app to a per-user location.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import refresh_example_report
import stamp_version

# --- Project identity (single source of truth for installer metadata) -------
APP_DISPLAY_NAME = "o7Debrief"
APP_DESCRIPTION = "Commander Mission Debrief"
APP_AUTHOR = "Oliver Ernster"
INSTALLER_NAME = "o7DebriefSetup"

# Repository layout, resolved relative to this script.
PROJECT_ROOT = Path(__file__).resolve().parent
ENTRY_STEM = "main"  # buildexe.py compiles main.py, so the bundle is main.dist.
APP_BUNDLE_DIR = PROJECT_ROOT / "dist" / f"{ENTRY_STEM}.dist"
LICENSE_FILE = PROJECT_ROOT / "LICENSE"
GPL_FILE = PROJECT_ROOT / "LICENSE-GPL-3.0.txt"
ICON_FILE = PROJECT_ROOT / "assets" / "o7debrief.ico"
VERSION_FILE = PROJECT_ROOT / "VERSION"

# Installer entry point. This PySide6 program is not created by this build
# tooling, which only compiles and packages it.
#
# The entry script sits at the repository root rather than inside the package:
# a script is compiled with its own directory on the module search path, so
# compiling installer/app.py directly would leave the ``installer.*`` imports
# unresolvable. Compiling from the root gives Nuitka the same layout it
# reproduces in the bundle.
INSTALLER_DIR = PROJECT_ROOT / "installer"
INSTALLER_ENTRY = PROJECT_ROOT / "installer_main.py"
INSTALLER_PACKAGE = "installer"

# Staging + output locations. The installer is compiled into a temporary dist
# folder and then moved into place, so a running copy of an older installer
# cannot break the build mid-compile (mirrors ClearBudget/buildinstaller.py).
PAYLOAD_DIR_NAME = "payload"
PAYLOAD_STAGE_DIR = INSTALLER_DIR / PAYLOAD_DIR_NAME
FINAL_DIST_DIR = PROJECT_ROOT / "dist-installer"
TEMP_DIST_DIR = PROJECT_ROOT / "dist-installer.build"

# Structural defaults. The version fallback is a sentinel rather than a
# plausible number: if VERSION cannot be read, the build must ship something no
# one mistakes for a release.
DEFAULT_VERSION = "0.0.0-dev"
DEFAULT_JOBS = 1
PE_VERSION_PARTS = 4
PE_VERSION_PAD_VALUE = "0"
CONSOLE_MODE = "disable"

# Retry parameters for deleting a file briefly locked by AV/Explorer.
UNLINK_ATTEMPTS = 20
UNLINK_DELAY_SECONDS = 0.15


def read_version() -> str:
    """Return the project version from the VERSION file, else a safe default."""
    try:
        version = VERSION_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        version = ""
    return version or DEFAULT_VERSION


def to_pe_version(version: str) -> str:
    """Normalise a semantic version into the 4-part numeric form Nuitka wants."""
    numeric_parts: list[str] = []
    for raw_part in version.split("."):
        digits = "".join(ch for ch in raw_part if ch.isdigit())
        numeric_parts.append(digits if digits else PE_VERSION_PAD_VALUE)
        if len(numeric_parts) == PE_VERSION_PARTS:
            break
    while len(numeric_parts) < PE_VERSION_PARTS:
        numeric_parts.append(PE_VERSION_PAD_VALUE)
    return ".".join(numeric_parts)


def resolve_python() -> str:
    """Return the interpreter to drive Nuitka (prefer the project venv)."""
    venv_python = PROJECT_ROOT / "venv" / "Scripts" / "python.exe"
    if venv_python.exists():
        return str(venv_python)
    return sys.executable


def parallel_jobs() -> str:
    """Return the number of parallel compile jobs as a string."""
    return str(os.cpu_count() or DEFAULT_JOBS)


def copyright_text() -> str:
    """Return the copyright string embedded in the PE version resource."""
    return f"Copyright {APP_AUTHOR}"


def require_windows() -> None:
    if os.name != "nt":
        raise SystemExit("[buildinstaller] buildinstaller.py is Windows-only.")


def retry_unlink(path: Path) -> None:
    """Delete a file that may be briefly locked by AV/Explorer."""
    if not path.exists():
        return
    last_exc: Exception | None = None
    for _ in range(UNLINK_ATTEMPTS):
        try:
            path.unlink(missing_ok=True)
            return
        except OSError as exc:
            last_exc = exc
            time.sleep(UNLINK_DELAY_SECONDS)
    if last_exc:
        raise last_exc


def replace_file(src: Path, dst: Path) -> None:
    """Replace dst with src, tolerating a locked destination on Windows."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        retry_unlink(dst)
    shutil.move(str(src), str(dst))


def stage_payload() -> None:
    """Stage the built app bundle and LICENSE into the installer payload dir.

    The payload directory is rebuilt from scratch every run so a stale bundle
    from a previous build cannot ship inside the installer.
    """
    if not APP_BUNDLE_DIR.exists():
        raise SystemExit(
            f"[buildinstaller] App bundle not found at {APP_BUNDLE_DIR}.\n"
            "Run `python buildexe.py` first to produce the standalone bundle."
        )

    if PAYLOAD_STAGE_DIR.exists():
        shutil.rmtree(PAYLOAD_STAGE_DIR, ignore_errors=True)
    PAYLOAD_STAGE_DIR.mkdir(parents=True, exist_ok=True)

    bundle_dst = PAYLOAD_STAGE_DIR / APP_DISPLAY_NAME
    print(f"[buildinstaller] Staging app bundle: {APP_BUNDLE_DIR} -> {bundle_dst}")
    shutil.copytree(APP_BUNDLE_DIR, bundle_dst)

    # Nuitka's onefile build strips loose executables and DLLs from an included
    # data directory; the staged bundle above therefore ships only the app's
    # non-binary files (enough for the installer UI). Archive the full bundle
    # into a single zip too: a zip is opaque data that Nuitka embeds verbatim
    # and the installer extracts it on deploy to restore the exe and its DLLs.
    archive_path = shutil.make_archive(
        str(bundle_dst), "zip", root_dir=str(APP_BUNDLE_DIR)
    )
    print(f"[buildinstaller] Archived bundle for deploy: {archive_path}")

    if LICENSE_FILE.exists():
        shutil.copy2(LICENSE_FILE, PAYLOAD_STAGE_DIR / "LICENSE")
        print(f"[buildinstaller] Staged LICENSE into payload from {LICENSE_FILE}")
    else:
        print(f"[buildinstaller] WARNING: LICENSE not found at {LICENSE_FILE}.")


def build_installer() -> int:
    """Compile the installer UI into a onefile executable. Returns a code."""
    require_windows()

    if not INSTALLER_ENTRY.exists():
        raise SystemExit(
            f"[buildinstaller] Installer UI entry script not found at "
            f"{INSTALLER_ENTRY}.\n"
            "Expected the PySide6 installer UI there. This build tooling "
            "compiles and packages it but does not create it."
        )

    stamped = stamp_version.main([])
    if stamped != 0:
        raise SystemExit("[buildinstaller] Version stamping failed.")

    if refresh_example_report.main([]) != 0:
        raise SystemExit("[buildinstaller] Example report refresh failed.")

    version = read_version()
    pe_version = to_pe_version(version)
    python_exe = resolve_python()
    jobs = parallel_jobs()

    print(
        f"[buildinstaller] Building {INSTALLER_NAME} for {APP_DISPLAY_NAME} {version}"
    )
    print(f"[buildinstaller] Installer UI: {INSTALLER_ENTRY}")
    print(f"[buildinstaller] Python: {python_exe}")
    print(f"[buildinstaller] Parallel jobs: {jobs}")

    # 1) Stage the payload (built app bundle + LICENSE).
    stage_payload()

    # 2) Reset temporary build/output locations.
    for path in (TEMP_DIST_DIR,):
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)

    nuitka_args: list[str] = [
        python_exe,
        "-m",
        "nuitka",
        "--onefile",
        "--assume-yes-for-downloads",
        "--enable-plugin=pyside6",
        f"--jobs={jobs}",
        f"--windows-console-mode={CONSOLE_MODE}",
        f"--output-dir={TEMP_DIST_DIR}",
        f"--output-filename={INSTALLER_NAME}.exe",
        # Windows PE version metadata for the installer binary.
        f"--company-name={APP_AUTHOR}",
        f"--product-name={APP_DISPLAY_NAME} Setup",
        f"--file-version={pe_version}",
        f"--product-version={pe_version}",
        f"--file-description={APP_DESCRIPTION} Installer",
        f"--copyright={copyright_text()}",
        # Compile the whole installer package, not only what the entry script
        # reaches statically.
        f"--include-package={INSTALLER_PACKAGE}",
        # Embed the staged payload (app bundle + LICENSE) inside the installer,
        # under the package directory. The installer resolves its payload
        # relative to the installer package in both source and compiled runs,
        # so both find it in the same place.
        (
            f"--include-data-dir={PAYLOAD_STAGE_DIR}"
            f"={INSTALLER_PACKAGE}/{PAYLOAD_DIR_NAME}"
        ),
    ]

    if ICON_FILE.exists():
        nuitka_args.append(f"--windows-icon-from-ico={ICON_FILE}")
        print(f"[buildinstaller] Icon: {ICON_FILE}")
    else:
        print(
            f"[buildinstaller] WARNING: icon not found at {ICON_FILE}; "
            "building installer without an embedded icon."
        )

    # Ship the LICENSE alongside the binary too, so the installer UI can show it
    # directly without unpacking the payload first.
    if LICENSE_FILE.exists():
        nuitka_args.append(f"--include-data-file={LICENSE_FILE}=LICENSE")
    # The LGPL builds on the GPL, so its text has to travel with it.
    nuitka_args.append(f"--include-data-file={GPL_FILE}={GPL_FILE.name}")

    if VERSION_FILE.exists():
        nuitka_args.append(f"--include-data-file={VERSION_FILE}=VERSION")

    nuitka_args.append(str(INSTALLER_ENTRY))

    print("[buildinstaller] Running Nuitka with args:")
    for part in nuitka_args:
        print("  ", part)

    result = subprocess.run(nuitka_args, cwd=str(PROJECT_ROOT), check=False)
    if result.returncode != 0:
        print(
            f"[buildinstaller] ERROR: Nuitka build failed (exit {result.returncode}).",
            file=sys.stderr,
        )
        return result.returncode

    built_exe = TEMP_DIST_DIR / f"{INSTALLER_NAME}.exe"
    final_exe = FINAL_DIST_DIR / f"{INSTALLER_NAME}.exe"

    if not built_exe.exists():
        print(
            f"[buildinstaller] ERROR: build finished but {built_exe} was not found.\n"
            "Check the Nuitka output above for details.",
            file=sys.stderr,
        )
        return 1

    try:
        replace_file(built_exe, final_exe)
    except PermissionError as exc:
        raise SystemExit(
            "[buildinstaller] Unable to overwrite the installer EXE because it "
            "is in use.\nClose any running installer instances, then try again."
        ) from exc

    shutil.rmtree(TEMP_DIST_DIR, ignore_errors=True)

    size_mb = final_exe.stat().st_size / (1024 * 1024)
    print(f"[buildinstaller] [OK] Built installer: {final_exe}")
    print(f"[buildinstaller] Installer size: {size_mb:.1f} MB")
    return 0


def main() -> int:
    return build_installer()


if __name__ == "__main__":
    raise SystemExit(main())
