"""Render the actual PPTX to PDF and page PNGs; never substitute plan-drawn previews."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from .common import sha256

POWERPOINT_SCRIPT = r'''param([Parameter(Mandatory=$true)][string]$InputPath,
      [Parameter(Mandatory=$true)][string]$OutputPath)
$ErrorActionPreference = 'Stop'
$application = $null
$presentation = $null
try {
  $application = New-Object -ComObject PowerPoint.Application
  $presentation = $application.Presentations.Open($InputPath, -1, 0, 0)
  $presentation.SaveAs($OutputPath, 32)
  $presentation.Close()
  $presentation = $null
  $application.Quit()
  $application = $null
  exit 0
} catch {
  Write-Error $_
  if ($presentation -ne $null) { $presentation.Close() }
  if ($application -ne $null) { $application.Quit() }
  exit 1
}
'''


def _run(command: list[str], timeout: int = 240) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout,
                          encoding="utf-8", errors="replace")


def _powerpoint_executable() -> str | None:
    if os.name != "nt":
        return None
    found = shutil.which("POWERPNT.EXE")
    if found:
        return found
    candidates = [
        Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Microsoft Office/root/Office16/POWERPNT.EXE",
        Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Microsoft Office/root/Office16/POWERPNT.EXE",
    ]
    return next((str(path) for path in candidates if path.is_file()), None)


def _libreoffice_pdf(deck: Path, pdf: Path, workdir: Path) -> tuple[bool, str]:
    executable = shutil.which("soffice") or shutil.which("libreoffice")
    if not executable:
        return False, "未找到 LibreOffice"
    profile = (workdir / "lo_profile").resolve()
    profile.mkdir(parents=True, exist_ok=True)
    command = [
        executable, "--headless", f"-env:UserInstallation={profile.as_uri()}",
        "--convert-to", "pdf", "--outdir", str(pdf.parent), str(deck),
    ]
    try:
        process = _run(command)
    except Exception as exc:
        return False, f"LibreOffice 调用失败：{exc}"
    generated = pdf.parent / f"{deck.stem}.pdf"
    if process.returncode == 0 and generated.is_file():
        if generated != pdf:
            generated.replace(pdf)
        return True, process.stdout[-1000:]
    return False, f"LibreOffice 返回 {process.returncode}：{process.stderr[-1000:]}"


def _powerpoint_pdf(deck: Path, pdf: Path, workdir: Path) -> tuple[bool, str]:
    executable = _powerpoint_executable()
    if not executable:
        return False, "未找到 PowerPoint"
    script = workdir / "render_powerpoint.ps1"
    script.write_text(POWERPOINT_SCRIPT, encoding="utf-8", newline="\n")
    shell = shutil.which("powershell") or shutil.which("pwsh")
    if not shell:
        return False, "找到 PowerPoint，但缺少 PowerShell 调用器"
    command = [shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
               "-InputPath", str(deck.resolve()), "-OutputPath", str(pdf.resolve())]
    try:
        process = _run(command)
    except Exception as exc:
        return False, f"PowerPoint 调用失败：{exc}"
    if process.returncode == 0 and pdf.is_file():
        return True, f"PowerPoint COM ({executable}) {process.stdout[-500:]}"
    return False, f"PowerPoint 返回 {process.returncode}：{process.stderr[-1500:]}"


def _pdf_to_png(pdf: Path, output_dir: Path, dpi: int) -> tuple[list[Path], str]:
    for old in output_dir.glob("slide-*.png"):
        old.unlink()
    executable = shutil.which("pdftoppm")
    if executable:
        prefix = output_dir / "page"
        process = _run([executable, "-png", "-r", str(dpi), str(pdf), str(prefix)])
        if process.returncode != 0:
            return [], f"pdftoppm 返回 {process.returncode}：{process.stderr[-1000:]}"
        raw_pages = sorted(output_dir.glob("page-*.png"), key=lambda p: int(p.stem.split("-")[-1]))
        pages = []
        for index, raw in enumerate(raw_pages, start=1):
            target = output_dir / f"slide-{index:03d}.png"
            raw.replace(target)
            pages.append(target)
        return pages, "pdftoppm"
    try:
        import fitz
        document = fitz.open(pdf)
        pages = []
        matrix = fitz.Matrix(dpi / 72.0, dpi / 72.0)
        for index, page in enumerate(document, start=1):
            target = output_dir / f"slide-{index:03d}.png"
            page.get_pixmap(matrix=matrix, alpha=False).save(target)
            pages.append(target)
        document.close()
        return pages, "PyMuPDF"
    except Exception as exc:
        return [], f"既无 pdftoppm，也无法使用 PyMuPDF：{exc}"


def render_previews(deck: Path, output_dir: Path, workdir: Path, dpi: int = 120) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    pdf = output_dir / "deck.pdf"
    attempts: list[dict[str, Any]] = []
    engine = None
    messages = []
    for name, renderer in (("libreoffice", _libreoffice_pdf), ("powerpoint_com", _powerpoint_pdf)):
        ok, message = renderer(deck, pdf, workdir)
        attempts.append({"engine": name, "ok": ok, "message": message})
        if ok:
            engine = name
            break
        messages.append(message)
    result: dict[str, Any] = {
        "status": "unavailable", "engine": engine, "pdf": None, "png": [],
        "attempts": attempts, "limitations": [], "dpi": dpi,
    }
    if not engine:
        result["limitations"].append("无法从实际 PPTX 导出 PDF：" + "；".join(messages))
        (output_dir / "RENDER_UNAVAILABLE.txt").write_text(
            "真实预览未生成。需要 LibreOffice，或 Windows PowerPoint + PowerShell。\n" + "\n".join(messages),
            encoding="utf-8", newline="\n")
        return result
    pages, png_engine = _pdf_to_png(pdf, output_dir, dpi)
    result.update({
        "status": "rendered" if pages else "pdf_only",
        "pdf": str(pdf), "pdf_sha256": sha256(pdf),
        "png": [str(path) for path in pages], "png_engine": png_engine,
    })
    if not pages:
        result["limitations"].append("PDF 已生成，但 PNG 导出失败：" + png_engine)
    return result
