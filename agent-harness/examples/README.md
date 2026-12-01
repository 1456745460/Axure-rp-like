# CLI 示例

## build-admin.py — 从 0 到 6 页后台原型

```bash
cd agent-harness
pip install -e .
python3 examples/build-admin.py /tmp/prototype-demo
```

脚本用 `python3 -m cli_anything.prototype_design` 走完整流程：

1. `project new` + `project theme` 定设计令牌；
2. 先 `page add` 拿目标页 id，再用 `scaffold admin --nav-goto/--nav-icon/--breadcrumb/--user`
   建母版页（返回值 `navItems` 直接可用，不用手抄导航 id）；
3. `scaffold stats --note`、`scaffold table --row-json/--row-actions`、
   `scaffold form`（`span`/`state`/`help`/`error`）、`scaffold state`；
4. `project sync-chrome --from <母版页> --to all` 同步侧栏/顶栏；
5. `validate --overlap --render`（无头浏览器探针）；
6. `export html --landing`、`export png`，以及迭代用的 `export png --only <page>`。

推荐的工作模式：**控件构造函数 → 稳定 id → 每页一次 batch → validate → png 目视 → 微调**。
批量写入用 `upsert`（不传坐标保留旧值）+ `--prune`（清掉本批没写到的旧 id），
改结构时不必逐条 `widget remove`。
