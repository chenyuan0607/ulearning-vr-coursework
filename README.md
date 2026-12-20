# ulearning-vr-coursework

用于完成优学院「新时代实践教育」平台（数字马院 / `720vr.moocpeople.cn`）思政课 **VR 全景创作 / 虚拟仿真资源作业** 的 Agent Skill。

覆盖登录后的全流程：课程任务速读 → 账号一致性核验 → 公共场馆选景 → 跨平台并发备素材（16:9 封面 + 语音解说）→ 单回合上传建作品导场景 → 四象限固定坐标批量配热点 → 首末景预览自检并提交审核 → 自动附带 220–260 字原创心得体会。

## 核心特点

- **账号一致性硬门禁**：每次跨站跳转或重登必核对姓名/学号，发现不一致立即停止一切写操作。
- **极速低耗流程**：课程页 3 步速读、单景脚本合并、常用长征场馆免探馆速查、分批复用执行。
- **跨平台素材工具**：内置 [`scripts/prepare_assets.py`](scripts/prepare_assets.py)，自动校验 `script_plan.json`、生成 `1200×675` 封面（≤ 1MB）与 `edge-tts` 并发 `.mp3` 解说。
- **开源友好**：无个人隐私信息、无硬编码本机路径，兼容 Antigravity、Claude Code、Codex 等支持 `SKILL.md` 的 Agent 工具。

## 目录结构

```text
ulearning-vr-coursework/
├── SKILL.md                          # 主技能指令（精简核心流程与硬门禁）
├── README.md                         # 项目说明与使用指南
├── LICENSE                           # MIT 许可证
├── .gitignore                        # Git 忽略配置
├── scripts/
│   └── prepare_assets.py             # 跨平台并发素材生成脚本（封面 + TTS 配音 + 校验）
├── references/
│   ├── venues-and-specs.md           # 平台入口、常用场馆速查与作品规格详表
│   ├── editor-and-troubleshoot.md    # 四象限固定坐标、单景复用序列与高频坑点
│   └── reflection-guide.md           # 220–260 字原创心得体会撰写指南
└── examples/
    └── script_plan.example.json      # 脱敏示例配置（2 景示范）
```

## 安装方法

将本仓库克隆或复制到对应 Agent 的 skills 目录：

- **Antigravity**：`~/.gemini/config/skills/ulearning-vr-coursework/`
- **Claude Code**：`~/.claude/skills/ulearning-vr-coursework/`
- **Codex**：`~/.codex/skills/ulearning-vr-coursework/`

```bash
git clone https://github.com/<your-username>/ulearning-vr-coursework.git ~/.gemini/config/skills/ulearning-vr-coursework
```

## 配套脚本使用（可选）

### 安装依赖

```bash
pip install edge-tts pillow
```

- 封面渲染需本机安装 Chrome / Chromium / Edge（无浏览器时可手动准备 `1200×675` JPG，≤ 1MB）。
- macOS 额外支持 `sips` 图片转换、`afinfo` 时长检测，以及 `say` + `afconvert` + `lameenc` 离线配音兜底。
- Linux / Windows 推荐安装 `ffprobe`（或 `pip install mutagen`）用于自动校验音频时长。

### 运行示例

```bash
# 仅校验 JSON 结构与字数规范
python3 scripts/prepare_assets.py --plan examples/script_plan.example.json --check-only

# 生成封面与全部场景语音解说
python3 scripts/prepare_assets.py --plan examples/script_plan.example.json --out ./output

# 同时将产物同步复制到浏览器自动化上传目录
python3 scripts/prepare_assets.py \
  --plan ./script_plan.json \
  --out ./output \
  --copy-to /path/to/uploads
```

## 适用触发词

在支持该 Skill 的 Agent 中提到以下关键词即可触发：

- `数字马院`、`VR全景作业`、`VR视频作业`、`720vr`、`长征精神VR`、`优学院 VR 创作`

## 合规与学术诚信声明

- 本项目仅供个人学习与课程辅助效率提升使用，请遵守所在高校课程考核与平台规范。
- 严禁操作他人账号、代他人提交、复用同一作品换皮多交或代做计分答题。
- 若使用脚本或语音工具辅助生成封面/配音，请在作品简介与末景文本热点中如实说明。

## License

[MIT](LICENSE)
