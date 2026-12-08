# Dinohraje.cz

Web kanálu Dino Hraje. Stránka se generuje z RSS YouTube kanálu (`build.py`), každých 30 minut ji obnoví GitHub Actions a nasadí na GitHub Pages.

- `template.html` – vzhled stránky
- `config.json` – kanál, doména, GA4 ID
- `data/videos.json` – uložený seznam videí (RSS drží jen posledních 15)
- Ruční obnovení: Actions → „Aktualizace webu“ → Run workflow
