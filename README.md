# Crosswire Arena — B3 游玩轨迹交付包（多人联机 · 困难）

**选题一句话**：两名玩家在 25×15 的电网竞技场里各驾驶一条光迹，每 tick 沿当前朝向前进一格、只能左右 90° 转向，每人每回合有一次 3 格"跃迁（blink）"；撞墙、越界或撞入任一玩家的轨迹即出局，先到 3 分者胜。困难档在回合第 30 / 55 / 80 tick 依次把安全区收缩为 23×13 → 21×11 → 19×9，场地另有 7 个墙格；权威服务器以 20 Hz 推进，每帧画面、每 tick 操作与结果在同一份状态上对齐记录。

本包是一套**原创、可运行、可逐 tick 重放、可逐帧重渲染复核**的多人联机游玩轨迹材料：1 个可运行工程（源码、素材渲染器、版本历史、设计说明）＋ 4 条完整轨迹（3 条 v0.2.0 当前版本完整对局 ＋ 1 条 v0.1.0 缺陷复现；后者是按旧规则录制的负样本，不计入当前版本完整对局，seed 3 同时有 v0.1.0 缺陷版与 v0.2.0 修复版，可直接对照）＋ 1 份内部试玩评审 ＋ 校验证据。除运行时依赖 Pillow（含其内置 Aileron 字体）外，没有第三方游戏素材、真实生产数据、凭证或个人信息。每局由 2 个确定性 bot 客户端（各占独立操作系统进程）经回环 TCP 接入权威服务器；轨迹形态是逐 tick 输入/状态/事件＋每 4 tick（及末 tick）的 PNG 画面序列（5 fps），不是封装视频，也不含真人玩家、键盘前端或音视频。

## 交付清单与实测结果

| 验收项 | 交付物 | 实测事实（本包 4 条轨迹） |
|---|---|---|
| 1. 一套「多人联机·游玩轨迹」＋结构/格式说明 | `data/trajectories/` 4 条轨迹；`docs/DELIVERY.md`；本 README | 3 条 v0.2.0 完整对局 ＋ 1 条 v0.1.0 缺陷复现；共 1,115 tick、285 帧、309 个文件、13,570,858 字节（12.94 MiB）；文件数仅指 4 条轨迹目录内，不含工程/文档/证据 |
| 2. 工程能运行 | `src/crosswire/`、`scripts/`、`tests/` | 30 个自动测试通过（含 1 个真实 TCP 双客户端端到端录制—校验测试与 2 个篡改拒绝测试）；命令见下 |
| 2. 轨迹三要素可对齐 | 每条轨迹的 `frames/`、`inputs.jsonl`、`states.jsonl`、`events.jsonl`、`trajectory.csv` | 逐 tick 重放 1,115/1,115 tick 一致；285/285 帧由记录状态重渲染后像素级一致；0 次漏输入 |
| 2. 评审可定位到版本与场景 | `docs/PLAYTEST.md` | BUG-001：v0.1.0 tag/commit `fd5c5d8`、match `cw-v010-bug001-seed03`、tick 11/12、帧 `frame_00012.png`、坐标 (11,9)/(11,8)；同 seed 3 的 v0.2.0 对照 `cw-v020-seed03` 中 0 次重叠 |
| 3. 可供量 | 见下文「同类可供量」 | 本单交付 1 套（4 条轨迹）；追加同类对局的机器耗时已实测，估算单列并注明未做批量实测 |
| 4. 来源与授权 | `docs/SOURCES.md`、`LICENSE`、`CONTENT-LICENSE.md`、`THIRD_PARTY_NOTICES.md` | 代码原创 MIT；文档/帧/轨迹/评审原创 CC BY 4.0；运行时仅 Pillow（MIT-CMU）与内置 Aileron 字体（No Rights Reserved） |

### 四条轨迹

| 轨迹目录 | 版本（tag / commit） | 场景 | 玩家（slot 1 / slot 2） | tick / 名义时长 | 帧 | 结果 | 记录结果 |
|---|---|---|---|---|---|---|---|
| `cw-v020-seed03` | v0.2.0 / `459d6bb` | `hard-duel:seed03` | ALPHA-01 / BRAVO-01 | 305 / 15.25 s | 78 | 2 : 3，BRAVO-01 胜 | `points` 结束；9 次风暴收缩（最大 margin 2）；1 次合法跃迁；0 重叠；0 次路径违规 |
| `cw-v020-seed10` | v0.2.0 / `459d6bb` | `hard-duel:seed10` | CHARLIE-01 / DELTA-01 | 298 / 14.90 s | 76 | 3 : 2，CHARLIE-01 胜 | `points` 结束；9 次风暴收缩（最大 margin 2）；1 次合法跃迁；0 重叠 |
| `cw-v020-seed50` | v0.2.0 / `459d6bb` | `hard-duel:seed50` | ECHO-01 / FOXTROT-01 | 267 / 13.35 s | 68 | 3 : 1，ECHO-01 胜 | `points` 结束；风暴安全区收到 19×9（margin 3）；2 次撞墙、2 次自撞轨迹；0 重叠 |
| `cw-v010-bug001-seed03` | v0.1.0 / `fd5c5d8` | `bug-repro:BUG-001` | ALPHA-01 / BRAVO-01 | 245 / 12.25 s | 63 | 0 : 3，BRAVO-01 胜 | 缺陷复现：124 tick 两人同格存活；9 次跃迁路径穿过被占格；0 漏输入 |

每条的 `manifest.json` 记录：完整规则快照与 `rules_hash`、seed、`game.version`、`git_commit` / `git_tag` / `git_dirty`、两名玩家的独立客户端地址与端口、输入包数（245/305/298/267，各自等于 tick 数）、漏输入数 0、对齐契约、各文件 SHA-256、结果与结束原因。四条均在 `git_dirty=false` 的干净提交上录制：v0.2.0 三条的规则哈希为 `79006f...`，v0.1.0 一条为 `1fa3cb...`；录制墙钟 12.28–15.29 s，比名义时长多 33–38 ms（20 Hz 实时节奏）。

**文件清单（309 个）**：每条轨迹目录含 6 个非帧文件（`manifest.json`、`inputs.jsonl`、`states.jsonl`、`events.jsonl`、`frames.jsonl`、`trajectory.csv`）与帧 PNG；309 = 285 张 PNG + 4×6 个非帧文件（目录自身不计）。285 帧含 4 张 tick 0 初始帧（每条轨迹首帧必为 tick 0）；帧 tick 为 `{t ∈ [0,N] : t % 4 == 0} ∪ {N}`。`summary.json` 的 `material_role` 字段把当前版本完整对局标为 `full_match`、旧版缺陷复现标为 `defect_reproduction`，`verification.json` 的 `pass_policy` 说明两者的校验口径。

**计数口径**：风暴按回合重置；`storm` 事件是回合内 `round_tick` 跨过 30/55/80 边界时各计一次，因此 3 条 v0.2.0 对局各 9 次（seed 3 五回合分别为 2/2/1/2/2）；只有 seed 50 的回合 2 达到 `round_tick` 80（全局 tick 140），出现 margin 3。跃迁为每人每回合 1 次（每回合重置）。v0.1.0 缺陷局的 5 回合含 2 个平局（tick 107、209，双方同 tick 死亡），3 个得分回合均由 P2 得分，故比分为 0:3。

## 工程能运行：复现命令

环境：Python 3.14.0（仅标准库即可运行服务器/客户端/校验/扫描；渲染与逐帧校验需 Pillow 12.1.1；Windows 11 实测）。Pillow 的唯一外部用途是 PNG 编解码与矢量绘制，字体为 Pillow 内置的 Aileron Regular，不读取任何外部素材文件。要复现本包记录环境，可用 `requirements-lock.txt` 锁定（Pillow==12.1.1；Python 3.14.0）；换环境时先用 `--no-render` 做状态/输入/事件/CSV/文件哈希校验。

```powershell
# 1) 安装唯一第三方依赖（Pillow>=10.1；记录环境可用 requirements-lock.txt 锁定 Pillow==12.1.1）
python -m pip install -r requirements.txt

# 2) 全量测试：30 个自动测试（25 个引擎用例 + 3 个回归/确定性 + 1 个渲染确定性 + 1 个真实联机端到端，端到端内含 2 个篡改拒绝断言）
python -m unittest discover -s tests -v

# 3) 全量校验 4 条轨迹（读回、重放 1,115 tick、重渲染 285 帧并比对像素）
python scripts/verify_all.py

# 4) 输出逐条汇总（表格与 evidence/summary.json）
python scripts/summarize.py

# 5) 单条复核（示例：v0.2.0 seed 3）
python scripts/verify_trajectory.py data/trajectories/cw-v020-seed03

# 6) 新录一条真实联机对局（示例：seed 61，约 15 秒）
python scripts/record_match.py --match-id cw-v020-demo --seed 61 --bot1-name NOV-01 --bot2-name VIOLET-01

# 7) 种子扫描（不联网、不出帧；用于选局或复现缺陷）
python scripts/scan_seeds.py --game-version 0.2.0 --seed-start 1 --seed-end 10
python scripts/scan_seeds.py --game-version 0.1.0 --seed-start 3 --seed-end 3
```

实测结果（原文在 `evidence/`）：

- 测试：`Ran 30 tests ... OK`（`evidence/test-unit.log`）。
- 校验：`evidence/verification.json` → `all_ok: true`，`trajectory_count: 4`，`totals: {ticks: 1115, frames: 285, frames_rendered_and_matched: 285, replay_ticks: 1115, missed_inputs: 0, blinks: 12, storm_events: 34, death_events: 21, alive_overlap_ticks: 124, blink_path_violations: 9}`；124 次重叠与 9 次跃迁路径违规**只**出现在 v0.1.0 缺陷复现轨迹中，3 条 v0.2.0 轨迹均为 0。`evidence/verify-all.log` 记录了 4 条均 `OK` 的逐条结果。
- 校验通过口径：`verify_all.py` 的 `ALL OK` 指每条轨迹在**其 manifest 记录的规则快照**下自洽。v0.1.0 的两个规则开关为 false（`head_on_same_cell_is_lethal`、`blink_requires_clear_path`），故 124 个双活同格 tick 与 9 次跃迁路径违规作为**预期缺陷证据**被 audit 计数，不判错；v0.2.0 两个开关为 true，出现任一重叠、路径违规或存活玩家站在风暴区即 FAIL（本包 3 条 v0.2.0 均为 0）。`evidence/verification.json` 的 `pass_policy` 字段与 `evidence/verify-all.log` 的 `PASS POLICY` 行记录了该口径。
- 录制墙钟：seed03 15.29 s（名义 15.25 s）、seed10 14.94 s（14.90 s）、seed50 13.39 s（13.35 s）、缺陷复现 12.28 s（12.25 s），均比名义时长多 33–38 ms。
- 校验耗时：4 条合计约 6 s（含 285 帧重渲染，本机空载实测；耗时随机器负载变化）；测试 30 条约 15 s；单条扫描约 1–3 s（bot 决策为纯 Python）。

## 已实现的验收对应关系

1. **一套材料 + 结构/格式说明**：4 条轨迹的目录规范、字段表、对齐语义、示例行见 `docs/DELIVERY.md`。
2. **工程能运行**：`scripts/record_match.py` 在录制主进程内运行权威服务器线程，并拉起 2 个独立客户端子进程，实时录制一局；`tests/test_pipeline.py::EndToEndTests` 在临时目录自动执行这条真实 TCP 路径，再调用校验器，并验证改写一条状态或一个 PNG 字节都会被拒绝。
3. **三要素可对齐**：索引约定：`state[0]` 为 tick 0 初始状态、tick 0 输入为空；对 t≥1，`state[t] = step(state[t-1], inputs[t])`（第 t 行输入产生 tick t 的状态，不是 tick t+1）。对任意帧 tick `t`：画面 `frames/frame_{t:05d}.png = render(state[t], inputs[t])`；操作 `inputs.jsonl` 的 tick `t` 行就是 `sim.step()` 生成 `state[t]` 时所应用的输入；结果（位置、方向、分数、存活、跃迁次数、风暴边界、胜者、结束原因）全部在 `states.jsonl` 的 `state[t]` 内。校验器从 `state[0]` 按输入重放到终局，逐 tick 比对完整状态与哈希，再把每一帧用记录状态重渲染并比对像素。完整定义见 `docs/DELIVERY.md` §3。
4. **评审可定位到版本与场景**：`docs/PLAYTEST.md` 每条评审均带 `version / tag / commit / match_id / scenario / seed / tick / 帧文件 / 坐标 / 命令`。BUG-001（同格相遇不判死）与 BUG-002（跃迁只查落点、穿墙穿轨迹）在 v0.1.0 复现轨迹中各有实测证据，修复与回归测试在 v0.2.0，且同 seed 3 的 v0.2.0 对局作为对照。
5. **来源与授权**：`docs/SOURCES.md` 逐项列明代码、文档、帧、轨迹、规则、运行时依赖与字体；MIT（代码）与 CC BY 4.0（非代码内容）均明确允许 AI 模型训练与评测、复制、改写加工、分发和商业使用，署名方式已写明。

## 同类可供量

- **本单可供量：1 套（上表 4 条轨迹）**：3 条 v0.2.0 完整对局 ＋ 1 条 v0.1.0 缺陷复现；合计 1,115 tick、285 帧、309 个文件、12.94 MiB（309 为该 4 条轨迹目录内文件，不含工程/文档/证据）；每条对应 2 个独立客户端进程、0 漏输入、clean git 溯源。
- **同引擎追加（同一 Crosswire Arena 困难规则、同一 `chaser` bot、不同 seed）**：按单条 250–350 tick 计，单条机器实测录制 12.3–15.3 s（20 Hz 实时节奏，2 客户端并行）＋ 回放/重渲染校验约 2 s，合计约 14–17 s/条；计入批次准备、抽检、复跑与打包，按 60–90 s/条保守计，**1 小时可追加约 40–60 条经校验的同类对局**（条 = 单条轨迹/一场对局；按本单 4 条/套口径约 10–15 套；未做整批连续实测；建议按 20 条≈5 套为一批试产并抽检）。证据：`evidence/record-*.log`、`evidence/verify-all.log`、`evidence/scan-v020-seeds1-60.log` 与 `evidence/scan-v010-seeds1-8.log`。
- **不在本单可供范围**：全新游戏工程或新规则集（按新单评估）；真人玩家/真人出镜/语音解说/成片视频；键盘图形前端、手柄、触屏；公网高延迟/丢包下的联机；其他难度档位（如需要，可在同一引擎上以新规则快照+新 seed 另做）；其他语言版本的文档；任何第三方 IP 素材。随时可接入的开放协议（`client.py`：`join → welcome → state → input → end`）允许第三方写键盘客户端，但本单不提供。

## 修改边界与依赖

- 报价覆盖：本包已建成的工程源码与文档、困难规则、2 个 bot 策略、4 条轨迹、1 份内部试玩评审（含 2 个缺陷复现与修复回归）、校验/扫描工具与证据、范围内 1 轮客观缺陷或格式修订（不扩大交付数量与规则范围）。
- 依赖：Python 3.10+（本包 3.14.0）；Pillow ≥ 10.1（本包 12.1.1，MIT-CMU）；Git 仅用于溯源，不参与运行。无网络、数据库、付费素材、云服务或 GPU 依赖。运行不需要管理员权限或任何凭证。
- 排除项：新增规则/地图/游戏、真人试玩或解说、视频成片与配音、超出 4 条的新增轨迹（可按「同类可供量」另议）、新增语言、第三方游戏素材，以及验收后的新需求。
- 已知边界：帧像素与 PNG 字节哈希在 Pillow 12.1.1 / Python 3.14.0 / Windows 11 下记录；换 Pillow 或字体版本重渲染可能有像素差异，此时可先用 `verify_trajectory.py --no-render` 做状态/输入/事件/CSV/文件哈希校验。未做公网延迟、丢包、抖动、长时间稳定性（> 1,800 tick）、安全渗透或真人可玩性测试，详见 `docs/PLAYTEST.md` 的「评审边界」。

## 目录

```
project/
├─ README.md                    本文件
├─ LICENSE                      MIT（代码）
├─ CONTENT-LICENSE.md           CC BY 4.0（文档、帧、轨迹、评审）
├─ THIRD_PARTY_NOTICES.md       运行时依赖与字体说明
├─ requirements.txt             Pillow>=10.1
├─ requirements-lock.txt        记录环境锁定 Pillow==12.1.1（Python 3.14.0）
├─ docs/
│  ├─ DESIGN.md                 设计说明/设计草案：规则、确定性、联机协议、bot 与渲染
│  ├─ DELIVERY.md               交付结构、文件格式、对齐契约、示例与复核步骤
│  ├─ SOURCES.md                来源、版本、授权与合规清单
│  └─ PLAYTEST.md               内部试玩评审（版本/场景/tick/帧定位）
├─ src/crosswire/               引擎、服务器、客户端、bot、渲染、录制
├─ scripts/                     录制、单条校验、批量校验、汇总、种子扫描
├─ tests/                       引擎单测 + 回归 + 确定性 + 真实联机端到端
├─ data/trajectories/           4 条交付轨迹（每条 69–84 个文件）
└─ evidence/                    校验报告、汇总、录制/扫描/测试日志
```

**来源与授权摘要**：代码为本单原创并以 MIT 发布；文档、评审、渲染帧、输入/状态/轨迹数据为本单自创并以 CC BY 4.0 发布（明确允许 AI 训练与评测、改写加工、再分发与商业使用，需署名）。自创内容未使用第三方图像/音频/额外字体文件/地图或第三方游戏素材；运行时使用 Pillow 及其内置 Aileron 字体（见 `THIRD_PARTY_NOTICES.md`）；无真实玩家数据、生产数据、账号凭证。完整清单与逐项授权见 `docs/SOURCES.md`。
