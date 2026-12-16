from pathlib import Path
from aurora_theme import render
render('recepcao-anterior',Path('recepcao.template').read_text(encoding='utf8'))
