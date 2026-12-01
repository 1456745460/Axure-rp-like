# Test Plan — cli-anything-prototype-design

## Test Inventory Plan

- `test_core.py`: 16 unit tests planned (document JSON, tree/pages, widgets with injected defaults, session undo)
- `test_full_e2e.py`: 6 E2E tests planned (real `buildExportHtml`, installed CLI subprocess)

## Unit Test Plan

### `core/project.py`

- create / save / load / overwrite / bad JSON / missing fields
- add / rename / switch page; folder + move; delete last page recreates 首页
- expected: covered in `test_core.py`

### `core/widgets.py`

- add uses library-shaped defaults, clamps coordinates, `--set` overrides props
- move / remove missing id fails loudly

### `core/session.py`

- undo / redo; history JSON is not beside the project file; cap at 60

No Node in unit tests.

## E2E Test Plan

### Real backend

- Create a project, add a button whose text is `保存草稿`, export HTML via `buildExportHtml`
- Verify: file exists, size > 0, starts with `<!DOCTYPE html>`, contains `保存草稿`, print artifact path
- Missing Node must fail, not skip

### CLI subprocess

- `_resolve_cli("cli-anything-prototype-design")`
- `--help` exits 0
- `--json project new` writes JSON document
- refuse overwrite; `--dry-run page add` does not persist
- full workflow: new → add page → add widget → export HTML → undo

## Realistic Workflow Scenarios

### Workflow: login draft

- Simulates: agent builds a two-page 登录稿 and exports offline HTML
- Operations: `project new` → `page add 列表` → `widget add button --set text=保存草稿` → `export html`
- Verified: project JSON has two pages; HTML contains the button text and doctype

## Test Results

```
CLI_ANYTHING_FORCE_INSTALLED=1 python3 -m pytest cli_anything/prototype_design/tests/ -v --tb=no
```

```
============================= test session starts ==============================
platform darwin -- Python 3.14.3, pytest-9.2.0, pluggy-1.7.0
collected 21 items

test_core.py::test_create_project_matches_editor_start PASSED
test_core.py::test_blank_name_falls_back PASSED
test_core.py::test_save_and_load_round_trip PASSED
test_core.py::test_save_refuses_overwrite PASSED
test_core.py::test_load_missing_and_bad_json PASSED
test_core.py::test_load_rejects_wrong_shape PASSED
test_core.py::test_add_rename_switch_page PASSED
test_core.py::test_folder_and_move PASSED
test_core.py::test_move_into_self_fails PASSED
test_core.py::test_delete_last_page_recreates_home PASSED
test_core.py::test_rename_node_syncs_page_name PASSED
test_core.py::test_save_is_utf8 PASSED
test_core.py::test_add_widget_uses_library_defaults_and_clamps PASSED
test_core.py::test_set_move_remove_widget PASSED
test_core.py::test_session_undo_redo_and_history_file PASSED
test_core.py::test_session_dry_history_cap PASSED
test_full_e2e.py::test_true_backend_html_export PASSED
test_full_e2e.py::TestCLISubprocess::test_help PASSED
test_full_e2e.py::TestCLISubprocess::test_project_new_json PASSED
test_full_e2e.py::TestCLISubprocess::test_refuse_overwrite_and_dry_run PASSED
test_full_e2e.py::TestCLISubprocess::test_full_export_workflow PASSED

======================== 21 passed, 1 warning in 0.86s =========================
```

Subprocess tests printed `[_resolve_cli] Using installed command: .../cli-anything-prototype-design`.

## Summary Statistics

- Total: 21
- Pass rate: 100%
- Backend: Node `buildExportHtml` (not a Python renderer)

## Coverage Notes

- Does not open JSON in the Vue/Tauri editor (deferred).
- Live preview / `cli-hub previews` not implemented.
- PyPI publish not in scope.

## v1.5 additions (`test_v15.py`)

- `session`：`project new` / `project open` 跨进程记住项目（`current.json` 指针）、指针失效不阻塞命令、`--dry-run new` 不落指针。
- `batch`：非 `DocumentError` 包装成 `ops[i]（op id）失败：…`；`--continue-on-error` 逐项带 `id` 与 `error`；CLI 退出码 1 + JSON。
- 空项目提示、`resolve_page_id`（id / 名称 / 重名）、`goto:` 与 `toggle:` 接受名称。
- `validate`：`text_box_metrics` 读 `style.padding`/`style.lineHeight`；`table_cell_padding` 影响折行估算；装饰 `icon` 与 `props.ignoreOverlap` 豁免重叠。
- `defaultStyles`（合并顺序、`--replace`、保存/重载、CLI `project styles`）、theme 的 `controlHeight`/`buttonHeight` 默认高度。
- `widget batch` 每条 op 的 `page`；`sync-chrome --prefix/--id`（幂等、无匹配时报错）。
- `project outline` / `project diff`（含 `--brief`）。
- 渲染侧在 `tests/v15.test.js`（Node）：表格 `variant`、图标 props、`scopeHtmlContent`、主题组件令牌、`serializeProjectDocument` 保留 `theme`/`defaultStyles`。
