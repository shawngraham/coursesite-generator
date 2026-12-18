# coursesite-generator
Got tired of trying to figure out everybody else's hugo, jekyll templates etc so rolled my own. Ymmv.

## Local Development

```bash
python build.py
python -m http.server --directory docs 8000
```

Open http://localhost:8000 in your browser. Because I originally built this for my history of the internet class there's a little 'eras' widget that lets you view the site as if (more or less) you were looking at it during an earlier era of the net. You can turn this off in the config.json

Click Eras in the header (or press E) to switch between PLATO IV, Dial-Up BBS, Early Web (1995), Web 2.0, and Modern modes, or link directly with ?era=plato, ?era=bbs, ?era=web1995, ?era=web20, or ?era=modern.

## Adding Course Content

Create or edit .md files inside content/ and rerun python build.py. Supported media shortcodes:

```
    {{image src="static/media/example.png" alt="..." caption="..."}}

    {{video src="static/media/clip.mp4" caption="..."}} or {{video youtube="VIDEO_ID" caption="..."}}

    {{audio src="static/media/clip.wav" title="..." caption="..."}}

    {{map lat="40.11" lon="-88.22" zoom="13" label="..." caption="..."}}

    {{model src="static/media/artifact.glb" alt="..." caption="..."}}

    {{iframe src="https://..." title="..." height="400" caption="..."}}
```

If you used this as a template, turn on github pages and use github actions (there's a workflow in .github). If you're using/developing locally, you can push just the /docs folder if you want and set up github to deploy from a branch (and select 'docs' as source).

To spin up a new course (e.g., HIST5706 without the Era switcher, or another media history course with it enabled):

Edit config.json (change course_code, site_title, instructor, quick_info, eras.storage_key, and optionally set "eras": { "enabled": false }).

