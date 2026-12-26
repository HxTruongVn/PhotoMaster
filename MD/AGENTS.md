# Working on Photo Master

```yaml
repo: HxTruongVn/PhotoMaster
branch: main
application: Dual_PS_Sync/PhotoMaster
documentation: MD
languages:
  vi: [README.md, CHANGELOG.md, history.md]
  en: [ARCHITECTURE.md, AGENTS.md, TODO.md]
```

Read this file explicitly when working outside MD/. A nested AGENTS.md may only be discovered automatically for edits inside its directory.

## Start small

1. Check the current branch tip, user request and any applicable instructions. Keep unrelated edits intact.
2. Read the relevant [task](TODO.md) and [architecture section](ARCHITECTURE.md). Use the table below to open only the affected code and tests. Read historical entries only when tracing regressions.
3. Reproduce the reported behavior where possible. Record mode, app and Bridge versions, last action, expected result and observation. Label an untested hypothesis.
4. Edit the active application tree. Keep source launchers working. Leave the older parent copy and packaging untouched unless the task requires them.

| Change | Start in the application tree | Relevant checks under tests/ |
| --- | --- | --- |
| Connection or proof | photomaster/photoshop/, PhotoMasterBridge/ | test_photoshop.cjs, test_tabs.cjs, check_ps_button.py, check_modal_preview.py, check_cancel.py |
| CAF | photomaster/caf/, both renderers, PhotoMasterBridge/portrait_pipeline.js | test_caf.py, check_caf.py |
| Portrait and regions | Presets/PortraitRules.json, photomaster/core/, photomaster/ui/automatic_tools.py | test_rules.py, test_body_regions.py, test_portrait_tools.py, test_layers.py |
| Display, state or export | photomaster/ui/, photomaster/core/delivery.py | check_display.py, check_preferences.py, test_delivery.py |
| Setup or release | tools/, build/, docs/BUILD.md | test_setup.py, test_setup_jobs.py, test_bridge_install.py, test_release.py |

## Verification and delivery

Run relevant checks from the application root. The broader checks are listed below.

```sh
python -I build/release.py check
python -m unittest discover -s tests
node tests/test_tabs.cjs
node tests/test_photoshop.cjs
```

- Run relevant check_*.py scripts separately. unittest discovery targets test*.py. Report missing dependencies, skipped checks and platform limits.
- Use disposable documents for live Photoshop tests. Verify source preservation, cancellation and reconnect where relevant. Mocked UXP tests cannot confirm real host behavior.
- Keep customer images, logs with private paths, tokens, models and local environment files out of commits.
- For releases, review build/source_files.txt and follow [BUILD.md](../Dual_PS_Sync/PhotoMaster/docs/BUILD.md). Generate release metadata through the build tools. Avoid editing generated hashes by hand.
- Review the diff against the latest main. For authorized direct updates, use a non-force write against the expected parent. Reconcile concurrent changes before retrying. Verify the resulting files.

## Maintain the project documents

Update affected documents alongside the change. During scheduled reviews compare relevant commits since the last verified review, including test evidence. If the review boundary is unknown, compare current source with documented behavior. Skip writes when there is no material change.

| Document | Update trigger |
| --- | --- |
| [README](README.md) | New user steps, settings, output behavior or troubleshooting guidance |
| [ARCHITECTURE](ARCHITECTURE.md) | Changed ownership, protocol, data flow, storage or runtime contract |
| AGENTS.md | Changed workflow, commands, test locations or repository conventions |
| [TODO](TODO.md) | New evidence, acceptance criteria, priority changes or verified completion |
| [CHANGELOG](CHANGELOG.md) | Meaningful user-facing changes. Use “Chưa phát hành” until a version is confirmed. Preserve older entries. |
| [history](history.md) | Append consequential decisions in Vietnamese with context, rationale, impact and a verified version or commit when available. Link superseded decisions. Avoid duplicating release notes or guessing intent. |

Keep stable task IDs, link evidence and distinguish shipped code from real-device verification. Validate relative links and YAML blocks. Avoid duplicate histories in the root README and date-only commits.
