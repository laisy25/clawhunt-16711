# 设计说明（DESIGN）

本文说明 Crosswire Arena 的规则、确定性契约、联机协议、bot 与渲染器实现，以及为什么这样选。文件格式与验收命令见 `DELIVERY.md`，试玩结论见 `PLAYTEST.md`。

## 1. 命题与规则（困难档）

**一句话**：25×15 网格上的双人光迹对决，先到 3 分者胜；困难档叠加 7 个墙格、每人每回合 1 次 3 格"跃迁"和回合内收缩的红色风暴区。

规则常量的唯一来源是 `src/crosswire/rules.py` 的规则快照；每条轨迹的 `manifest.game.rules` 保存录制时的完整快照，并以规范化 JSON 的 SHA-256 作为 `rules_hash`。v0.2.0 快照要点：

| 项 | 值 |
|---|---|
| 网格 / 墙格 | 25 × 15；墙格 `(6,3) (6,11) (12,6) (12,7) (12,8) (18,3) (18,11)` |
| 出生 | P1 `(4,7)` 朝 R；P2 `(20,7)` 朝 L |
| 时钟 | `tick_rate_hz=20`（50 ms/tick）；每 4 tick 一帧（5 fps），末 tick 必有帧 |
| 每 tick 前进 | 1 格；存活玩家每次 `step` 都必须移动（没有"停"） |
| 转向 | `left` 逆时针 90°，`right` 顺时针 90°；两者同时为真 → 不转向 |
| 跃迁（blink） | 每人每回合 1 次（回合重置）；沿当前朝向跳 3 格。v0.2.0 要求路径 3 格与落点全部在界内、不是墙、不在任一方（移动前）轨迹内、不在风暴内。条件不满足时请求被忽略：照常前进 1 格、不扣次数 |
| 轨迹 | 所有存活时经过的格子（含出生格与当前头格）。正常移动进入任一方移动前轨迹（含对手旧头格）即死；双方互换位置时各自进入对方旧头格，双方都死 |
| 同格相遇 | v0.2.0：双方移动后落在同一格 → 双方死亡（`head_on`），回合平局。这是 BUG-001 的修复点 |
| 风暴 | 安全区为 `[m, W-1-m] × [m, H-1-m]`，`m = 0 (round_tick<30)；否则 min(3, 1 + floor((round_tick-30)/25))`，即在回合 tick 30/55/80 变为 1/2/3。移动结束后落在安全区外的存活玩家死亡（`storm`）。所以 3 档安全区是 19×9（x∈[3,21], y∈[3,11]），出生点仍在安全区内 |
| 回合与得分 | 一方死亡 → 另一方 +1 分（`point`）；双方同 tick 死亡或回合达到 700 tick → 平局（`draw` / `draw_timeout`），不得分。回合结束后，下一个 tick 在 `step` 开头重置出生、轨迹、跃迁次数与风暴，并在同一 tick 应用新回合输入 |
| 比赛结束 | 回合结束时有人达到 3 分 → `points`；或总 tick 达到 1,800 → `tick_cap`；或完成 12 回合 → `round_cap`。封顶时分数高者胜，同分则 `winner=null`。终局状态的 `finished=true` |
| 事件 | `round_start / storm / blink / death / head_on / round_end / match_end`（模拟事件）；`client_join / server_match_start / missed_input`（记录事件） |

`step(state, inputs, rules)` 的实际顺序是：① 若上一 tick 回合已结束且比赛未结束，先重置回合；② `tick += 1`，`round_tick += 1`，按 `round_tick` 更新 `storm`；③ 同时结算双方转向；④ 同时结算双方跃迁/前进（跃迁合法性只依赖移动前状态）；⑤ 以移动前轨迹判定撞墙/越界/撞轨迹/进风暴，再做同格相遇判定（v0.2.0）；⑥ 写入新位置、方向、余下跃迁次数、存活标志，把存活者的新头格加入轨迹（死者不延长轨迹）；⑦ 结算回合结果与得分；⑧ 结算比赛终局。全程不使用随机数与墙钟，时间只出现在记录层（`arrival_ms`、`wall_ms`、`wall_duration_ms`）。

**计数口径**：`storm` 事件是回合内 `round_tick` 跨过 30/55/80 边界时各计一次（每回合最多 3 次，随回合重置），**不是**整局只计三次；3 条 v0.2.0 对局各 9 次（例如 seed 3 的五回合分别为 2/2/1/2/2 次）。只有 seed 50 的回合 2 达到 `round_tick` 80（全局 tick 140）出现 margin 3；其余回合都在 80 前结束，因此不会到 19×9。跃迁次数每人每回合重置为 1。v0.1.0 缺陷局的 0:3 是 5 回合（3 个得分回合 + 2 个平局）的结果。

**为什么把风暴起点设到回合第 30 tick**：实测 bot 回合多在 30–90 tick 结束；若按 160 tick 起风，交付对局中风暴永远不会出现，"困难"只剩规则文本。改为 30/55/80 后，3 条 v0.2.0 完整对局共出现 27 次风暴事件（4 条合计 34 次），其中 seed 50 的回合 2 真正进入 19×9 安全区。代价是回合更短、更惩罚迟疑——这正符合"困难"定位。

## 2. 确定性契约

- **纯函数转移**：`step` 只依赖 `(state, inputs, rules)`，内部 `deepcopy` 后修改并返回新状态；不读环境变量、时间、随机源或文件。同一输入序列必得同一状态序列。
- **完整状态**：一个状态包含 tick、回合号、回合内 tick、风暴边界、双方位置/方向/分数/余量/存活、双方完整轨迹、回合结果、比赛结果。结果不是事后统计，而是状态的一部分。
- **规范哈希**：`canonical_json = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`，UTF-8；`state_hash = sha256(canonical_json(state))`，`rules_hash` 同理。键序不影响哈希。
- **输入记录语义**：`inputs.jsonl` 的 tick `t` 行就是 `step(state[t-1], inputs[t])` 实际应用的输入（tick 0 固定空），即对 t ≥ 1 有 `state[t] = step(state[t-1], inputs[t])`；第 t 行输入对应 tick t 的状态，不是 tick t+1。客户端在收到 `state[t-1]` 后选择它，因此重放只需输入序列，不需要重跑 bot。
- **帧函数**：`frame(t) = render(state[t], inputs[t], meta, rules)`；在 `t % 4 == 0` 或 `t == 末 tick` 时保存。PNG 字节哈希与解码后 RGB 像素哈希都入 `frames.jsonl`。重渲染校验的是像素哈希；在 Pillow 12.1.1 下 PNG 字节哈希也稳定。
- **规则快照不可变**：旧轨迹自带规则快照，校验器按快照重放。v0.2.0 代码保留 v0.1.0 快照（两个布尔规则开关为 false），因此不必 checkout 旧代码就能复现历史缺陷——这使 BUG 回归测试与旧记录校验可在同一版本完成。
- **清洁溯源**：录制时由 `recorder.git_provenance()` 读取 `HEAD`、精确 tag、分支与已跟踪文件是否修改，写入 manifest；`verify_all.py` 默认要求 `git_dirty=false` 且 tag 指向记录的 commit。

`state` 示例（v0.2.0，seed 3，tick 137，节选）：

```json
{"tick":137,"round":3,"round_tick":11,"storm":0,
 "players":[{"slot":1,"x":11,"y":11,"dir":"D","score":1,"blink":0,"alive":true},
            {"slot":2,"x":12,"y":10,"dir":"D","score":1,"blink":1,"alive":true}],
 "trails":{"1":[[...],[11,8],[11,11]],"2":[[...],[12,10]]},
 "round_result":null,"round_winner":null,"winner":null,"finished":false,"end_reason":null}
```

该 tick 输入 P1=`RB`（右转后向前跃迁 3 格 `(11,8)→(11,11)`）、P2=`L`；对应 `frame_00136.png` 与重渲染都含此位置。

## 3. 联机与录制

- **拓扑**：录制主进程内运行权威服务器（同时是唯一轨迹写入者），另启动 2 个客户端子进程（各为独立操作系统进程），经 `127.0.0.1` 的临时端口建立两条独立 TCP 连接。服务器为每个连接起读线程；主循环按 20 Hz 节拍推进。
- **协议**：NDJSON over TCP，一行一条 JSON。消息：
  - C→S `{"type":"join","slot":1|2,"name":"…","strategy":"chaser"}`（连接后首条）。
  - S→C `{"type":"welcome","slot":…,"match_id":…,"seed":…,"rules":{…},"input_lead_ticks":0}`。
  - S→C `{"type":"state","tick":t-1,"state":{…}}`（每 tick 节拍开始时发送）。
  - C→S `{"type":"input","tick":t,"input":{"left":bool,"right":bool,"blink":bool}}`。
  - 终局后 S→C 再发一次终局 `state` 与 `{"type":"end","winner":…,"scores":{…},"end_reason":…,"ticks":…}`。
- **时序**：`input_lead_ticks = 0`，即客户端看见 `state[t-1]` 后才能决定 tick `t` 的输入，每 tick 一个 RTT。服务器以 `start + (t-1)/20 s` 为节拍基准发送状态；在 400 ms 的 `input_timeout_ms` 内没收到某玩家的 tick `t` 输入，就把该玩家记一次 `missed_input`、按空输入（直行、不跃迁）继续，并在 manifest 中可审计。本地回环实测每 tick 的 bot 决策与传输之和远低于 50 ms，4 条轨迹均为 0 漏输入。录制是真实 20 Hz 实时节奏，故墙钟约等于名义时长。
- **客户端只见公开状态**：`client.py` 不读文件、不共享进程内存；bot 仅依据收到的 `state` 与 `rules` 决策。两个客户端使用同一策略但各自的 PRNG 流由 `(seed, slot)` 派生，避免镜像同步。
- **防覆盖**：`record_match.py` 拒绝已存在的输出目录；录制结束写 `manifest.json` 后返回 0。

## 4. Bot 策略（chaser）

`src/crosswire/bots.py` 的 `ChaserBot` 是交付对局的"困难"对手，确定性、无学习、无隐藏信息：

1. 以 `start_state(state, rules)` 得到本 tick 的"生效前状态"（上 tick 若回合结束，先应用重置），避免在回合切换 tick 上误判。
2. 候选动作 = `straight/left/right` × `blink∈{否，若有余量则是}`，最多 6 个。
3. 对每个候选，按对手三种转向（直行/左/右、不跃迁）分别预测一 tick：统计**存活**次数（0–3）；对每个存活分支再做一 tick 前瞻（自己三种转向、对手直行）：若至少一种后续动作存活则记为"前瞻存活"。
4. 评分键：`(存活次数, 前瞻存活次数, -(到对手头的 BFS 距离 + 4如果使用跃迁))`，取最大；完全相同者用本 bot 的 xorshift32 流随机选一（`rng = seed ^ (0x9E3779B9 * slot)`）。
5. 只用 bbox 内的 BFS 距离作为进攻倾向，障碍 = 墙、双方轨迹（目标头格除外）、风暴区。

这样选的原因：① 最坏情况安全约束让 bot 在 v0.2.0 中不会主动走进同格相遇，但在被轨迹与风暴逼住时仍可能死亡，比赛会在 200–400 tick 内自然结束；② 距离项让双方积极接战，产生风暴收缩下的夹击与自陷；③ 4 格跃迁惩罚避免把稀缺资源浪费在开局冲刺，只在逃生/明显缩短路线时使用；④ 每 tick 约 70 次纯 Python `step` 预测，单进程单 tick 耗时在回环预算（50 ms）内，实测 0 漏输入。

`straight` 策略（从不转向/不跃迁）只用于测试。

## 5. 渲染器（renderer-1）

- 纯函数 `render_frame(state, inputs, meta, rules)`；固定 1128×568：左边 25×15 格 ×32 px 竞技场，右边 260 px HUD。仅用 Pillow 的 `ImageDraw` 图元与 `ImageFont.load_default(size=…)`（Aileron Regular，随 Pillow 分发），无任何外部图片/字体/纹理文件。
- 画面元素：棋盘格底、网格线、墙块、红色风暴区与安全区描边、双方轨迹（暗色圆角块）与头（亮色圆角块＋朝向三角；死亡显示灰头红叉）、HUD（match id、version、tick/秒、round、round_tick、storm margin 与安全尺寸、双方分数/朝向/跃迁次数/存活、当前 tick 输入文本、状态/终局横幅、图例、`rules_hash` 前 12 位）。
- HUD 的输入文本与 `inputs.jsonl` 的 `inputs_text` 同源（`L`/`R`/`B`，空为 `-`），便于肉眼把画面与 CSV 对齐。
- 为什么用 PNG 而不是视频：逐帧文件可与 `frames.jsonl` 的像素哈希一一对应，能自动验证"画面 = 渲染(state, input)"；视频编码不可逐像素复核。5 fps 是有意的体积/可读性折中（4 条共 285 帧，帧数据约 12.1 MB）。

## 6. 版本历史与缺陷

| 版本 | commit / tag | 内容 |
|---|---|---|
| 0.1.0 | `fd5c5d8` / `v0.1.0` | 引擎、协议、bot、录制器、扫描器。规则开关 `head_on_same_cell_is_lethal=false`、`blink_requires_clear_path=false` → BUG-001、BUG-002 存在 |
| 0.2.0 | `459d6bb` / `v0.2.0` | 两开关置 true：同格相遇双方死亡；跃迁检查整条 3 格路径。加入校验器、批量校验、汇总、30 个测试、第三方声明；保留 0.1.0 规则快照 |

- **BUG-001（v0.1.0）**：`step` 只检查"新头格是否在对方移动前轨迹/墙/风暴中"，从不比较双方**新头格是否相同**。双方同 tick 进入同一空格时都在旧轨迹之外，于是双活重叠。修复：移动后用 `new_pos[1] == new_pos[2]` 判双方 `head_on` 死亡、回合平局。详细证据见 `PLAYTEST.md`。
- **BUG-002（v0.1.0）**：跃迁合法性只检查落点格，不检查中间两格，因此可以越过墙或对方头/轨迹落在空格上。修复：v0.2.0 检查路径 3 格全部满足界内、非墙、非任一轨迹、非风暴。
- 为什么不"直接改历史"：旧缺陷复现轨迹是交付物的一部分，保留 v0.1.0 快照与 tag 使"录制时的规则"可独立重放；v0.2.0 用同一引擎、同一 seed 产出对照，把"修复"变成可重测的事实。

## 7. 取舍与已知限制

- 选择自研轻量引擎而非现成游戏引擎：保证 step 纯函数、hash 可复算、只依赖 Pillow；代价是没有音效、粒子、镜头等商业游戏表现，这些不在本单范围。
- 选择 bot 对局：可复现、无隐私、可自动化；代价不是真人试玩数据，"试玩评审"是内部技术评审（见 `PLAYTEST.md` 声明）。
- 选择 20 Hz 锁步：每 tick 一次状态广播，无需客户端预测/回滚，故事件简单、可审计；代价是每 tick 一个 RTT，只适合本地/低延迟环境（本包只验证回环）。
- 回合在下一 tick 开头重置并立即应用输入，因此不存在"空转"的重置 tick；画面可能在回合间跳变（死亡帧在 t，下一帧已是新回合），这由 `round_result` 与 `round_start` 事件明确标记，校验器按同一逻辑重放。
- 风暴最大 margin 3 只在 seed 50 的第 2 回合实际到达（回合 tick 80）；其余交付回合最高 margin 2。更深的收缩没有在交付对局中自然出现，单元测试覆盖了 3 档边界与安全区外致死。
