"""Os testes rodam sempre em portugues (o idioma-fonte), mesmo que o jogo local esteja configurado em ingles."""
import os

os.environ["FT_LANG"] = "pt"
