# 住院药房发药用药合规复核

> 住院药房把当批待发药住院医嘱导出的提药单投进来，3 分钟内拿到一份《发药前待确认清单》——每条写明医嘱号、触发的规范条款（文件 + 文号 + 条款）、依据短引和原始医嘱行，药师逐条确认后再决定是否拦截发药。

本产品只做**发药前的合规复核与药师辅助**：它把「医嘱逐行对照规范」这件事从肉眼比对变成可核对的待确认清单，并保留每一条判定的原始出处。**它不诊断、不给治疗建议、不自动退药、不代签，也不替药师放行。**

---

## 适用场景 / 目标岗位

| 岗位 | 什么时候用 | 得到什么 |
|------|------------|----------|
| 住院药房发药药师 | 每日集中摆药前，病区提药单已生成、药品还没发出 | 一份只含「需要我确认的行」的清单：医嘱号、触发条款、依据短引、原始医嘱行 |
| 临床药师 | 清单里有语义类提示（跨行比较、备注与用药冲突） | 带依据的提示条目，标注这是要人判断的，不是结论 |
| 药学部质量控制岗 | 月度处方点评、药事会准备材料 | 留痕（依据条款 + 确认人 + 回执号 + 目录版本），可回查到原始批次 |
| 信息科接口岗 | 首次部署、联调 HIS 接口 | 明确的接口形态与凭据位置（环境变量），凭据不落在代码里 |

**频率**：日频，每批 3–40 分钟。**替代的重复劳动**：把导出表拼进 Excel 逐行对照规范 → 肉眼比对分级/处方权/量限 → 手抄进干预记录。

---

## 能力要点

- **只把该看的行挑出来**：一屏一张待确认清单，合规行不打扰药师；行内抽屉一点即见原始医嘱行与依据条款原文。
- **每条判定都带出处**：文件、文号、条款、原文短引四件套齐全，可直接抄进药事会材料，不必回查法规原文。
- **查不到就写「不可判定」**：院内目录没收录这条药、这天数缺失，都进「待药师裁定」，绝不默认合规。
- **脏数据照单全收**：GB18030 生僻字、全角数字、合并表头、空行脏行、超长备注截断都能读进来，截断与归一痕迹逐行留痕。
- **跳过的行也留痕**：判定信息密度不足的行整段跳过，但行号与原因写进批次摘要，不会被当成「今天没医嘱」。
- **批次可回溯**：批次号、输入行数、跳过行数、命中数、不可判定数逐批落盘，药师次日能回看昨天的批次。

---

## 快速开始

### 依赖

- Python ≥ 3.10（开发与验证环境：Python 3.10）
- 核心运行时依赖 `openpyxl`（读 HIS 导出提药单 / 院内目录 xlsx），`pip install -e .` 即带齐。
- 可选依赖：界面层 `PySide6`（托盘 / 主屏 / 行内抽屉）、模型网关与接口 `httpx`。按需安装 `pip install -e '.[ui,llm]'`；不装也能跑 `slice` / `parity` / `bench` / `export` 全部命令行产物。

### 安装

```bash
git clone <本仓库>
cd inpatient-dispense-review

# 方式一：装成可执行包（推荐，装完 `python -m inp_review` 直接可用）
python -m pip install -e .

# 方式二：不装包，直接用源码目录跑
PYTHONPATH=src python -m inp_review --help
```

### 配置

竖切阶段无需任何凭据即可跑通；接院内接口时按下表把凭据放进环境变量，**代码与日志里不出现密钥**。

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `INP_DENSITY_THRESHOLD` | `0.35` | 判定信息密度门控阈值；密度 ≤ 阈值即整段跳过（等于阈值也跳） |
| `INP_REMARK_MAX_CHARS` | `200` | 备注截断长度；超长备注截断并在行内留痕 |
| `INP_MAX_BATCH_ROWS` | `20000` | 单批行数上限，超过显式提示分批 |
| `HIS_BASE_URL` | 空 | HIS 服务地址（入站读 + 出站写回） |
| `HIS_API_TOKEN` | 空 | HIS 读接口与写回接口的 Bearer 凭据位 |
| `PHARMACY_API_TOKEN` | 空 | 药品目录 / 处方权名录接口凭据位 |
| `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` | 空 | 模型网关端点与凭据位（OpenAI 兼容协议，单一网关） |

### 构建与验证

```bash
# 1) 造样例数据（脱敏占位数据：合并表头、脏行、全角数字、生僻字、超长备注）
python scripts/make_samples.py --out-dir tests/samples

# 2) 跑竖切主路径：真实形态提药单 → 带依据的判定表 + 批次摘要
python -m inp_review slice \
  --input tests/samples/当批提药单样例.xlsx \
  --out out/verdicts.csv

# 3) 跑测试
python -m pytest tests/ -q
```

预期：`out/verdicts.csv` 生成，样例批次产出 **2 条命中 + 2 条不可判定**，`out/batch-summary.json` 记录输入 12 行、门控跳过 4 行。

### 主命令速查

```bash
# 跑一遍发药前复核，判定表落在 out/verdicts.csv
python -m inp_review slice --input <提药单.xlsx> --out out/verdicts.csv

# 指定院内药品目录（缺省时在提药单同目录按「药品目录」关键词自动找）
python -m inp_review slice --input <提药单.xlsx> --catalog <院内药品目录.xlsx> --out out/verdicts.csv

# 调整密度门控阈值（改动会记进批次摘要，便于复现差异）
python -m inp_review slice --input <提药单.xlsx> --out out/verdicts.csv --threshold 0.4

# 重新造样例数据
python scripts/make_samples.py --out-dir tests/samples
```

---

## 命令 / API / 配置说明

### 关键配置项

见上文「快速开始 → 配置」表；所有配置均可由环境变量覆盖，不需要改代码。

### CLI 子命令 / 接口端点

| 命令或路径 | 用途 | 关键参数 |
|------------|------|----------|
| `python -m inp_review slice` | 读一份提药单，产出带依据的判定表与批次摘要 | `--input`（必填）、`--catalog`、`--out`、`--summary`、`--threshold` |
| `python -m inp_review parity` | 对拍：压缩 vs 不压缩待确认条目集合一致率，低于阈值非零退出 | `--input`、`--catalog`、`--threshold`、`--out` |
| `python -m inp_review bench` | 实测 benchmark（耗时 / 召回 / 误报 / 漏判 / 净增量 / 一致率 / 规模），落 `reports/bench.json` | `--out` |
| `python -m inp_review export` | 从判定表 CSV 导出《发药前待确认清单》xlsx（导出前隐私检查） | `--input`（必填）、`--out` |
| `python scripts/make_samples.py` | 生成脱敏样例数据（提药单 / 药品目录 / 处方权名录） | `--out-dir` |
| `python scripts/synthdata.py` | 生成固定 seed 可复现的合成压力集（含脏数据矩阵，不写入 `tests/gold/`） | `--seed`、`--rows`、`--dirty`、`--out-dir` |
| `python scripts/capture_screenshots.py` / `capture_evidence.py` | 离屏渲染真实运行截图（主屏各态 / 终端回显 / 导出片段） | 无（输出到 `docs/screenshots/`） |
| `GET {his_base_url}/api/v1/medication-orders` | HIS 医嘱入站读取（`HisApiSource` 适配器） | `Authorization: Bearer $his_api_token` |
| `GET {his_base_url}/api/v1/drug-catalog` | 院内药品目录入站读取 | `Authorization: Bearer $pharmacy_api_token` |
| `POST {his_base_url}/api/v1/medication-interventions` | 药师确认后幂等写回药事干预留痕 | `Authorization: Bearer $his_api_token`、`Idempotency-Key: sha256(batch_no\|order_no\|rule_id)` |

### 错误与降级

| 场景 | 表现 | 处理方式 |
|------|------|----------|
| 提药单缺必需列（住院号 / 医嘱号 / 药品码） | 进程以退出码 2 退出，报「取数失败：[E_MISSING_COLUMN]」 | 列出期望列名与实际表头，人工改导出模板或用 `--catalog` 指定目录 |
| 同一医嘱号对应不同住院号 | 退出码 2，报「[E_ENTITY_BINDING] 实体绑定失败」 | 整批判失败并显式报错，不静默跳过（静默跳过 = 可能发错药） |
| 药品码在院内目录命中 0 条 | 该条判「不可判定」，进待药师裁定 | 不默认合规，药师自行判断 |
| 药品目录文件缺失 | 退出码 2，报「未找到院内药品目录」 | 把目录表放到提药单同目录，或用 `--catalog` 显式指定 |
| 行判定信息密度不足（备注行、空行、重复表头） | 不进判定引擎，行号与原因写进批次摘要 | 可回溯，不会被当作「今天没医嘱」 |
| 模型端点不可达 / 超时 / 结构非法 / 超预算 / 编造条款号 | 顶部显式降级条 + 语义条目标「模型不可用，未判定」，五类失败均留痕 | 只跑确定性规则层，低置信度项转待药师裁定；不推进确认状态，不写回 |

### 对接现有系统

- **入站读**：HIS 医嘱、院内药品目录、处方权名录三种来源，产出**同一个内部结构**，后续判定不因来源不同而改口径。
- **补充输入**：HIS 导出提药单 xlsx / csv（文件投递形态），支持 UTF-8 / GB18030 / GBK 编码探测与合并表头识别。
- **出站写**：药师逐条确认后，向 HIS 药事干预留痕接口幂等写回，拿回执号；幂等键 `sha256(batch_no|order_no|rule_id)`，同批重投不产生第二条留痕。
- **凭据**：一律从环境变量读；真实端点本轮未实连，脱敏替身只出现在测试数据层（httpx MockTransport）。
- **院内脱敏模式**：由 `inp_review.egress.py` 的硬开关控制，打开后写回与模型调用一律拒绝（异常继承 `BaseException`，不会被 `except Exception` 误吞），用于培训与演示。
- **四形态取数一致性**：SQL 视图 / 文件投递 / HIS 接口 / 人工台账四路取同一批样例产出逐字段相等的 `MedOrderRow`，由 conformance 校验守住。

---

## 典型场景

### 场景 1：住院药房发药药师，摆药前扫一遍当批提药单

1. 病区提药单导出完成，药师把它放进复核窗口（或让托盘自动拉取）。
2. 系统按行分派、跳过没有判定信息的行，剩下的进规则判定。
3. 药师看到 2 条命中（麻醉/精一超 1 日常量）与 2 条不可判定，逐条点开抽屉核对原始医嘱行。
4. 药师逐条确认或驳回，确认项一次性幂等写回 HIS 拿回执号；驳回理由进规则卡归纳。

```bash
python -m inp_review slice \
  --input tests/samples/当批提药单样例.xlsx \
  --out out/verdicts.csv
```

### 场景 2：临床药师，评审语义类提示

1. 清单里带「语义层」标记的条目，是跨行比较或备注与用药冲突这类需要人判断的提示。
2. 临床药师点开条目，抽屉里是命中的原始医嘱行与依据条款原文，不是一句模型结论。
3. 判断结果由药师给出；两层结论不一致时两栏并列展示，进「待药师裁定」，系统不自动取一方。

```bash
# 判定表「判定层级」列标注规则层 / 语义层；语义类条目「判定」为「待裁定」
python -m inp_review slice --input <提药单.xlsx> --out out/verdicts.csv
# 语义层分层数字（precision / recall / 拒判率）见 reports/gold-matrix.md
```

### 场景 3：药学部质量控制岗，月度处方点评备料

1. 从批次账里按日期检索上月批次，拿走每条判定的依据条款与确认人。
2. 导出《发药前待确认清单》xlsx 交科留档，条目含原始行号，可逐条对回原始医嘱。
3. 留痕含目录版本，便于说明「当时按的是哪一版院内药品目录」。

```bash
# 导出《发药前待确认清单》xlsx（导出前自动做隐私检查）
python -m inp_review export --input out/verdicts.csv --out out/发药前待确认清单.xlsx
# 批次摘要（批次号 / 输入 / 跳过 / 命中 / 不可判定 / 目录版本）
cat out/batch-summary.json
```

---

## 输出样例

### 判定表（`out/verdicts.csv`）

每行一条待确认条目，字段顺序：住院号、医嘱号、药品名称、规格、药品类别、源行号、规则编号、规则名称、判定、判定层级、依据文件、文号、条款、依据短引、补充依据、命中说明、原始医嘱行。

```
住院号,医嘱号,药品名称,规格,药品类别,源行号,规则编号,判定,依据文件,文号,条款,依据短引,...
<ENCOUNTER-0001>,<ORDER-0001>,盐酸哌替啶注射液,2ml:10mg,麻,3,R1,命中,《处方管理办法》,卫生部令第53号,第二十五条,
  为住院患者开具的麻醉药品和第一类精神药品处方应当逐日开具，每张处方为1日常用量。...
```

样例中的住院号、医嘱号、药品码一律是占位符（`<ENCOUNTER-…>` / `<ORDER-…>` / `<DRUG-…>`），不是真实患者标识。

### 批次摘要（`out/batch-summary.json`）

```json
{
  "batch_no": "当批提药单样例-20261121",
  "input_rows": 12,
  "dispatched_rows": 12,
  "gated_out_rows": 4,
  "judged_rows": 8,
  "hit_count": 2,
  "clear_count": 1,
  "undecidable_count": 2,
  "density_threshold": 0.35
}
```

### 终端回显

```
批次 当批提药单样例-20261121
  输入行数        12
  分派行数        12
  门控跳过行数    4
  进入判定行数    8
  命中            2
  不可判定        2
```

---

## 概念 / 实测对照

### 视觉目标

视觉目标以结构化卡片形式记录在 `docs/concepts/视觉目标卡.md`：主屏是「像医院纸质发药单的结构」——药名-剂量-途径栏栏对齐、逐行可勾、药师用笔划掉已核的那几行；每一行结论后紧跟一个可点的「原文行」锚点和一句「依据条款」短引。设计令牌层（`theme.py` → `theme.qss`）与**主屏视觉骨架**已落地，见 `docs/DESIGN.md` 第 5 节与第 9 节。

### 实测证据

当前可核对的实测证据分三类：**真实终端回显**（subprocess 跑真实命令捕获 stdout）、**真实产物**（`slice` / `export` 落盘文件）、**真实控件渲染**（离屏 Qt 加载 `theme.qss` 起真实 `ReviewMainWindow` 灌数据后 `grab()`）。全部由 `scripts/capture_screenshots.py` 与 `scripts/capture_evidence.py` 重跑生成，逐张非空。

- 主屏满数据态（左侧待确认核查表 + 右侧已确认栏 + 底部对拍一致率行）：

![主屏 · 满数据](docs/screenshots/run-01-full.png)

- 空态 / 错态 / 加载态 / 降级态（都不是「今天没医嘱」；降级态明示「只跑规则层，语义未判定」）：

![主屏 · 空态](docs/screenshots/run-02-empty.png)

![主屏 · 错态](docs/screenshots/run-03-error.png)

![主屏 · 加载态](docs/screenshots/run-04-loading.png)

![主屏 · 降级态](docs/screenshots/run-05-degraded.png)

- 行内抽屉展开态（原始医嘱行 + 依据条款短引）：

![主屏 · 抽屉展开](docs/screenshots/run-06-drawer.png)

- 真实终端会话（slice / export / parity 三条命令的真实回显）：

![终端会话 · slice 与 export 与 parity](docs/screenshots/run-07-terminal.png)

- 真实导出的《发药前待确认清单》xlsx 片段（openpyxl 读真实产物渲染）：

![导出清单 · xlsx 片段](docs/screenshots/run-08-xlsx.png)

主题样张（控件四态 / 表格密度 / 等宽数字）与主屏骨架七态另见 `theme-gallery-*.png` 与 `skeleton-*.png`，由 `python scripts/render_theme_gallery.py` 与 `python scripts/render_ui_states.py` 重新生成。

> **诚实标注**：上面全部是**实测**（真实命令输出、真实产物、真实控件渲染），`docs/concepts/视觉目标卡.md` 是**目标**。主屏截图的数据行是脱敏占位符（`<ORDER-0001>` / 示例药品），不接真实患者数据 —— 这是隐私纪律，不是功能缺失：确认状态机、写回回执、对拍一致率在产品里已落地（`src/inp_review/review/confirm.py`、`writeback/`、`review/parity.py`），截图用占位数据展示其界面形态。终端与 xlsx 两图是同一批脱敏样例的真实命令产物。本轮不放置任何设计稿或概念图充数。

---

## 架构与数据流

```
HIS 导出提药单 xlsx / csv ─┐
                          ├─► 取数适配（file_drop）──► 统一内部结构 MedOrderRow
院内药品目录 xlsx ────────┘        （编码探测 / 合并表头 / 全角归一 / 截断留痕）
                                        │
                                        ▼
                              形态分派（router）
                    药品行 / 备注散文 / 院内心数据 / 无法判定
                                        │
                                        ▼
                              密度门控（gate）
              密度 ≤ 阈值 ⇒ 整段跳过（不解析、不入库、不留标记），行号与原因留痕
                                        │
                                        ▼
                              规则判定（rules）
              R1 麻醉/精一住院逐日开具且 1 日常量（依据：处方管理办法 第二十五条）
                                        │
                    ┌───────────────────┴───────────────────┐
                    ▼                                       ▼
             命中 / 不可判定                          清单位置（待药师确认）
                    │                                       │
                    ▼                                       ▼
            out/verdicts.csv                    药师逐条确认 → 幂等写回 HIS 留痕
                                                        │
                                                        ▼
                                          out/batch-summary.json（批次账）
```

### 关键不变量

- **实体绑定三键**：`住院号 + 医嘱号 + 院内药品码`；不接受仅凭药品名匹配；同医嘱号不同住院号 → 整批判失败并显式报错，不静默跳过。
- **查不到即不可判定**：目录未命中、字段缺失一律进「待药师裁定」，绝不默认合规。
- **每条判定可回指**：判定条目带源行号与原始医嘱行原文，能逐条对回提药单。
- **跳过必须留痕**：门控跳过的行记行号与理由，进批次摘要，不进原文库也不产生检索标记。
- **幂等写回**：写回键 `sha256(batch_no|order_no|rule_id)`，同批重投不产生第二条留痕；只有药师确认过的条目才允许出现在写回请求里。
- **失败不静默改数据**：取数失败显式报错并给可区分错误码；模型不可达时只跑规则层，不推进任何状态。

---

## 安全与合规边界

- 本产品只做**审核辅助与文书性提示**：不输出诊断或治疗建议，不代签、不代确认、不自动退药、不自动改医嘱、不推进任何临床或业务状态。
- 写回只发生在药师逐条确认之后；两层判定冲突时两栏并列、进「待药师裁定」，不自动取一方。
- 留痕只落住院号 + 医嘱号 + 院内药品码 + 依据条款，不落姓名、身份证、联系方式、诊断全文；日志只记行号、字段名与错误码。
- 规则包须由医疗机构制定或经医疗机构审核确认后才会产出阻断结论；未确认的规则包只产出待确认条目。

---

## 验收与自检

| 验收项 | 命令 | 期望结果 |
|--------|------|----------|
| 样例数据可重建 | `python scripts/make_samples.py --out-dir tests/samples` | 生成提药单 / 药品目录 / 处方权名录三个 xlsx，占位标识无拟真住院号 |
| 合成压力集可复现 | `python scripts/synthdata.py --seed 20261121 --rows 1000 --dirty all --out-dir /tmp/s` | 同 seed 两次产物 sha256 一致，不写入 `tests/gold/` |
| 竖切主路径跑通 | `python -m inp_review slice --input tests/samples/当批提药单样例.xlsx --out out/verdicts.csv` | 退出码 0，`out/verdicts.csv` 4 行（2 命中 + 2 不可判定） |
| 判定带依据 | 读 `out/verdicts.csv` | 每行含规则编号 `R1`、文号 `卫生部令第53号`、条款 `第二十五条`、依据短引、源行号与原始医嘱行 |
| 门控跳过留痕 | 读 `out/batch-summary.json` | `gated_out_rows = 4`，跳过的行号与原因在 `skipped` 里 |
| 对拍一致率闸门 | `python -m inp_review parity --input tests/samples/当批提药单样例.xlsx` | 一致率 ≥0.95；低于阈值非零退出并出漏判清单 |
| 实测 benchmark | `python -m inp_review bench --out reports/bench.json` | 产出耗时 / 召回 / 误报 / 漏判 / 净增量 / 一致率 / 1000 行规模七组实测数字 |
| 导出清单 | `python -m inp_review export --input out/verdicts.csv --out out/发药前待确认清单.xlsx` | xlsx 生成，隐私检查通过，无姓名 / 身份证 / 联系方式 / 诊断全文 |
| 金标准全量回归 | `python -m pytest tests/ -q` | 全绿；`reports/gold-matrix.md` 四数达门槛（precision ≥0.92 / recall ≥0.85 / 拒判率 ≥0.10 / 一致率 ≥0.95） |
| 截图非空 | `python scripts/capture_screenshots.py && python scripts/capture_evidence.py` | `docs/screenshots/run-01…08.png` 逐张 >1KB 且脱敏 |
| 关注区块完整 | `grep -q '## 关注我们' README.md && grep -q 'qrcode.jpg' README.md` | 两条都命中，`qrcode.jpg` 与 README 同级 |

---

## 项目结构

```
inpatient-dispense-review/
├── README.md / README_EN.md            # 产品说明（中文 / 英文）
├── LICENSE                             # MIT 许可证
├── qrcode.jpg                          # 关注区块用图（不纳入 .gitignore）
├── pyproject.toml / requirements.txt    # 依赖与入口（pip install -e .）
├── .gitignore                          # 排除缓存 / 运行时产物 / 凭据，不排除 qrcode.jpg
├── src/inp_review/
│   ├── __main__.py / cli.py            # 进程入口 / CLI：slice·parity·bench·export
│   ├── config.py / models.py           # 环境变量配置面 / 统一内部结构 MedOrderRow
│   ├── egress.py                       # 脱敏模式硬开关（拒绝外发，异常不可被误吞）
│   ├── adapters/                       # 四形态取数：base 协议 + file_drop / sql_view /
│   │   │                               #   his_api / manual_roster + conformance 一致性校验
│   │   └── ...
│   ├── dispatch/                       # router 三路分派 / density 密度估算 /
│   │   │                               #   gate 门控留痕 / protected 受保护行 fail-closed
│   │   └── ...
│   ├── rules/                          # pack+loader 版本化规则包（R1–R16 带依据）/
│   │   │                               #   catalog_rules 目录 join / limit_rules 量限 /
│   │   │                               #   regression 金标准混淆矩阵
│   │   └── ...
│   │   └── rulepack/rules-v1.yaml      # 规则包：文件+文号+条款+原文短引
│   ├── ccr/                            # 原文库：store WAL / marker 幂等 / retrieve 行级回指 / TTL
│   ├── review/                         # engine 编排 / baseline 不压缩基线 / parity 对拍 /
│   │   │                               #   confirm 确认状态机
│   │   └── ...
│   ├── semantic/                       # gateway 单一 OpenAI 兼容协议 / judge 跨行判定 /
│   │   │                               #   conflict 冲突并列 / degrade 五类失败降级
│   │   └── ...
│   ├── writeback/                      # his_client 幂等写回+回执 / retry 退避队列 / audit 审计
│   ├── storage/                        # batch_ledger 批次账持久化 / logging 结构化日志
│   ├── report/                         # verdicts 判定表 CSV / export 待确认清单 xlsx
│   ├── bench/benchmark.py              # 实测 benchmark（不写死数字）
│   └── ui/                             # tray 托盘心跳 / main_window 行为态 / skeleton /
│       │                               #   drawer 行内抽屉 / states 七态 / delegates /
│       │                               #   table_model / theme_loader / icons
│       └── ...
├── theme.py / theme.qss / tokens.json  # 设计令牌唯一真源 / 令牌化样式 / 机器可读令牌
├── assets/
│   ├── icons/{14,16,20}/*.svg          # Lucide 图标三档（ISC，运行期着色）
│   └── ui/*.svg                        # QSS 内嵌的预着色派生（下拉箭头 / 勾选标记）
├── scripts/
│   ├── make_samples.py / synthdata.py  # 脱敏样例 / 固定 seed 可复现合成压力集
│   ├── capture_screenshots.py          # 离屏渲染主屏六态真实截图
│   ├── capture_evidence.py             # 终端回显 + 导出 xlsx 片段证据图
│   ├── render_theme_gallery.py / render_ui_states.py  # 主题样张 / 骨架七态
│   └── fetch_icons.py                  # 抓取 Lucide 图标（增补图标时才需联网）
├── tests/
│   ├── gold/                           # 人工手写金标准 ≥60 例（负样本 ≥50%，唯一「判得对」证据）
│   ├── stress/                         # 1000 行合成压力集（不参与金标准回归）
│   ├── samples/                        # 脱敏样例数据（提药单 / 药品目录 / 处方权名录）
│   └── test_*.py                       # 分层回归：规则 / 分派 / 门控 / 原文库 / 对拍 /
│                                       #   语义 / 适配 / 写回 / UI / benchmark / 最终闸门
├── reports/
│   ├── gold-matrix.md                  # 规则层 + 语义层混淆矩阵（四数达门槛）
│   ├── semantic-matrix.md / density-correlation.md
│   └── bench.json                      # 本轮实测 benchmark 数字
└── docs/
    ├── DESIGN.md                       # 令牌表 / 七态 / 控件覆盖 / 偏离说明
    ├── concepts/                       # 视觉目标（结构化卡片）
    └── screenshots/                    # real 运行截图：run-01…08 + 骨架七态 + 主题样张
```

---

## License

MIT

---

## 关注我们

欢迎扫码关注公众号，获取项目更新与交流加群：

![关注我们](qrcode.jpg)