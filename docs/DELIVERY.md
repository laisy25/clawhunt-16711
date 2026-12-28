# 交付结构与格式说明（DELIVERY SPEC）

本文定义本单交付的三类材料——**可运行工程**、**游玩轨迹**、**试玩评审**——的结构、字段、对齐契约与复核方法。字段名与目录名以本文与代码为准；4 条交付轨迹全部按此格式生成并通过 `scripts/verify_all.py`。

## 1. 交付单元与目录结构

本单交付 **1 套** = 下列 `project/` 目录（可整目录打包）：

```
project/
├─ requirements.txt                Pillow>=10.1（常规安装）
├─ requirements-lock.txt           记录环境锁定：Pillow==12.1.1（Python 3.14.0）
├─ src/crosswire/                 可运行工程源码（MIT）
│  ├─ rules.py                    0.1.0 / 0.2.0 规则快照；rules_hash
│  ├─ sim.py                      唯一状态转移 step()、规范哈希、辅助审计
│  ├─ bots.py                     chaser / straight 确定性 bot
│  ├─ server.py                   权威 20 Hz TCP 服务器 + 录制流程（唯一写入者）
│  ├─ client.py                   独立客户端进程；协议已开放
│  ├─ recorder.py                 轨迹目录写出、帧保存、哈希与 manifest
│  ├─ render.py                   纯函数 PNG 渲染器（renderer-1）
│  └─ __init__.py
├─ scripts/
│  ├─ record_match.py             主进程内起服务器线程 + 2 个客户端子进程，录 1 条轨迹
│  ├─ verify_trajectory.py        单条：重放 + 重渲染 + 事件/CSV/网络审计
│  ├─ verify_all.py               批量校验并写 evidence/verification.json
│  ├─ summarize.py                读 manifest/校验结果生成 evidence/summary.json
│  └─ scan_seeds.py               进程内种子扫描（选局/缺陷复现；不出帧）
├─ tests/
│  ├─ test_engine.py              25 个规则/碰撞/跃迁/风暴/回合/比赛用例
│  └─ test_pipeline.py            回归、确定性、渲染确定性、真实联机端到端与篡改拒绝
├─ docs/                          DESIGN / DELIVERY / SOURCES / PLAYTEST
├─ data/trajectories/<match_id>/  每条轨迹一个目录（见 §2）
└─ evidence/                      校验报告、汇总、录制/扫描/测试日志
```

版本历史：Git 仓库位于 `project/`；`v0.1.0` = `fd5c5d8`（含 BUG-001/002 的规则基线，目前保留 tag），`v0.2.0` = `459d6bb`（修复两个缺陷，加入校验器、测试与第三方声明）。本交付另有 release 与后续文档/校验提交收纳文档、4 条轨迹与证据。每条轨迹的 `manifest.game` 记录录制时的 commit/tag 与规则快照。

## 2. 单条轨迹目录规范

```
data/trajectories/<match_id>/
├─ manifest.json      溯源、规则快照、统计、对齐契约、文件哈希
├─ inputs.jsonl       每 tick 一行：实际应用的输入（tick 0 为空）
├─ states.jsonl       每 tick 一行：完整状态 + 规范状态哈希
├─ events.jsonl       模拟事件与网络/记录事件（带 tick）
├─ frames.jsonl       帧索引（tick → PNG、文件哈希、像素哈希、状态哈希）
├─ trajectory.csv     对齐主表（tick → 时间、帧文件、双方输入、分数、状态哈希）
└─ frames/frame_00000.png … frame_NNNNN.png
```

- 帧文件名按 tick 零填充 5 位：`frame_00137.png` 对应 tick 137。
- 帧 tick 集合 = `{t ∈ [0,N] : t % 4 == 0} ∪ {N}`，N 为末 tick；tick 0 必有帧，末 tick 必有终局帧。
- 一个目录只对应一条完整比赛（从初始状态到 `finished=true`），不截断。
- 非帧文件固定 6 个：`manifest.json`、`inputs.jsonl`、`states.jsonl`、`events.jsonl`、`frames.jsonl`、`trajectory.csv`。4 条轨迹共 24 个非帧文件、285 张 PNG（其中 4 张为 tick 0 初始帧），合计 **309 个文件**（`frames/` 目录本身不计）。
- 本交付的 4 个目录：`cw-v020-seed03`、`cw-v020-seed10`、`cw-v020-seed50`、`cw-v010-bug001-seed03`。其中前 3 条是 v0.2.0 当前版本完整对局，最后 1 条是 v0.1.0 缺陷复现负样本。

## 3. 对齐契约（三要素如何对齐）

规则快照（`manifest.game.rules`）中 `tick_rate_hz = 20`、`frame_every_n_ticks = 4`。定义：

- `state[0]`：`sim.initial_state(rules)`（tick 0，双方在出生点，轨迹各只有出生格，跃迁次数 1，无得分、未结束）。
- `inputs[t]`（t ≥ 1）：`inputs.jsonl` 中 tick=t 行的 `inputs` 对象，**就是** `sim.step()` 产生 `state[t]` 所应用的输入。客户端在收到 `state[t-1]` 后选择它（`input_lead_ticks=0`）。
- `state[t]`：应用 `inputs[t]` 后的完整状态，含双方 `x,y,dir,score,blink,alive`、双方完整 `trails`、`round`、`round_tick`、`storm`、`round_result`、`round_winner`、`winner`、`finished`、`end_reason`。
- `frame(t)`：`render_frame(state[t], inputs[t], meta, rules)` 的 RGB 图像（1128×568）；只有帧 tick 保存为 `frames/frame_{t:05d}.png`。
- 哈希：`state_hash = sha256(canonical_json(state))`；`canonical_json` 为键排序、无多余空白的 UTF-8 JSON。`pixels_sha256 = sha256(解码后 RGB 字节)`；`file_sha256 = sha256(PNG 文件字节)`。

**索引约定（消除歧义）**：`state[0]` 是 tick 0 的初始状态，`inputs.jsonl` 的 tick 0 行为空；对 t ≥ 1，`state[t] = step(state[t-1], inputs[t])`，即第 t 行输入产生 tick t 的状态（**不是** tick t+1）。`trajectory.csv` 的 tick 列与 `states.jsonl`、`inputs.jsonl` 的 tick 一一对应，首行是 tick 0。所谓"画面录制"即本契约下的逐帧 PNG（5 fps）＋逐 tick 输入/状态/事件，**不是封装视频**；这与 `manifest.alignment` 中的机器可读定义一致。

因此对每个帧 tick `t`：

```
画面  frames/frame_{t:05d}.png = render(state[t], inputs[t])
操作  inputs.jsonl 的 tick t 行 = 生成 state[t] 所应用的输入
结果  states.jsonl 的 tick t 行 = 该帧对应的位置/分数/存活/风暴/胜负
```

**对齐示例一（v0.2.0 跃迁，seed 3，tick 137）**：

- `inputs.jsonl`：`{"tick":137,"inputs":{"1":{"blink":true,"left":false,"right":true},"2":{"blink":false,"left":true,"right":false}},"inputs_text":{"1":"RB","2":"L"},"received":{"1":true,"2":true},"arrival_ms":{"1":6804.839,"2":6804.853}}`
- `states.jsonl`（tick 137）：P1 由 `(11,8)` 右转并跃迁到 `(11,11)`，`dir=D`，`blink` 1→0；P2 左转到 `(12,10)`；`hash = d0e263d6…`。
- `events.jsonl`：`{"tick":137,"type":"blink","slot":1,"from":[11,8],"dir":"D","path":[[11,9],[11,10],[11,11]],"to":[11,11]}`。
- `trajectory.csv`：`137,6850.0,,RB,L,1,1,d0e263d63d3175ca085cd1417870e95df792b5ca41e1e94cc4d52c5e58c8592b`（tick 137 不是 4 的倍数，故 `frame_file` 为空）。
- 相邻帧：`frames/frame_00136.png`（跃迁前，P1 在 `(11,8)`）与 `frame_00140.png`（跃迁后），两者都由记录状态重渲染并像素匹配。

**对齐示例二（v0.1.0 BUG-001，seed 3，tick 12）**：

- `states.jsonl`（tick 12）：P1 与 P2 **同时**位于 `(11,8)`，`dir=U`，双方 `alive=true`、`score=0`，`hash = acd03011…`。
- `trajectory.csv`：`12,600.0,frames/frame_00012.png,L,R,0,0,acd030118ee61dd94a0e4a9bf97057ffdfd731b3ce9cbc30ecb7b70ce9ca7f65`。
- `events.jsonl` 在 tick 11/12 没有死亡/同格事件；`frame_00012.png` 的 HUD 同时显示 P1、P2 均 `ALIVE`。`verify_trajectory.py` 的规则审计报告 `alive_overlap_ticks=124`、首次 `tick=11 at (11,9)`；同 seed 的 v0.2.0 `cw-v020-seed03` 为 0。

**对齐示例三（v0.2.0 风暴与撞墙，seed 50，tick 140）**：

- `events.jsonl`：`{"tick":140,"type":"storm","margin":3,"safe":[3,3,21,11]}`，随后 `{"tick":140,"type":"death","slot":1,"cause":"wall","at":[18,11]}`、`round_end`（winner 2，比分 1:1，round_tick 80）。
- `states.jsonl`（tick 140）：`storm=3`，P1 在 `(18,11)` 且 `alive=false`，P2 在 `(14,3)` 存活。
- `frames/frame_00140.png`：HUD 显示 `storm margin 3 · safe 19 x 9`、`ROUND 2: P2 +1`、`P1 1 : 1 P2`；`trajectory.csv` 行 `140,7000.0,frames/frame_00140.png,R,-,1,1,196831fb…`。

## 4. 文件字段

### 4.1 `manifest.json`

| 字段 | 含义 |
|---|---|
| `schema` | 固定 `clawhunt.playtrajectory/1` |
| `material_type` | 固定 `multiplayer_playthrough_trajectory` |
| `match_id` / `scenario` | 轨迹目录名 / 场景标签（`hard-duel:seedNN`、`bug-repro:BUG-001`） |
| `created_utc` / `ended_utc` | 录制会话起止 UTC |
| `game.id/title/difficulty/version` | `crosswire-arena`、`Crosswire Arena`、`hard`、`0.1.0` 或 `0.2.0` |
| `game.git_commit` / `git_tag` / `git_branch` / `git_dirty` | 录制时 Git 溯源；交付 4 条均 `git_dirty=false`，tag 分别指向记录 commit |
| `game.renderer` | `renderer-1` |
| `game.rules` | 录制时的完整规则快照（网格、墙、出生点、转向、跃迁、比赛、风暴、缺陷开关等） |
| `game.rules_hash` | 规则规范 JSON 的 SHA-256（v0.2.0 = `79006f…`，v0.1.0 = `1fa3cb…`） |
| `game.seed` | 对局种子；bot 的 PRNG 由 `(seed, slot)` 派生 |
| `game.tick_rate_hz/frame_rate_hz/frame_every_n_ticks` | 20 / 5 / 4 |
| `game.canvas` | `{width:1128,height:568}` |
| `players[]` | 每个 slot 的 `name`、`strategy`、`kind`（确定性 bot 客户端，独立进程） |
| `network` | 协议、回环地址与端口、节拍说明、`input_lead_ticks=0`、`input_timeout_ms=400`、逐客户端 `remote`（IP:临时端口）、`join_utc`、`input_packets`、`missed_inputs`、总漏输入数与起止 UTC |
| `result` | `winner`、`scores`、`rounds`、`end_reason`、`finished`、`ticks`、`duration_ms`（名义）、`wall_duration_ms`（墙钟）、`final_state_hash` |
| `alignment` | 机器可读对齐契约（与本文件 §3 一致） |
| `counts` | `ticks`、`states`、`input_rows`、`frames`、`events`、`sim_events`、`network_events`、`missed_inputs`、`blink_events`、`death_events`、`head_on_events`、`storm_events`、`round_end_events` |
| `files` | 各逻辑文件相对路径 |
| `file_hashes` | `inputs.jsonl / states.jsonl / events.jsonl / frames.jsonl / trajectory.csv` 的 SHA-256 |

### 4.2 `inputs.jsonl`（每 tick 一行）

```json
{"tick":49,"inputs":{"1":{"blink":true,"left":false,"right":true},"2":{"blink":true,"left":true,"right":false}},"inputs_text":{"1":"RB","2":"LB"},"received":{"1":true,"2":true},"arrival_ms":{"1":2406.561,"2":2406.578}}
```

- `inputs` 为规范化布尔对象；`inputs_text` 字符集 `L/R/B`（同时按下的组合按 L→R→B 顺序拼接，空为 `-`）。
- `received` 表示服务器是否在 400 ms 等待上限内收到该玩家该 tick 的输入；`arrival_ms` 为相对对局开始的接收时刻（毫秒，3 位小数）。
- 漏输入会在 `events.jsonl` 记 `missed_input`，并以空输入继续；重放按记录值。tick 0 固定空输入、`received=false`、`arrival_ms=null`。
- 通用约束：`tick=t` 行的输入只应用于生成 `state[t]`。

### 4.3 `states.jsonl`（每 tick 一行）

```json
{"tick":140,"hash":"196831fb8d7d609f9f9c7f55b12f9f8610d852bd6c7b16cf1318df27b735117c","wall_ms":7021.35,"state":{"tick":140,"round":2,"round_tick":80,"storm":3,"players":[{"slot":1,"x":18,"y":11,"dir":"D","score":1,"blink":1,"alive":false},{"slot":2,"x":14,"y":3,"dir":"L","score":1,"blink":1,"alive":true}],"trails":{"1":[[...]],"2":[[...]]},"round_result":"point","round_winner":2,"winner":null,"finished":false,"end_reason":null}}
```

（上例 `trails` 省略为 `[[...]]`，实际文件为完整坐标列表；`wall_ms` 为记录时刻，与状态哈希无关。）

### 4.4 `events.jsonl`

每行一个事件：`tick`、`type` 及类型相关字段。模拟事件：`round_start`（`round`）、`storm`（`margin`, `safe:[x0,y0,x1,y1]`）、`blink`（`slot`, `from`, `dir`, `path` 3 格, `to`）、`death`（`slot`, `cause` ∈ `out_of_bounds|wall|trail_own|trail_other|storm|head_on`, `at`）、`head_on`（`at`, `slots`，仅 v0.2.0 规则会产生）、`round_end`（`round`, `result` ∈ `point|draw|draw_timeout`, `winner`, `scores`, `round_tick`）、`match_end`（`winner`, `scores`, `end_reason`, `rounds`）。记录事件：`client_join`（`slot`, `name`, `strategy`, `remote`）、`server_match_start`、`missed_input`（`slot`, `wait_ms`）。事件按 tick 稳定排序；校验器重放 `state[0..N]` 重新生成全部模拟事件并与 `events.jsonl` 的模拟事件逐条比较。

### 4.5 `frames.jsonl`

```json
{"tick":136,"file":"frames/frame_00136.png","file_sha256":"3e773049…","pixels_sha256":"d9c4a2d5…","width":1128,"height":568,"state_hash":"04e3faea…"}
```

`file_sha256` 是 PNG 文件字节哈希；`pixels_sha256` 是 Pillow 解码后 RGB 字节哈希；`state_hash` 必须等于 `states.jsonl` 该 tick 的状态哈希。每个帧 tick 一行。

### 4.6 `trajectory.csv`

表头：`tick,time_ms,frame_file,input_p1,input_p2,score_p1,score_p2,state_hash`。每 tick 一行，共 N+1 行；`time_ms = tick × 1000 / 20`（一位小数）；非帧 tick 的 `frame_file` 为空；`input_*` 与 `inputs_text` 一致；分数与 `states` 一致；`state_hash` 为对应状态哈希。

## 5. 校验契约与实测

**通过口径**：`ok` / `ALL OK` 表示轨迹与其 **manifest 记录的规则快照**逐 tick 自洽，不代表轨迹中不存在缺陷。v0.1.0 快照的 `head_on_same_cell_is_lethal` 与 `blink_requires_clear_path` 均为 false，124 个双活同格 tick 与 9 次跃迁路径违规被规则审计如实计数，作为缺陷复现证据保留，不判为错误；v0.2.0 快照两开关均为 true，若出现任一同格存活、跃迁路径违规或存活玩家站在风暴区，校验即 FAIL（本包 3 条 v0.2.0 轨迹均为 0）。`verify_all.py` 会把该项写入 `evidence/verification.json` 的 `pass_policy` 并在输出中打印 `PASS POLICY` 行。

单条命令：`python scripts/verify_trajectory.py data/trajectories/<match_id> [--no-render] [--require-clean-git]`。校验器逐项执行并在 JSON 报告中列出错误：

1. `schema`、`material_type`、渲染器版本、规则与 `rules_hash` 一致；`game.version == rules.version`；20 Hz / 每 4 tick。
2. `file_hashes` 与 5 个主文件的实际 SHA-256 一致。
3. `states`/`inputs` 的 tick 连续 0..N；每个 `states` 行哈希正确；tick 0 输入为空。
4. `states[0] == initial_state(rules)`；从该状态按 `inputs[1..N]` 重放，逐 tick 完整状态相等（`ticks_replayed`），并重新生成模拟事件与记录逐条相等。
5. 帧集合恰为规则规定；每个 PNG 存在、尺寸 1128×568、`file_sha256` 与解码 `pixels_sha256` 与实际一致、`state_hash` 与 `states` 一致；`--no-render` 关闭时用记录状态+输入重渲染，像素哈希必须一致。
6. `trajectory.csv` 行数、时间、帧名、输入文本、分数、哈希逐行与 JSONL 一致。
7. `result`、`match_end` 事件、终局状态、`final_state_hash` 一致；`finished=true`；`wall_duration_ms ≥ duration_ms − 50`。
8. `counts` 与 `network` 自洽：2 个客户端、不同回环端点、各自 `input_packets = ticks − missed`、`missed_inputs` 与 `missed_input` 事件及 `received=false` 行一致、输入为空。
9. 规则审计：`blink` 事件的路径必须从移动前头格出发、长度 3 格；若 `blink_requires_clear_path=true` 则任一被占格即报错；`head_on_same_cell_is_lethal=true` 时任一"双方同格存活"即报错；任何存活玩家站在风暴区即报错。审计计数写入报告（v0.1.0 的违规按"已记录的缺陷"呈现，不静默忽略）。
10. `--require-clean-git`（`verify_all.py` 默认开启）：`git_dirty=false`、commit 为 40 位、tag 可解析且指向记录的 commit。

**本次实测**（`evidence/verification.json`，Python 3.14.0 + Pillow 12.1.1 + Windows 11）：

| 轨迹 | 版本 | tick 重放 | 帧重渲染一致 | 状态/事件/CSV | 漏输入 | 同格存活 tick | 跃迁路径违规 |
|---|---|---|---|---|---|---|---|
| `cw-v010-bug001-seed03` | 0.1.0 | 245/245 | 63/63 | 通过 | 0 | 124（BUG-001） | 9（BUG-002） |
| `cw-v020-seed03` | 0.2.0 | 305/305 | 78/78 | 通过 | 0 | 0 | 0 |
| `cw-v020-seed10` | 0.2.0 | 298/298 | 76/76 | 通过 | 0 | 0 | 0 |
| `cw-v020-seed50` | 0.2.0 | 267/267 | 68/68 | 通过 | 0 | 0 | 0 |

合计 `all_ok: true`、`errors: []`；1,115/1,115 tick、285/285 帧、12 次跃迁（其中 9 次违规全部在 v0.1.0 复现轨迹）、34 次风暴事件、21 次死亡、0 漏输入。`evidence/verify-all.log` 为批量输出；逐条报告在 `evidence/verify-*.json`。30 个自动测试见 `evidence/test-unit.log`（`Ran 30 tests ... OK`）。

## 6. 复现与扩展

环境锁定：记录与校验环境为 Python 3.14.0 + Pillow 12.1.1（Windows 11；`evidence/environment.txt`）。`requirements-lock.txt` 给出 `Pillow==12.1.1`；换 Pillow/字体版本时先用 `--no-render` 做状态/输入/事件/CSV/文件哈希校验。

- **重放历史规则**：无需 checkout。`scripts/scan_seeds.py --game-version 0.1.0 --seed-start 3 --seed-end 3` 使用保留的 0.1.0 规则快照，输出 `overlaps=124`、`bad_blinks=9`；`--game-version 0.2.0` 同 seed 输出 `overlaps=0`、`bad_blinks=0`，本包 4 条轨迹的校验也按各自快照执行。
- **新录轨迹**：`python scripts/record_match.py --match-id <id> --seed <n> [--game-version 0.2.0] [--scenario s] [--bot1-name A --bot2-name B]`。脚本绑定临时端口、启动 1 服务器线程与 2 个客户端子进程，写 `data/trajectories/<id>/`；目录已存在则拒绝。测试用 `--max-ticks` 等覆盖会写入规则快照并改变 `rules_hash`，仅用于测试。
- **改引擎**：若改规则常量或 `step` 语义，应提升版本号并重录；旧轨迹依赖自带快照与旧渲染环境复验。
- **人工接入**：`client.py` 是 NDJSON/TCP 客户端；实现 `join → welcome → state → input → end` 的任意前端（键盘、真实玩家）可替换 bot，无需改服务器与录制格式。本单不包含图形/键盘前端。

## 7. 数量核对

- 口径：**条 = 单条轨迹（一场对局）**；**1 套 = 本单 4 条**（3 条 v0.2.0 当前版本完整对局 + 1 条 v0.1.0 缺陷复现负样本）；同引擎追加 20 条 ≈ 5 套（按本单 4 条/套换算）。
- 轨迹数：**4**（3 条 v0.2.0 完整对局 + 1 条 v0.1.0 缺陷复现）。`summary.json` 的 `material_role` 将两者分别标为 `full_match` 与 `defect_reproduction`；`verification.json` 的 `pass_policy` 说明旧版审计计数是预期缺陷证据。
- 计数口径：风暴按回合重置，`storm` 事件在回合内 `round_tick` 跨过 30/55/80 时各计一次（每回合最多 3 次）；3 条 v0.2.0 对局各 9 次。仅 seed 50 的回合 2 达到 `round_tick` 80（全局 tick 140）出现 margin 3。跃迁为每人每回合 1 次。v0.1.0 缺陷局的 0:3 = 5 回合中的 3 个得分回合（tick 52/148/245，均为 P2 得分）+ 2 个平局回合（tick 107/209，双方同 tick 死亡）。
- tick：305 + 298 + 267 + 245 = **1,115**；状态行 306 + 299 + 268 + 246 = **1,119**。
- 帧：78 + 76 + 68 + 63 = **285**（含 4 张 tick 0 初始帧）；帧数据 12,140,732 字节。
- 文件：84 + 82 + 74 + 69 = **309** 个 = 285 张 PNG + 4×6 个非帧文件（仅 4 条轨迹目录内；不含工程源码、文档与 evidence）；合计 **13,570,858 字节（12.94 MiB）**。
- 每条对局：2 个独立客户端进程、真实回环端口不同、0 漏输入、录制墙钟 12.28–15.29 s（名义 12.25–15.25 s）。
- 完整对局局均（3 条 v0.2.0）：290 tick、约 4.7 回合（4–5）、74 帧；缺陷复现：245 tick、5 回合、63 帧。
