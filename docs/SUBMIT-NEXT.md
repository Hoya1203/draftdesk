# Finishing the Cloud9 x JetBrains submission (one step left)

Status at 2026-12-15 21:35 KST: everything is built, deployed, pushed, filmed and the
Devpost project is **saved at step 4/5 (Submit)**. Only "Submit project" is unclicked.

## What is live

| Item | Value |
| --- | --- |
| Live demo | https://draftdesk-300.pages.dev/ |
| Code | https://github.com/Hoya1203/draftdesk (public, MIT) |
| Demo video (2:29, public) | https://youtu.be/7y77VLKfCYk |
| Devpost project (draft) | https://devpost.com/software/draftdesk-the-fearless-draft-war-room (id 1350594) |
| Submit step | https://devpost.com/submit-to/31571-cloud9-x-jetbrains-sky-s-the-limit-hackathon-2026/manage/submissions/1350594-draftdesk-the-fearless-draft-war-room/finalization |
| Deadline | 2027-01-13 04:00 KST (editable until then) |

## The one dependency

The Devpost form and project story state that **PyCharm** was used and that the
`.idea` project configuration is committed. The repository does not contain
`.idea` yet — the owner planned to open the repo in PyCharm later.

So, before clicking Submit, do one of these:

1. **If the owner has opened the project in PyCharm** — verify `.idea/` is in the
   repository (`gh api /repos/Hoya1203/draftdesk/contents --jq '.[].name'`), then
   submit. Nothing else to change.
2. **If not, and the owner is happy with the actual workflow** — edit two texts to
   remove the PyCharm claim before submitting:
   - Project details → About the project → section `## JetBrains tools`
   - Additional info → "Explain how your project meets the main technology requirement"
   Replace "PyCharm" with the JetBrains tool actually used (and only if it was
   really used — Stage One is a pass/fail check on this requirement).

## Submitting (what to click)

1. Open the Submit step URL above (signed in as `leejh12031203`).
2. Tick the terms checkbox.
3. Click **Submit project**.
4. Verify: the project page shows the submission with "Submitted to Cloud9 x
   JetBrains…", and My projects lists it as submitted.
5. Update the `글로벌 해커톤 현황판` mini-app (`c0c4fd8d-7e27-4e72-9a6a-991eaceffce9`):
   `cloud9-jetbrains` → status `submitted`, label `제출 완료 · SUBMITTED`, and move
   the counts (제출 10→11, 등록 11→10).

## If something needs rebuilding

```bash
cd work/cloud9-draftdesk
python -m draftdesk.cli build --data data/sample-scouting.json --out web/data   # artifacts
python -m pytest -q                                                             # 37 tests
node --test web/tests/engine.test.mjs                                           # 17 tests
python3 tools/e2e_check.py                                                      # browser E2E
python3 tools/build_demo_video.py --stage tts --work ./videowork                # then record, assemble
```

Deploy:

```bash
cd /workspace && set -a; . /workspace/.config/fitcheck/cloudflare.env; set +a
export PATH=/workspace/work/_node/node-v22.20.0-linux-x64/bin:$PATH
cd /workspace/work/_wrtool && ./node_modules/.bin/wrangler pages deploy \
  /workspace/work/cloud9-draftdesk/web --project-name draftdesk --branch main --commit-dirty=true
```
