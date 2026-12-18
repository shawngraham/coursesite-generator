# HIST 1900: History of the Internet — Course Website

Static course website generated from Markdown by `build.py` and hosted on GitHub Pages.

## Local Development

```bash
python build.py
python -m http.server --directory docs 8000
```

Open http://localhost:8000 in your browser. Click Eras in the header (or press E) to switch between PLATO IV, Dial-Up BBS, Early Web (1995), Web 2.0, and Modern modes, or link directly with ?era=plato, ?era=bbs, ?era=web1995, ?era=web20, or ?era=modern.

Adding Course Content

Create or edit .md files inside content/ and rerun python build.py. Supported media shortcodes:

```
    {{image src="static/media/example.png" alt="..." caption="..."}}

    {{video src="static/media/clip.mp4" caption="..."}} or {{video youtube="VIDEO_ID" caption="..."}}

    {{audio src="static/media/clip.wav" title="..." caption="..."}}

    {{map lat="40.11" lon="-88.22" zoom="13" label="..." caption="..."}}

    {{model src="static/media/artifact.glb" alt="..." caption="..."}}

    {{iframe src="https://..." title="..." height="400" caption="..."}}
```

---

### Next Steps to Launch

1. Save the files above into a new repository.
2. Run `python build.py` to generate the `docs/` output folder and starter media files.
3. Preview locally with `python -m http.server --directory docs 8000`.
4. Push to GitHub and enable **Settings → Pages → GitHub Actions** (using `.github/workflows/deploy.yml`) or **Deploy from a branch (`main` / `/docs`)**.

---

To spin up a new course (e.g., HIST5706 without the Era switcher, or another media history course with it enabled):

Edit config.json (change course_code, site_title, instructor, quick_info, eras.storage_key, and optionally set "eras": { "enabled": false }).

Or keep multiple configs and run:
```
python build.py --config other-course.json
```