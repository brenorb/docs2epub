from bs4 import BeautifulSoup
from docs2epub.epub2_math import find_formulas, Formula


def test_distill_equations_preserve_inline_and_block_semantics():
  soup = BeautifulSoup('<p>Batch <d-math>bs</d-math>.</p><d-math block="">N = h^2</d-math>', "lxml")
  assert [formula for _, formula in find_formulas(soup)] == [Formula("bs", False), Formula("N = h^2", True)]


def test_code_examples_are_not_rendered_as_equations():
  soup = BeautifulSoup('<pre><code><d-math>example</d-math></code></pre>', "lxml")
  assert find_formulas(soup) == []
