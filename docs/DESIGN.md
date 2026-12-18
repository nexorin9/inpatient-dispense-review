# 设计系统：住院药房发药用药合规复核

> 令牌先行。颜色 / 字号 / 间距 / 圆角 / 动效时长只在 **`theme.py`** 里定义；
> `theme.qss` 由它生成，业务代码不写裸值（例外只有 `0` / `1px` / `100%`）。
> 硬约束：`uis/UI_BASELINE.md`（令牌先行 · 一屏一个主角 · 七态齐备）。

---

## 1. 令牌真源与生成流程

| 文件 | 角色 | 谁改 |
|------|------|------|
| `theme.py` | **令牌唯一真源**（`TOKENS` 字典）+ `theme.qss` 生成器 | 改色值 / 字号 / 间距的人 |
| `theme.qss` | 生成物（25 类控件），**禁止手改** | 不手改 |
| `tokens.json` | 机器可读令牌（`src/inp_review/ui/theme_loader.py` 运行期读它） | 不手改 |
| `src/inp_review/ui/theme_loader.py` | 装载 QSS / 读令牌 / 等宽数字 / 动效时长 | 运行时逻辑 |
| `src/inp_review/ui/icons.py` | Lucide SVG 装载（`QSvgRenderer` 运行期着色） | 运行时逻辑 |

```bash
python theme.py            # 重新生成 theme.qss 与 tokens.json
python theme.py --check    # 漂移检查：生成物与 theme.py 不一致则退出码 1（CI 用）
python3 ../cf_ui_ref.py --audit .   # UI 体检，必须 0 error
```

**为什么要有 `theme.py` 这一层**：QSS 不支持 CSS 变量。若把色值直接写进 `theme.qss`，
改一次主色要动几十处，且无法校验「业务代码有没有漏写裸值」。真源放在 Python 字典里，
生成器负责展开，色值只有一处。

---

## 2. 令牌表

### 2.1 颜色（中性地基 + 一个主色 + 语义四色）

| 令牌 | 值 | 用途 |
|------|----|------|
| `color.page` | `#F7F8F8` | 页面底（比纯白柔和，长时间看不刺眼） |
| `color.surface` | `#FFFFFF` | 卡片底 / 表格底 |
| `color.surface_sunken` | `#F1F3F4` | 表头、次级面、禁用底 |
| `color.surface_soft` | `#FAFBFB` | 表格隔行 |
| `color.border` | `#E3E7EA` | 分隔线（1px hairline） |
| `color.border_strong` | `#CFD6DB` | 输入框 / 按钮描边 |
| `color.text` | `#1A1F24` | 主文字（不用纯黑） |
| `color.text_muted` | `#5B6670` | 次文字：说明、时间、来源 |
| `color.text_placeholder` | `#98A2AC` | 占位文字 / 禁用文字 |
| `color.primary` | `#175CD3` | **唯一主色**：主按钮、选中态、关键数字 |
| `color.primary_hover` / `pressed` / `soft` | `#124BB0` / `#0E3D92` / `#EAF1FD` | 主色三态与淡底 |
| `color.danger` | `#B42318` | 违规 / 失败 / 必须处理 |
| `color.warning` | `#B54708` | 待确认 / 临界 |
| `color.success` | `#067647` | 通过 / 已闭环 |
| `color.info` | `#175CD3` | 提示 / 说明 |
| `color.focus_ring` | `#175CD3` | 焦点环（与相邻色对比 ≥ 3:1） |
| `color.tooltip_bg` / `tooltip_text` | `#1A1F24` / `#FFFFFF` | 悬浮提示 |

语义四色**状态专用，不得挪作装饰**；颜色不单独承载含义 —— 状态必须同时有图标或文字
（WCAG 1.4.1）。医疗告警语境下红色一律表示危险，不与金融涨跌混用。

### 2.2 字号与行高

| 令牌 | 值 | 用途 |
|------|----|------|
| `font.size_xs` | 12px | 表头、辅助说明、标签、状态栏 |
| `font.size_sm` | 13px | 表格正文、紧凑列表 |
| `font.size_base` | 14px | 正文、表单、按钮 |
| `font.size_lg` | 16px | 区块标题 |
| `font.size_xl` | 20px | 页面内标题 / 顶部三个数字 |

- 字重只用 400 / 500 / 600（700 以上中文会糊）。
- 行高：标题 1.25，正文 1.5，表格 1.35，数字卡片 1.1。
- **正文不小于 12px**；表头允许 12px。

### 2.3 间距 / 圆角 / 阴影 / 动效 / 尺寸

| 组 | 令牌 | 值 |
|----|------|----|
| 间距（4 基数、8 主格） | `space.1` … `space.10` | 4 / 8 / 12 / 16 / 20 / 24 / 32 / 40px |
| 圆角 | `radius.sm` / `md` / `lg` / `pill` | 4 / 6 / 8 / 999px |
| 阴影 | `shadow.card` / `popover` / `modal` | 供 `QGraphicsDropShadowEffect`（QSS 不支持 `box-shadow`） |
| 动效 | `duration.fast` / `base` / `panel` | 120 / 180 / 240ms |
| 行高 | `size.row` / `row_compact` / `row_click` / `header` | 36 / 32 / 44 / 40px |
| 按钮 | `size.button_sm` / `md` / `lg` | 32 / 36 / 44px |
| 图标 | `size.icon_sm` / `md` / `lg` | 14 / 16 / 20px |
| 布局 | `size.sidebar` / `content_max` / `page_padding` | 240 / 1280 / 24px |

动效**只做三处**：按钮按下（位移 1px + 收紧阴影，120ms）、行悬停高亮与 tooltip（180ms）、
行内抽屉进出（240ms）。本产品没有路由切换，故不用 320ms 档。

### 2.4 动效降级契约

跨栈沿用 CSS 媒体特性名 **`prefers-reduced-motion`** 作为契约键（记在
`tokens.json → motion_reduced_key`）：

- Qt 侧：`theme_loader.motion_duration(name, reduced_motion=True)` 返回 `0`；
  `INP_REDUCED_MOTION=1` 时抽屉改为瞬时显示、按钮不再位移；
- Web 侧（本产品无 Web 面）：同名媒体查询块，时长归零、只保留透明度变化。

---

## 3. 生成器初稿与改写（留痕）

`python3 ../cf_ui_ref.py --design-system -p "住院药房发药用药合规复核" --stack pyqt` 的初稿
落在 `design-system/default/`（`MASTER.md` + `tokens.css` + `tokens.json`），
**作为基线改写的留痕保留，不是产品令牌**。初稿与基线的冲突及改法：

| 初稿值 | 问题 | 本项目取值 | 依据 |
|--------|------|-----------|------|
| Primary `#15803D`（药妆绿） | 绿色在医疗告警语境里与「合规 / 通过」混同，且与 `danger` 红并置时色盲难辨 | `#175CD3`（唯一主色） | UI_BASELINE §四 |
| Background `#F0FDF4` / Border `#BBF7D0` | 大面积绿色底 + 高饱和边框，长时间看刺眼 | `#F7F8F8` / `#E3E7EA` | UI_BASELINE §四 |
| Heading `Inter` + Body `Playfair Display` | 衬线展示体不是中文系统栈，且需联网加载 Google Fonts | 系统中文字体栈（离线） | UI_BASELINE §二 |
| 仅 Primary / Destructive 两色 | 缺语义四色 | danger / warning / success / info 齐备 | UI_BASELINE §四 |
| 字号 16px 起步 | 核查类表格密度不够 | 12 / 13 / 14 / 16 / 20 五档 | UI_BASELINE §二（界面密度高于内容站） |

---

## 4. 七态对照

| 状态 | 按钮 `QPushButton` | 输入 `QLineEdit` | 勾选 `QCheckBox` | 表格行 |
|------|-------------------|-----------------|------------------|--------|
| 默认 | 白底 + `#CFD6DB` 描边 | 白底 + 描边 | 16px 方框 | 白底 / 隔行 `#FAFBFB` |
| 悬停 | 描边转主色、文字转主色 | 描边转主色 | 描边转主色 | 行底 `#EAF1FD` |
| 按下 | 底色 `#EAF1FD` | — | — | — |
| 焦点可见 | 2px `#175CD3` 描边（`margin:-1px` 免跳动） | 2px 主色描边 | 文字转主色 | 表体 1px 主色描边 |
| 禁用 | 灰底 + `#98A2AC` 文字 | 灰底 + 灰字 | 灰底、取消勾选标记 | — |
| 加载 | 主按钮转 loading（文字不变、禁止重复提交） | — | — | 进度条 + 「已完成 N / M 行」 |
| 空 / 错 | 错态用危险色文案 + 「重试」次按钮 | 错误态红框 + 就近提示 | — | 空态给文案与下一步动作，**不用空清单冒充「今天没医嘱」** |

七态已在主屏视觉骨架上逐态铺开并各有一张真实渲染截图（`docs/screenshots/skeleton-*.png`，
渲染脚本 `scripts/render_ui_states.py`）；本表是各控件的样式契约。

---

## 5. 控件覆盖

`theme.qss` 覆盖 **26 类**控件（机检要求 ≥ 10）：
`QMainWindow` `QDialog` `QWidget` `QFrame` `QLabel` `QPushButton` `QToolButton` `QCheckBox`
`QRadioButton` `QLineEdit` `QTextEdit` `QPlainTextEdit` `QComboBox` `QSpinBox`
`QTableView` `QHeaderView` `QTreeWidget` `QListWidget` `QTabBar` `QToolTip`
`QScrollBar` `QStatusBar` `QProgressBar` `QGroupBox` `QMenu` `QSplitter`。

**变体属性**（设置后需 `style().unpolish(w); style().polish(w)` 才会生效）：

| 属性 | 取值 | 用途 |
|------|------|------|
| `variant` | `primary` / `danger` / `ghost` / `subtle` | 按钮层级（每屏只保留一个 primary） |
| `variant`（进度条） | `slim` | 8px 细进度条（不显示文字，文字另置 QLabel） |
| `size` | `sm` / `lg` | 按钮高度 32 / 44 |
| `role` | `title` / `section` / `metric` / `muted` / `danger` / `warning` / `success` | QLabel 文本层级 |
| `role`（QFrame） | `card` / `sunken` / `drawer` / `divider` | 卡片底 / 次级面 / 行内抽屉 / 分隔线 |
| `invalid` | `true` | 输入框错误态（红框 + 就近提示） |

### 5.1 级联顺序：焦点环必须排在 variant 规则之后

Qt 样式表里，**属性选择器（`[variant="primary"]`）与伪状态（`:focus`）同权重时按源码顺序裁决**。
把 `QPushButton:focus` 写在 variant 规则之前，焦点环会被后面的 `[variant=...]` 盖掉 ——
实测表现是：聚焦前后整窗逐像素比对 **0 个像素不同**，焦点环根本不显示。

现在的写法（`theme.py` 模板末尾）：

```
QPushButton[variant="primary"]:focus,
QPushButton[variant="danger"]:focus { border: 2px solid {color.on_primary}; margin: -1px; }
QPushButton[variant="ghost"]:focus,
QPushButton[variant="subtle"]:focus { border: 2px solid {color.focus_ring}; margin: -1px; }
```

填充态按钮（蓝底 / 红底）用 **白环**（`on_primary`）——蓝底上的蓝环看不见；
浅底按钮用主色环。`tests/test_ui_skeleton.py::test_theme_qss_focus_rules_come_after_variants` 守住这个顺序。

---

## 6. 图标

- **库**：Lucide（ISC），SVG，随仓库提交，**运行期不联网**。
- **档位**：14 / 16 / 20px（`assets/icons/{14,16,20}/`），跟字号走。
- **着色**：源文件描边为 `currentColor`，`ui/icons.py` 在渲染时替换为实际颜色，
  一份资产可当浅色/深色/主色底用。
- **QSS 内嵌图**：`assets/ui/` 下是同几何的**预着色派生**（`arrow-down.svg` 下拉箭头、
  `check-on-primary.svg` 勾选标记）—— QSS 的 `image:` 不认 `currentColor`。
- **禁止 emoji 当图标**（机检 `EMOJI_ICON` 会扫）。
- 许可与来源见 `assets/icons/LICENSE.txt`。

---

## 7. 表格与数字（核查类产品的主界面）

- `QTableView` + `QAbstractTableModel`（**不用 `QTableWidget`**）。
- 表头固定 40px、高 12px 字；数据行 36px、13px 字；隔行 `#FAFBFB`。
- **数值列右对齐 + 等宽数字**：CSS 契约为 `tabular-nums`（`tokens.json →
  font.numeric_variant`），Qt 侧映射为 OpenType `tnum` 特性
  （`theme_loader.numeric_font()`），医嘱号、数量、一致率、耗时**不再跳字**。
- 超过 200 行分页（本产品每页 200 行），不虚拟滚动。
- 长文本截断 + tooltip + 行内抽屉展开原文行。

---

## 8. 字体、焦点与对比度

- 字体栈（离线，不联网加载）：
  `-apple-system, BlinkMacSystemFont, "PingFang SC", "HarmonyOS Sans SC",
  "Source Han Sans SC", "Noto Sans CJK SC", "Microsoft YaHei", system-ui, sans-serif`。
- 焦点环：2px `#175CD3`；`outline` 不禁用；焦点态不靠颜色单独承载（另有边框加粗）。
- 对比度抽检：正文 `#1A1F24` on `#FFFFFF`、次文字 `#5B6670` on `#FFFFFF`、
  主按钮文字 `#FFFFFF` on `#175CD3`，均 ≥ 4.5:1。

---

## 9. 视觉目标 vs 实测

| | 位置 | 说明 |
|---|------|------|
| 视觉目标 | `docs/concepts/视觉目标卡.md` | 结构化视觉目标卡（起始态 / 首个可用瞬间 / 成形态）；本环境无图像生成能力，**不伪造概念图** |
| 令牌层实测 | `docs/screenshots/theme-gallery-controls.png`、`theme-gallery-table.png` | **真实渲染**：离屏 Qt 加载 `theme.qss` 后 `grab()` 出来的图（脚本 `scripts/render_theme_gallery.py`） |
| 主屏骨架实测 | `docs/screenshots/skeleton-*.png`（7 张） | **真实渲染**：离屏 Qt 驱动真实鼠标 / 键盘事件（移动、按下不松开、置焦点）后抓屏（脚本 `scripts/render_ui_states.py`） |

诚实标注：`skeleton-*.png` 是**骨架态** —— 版面、令牌、七态、行内抽屉都已成型，
但表格里是脱敏占位数据（`<ORDER-0001>` 一类），**尚未接上真实批次与写回流程**。
成形态截图（真实批次数据、确认状态机、写回回执号）随数据链路落地后补齐。
样张中的表格为脱敏占位数据，不含真实住院号与药名。

## 9.1 主屏骨架的版面（任务 3 落地）

```
┌ 标题 + 批次副标题 ─────────────────────── [确认并写回] [导出清单] [重新拉取] ┐
│ ┌ 待确认 ─┐ ┌ 已回写 ─┐ ┌ 一致率 ─┐   ← 顶部三个大数字（状态锚点）        │
├──────────┴──────────┴──────────┴──────────────────────────────────────────┤
│ 待确认核查表（2/3 主位）            │ 已确认栏（1/3 次位）                │
│ QTableView + QAbstractTableModel    │ QListWidget（勾选图标 + 回执号）     │
│ 医嘱号│药品规格│剂量途径│触发条款│ │                                     │
│ 依据短引│操作                      │ 批次摘要卡片（输入/跳过/命中/…）     │
│ ── 行内抽屉 ──────────────────     │                                     │
│ 原始医嘱行 · 第 N 行 + 依据条款     │                                     │
├──────────────────────────────────────┴─────────────────────────────────────┤
│ 压缩 vs 不压缩 · 待确认条目集合一致率  ▓▓▓▓░░ 97%                          │
└────────────────────────────────────────────────────────────────────────────┘
```

| 决定 | 理由 |
|------|------|
| 核查表占 2/3、已确认栏占 1/3 | 一屏一个主角：药师的主要动作是「逐条确认待确认」，不是看已确认列表 |
| 表格用 `QTableView` + `QAbstractTableModel` | 逐格塞 widget 的写法在千级行下必然塌；分级标签另用委托画 |
| 分级（阻断 / 待裁定 / 提示）用**委托画标签**，不用模型颜色 | 带 QSS 时 Qt 一律从样式表解析单元格颜色，模型的 `ForegroundRole` / `BackgroundRole` 会被盖掉（实测） |
| 阻断行左端一条 3px 语义色竖条 | 视觉目标卡的「首行左端一条分级标记」；颜色是辅助，文字仍写着分级词 |
| 抽屉 240ms 进场，动效降级后瞬时 | 契约键 `prefers-reduced-motion`（见 §2.4） |
| 空态写「尚未取数」而非「今天没有医嘱」 | 空清单不得冒充业务事实；错态同理 |

### 9.2 离屏抓屏的一个坑

`QWidget.grab()` 抓**父窗口**时，子控件的**焦点环不会被画出来**（聚焦前后整窗逐像素
比对 0 差异）；单独 `grab()` 该控件则画得出来。所以焦点态截图是「整窗 + 单独抓焦点
控件」两张真实渲染合成的，不是手工描边。其余六个状态直接抓整窗。

---

## 10. 已知偏离（与 UI_BASELINE 的差异及理由）

| 偏离 | 理由 |
|------|------|
| QSS 用 `px` 字号（机检 `PX_FONT_SIZE` 告警） | Qt 样式表只支持 px 与关键字，不支持 `rem`；桌面端无浏览器字号偏好问题 |
| 阴影走 `QGraphicsDropShadowEffect` 而非 QSS | QSS 不支持 `box-shadow`；阴影令牌集中在 `tokens.json` |
| 不做 Web 四档视口 | 交付形态是桌面窗口，改为窗口尺寸档（1440 / 1024 / 768） |
| 不做深色主题 | 本轮只交付浅色；深浅两套令牌在 `TOKENS` 里按角色分层，后续加 `theme_dark.py` 不必改结构 |

---

## 11. 验收

```bash
python3 ../cf_ui_ref.py --audit .     # 0 error（当前 0 error / 1 warn：px 字号，Qt 限制）
python theme.py --check                # 令牌与生成物一致
python -m pytest tests/test_theme.py -q
```
