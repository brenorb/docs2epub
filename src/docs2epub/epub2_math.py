"""Render marked-up documentation equations as offline EPUB2 assets."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

from bs4 import BeautifulSoup, Tag

_TEX = re.compile(r"^\\\((.+)\\\)$|^\\\[(.+)\\\]$", re.S)
_MATHML = "{http://www.w3.org/1998/Math/MathML}"
_EM = 16
_MAX_TEX = 16_384


@dataclass(frozen=True)
class Formula:
  tex: str
  display: bool


@dataclass(frozen=True)
class MathImage:
  path: str
  width_em: float
  depth_em: float


def find_formulas(soup: BeautifulSoup) -> list[tuple[Tag, Formula]]:
  result = []
  for tag in soup.select("span.math, div.math, d-math"):
    if tag.find_parent(["pre", "code"]):
      continue
    if tag.name == "d-math":
      result.append((tag, Formula(tag.get_text().strip(), tag.has_attr("block"))))
      continue
    match = _TEX.fullmatch(tag.get_text().strip())
    if match:
      inline, display = match.groups()
      result.append((tag, Formula((inline or display).strip(), display is not None)))
  return result


def _pandoc_mathml(pandoc: str, formulas: list[Formula]) -> dict[Formula, ET.Element]:
  def run(source: str, reader: str, writer: str, *args: str) -> str:
    return subprocess.run(
      [pandoc, "-f", reader, "-t", writer, *args], input=source,
      capture_output=True, text=True, encoding="utf-8", check=True, timeout=120,
    ).stdout

  version = json.loads(run("", "html", "json"))["pandoc-api-version"]
  doc = {
    "pandoc-api-version": version,
    "meta": {},
    "blocks": [{"t": "Para", "c": [{"t": "Math", "c": [
      {"t": "DisplayMath" if item.display else "InlineMath"}, item.tex,
    ]}]} for item in formulas],
  }
  # Each AST paragraph is one equation. Unsupported TeX is emitted as a span
  # instead of MathML, so it cannot shift the positions of later equations.
  html = run(json.dumps(doc), "json", "html5", "--mathml", "--wrap=none")
  paragraphs = BeautifulSoup(html, "lxml").find_all("p")
  if len(paragraphs) != len(formulas):
    return {}
  result = {}
  for formula, paragraph in zip(formulas, paragraphs, strict=True):
    if paragraph.math is None:
      continue
    try:
      node = ET.fromstring(str(paragraph.math))
    except ET.ParseError:
      continue
    semantics = node.find(f"{_MATHML}semantics")
    if semantics is not None:
      node.remove(semantics)
      node.extend(child for child in semantics if child.tag != f"{_MATHML}annotation")
    # TeX can end an aligned derivation with a trailing line break. Remove the
    # empty line before rendering, not the preceding equations.
    for table in node.iter(f"{_MATHML}mtable"):
      while len(table) > 1 and not "".join(table[-1].itertext()).strip():
        table.remove(table[-1])
    result[formula] = node
  return result


def _image(formula: Formula, mathml: ET.Element | None, output: Path) -> MathImage:
  from resvg_py import svg_to_bytes
  from ziamath import Latex, Math

  def to_svg(expression):
    svg = expression.svgxml()
    width = float(svg.attrib["width"])
    height = float(svg.attrib["height"])
    if not 0 < width <= 4096 or not 0 < height <= 4096 or len(svg) == 0:
      raise ValueError("empty or oversized equation")
    return ET.tostring(svg, encoding="unicode"), width

  try:
    if mathml is None:
      raise ValueError("no Pandoc MathML")
    expression = Math(mathml, size=_EM)
    svg, width = to_svg(expression)
  except (ValueError, IndexError, TypeError):
    # The second parser often supports TeX that Pandoc cannot translate.
    expression = Latex(formula.tex, size=_EM, inline=not formula.display)
    svg, width = to_svg(expression)
  output.write_bytes(svg_to_bytes(svg_string=svg, zoom=2, background="#fff", skip_system_fonts=True))
  return MathImage(
    path=f"{output.parent.name}/{output.name}",
    width_em=width / _EM,
    depth_em=min(0, (expression.getyofst() - 1) / _EM),
  )


def embed_formulas(pandoc: str, documents: list[BeautifulSoup], assets_dir: Path) -> None:
  occurrences = [pair for document in documents for pair in find_formulas(document)]
  if not occurrences:
    return
  unique = list(dict.fromkeys(formula for _, formula in occurrences))
  eligible = [formula for formula in unique if 0 < len(formula.tex) <= _MAX_TEX]
  try:
    mathml = _pandoc_mathml(pandoc, eligible) if eligible else {}
  except (OSError, ValueError, KeyError, subprocess.SubprocessError):
    mathml = {}
  assets_dir.mkdir(parents=True, exist_ok=True)
  cache = {}
  for index, formula in enumerate(eligible):
    try:
      cache[formula] = _image(formula, mathml.get(formula), assets_dir / f"math-{index}.png")
    except Exception:
      # Keep the source formula in the book rather than silently dropping it.
      continue
  failed = 0
  for tag, formula in occurrences:
    if tag.name == "d-math":
      tag.name = "div" if formula.display else "span"
      tag.attrs.pop("block", None)
    image = cache.get(formula)
    if image is None:
      failed += 1
      continue
    tag.clear()
    style = f"width:{image.width_em:.3f}em; max-width:100%; height:auto;"
    if not formula.display:
      style += f" vertical-align:{image.depth_em:.3f}em;"
    img = Tag(name="img", attrs={"src": image.path, "alt": formula.tex, "style": style})
    tag.append(img)
    tag["class"] = "math-display" if formula.display else "math-inline"
  if failed:
    print(f"Could not render {failed} equation(s); kept the original TeX in the EPUB.", file=sys.stderr)
