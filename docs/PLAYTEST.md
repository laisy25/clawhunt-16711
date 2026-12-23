# 内部试玩评审（PLAYTEST）

**性质声明**：本评审是交付方对**本包合成 bot 对局**的内部技术评审——逐帧看图、逐 tick 对照 `states/inputs/events/trajectory.csv`、运行规则审计并与 v0.2.0 同 seed 对照。它不是第三方真人玩家评价，也不冒充真人试玩；"玩家评价"如有需要，应在另单用真人前端采集（本包不含）。本文件覆盖"问题与 Bug 复现 + 版本/场景定位 + 修复复验"。

环境：Windows 11（10.0.26300），Python 3.14.0，Pillow 12.1.1，Git 2.56.1。评审对象：4 条轨迹、1,115 tick、285 帧、21 次死亡、12 次跃迁、34 次风暴事件、19 次回合结束；逐帧重渲染 285/285 像素一致，逐 tick 重放 1,115/1,115 一致（`evidence/verification.json`）。

**通过口径**：`verify_all.py` 的 `ALL OK` 指每条轨迹在**其 manifest 记录的规则快照**下自洽。v0.1.0 快照的两个缺陷开关为 false，故本文件中的 124 个双活同格 tick 与 9 次跃迁路径违规是**预期缺陷证据**（audit 计数），不判错；v0.2.0 开关为 true，出现任一重叠/路径违规/存活玩家站在风暴区即 FAIL（本包为 0）。本评审中 3 条为 v0.2.0 当前版本完整对局，1 条为 v0.1.0 缺陷复现负样本；`summary.json` 的 `material_role` 分别标为 `full_match` 与 `defect_reproduction`。本文的 285 帧含 4 张 tick 0 初始帧；309 个文件 = 285 张 PNG + 4×6 个非帧文件，均指 4 条轨迹目录内（不含工程、文档与 evidence）；画面为逐帧 PNG（5 fps）＋逐 tick 输入/状态/事件，不是封装视频。

**计数口径**：风暴按回合重置，`storm` 事件在回合内 `round_tick` 跨过 30/55/80 时各计一次（每回合最多 3 次）；3 条 v0.2.0 对局各 9 次，仅 seed 50 的回合 2 达到 `round_tick` 80 出现 margin 3。跃迁为每人每回合 1 次。v0.1.0 缺陷局的 0:3 为 5 回合中的 3 个得分回合（tick 52/148/245）+ 2 个平局回合（tick 107/209，双方同 tick 死亡），详见 §2、§5。

## 1. 评审索引

| match_id | 版本 / tag / commit | 场景 | 玩家（P1 / P2） | 结果 | 关键定位 |
|---|---|---|---|---|---|
| `cw-v010-bug001-seed03` | 0.1.0 / `v0.1.0` / `fd5c5d8` | `bug-repro:BUG-001` | ALPHA-01 / BRAVO-01 | 0 : 3，245 tick，5 回合，63 帧 | BUG-001 tick 11/12；BUG-002 tick 49 等 9 次 |
| `cw-v020-seed03` | 0.2.0 / `v0.2.0` / `459d6bb` | `hard-duel:seed03` | ALPHA-01 / BRAVO-01 | 2 : 3，305 tick，5 回合，78 帧 | 同 seed 对照、合法跃迁 tick 137、风暴 margin 2 |
| `cw-v020-seed10` | 0.2.0 / `v0.2.0` / `459d6bb` | `hard-duel:seed10` | CHARLIE-01 / DELTA-01 | 3 : 2，298 tick，5 回合，76 帧 | 合法跃迁 tick 199、终局帧 298 |
| `cw-v020-seed50` | 0.2.0 / `v0.2.0` / `459d6bb` | `hard-duel:seed50` | ECHO-01 / FOXTROT-01 | 3 : 1，267 tick，4 回合，68 帧 | 风暴 margin 3（tick 140）、2 次撞墙 |

复核入口：`python scripts/verify_all.py`（全量）；或 `python scripts/verify_trajectory.py data/trajectories/<match_id>`（单条，带 `--report` 可输出 JSON）。每条轨迹的 `manifest.json` 里有规则快照、两侧真实回环端点与输入包数（245/305/298/267，均 0 漏输入、`git_dirty=false`）。

## 2. 观察记录

### OBS-001：困难档风暴确实生效，并在 seed 50 到达最深一档

- 版本/场景：v0.2.0，`hard-duel:seed50`。
- 事件：tick 30 `storm margin 1`，tick 55 `margin 2`，tick 140 `margin 3, safe [3,3,21,11]`。
- 画面：`frames/frame_00140.png` 的 HUD 显示 `storm margin 3 · safe 19 x 9`、`ROUND 2: P2 +1`、比分 `P1 1 : 1 P2`；红色风暴环从 25×15 的四周各吃进 3 格。背景：回合 2（seed 50）在第 80 个回合内 tick 到达 margin 3，P1 同一 tick 撞上 `(18,11)` 的墙死亡（`death cause=wall`），P2 得 1 分。
- 对照：`frames/frame_00056.png`（seed 3，tick 56）显示 `storm margin 2 · safe 21 x 11`。4 条轨迹共 34 次风暴事件，其中 v0.2.0 部分 27 次。
- 判断：风暴边界、安全区尺寸、HUD 与 `events.jsonl` 三者一致；困难档的"场地随时间变窄"在交付对局里可见、可复核。上限 margin 3 已由 seed 50 的回合实到，单元测试另覆盖了 30/55/80 三档的边界判定。

### OBS-002：跃迁按规则生效，且 v0.2.0 的每次跃迁路径都可审计

- 版本/场景：v0.2.0，`hard-duel:seed03`，tick 137。
- 输入：`inputs.jsonl` tick 137 为 P1 `RB`、P2 `L`；`trajectory.csv` 行 `137,6850.0,,RB,L,1,1,d0e263d6…`。
- 事件：`{"tick":137,"type":"blink","slot":1,"from":[11,8],"dir":"D","path":[[11,9],[11,10],[11,11]],"to":[11,11]}`。
- 状态：P1 从 `(11,8)` 到 `(11,11)`，`blink=0`，存活；P2 到 `(12,10)`。`frame_00136.png` 为跃迁前的最后一帧（P1 在 `(11,8)`），`frame_00140.png` 为之后的安全区画面。校验器对该路径的三格（界内、非墙、非任一轨迹、非风暴）审计为 `blink_path_violations=0`。
- 其余合法跃迁：seed 10 tick 199，P2 由 `(17,3)` 跃迁至 `(17,0)`（路径 `(17,2),(17,1),(17,0)`，`frame_00196/00200.png` 前后可看）；seed 50 tick 194，P2 由 `(15,13)` 至 `(18,13)`（`frame_00192/00196.png`）。3 条 v0.2.0 轨迹共 3 次跃迁、全部路径合法；12 次跃迁里余下 9 次全部在 v0.1.0 复现轨迹中且全部违规（见 BUG-002）。

### OBS-003：对局节奏与回合切换

- seed 10（v0.2.0）回合结束于 tick 57 / 130 / 181 / 241 / 298，比分依次为 1:0 → 1:1 → 1:2 → 2:2 → 3:2，5 回合全部以 `point` 结束；`frames/frame_00298.png` 显示 `WINNER: P1`、`points · rounds 5`、`P1 3 : 2 P2`，P2 在 `(17,3)` 以红叉标出（cause `trail_own`）。
- seed 3（v0.2.0）回合结束于 tick 61 / 126 / 161 / 239 / 305，比分 2:3；发生 1 次 `trail_other` 死亡（tick 161，P1 在 `(7,13)`）与 4 次 `trail_own`。
- seed 50（v0.2.0）4 回合结束于 tick 60 / 140 / 205 / 267；2 次 `wall`（tick 140 的 `(18,11)`、tick 267 的 `(18,3)`）、2 次 `trail_own`。
- 3 条 v0.2.0 对局均为 4–5 回合、267–305 tick、以 `points` 结束；没有 `draw`、`head_on`、`draw_timeout` 或封顶结束。`round` 增加与回合重置发生在死亡 tick 的下一 tick；`round_end` / `round_start` 事件与 `state.round_result`、`frame` 的 `ROUND n: Px +1` 横幅一致（如 seed 3 的 tick 61/62、126/127）。
- 判断：回合切换、计分与 HUD 一致；比赛在 13–16 秒（名义）内分出胜负，节奏适合作为可复核的短对局样本。

### OBS-004：联机与输入

- 4 条轨迹各记录 2 个客户端：回环地址相同但端口不同（如 seed 3 为 `127.0.0.1:53681` 与 `:53682`），各有 245/305/298/267 个输入包，与 tick 数相等；`missed_inputs=0`；`arrival_ms` 相对本 tick 节拍起点为 1.6–21.8 ms（均值约 6 ms），远低于 400 ms 等待上限。
- `wall_duration_ms` 比名义时长多 33–38 ms（如 seed 3：15,287.5 vs 15,250.0）；即录制是实际 20 Hz 节奏而非加速回放。
- `legacy` 轨迹（v0.1.0）同样 2 客户端、0 漏输入，排除了"时序异常导致重叠"的解释：其重叠是规则/实现缺陷。

### OBS-005：困难档难度体感（基于规则压力与 bot 对局，不是真人主观评分）

- 困难档的四个压力来自：25×15 场地 + 7 个墙格、每回合 1 次跃迁、回合第 30/55/80 tick 的三档风暴收缩、以及 2 tick 最坏情况前瞻的 `chaser` bot。
- 3 条 v0.2.0 对局的主死亡原因是 `trail_own`（自陷，11/14），另有 1 次 `trail_other` 与 2 次 `wall`；未见 `head_on`，说明修复后的同格规则与 bot 的规避均在起作用。21 次死亡中 v0.1.0 的 7 次为 3 次 `trail_own`、2 次 `trail_other`、2 次 `storm`（其中 2 个回合双方同 tick 死亡 → 平局）。
- 判断：困难档不只是名字——风暴与墙体在 267–305 tick 的对局中被实际触碰；但 bot 对人是强是弱没有真人数据，不在本评审结论内。

### OBS-006：画面与数据一致性的抽样

- 285/285 帧重渲染与记录像素哈希一致（校验器）；HUD 的 `in RB / in L` 与 `inputs.jsonl` 的 `inputs_text` 同源；`trajectory.csv` 的每 tick 输入、比分、状态哈希与 JSONL 逐行一致。
- 抽样：seed 50 的 tick 140（风暴 margin 3、P1 撞墙、回合结束）、seed 3 的 tick 137（跃迁）、seed 10 的 tick 298（终局）、bug 轨迹的 tick 12（同格双活）与 tick 52（回合结束）、tick 49（双跃迁违规）均人工对照过 `events.jsonl`/`states.jsonl`/CSV。每一步的坐标、比分与哈希都可对上。

## 3. BUG-001：同格相遇不判死（严重，已修复）

| 项 | 内容 |
|---|---|
| 首次观察 | v0.1.0 规则、seed 3、match `cw-v010-bug001-seed03`、scenario `bug-repro:BUG-001`、tick 11 |
| 复现坐标 | tick 11 双方同时到 `(11,9)`（P1 朝 R、P2 朝 L）；tick 12 输入 P1 `L`、P2 `R`，双方转向 U 后同处 `(11,8)` |
| 画面/数据 | `frames/frame_00012.png`（HUD：双方 `ALIVE`、比分 0:0、`LIVE`）；`states.jsonl` tick 12 两人均为 `(11,8)`、`alive=true`；`trajectory.csv` 行 `12,600.0,frames/frame_00012.png,L,R,0,0,acd03011…` |
| 审计 | `verify_trajectory.py` 对 v0.1.0 轨迹报 `alive_overlap_ticks=124`，首次 `tick=11 at [11,9]`；逐 tick 列表见 `evidence/verify-cw-v010-bug001-seed03.json` 的 `audit.alive_overlaps_first` |
| 期望 | 规则规定"双方同 tick 进入同一格 → 双方死亡、回合平局、均不得分"（见 `docs/DESIGN.md` §1） |
| 实际 | 双方都存活，继续同格跑动；之后交替重合/分开（重合 tick 如 11、12、13、15、17、18、21、22……，共 124 个） |
| 根因 | 碰撞判定只把每个玩家与"移动前的轨迹/墙/风暴"比较，从未比较两枚**新头格**是否相同；规则开关 `head_on_same_cell_is_lethal=false`。同格格若不在旧轨迹中，双方都"合法"进入 |
| 影响 | 该局 245 tick 中 124 tick 双活同格；双方 bot 的预测也按同一错误规则评估（它们按快照里的开关读取），不会回避同格，比赛结果因此与 v0.2.0 不同（同 seed：v0.1.0 0:3/245 tick，v0.2.0 2:3/305 tick） |
| 修复 | v0.2.0（commit `459d6bb`）开关置 true，在移动后加 `new_pos[1] == new_pos[2] → 双方 dead，cause=head_on`，回合 `draw`、不得分，并入 `head_on` 事件 |
| 回归测试 | `tests/test_engine.py`：`test_same_cell_head_on_v020_is_lethal`（双方死、平局、无得分、事件、轨迹不写入）、`test_same_cell_head_on_v010_is_bug`（旧规则双活）、`test_crossing_swap_is_lethal_in_both_versions`（换位互撞在旧规则也应死——由轨迹判定）；`tests/test_pipeline.py::test_bug001_and_bug002_seed3_regression` 断言 seed 3：`overlap_ticks=[11,…]` 共 124、`overlaps=0`（v0.2.0） |
| 对照 | `cw-v020-seed03`（同 seed 3、同 bot 名、v0.2.0）：0 次同格存活、305 tick、2:3，见 `evidence/verify-cw-v020-seed03.json` |
| 复验命令 | `python -m unittest discover -s tests -p "test_engine.py" -v -k "head_on"`；`python -m unittest discover -s tests -p "test_pipeline.py" -v -k "regression"`；`python scripts/scan_seeds.py --game-version 0.1.0 --seed-start 3 --seed-end 3`（overlaps=124）对比 `--game-version 0.2.0`（overlaps=0） |

说明：BUG-001 的修复不改变"互换位置"的判定；换位时双方各自进入对方旧头格（旧头格在对方轨迹中），由轨迹规则杀掉，两个版本语义一致且有测试覆盖。

## 4. BUG-002：跃迁只查落点，可穿越墙/轨迹（严重，已修复）

| 项 | 内容 |
|---|---|
| 首次观察 | v0.1.0 规则、seed 3、match `cw-v010-bug001-seed03`、tick 49 |
| 复现输入 | tick 49：P1 `RB`、P2 `LB`（`inputs.jsonl`，双方各剩 1 次跃迁） |
| 复现坐标 | 移动前 P1 `(4,13)` 朝 D、P2 `(2,13)` 朝 D。P1 右转到 L 后跃迁至 `(1,13)`，路径 `(3,13),(2,13),(1,13)`；P2 左转到 R 后跃迁至 `(5,13)`，路径 `(3,13),(4,13),(5,13)`。两人的路径各自穿过对方的头/轨迹格，却都存活到 tick 50 以后（`states.jsonl` tick 49：P1 `(1,13)`、P2 `(5,13)`、`alive=true`、`blink=0`） |
| 审计 | 该轨迹 9 次跃迁全部为路径违规；同一校验器对 3 条 v0.2.0 轨迹报 0 次违规。`verify_trajectory.py` 报告 `blink_path_violations=9`，前 6 条见 `evidence/verify-cw-v010-bug001-seed03.json` 的 `audit.blink_path_violations_first` |
| 期望 | 跃迁要求路径 3 格与落点全部满足：界内、非墙、非任一方移动前轨迹、非风暴（`docs/DESIGN.md` §1）；否则请求被忽略、照常走 1 格且不扣次数 |
| 实际 | 只检查落点 `path[-1]`，中间格完全不查；因此能跳过墙/对手头/对手轨迹 |
| 根因 | 规则开关 `blink_requires_clear_path=false`；`sim.step` 中 `checks = path if flag else path[-1:]` |
| 影响 | 9/9 次旧版跃迁靠"穿障"完成，逃逸路线与结算不可信；v0.2.0 中同样 bot 的跃迁只在安全时发生，3 条交付对局共 3 次跃迁且路径全部通过审计 |
| 修复 | v0.2.0 开关置 true，逐格检查路径 3 格（界内/墙/双方轨迹/风暴）；不合法则按普通前进处理、不扣次数 |
| 回归测试 | `tests/test_engine.py`：`test_blink_through_wall_allowed_in_v010_bug`（旧规则穿墙成功）、`test_blink_through_wall_rejected_in_v020`（新规则被拒并按普通移动撞墙死亡、次数不减）、`test_blocked_landing_keeps_charge_and_moves_normally`、`test_blink_success_moves_three_cells`；`test_pipeline.py::test_bug001_and_bug002_seed3_regression` 断言 `bad_blink_count`：旧 9、新 0 |
| 复验命令 | `python -m unittest discover -s tests -p "test_engine.py" -v -k "blink_through_wall"`；`python scripts/scan_seeds.py --game-version 0.1.0 --seed-start 3 --seed-end 3`（bad_blinks=9）对比 `--game-version 0.2.0`（bad_blinks=0） |
| 备注 | tick 49 不是 4 的倍数，无对应帧；可用 `frame_00048.png`（跃迁前）与 `frame_00052.png`（后续回合结束）作画面上下文，tick 49 的位移由 `events.jsonl` 的 `blink` 事件、`inputs.jsonl` 与 `states.jsonl` 三处对齐证明。v0.2.0 对照在 tick 137 的合法跃迁有 `frame_00136/00140.png` 前后帧。 |

## 5. 回归与对照汇总

| 项 | v0.1.0 seed 3 | v0.2.0 seed 3（同 seed、同 bot 名） |
|---|---|---|
| 总 tick / 回合 | 245 / 5 | 305 / 5 |
| 比分 | 0 : 3（P2） | 2 : 3（P2） |
| 平局回合 | 2 次（tick 107、209，双方同 tick 死亡） | 0 次（5 回合均 point） |
| 双活同格 tick | 124 | 0 |
| 跃迁次数 / 路径违规 | 9 / 9 | 1 / 0 |
| 死亡原因 | trail_own 3、trail_other 2、storm 2 | trail_own 4、trail_other 1 |
| 每 tick 状态重放/帧重渲染 | 245/245、63/63 | 305/305、78/78 |
| 漏输入 | 0 | 0 |

结论：两个缺陷的症状、根因、修复、回归测试与同 seed 对照都可在本包内复核；v0.1.0 轨迹作为**缺陷复现样本**交付，不作为正常对局样本。使用者应按 `manifest.game.version` 区分：v0.2.0 的 3 条才是正常游玩轨迹。

## 6. 评审边界与未验证项

- 不是第三方真人试玩；没有真人主观评分、舒适度或"好不好玩"结论。bot 对人类的强弱未评测。
- 只在 `127.0.0.1` 回环、20 Hz、本机负载下录制；未做公网延迟/丢包/抖动、重连恢复、长时间稳定性（规则上限 1,800 tick/局，实际最长 305 tick）、时钟漂移或安全渗透。
- 渲染帧与 PNG 哈希在 Python 3.14.0 + Pillow 12.1.1 + Windows 11 下记录；换 Pillow/字体版本后像素可能有差异，可先用 `verify_trajectory.py --no-render` 做状态/输入/事件/CSV/文件哈希校验，再在记录环境复验像素。
- 交付对局的最大风暴边界是 seed 50 的 margin 3（回合 2，回合 tick 80 刚好达到）；margin 3 之后的持续压力、更长的风暴对抗只由规则与单元测试覆盖，没有长局样本。
- v0.2.0 的交付对局没有 `draw`、`draw_timeout`、`head_on`、`tick_cap`、`round_cap` 的实际发生样本（这些路径由单元测试覆盖）；旧版轨迹的 2 个平局来自双死而非同格规则。
- 没有音频、视频、配音、过场、镜头与本地化；HUD 只有英文标签；没有键盘/手柄/触屏前端，也没有 AI 对手以外的人类对手。
- "困难"是对规则压力（风暴、7 墙、单次跃迁、chaser 前瞻 bot）的描述，不等于针对人类玩家校准的难度曲线；如需真人校准，应另立规则版与真人试玩，不属本单交付。
- 未做跨平台（Linux/macOS）实测；脚本依赖 Python 标准库与 Pillow，理论上可移植，但帧哈希以记录环境为准。
