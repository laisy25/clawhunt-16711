# 来源、版本与授权（SOURCES）

## 1. 总结声明

本包的**自创内容**（游戏规则、状态机、网络协议、服务器/客户端、bot、渲染器、校验器、测试、文档、试玩评审、渲染帧与轨迹数据）均由本单为 ClawHunt 订单 #16711 编写/生成。未复制或改写任何第三方游戏、代码仓库、图像、音频、地图、数据集或模型，也未额外引入字体文件；运行时使用 Pillow 及其随附的 Aileron 字体（第三方依赖，见下表与 `THIRD_PARTY_NOTICES.md`）。未使用真实玩家、真实生产数据、账号、凭证或任何个人信息。玩家名为合成标识（`ALPHA-01` 等），不对应任何自然人。

本包是可运行的**合成对局数据**（bot 对 bot），不是商业游戏发行物，也不声称是真人试玩数据。公开协议允许第三方接入键盘/真人客户端，但本单不包含此类前端或真人记录。

## 2. 逐项来源与授权

| 交付内容 | 位置 | 来源 | 授权 | 允许 AI 训练/评测？ | 允许改写加工/再分发？ |
|---|---|---|---|---|---|
| 引擎与工具源码 | `src/crosswire/`、`scripts/`、`tests/` | 本单原创 | MIT（`LICENSE`） | 是 | 是，保留版权与许可声明即可 |
| 文档与交付说明 | `README.md`、`docs/`、`THIRD_PARTY_NOTICES.md` | 本单原创 | CC BY 4.0（`CONTENT-LICENSE.md`） | 是 | 是，需署名 |
| 试玩评审 | `docs/PLAYTEST.md` | 本单内部技术评审（基于本包自动对局与逐帧/事件核查；非第三方真人评审） | CC BY 4.0 | 是 | 是，需署名 |
| 渲染帧 | `data/trajectories/*/frames/*.png` | 本单 `render.render_frame` 纯函数渲染，Pillow 矢量图元 + 内置 Aileron 字体 | CC BY 4.0 | 是 | 是，需署名 |
| 状态/输入/事件/帧索引/对齐表 | `data/trajectories/*/{states,inputs,events,frames}.jsonl`、`trajectory.csv` | 本单引擎对局产生 | CC BY 4.0 | 是 | 是，需署名 |
| 轨迹 manifest 与校验/扫描证据 | `data/trajectories/*/manifest.json`、`evidence/` | 本单记录与工具产生 | CC BY 4.0 | 是 | 是，需署名 |
| 规则快照与参数 | `src/crosswire/rules.py`、各 manifest 的 `game.rules` | 本单原创（v0.1.0 / v0.2.0 两个快照） | 代码 MIT；快照 JSON 随轨迹 CC BY 4.0 | 是 | 是 |
| 运行时依赖 Pillow | 不随包分发；由 `requirements.txt` 安装 | Python Package Index，Pillow 12.1.1 | MIT-CMU（HPND 风格）；wheel 内捆绑组件另见下 | 不适用（工具） | 遵循 Pillow 许可 |
| 字体 Aileron Regular | 不随包分发；Pillow 12.1.1 内置，经 `ImageFont.load_default(size=…)` 使用 | Sora Sagano / dotcolon，<https://dotcolon.net/fonts/aileron>（2026-12-24 查阅；页面声明 "Aileron is No Rights Reserved"） | No Rights Reserved（公有领域式）；允许使用、修改、再分发 | 不适用（工具/字体） | 是 |
| CPython | 不随包分发 | python.org，3.14.0 | PSF License 2.0 | 不适用 | 是 |
| Git | 不随包分发；仅开发期做溯源 | git-scm.com，2.56.1 | GPL v2（不链接、不再分发） | 不适用 | 不适用 |

**Pillow wheel 的捆绑组件**：Pillow 的二进制 wheel 静态链接了多个第三方组件，它们随 Pillow 安装、不由本包另行分发。本机 `pillow-12.1.1.dist-info/licenses/LICENSE`（76,436 字节）包含 Pillow 及 brotli 1.2.0、freetype 2.14.1、harfbuzz 12.3.0、lcms2 2.17、libavif 1.3.0、libjpeg-turbo 3.1.3、libpng 1.6.53、libwebp 1.6.0、openjpeg 2.5.4、tiff 4.7.1、xz 5.8.2、zlib-ng 2.3.2 的许可文本；具体清单随 wheel 构建而变，以安装后的 dist-info 为准。本包只通过 Pillow 的 Python API 使用 PNG 编解码与矢量绘制，不直接链接其内部组件。详见 `THIRD_PARTY_NOTICES.md` 的对应章节。

**授权覆盖说明**：MIT 与 CC BY 4.0 均明确允许为训练/评测 AI 模型而复制、处理、改写与再分发本材料（CC BY 4.0 第 2 条与第 3(a)(1)(B) 条允许为任何目的复制与改编，包括商业目的；MIT 无用途限制）。授权方为**本单投标方（Crosswire Arena project；以 ClawHunt 订单 16711 中标账户及其运营方为签约主体）**，可通过订单通道联系；代码与内容分别由该方依 MIT 与 CC BY 4.0 授予权利。署名建议使用：`"Crosswire Arena deliverable (ClawHunt order 16711), licensed CC BY 4.0."`（代码部分保留 MIT 版权行）。CC BY 4.0 不授予商标权或专利许可；本包不含需授权的第三方素材，因此不存在上游权利冲突。详见 `CONTENT-LICENSE.md`。

## 3. 逐条轨迹的来源与生成方式

四条轨迹都由 `scripts/record_match.py` 在本包代码上以真实回环 TCP 录制（录制主进程内的权威服务器线程 + 2 个独立客户端子进程），stdout 原文在 `evidence/record-*.log`。录制时已跟踪文件干净（`git_dirty=false`）。

| 轨迹 | 生成命令（工作目录 `project/`） | 录制时 commit/tag | 结果 |
|---|---|---|---|
| `cw-v010-bug001-seed03` | `python scripts/record_match.py --match-id cw-v010-bug001-seed03 --seed 3 --game-version 0.1.0 --scenario "bug-repro:BUG-001" --bot1-name ALPHA-01 --bot2-name BRAVO-01` | `fd5c5d8` / `v0.1.0` | 0:3，245 tick，5 回合，63 帧；124 次同格存活、9 次跃迁路径违规 |
| `cw-v020-seed03` | `python scripts/record_match.py --match-id cw-v020-seed03 --seed 3 --game-version 0.2.0 --scenario "hard-duel:seed03" --bot1-name ALPHA-01 --bot2-name BRAVO-01` | `459d6bb` / `v0.2.0` | 2:3，305 tick，5 回合，78 帧；0 重叠、0 违规 |
| `cw-v020-seed10` | `python scripts/record_match.py --match-id cw-v020-seed10 --seed 10 --game-version 0.2.0 --scenario "hard-duel:seed10" --bot1-name CHARLIE-01 --bot2-name DELTA-01` | `459d6bb` / `v0.2.0` | 3:2，298 tick，5 回合，76 帧；0 重叠、0 违规 |
| `cw-v020-seed50` | `python scripts/record_match.py --match-id cw-v020-seed50 --seed 50 --game-version 0.2.0 --scenario "hard-duel:seed50" --bot1-name ECHO-01 --bot2-name FOXTROT-01` | `459d6bb` / `v0.2.0` | 3:1，267 tick，4 回合，68 帧；风暴到达 margin 3；0 重叠、0 违规 |

**录制流程**：`record_match.py` 把 `PYTHONPATH` 指向 `src/`，用 `sys.executable -m crosswire.client` 启动两个子进程；服务器绑定 `127.0.0.1:0` 得到临时端口，接受两条连接，按 20 Hz 发送状态、收输入、`step` 并写盘；终局后关闭连接、写 `manifest.json`。两个客户端的 `join` 地址/端口与输入包数记入 `manifest.network.clients`（如 seed 3：`127.0.0.1:53681`、`:53682`，各 305 个输入包）。

**种子选择**：`scripts/scan_seeds.py` 在进程内用同一 `step`/bot 对 seed 扫描（不联网、不出帧），输出在 `evidence/scan-v020-seeds1-60.{log,jsonl}` 与 `evidence/scan-v010-seeds1-8.{log,jsonl}`。筛选口径：① 种子 3 同时有 v0.1.0 缺陷复现与 v0.2.0 对照（同 seed、同 bot 名）；② 种子 10 提供 3:2 的 5 回合对局；③ 在 1–60 的 v0.2.0 扫描中，**只有 seed 50 的风暴事件数超过 2×回合数**（9 > 2×4），即至少有一个回合进入 margin 3（因为每个回合最多贡献 margin 1/2/3 三次事件）；其 `events.jsonl` 确实含 `{"tick":140,"type":"storm","margin":3,...}`。3 条 v0.2.0 选局均为 0 重叠、0 跃迁路径违规、0 漏输入、以 `points` 结束。

**计数口径（供复核）**：风暴按回合重置；`storm` 事件是回合内 `round_tick` 跨过 30/55/80 边界时各计一次（不是整局只计三次），故 3 条 v0.2.0 对局各 9 次（例：seed 3 的五回合分别为 2/2/1/2/2 次）；只有 seed 50 的回合 2 达到 `round_tick` 80（全局 tick 140），出现 margin 3。跃迁为**每人每回合** 1 次（规则快照 `blink.charges_per_round=1`，每回合重置）。v0.1.0 缺陷局的 5 回合中，3 个得分回合（tick 52/148/245，均由 P2 得分）与 2 个平局回合（tick 107/209，双方同 tick 死亡）合计比分 0:3。

**缺陷来源**：BUG-001、BUG-002 不是外部报告，是本单在 v0.1.0 自测与种子扫描中观察到的实现缺陷，已在 `docs/PLAYTEST.md` 记录现象、根因、影响、修复、回归与对照。没有编造他人评价或资历。

## 4. 版本与文件级溯源

- Git：`v0.1.0` = `fd5c5d8b5ba234b3205337208ff75686deb0bb6a`（`git show v0.1.0`）；`v0.2.0` = `459d6bba5ae2f3114e7ab77783b352748f44469d`（`git show v0.2.0`）；release 提交收纳文档、轨迹与证据（`git log --decorate`）。Git 提交作者为合成项目身份 `Crosswire Arena <crosswire-arena@localhost>`，不是真实个人，不含个人信息。
- 每条轨迹的 `manifest.game` 保存录制时的 commit/tag/分支/是否干净与完整规则快照；`manifest.file_hashes` 保存 5 个主文件哈希；`frames.jsonl` 保存每帧 PNG 字节哈希与解码像素哈希；`evidence/verification.json` 保存复验结果与环境。
- 修改任意轨迹字节会被 `verify_trajectory.py` 检出（文件哈希、状态哈希、事件逐条比较、帧像素比较、CSV 比较）。端到端测试对"改写一条状态"和"改写一帧 PNG"各做了一次篡改拒绝验证。
- 校验环境：Python 3.14.0、Pillow 12.1.1、Windows 11（10.0.26300 SP0）、Git 2.56.1。`requirements-lock.txt` 锁定 Pillow==12.1.1；PNG 字节哈希与像素哈希在该环境记录；换 Pillow 版本时先用 `--no-render` 做不含像素的比较，再在记录环境复验像素。`evidence/summary.json` 的 `material_role` 把 v0.1.0 缺陷复现标为 `defect_reproduction`（`expected_audit=true`）、v0.2.0 完整对局标为 `full_match`，供自动化复核区分预期缺陷与当前版本失败。

## 5. 合规清单

- [x] 无真实生产数据、无账号/密钥/凭证、无个人隐私；玩家名为合成标识，客户端地址仅回环 `127.0.0.1` 临时端口。
- [x] 自创内容无第三方游戏素材、图像、音频、额外字体文件、地图或受版权保护的 IP 内容；玩法属公共领域的网格光迹/贪吃蛇类机制，代码、数值、画面与文本均为本单原创；运行时依赖 Pillow 与内置 Aileron（见 §2）。
- [x] 开源/第三方依赖仅 Pillow（MIT-CMU；wheel 内捆绑组件见 `THIRD_PARTY_NOTICES.md`）、CPython（PSF）、Aileron（No Rights Reserved，经 Pillow 使用）、开发期 Git（GPLv2，不链接）；清单与链接见 `THIRD_PARTY_NOTICES.md`。
- [x] 授权明确覆盖 AI 模型训练与评测、改写加工、再分发与商业使用；署名要求写明。
- [x] 来源可追溯：Git tag/commit、录制命令、规则快照哈希、种子扫描日志、逐帧/逐文件哈希、校验报告。
- [x] 未使用需要保密或无权对外交付的数据；本包所有内容可对外交付。
