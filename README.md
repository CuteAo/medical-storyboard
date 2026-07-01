# 医学教学片分镜头自动生成系统

把一份**医学背景资料 docx + 一句教学需求**，自动变成**策划方案 + 分镜头脚本 + 每镜一张图 + 专业性审查报告**的端到端流水线。

参考案例：[F:\Claudecode\案例](../案例) 中的过敏性鼻炎+蝶翼神经节针刺教学片。

---

## 流程概览

对外 3 步，内部 5 步：

```
[输入]  背景资料.docx  +  教学需求.txt
   │
   ▼
┌─────────────────────────────────────────────┐
│ Step 1  文字脚本                            │
│   1.1 需求精炼  →  refined_requirements.json│
│   1.2 策划方案  →  plan.json + plan.docx    │
│   1.3 分镜头表  →  storyboard.json + .docx  │
└─────────────────────────────────────────────┘
   │
   ▼
┌─────────────────────────────────────────────┐
│ Step 2  图片生成                            │
│   每镜 prompt + negative prompt → API → PNG │
│   输出：images/shot_01.png ... shot_NN.png  │
└─────────────────────────────────────────────┘
   │
   ▼
┌─────────────────────────────────────────────┐
│ Step 3  专业性审查                          │
│   多模态模型对照「分镜文字 + 图片」          │
│   输出：review.json + review.md             │
└─────────────────────────────────────────────┘
```

每一步独立可单跑、可重跑、可手工修改中间产物。

---

## 安装

```bash
pip install -r requirements.txt
```

依赖：`openai` `python-docx` `pyyaml` `streamlit` `pillow` `requests` `pandas` `openpyxl`

---

## 配置

1. 复制 `config.example.yaml` 为 `config.yaml`
2. 按注释填入 API key 和 endpoint

支持的 LLM 后端（任选一个）：
- OpenAI（gpt-4o / gpt-4o-mini）
- DeepSeek（deepseek-chat / deepseek-reasoner）
- 智谱（glm-4 系列）
- 月之暗面（kimi 系列）
- 任何 OpenAI 兼容的 endpoint

支持的图片后端：
- OpenAI DALL-E 3
- 阿里通义万相（tongyi）
- 字节即梦（jimeng）
- 任何返回图片 URL/base64 的 HTTP API（自定义适配器）

支持的审查后端：
- OpenAI GPT-4o (vision)
- Anthropic Claude Sonnet (vision)
- 智谱 GLM-4V

---

## 快速开始

### Web 界面（推荐）

```bash
streamlit run app.py
```

浏览器里上传背景资料 + 写需求，点"开始生成"，每一步进度可见。

### 命令行

```bash
python cli.py \
  --background "F:\Claudecode\案例\相关背景资料.docx" \
  --requirement "F:\Claudecode\案例\需求.docx" \
  --output ./output/my_project
```

### 单步重跑

```bash
# 只重跑分镜头（用已生成的策划方案）
python cli.py --step storyboard --project my_project

# 只重跑某些镜头的图片
python cli.py --step image --project my_project --shots 5,7,12

# 只重跑审查
python cli.py --step review --project my_project
```

---

## 输出结构

```
output/{project_name}/
├── 00_inputs/
│   ├── background.txt           # 从 docx 提取的纯文本
│   └── requirement.txt
├── 01_refined_requirements.json # 结构化需求
├── 02_plan.json                 # 策划方案 JSON
├── 02_plan.docx                 # 策划方案 Word
├── 03_storyboard.json           # 分镜头 JSON
├── 03_storyboard.docx           # 分镜头 Word（12列表格）
├── 03_storyboard.xlsx           # 分镜头 Excel
├── 04_image_prompts.json        # 每镜的 prompt + negative
├── 04_images/
│   ├── shot_01.png
│   ├── shot_02.png
│   └── ...
├── 04_grid.png                  # 拼接的分镜网格图（参考案例样式）
├── 05_review.json               # 审查报告 JSON
├── 05_review.md                 # 审查报告 Markdown
└── final_report.pdf             # 总报告（含图+字+审查）
```

---

## 项目结构

```
medical_storyboard/
├── README.md
├── requirements.txt
├── config.example.yaml
├── config.yaml                  # 用户的 API key（gitignored）
├── prompts/
│   ├── 01_refine_requirements.md
│   ├── 02_plan.md
│   ├── 03_storyboard.md
│   ├── 04_image_prompt.md
│   └── 05_review.md
├── src/
│   ├── __init__.py
│   ├── config.py                # 配置加载
│   ├── llm.py                   # LLM 客户端（OpenAI 兼容）
│   ├── image_gen.py             # 图片生成适配器
│   ├── vision.py                # 多模态审查
│   ├── docx_io.py               # docx 读写
│   ├── pipeline.py              # 流水线协调
│   └── steps/
│       ├── step1_refine.py
│       ├── step2_plan.py
│       ├── step3_storyboard.py
│       ├── step4_image.py
│       └── step5_review.py
├── app.py                       # Streamlit Web UI
├── cli.py                       # 命令行入口
├── examples/                    # 示例脚本
└── output/                      # 运行产物
```

---

## 设计原则

1. **每步独立**：5 个步骤每个都是纯函数，输入 JSON 输出 JSON。可单跑、可重跑、可换实现。
2. **中间产物全保留**：每步生成的 JSON / docx 都写盘。哥哥可以手工改完再继续。
3. **API 解耦**：LLM/图片/审查后端通过配置切换，不动业务代码。
4. **失败可恢复**：图片生成断了重跑只补缺失的镜头；审查失败不阻塞前面产物。
